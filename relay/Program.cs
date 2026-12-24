using System.Diagnostics;
using System.Text.Json;
using System.Globalization;
using System.Runtime.InteropServices;

// A per-launch stdio adapter. Only a matched composer prediction can leave memory.
internal interface IReader {
    void Line(bool fromClient, ReadOnlySpan<byte> line);
}
internal sealed class Sample(string thread, string turn, string output, string logs, int desktopPid) : IReader
{
    string? pending;
    string? awaitingTurn;
    readonly bool next=thread=="next";
    bool complete;
    bool seen;
    readonly object gate=new();
    bool releasing;
    public void Finish(string state) {
        lock (gate) {
            if (complete) return;
            Volatile.Write(ref complete,true);
            State(state);
        }
    }
    readonly DateTimeOffset start = DateTimeOffset.UtcNow;
    static string? Str(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object &&
        e.TryGetProperty(key,out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static bool Prop(JsonElement e, string key, out JsonElement value) {
        value=default;
        return e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key,out value);
    }
    public void State(string name) {
        try { File.WriteAllText(Path.Combine(output,"state.txt"),name); } catch (IOException) {} catch (UnauthorizedAccessException) {}
    }
    public void Line(bool fromClient, ReadOnlySpan<byte> line) {
        if (Volatile.Read(ref complete)) return;
        if (DateTimeOffset.UtcNow-start>TimeSpan.FromMinutes(10)) {Finish("expired"); return;}
        if (fromClient && line.IndexOf("thread/sample"u8)<0 && (seen || line.IndexOf("thread/resume"u8)<0)
            && !(next && !seen && line.IndexOf("turn/start"u8)>=0)) return;
        if (!fromClient && Volatile.Read(ref pending)==null && Volatile.Read(ref awaitingTurn)==null) return;
        try {
            using var doc=JsonDocument.Parse(line.ToArray());
            var msg=doc.RootElement;
            if (!Prop(msg,"id",out var id) || id.ValueKind is not (JsonValueKind.Number or JsonValueKind.String)) return;
            var key=id.GetRawText();
            if (fromClient) {
                if (!Prop(msg,"params",out var p)) return;
                if(next && !seen && Str(msg,"method")=="turn/start" &&
                   Str(p,"threadId") is string selected && Guid.TryParseExact(selected,"D",out _) &&
                   Prop(p,"input",out var input) && input.ValueKind==JsonValueKind.Array &&
                   input.EnumerateArray().Any(item=>Str(item,"type")=="text") &&
                   !(Str(p,"turnTrigger")??"").StartsWith("automation",StringComparison.Ordinal)) {
                    seen=true; thread=selected;
                    Volatile.Write(ref awaitingTurn,key);
                    State("turn-requested"); return;
                }
                if (Str(p,"threadId")!=thread) return;
                if (!seen && Str(msg,"method")=="thread/resume") {seen=true; State("thread-requested"); return;}
                if (Str(msg,"method")!="thread/sample") return;
                if (Str(p,"threadSource")!="composer_predictions" || Str(p,"turnTrigger")!="composer_predictions"
                    || Str(p,"threadId")!=thread || Str(p,"expectedTurnId")!=Volatile.Read(ref turn)) return;
                lock(gate) {
                    if (complete) return;
                    if (pending!=null || releasing) {
                        Volatile.Write(ref complete,true);
                        State("ambiguous-samples");
                        return;
                    }
                    Volatile.Write(ref pending,key);
                    State("request-matched");
                }
                return;
            }
            if (Prop(msg,"method",out _)) return;
            if (next && key==Volatile.Read(ref awaitingTurn)) {
                Volatile.Write(ref awaitingTurn,null);
                if(Prop(msg,"result",out var res) && Prop(res,"turn",out var started) &&
                   Str(started,"id") is string idValue && Guid.TryParseExact(idValue,"D",out _)) {
                    Volatile.Write(ref turn,idValue);
                    State("turn-matched");
                } else { Volatile.Write(ref complete,true); State("turn-unavailable"); }
                return;
            }
            if (key!=Volatile.Read(ref pending)) return;
            lock(gate) {
                if (complete) return;
                Volatile.Write(ref pending,null);
                if (!Prop(msg,"result",out var r) || Str(r,"sourceTurnId")!=turn ||
                    Str(r,"text") is not { } text) { State("no-result"); return; }
                try {
                    using var body=JsonDocument.Parse(text);
                    var suggestion=Str(body.RootElement,"suggestion");
                    if (string.IsNullOrWhiteSpace(suggestion)) { State("no-suggestion"); return; }
                    releasing=true;
                    var received=DateTimeOffset.UtcNow;
                    State("response-matched");
                    _=Task.Run(()=>Release(suggestion,received));
                } catch(JsonException) { State("invalid-suggestion"); }
            }
        } catch (JsonException) { /* Invalid observations don't affect forwarding. */ }
    }
    // The response precedes the app's suppression check. Never persist unapproved text.
    async Task Release(string value, DateTimeOffset received) {
        for(int i=0;i<100;i++) {
            await Task.Delay(350);
            if (Volatile.Read(ref complete)) return;
            try {
                bool allowed=false;
                string marker=$" info [cumberbatch] cumberbatch_safety_decision sourceThreadId={thread} sourceTurnId={turn} suppressed=";
                foreach(var file in Directory.EnumerateFiles(logs,$"codex-desktop-*-{desktopPid}-t0-*.log",SearchOption.AllDirectories)) {
                    if(File.GetLastWriteTimeUtc(file)<received.UtcDateTime.AddSeconds(-1)) continue;
                    using var fs=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);
                    if (fs.Length>1024*1024) fs.Seek(-1024*1024,SeekOrigin.End);
                    using var sr=new StreamReader(fs);
                    while(sr.ReadLine() is { } line) {
                        int j=line.IndexOf(marker,StringComparison.Ordinal);
                        if(j<1 || !DateTimeOffset.TryParse(line[..j],CultureInfo.InvariantCulture,DateTimeStyles.AssumeUniversal,out var time)
                            || time<received.AddMilliseconds(-5) || time>DateTimeOffset.UtcNow.AddSeconds(1)) continue;
                        var decision=line[(j+marker.Length)..].Split(' ')[0];
                        if(decision=="true") { Finish("suppressed"); return; }
                        if(decision=="false") allowed=true;
                    }
                }
                if (allowed) lock(gate) {
                    if (complete) return;
                    string path=Path.Combine(output,"prediction.json");
                    var tmp=path+"."+Environment.ProcessId+".tmp";
                    File.WriteAllText(tmp,JsonSerializer.Serialize(new {source="thread/sample",threadId=thread,sourceTurnId=turn,received,suggestion=value}));
                    File.Move(tmp,path,true);
                    Volatile.Write(ref complete,true);
                    State("captured");
                    return;
                }
            } catch (IOException) {} catch (UnauthorizedAccessException) {}
        }
        Finish("no-desktop-confirmation");
    }
}

// Complete original chunks go to the destination, including CRLF and overlong lines.
internal sealed class Framer(IReader sample,bool fromClient)
{
    readonly MemoryStream line=new();
    bool skip;
    public void Feed(ReadOnlySpan<byte> chunk) {
        while (!chunk.IsEmpty) {
            int end=chunk.IndexOf((byte)10);
            var part=end<0 ? chunk : chunk[..end];
            if(line.Length+part.Length>1024*1024) skip=true;
            if(!skip) line.Write(part);
            if(end<0) break;
            if(!skip) sample.Line(fromClient,line.GetBuffer().AsSpan(0,(int)line.Length));
            line.SetLength(0);
            skip=false;
            chunk=chunk[(end+1)..];
        }
    }
}

internal static class Program
{
    [DllImport("kernel32.dll")] static extern IntPtr CreateJobObjectW(IntPtr attributes, IntPtr name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr handle, int kind, byte[] info, int size);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    // Bind only this invocation's exec-server to its adapter. Windows closes the job on adapter exit.
    static void BindExecLifetime() {
        IntPtr job=CreateJobObjectW(IntPtr.Zero,IntPtr.Zero);
        byte[] limits=new byte[144]; // JOBOBJECT_EXTENDED_LIMIT_INFORMATION, x64
        BitConverter.GetBytes(0x2000u).CopyTo(limits,16);
        if (job==IntPtr.Zero || !SetInformationJobObject(job,9,limits,limits.Length) ||
            !AssignProcessToJobObject(job,Process.GetCurrentProcess().Handle)) throw new IOException("Cannot bind test helper lifetime.");
    }
    static async Task Pump(Stream src, Stream dst, Framer? observer) {
        byte[] buffer=new byte[65536];
        int count;
        try {
            while((count=await src.ReadAsync(buffer))>0) {
                try { observer?.Feed(buffer.AsSpan(0,count)); } catch (Exception) { /* Always forward. */ }
                await dst.WriteAsync(buffer.AsMemory(0,count));
                await dst.FlushAsync();
            }
        } finally { dst.Close(); }
    }
    static string Env(string key) => Environment.GetEnvironmentVariable("AUTOME_"+key)??"";
    static async Task<int> Main(string[] args) {
        string cli=Env("REAL_CLI");
        if(!Path.IsPathFullyQualified(cli) || !File.Exists(cli) ||
           string.Equals(cli,Environment.ProcessPath,StringComparison.OrdinalIgnoreCase)) return 64;
        bool observe=args.Contains("app-server") && Directory.Exists(Env("OUT")) &&
            ((Env("THREAD")=="next" && Env("TURN")=="next") ||
            (Guid.TryParseExact(Env("THREAD"),"D",out _) && Guid.TryParseExact(Env("TURN"),"D",out _)));
        // Reconnects in the same run must not arm a second reader or replace the result.
        if(observe) {
            try { using var claim=File.Open(Path.Combine(Env("OUT"),"relay.claim"),FileMode.CreateNew,FileAccess.Write); }
            catch(IOException) { observe=false; }
            catch(UnauthorizedAccessException) { observe=false; }
        }
        var options=new ProcessStartInfo(cli) { UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true };
        foreach(var arg in args) options.ArgumentList.Add(arg);
        if (args.Contains("app-server") && Env("GUIDED")=="1") {
            // Separate test desktop only. Preserve the user's message byte for byte.
            foreach (var setting in new [] {
                "sandbox_mode=\"read-only\"",
                "approval_policy=\"on-request\"",
                "features.shell_tool=false",
                "features.unified_exec=false",
                "web_search=\"disabled\"",
                "developer_instructions=\"This isolated planning session is text only. Respond to the user's request with a concise practical plan. Do not use tools, inspect or modify files, install anything or take external actions, including on follow-up turns.\""
            }) {
                options.ArgumentList.Add("-c");
                options.ArgumentList.Add(setting);
            }
        }
        foreach(var key in options.Environment.Keys.Where(k=>k.StartsWith("AUTOME_")).ToArray()) options.Environment.Remove(key);
        options.Environment.Remove("CODEX_CLI_PATH");
        options.Environment["CODEX_APP_RUNTIME_CLI_PATH"]=cli;
        if(args.Contains("exec-server")) BindExecLifetime();
        using var child=Process.Start(options)!;
        var stderr=Task.Run(()=>Pump(child.StandardError.BaseStream,Console.OpenStandardError(),null));
        // Launcher writes the exact desktop main PID into this invocation's private folder.
        var pidFile=Path.Combine(Env("OUT"),"desktop.pid");
        int pid=0;
        for (int i=0;observe && i<30 && pid==0;i++) {
            try { int.TryParse(File.ReadAllText(pidFile).Trim(),out pid); } catch(IOException){}
            if(pid==0) await Task.Delay(30);
        }
        var sample=new Sample(Env("THREAD"),Env("TURN"),Env("OUT"),Env("LOGS"),pid);
        if(observe && pid<=0) { sample.State("missing-desktop-pid"); observe=false; }
        using var expiry=observe?new Timer(_=>sample.Finish("expired"),null,TimeSpan.FromMinutes(10),Timeout.InfiniteTimeSpan):null;
        if(observe) sample.State("connected");
        if(observe && Env("GUIDED")=="1")
            File.WriteAllText(Path.Combine(Env("OUT"),"guided"),pid.ToString());
        IReader reader=observe && Env("MULTI")=="1" ? new MusicSession(Env("OUT"),Env("LOGS"),pid) : sample;
        var input=Task.Run(()=>Pump(Console.OpenStandardInput(),child.StandardInput.BaseStream,observe?new Framer(reader,true):null));
        var output=Task.Run(()=>Pump(child.StandardOutput.BaseStream,Console.OpenStandardOutput(),observe?new Framer(reader,false):null));
        var exit=child.WaitForExitAsync();
        var first=await Task.WhenAny(input,output,exit);
        if (observe && first!=exit && await Task.WhenAny(exit,Task.Delay(5000))!=exit && !child.HasExited) child.Kill();
        await exit;
        try { await Task.WhenAll(output,stderr); } catch(IOException) {}
        return child.ExitCode;
    }
}
