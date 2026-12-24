using System.Text.Json;

// Passive observer. Each watch file is armed with a specific, verified user
// turn in a new music chat. Never use a different source turn on a retry.
internal sealed class MusicSession(string output, string logs, int pid) : IReader {
    readonly object gate=new();
    readonly DateTimeOffset deadline=DateTimeOffset.UtcNow.AddMinutes(12);
    int index;
    string? thread, turn;
    Sample? current;
    bool stopped;

    void Stop(){
        stopped=true;
        current?.Finish("interrupted");
        File.WriteAllText(Path.Combine(output,"interrupted"),"stop");
    }
    public void Line(bool client, ReadOnlySpan<byte> line) {
        lock(gate) {
            if(stopped || DateTimeOffset.UtcNow>deadline) return;
            if(!client){ current?.Line(false,line); return; }
            if(line.IndexOf("thread/sample"u8)<0 && line.IndexOf("turn/interrupt"u8)<0 &&
               line.IndexOf("turn/steer"u8)<0) return;
            try {
                using var d=JsonDocument.Parse(line.ToArray());
                var m=d.RootElement;
                if(!m.TryGetProperty("method",out var method))return;
                if(method.GetString() is "turn/interrupt" or "turn/steer"){Stop();return;}
                if(method.GetString()!="thread/sample")return;
                string watch=Path.Combine(output,"watch"+(index+1));
                if(index<3 && File.Exists(watch)){
                    string[] pair=File.ReadAllText(watch).Trim().Split(' ');
                    if(pair.Length!=2 || !Guid.TryParseExact(pair[0],"D",out _) ||
                       !Guid.TryParseExact(pair[1],"D",out _) ||
                       (thread!=null && thread!=pair[0]) || turn==pair[1]){Stop();return;}
                    thread=pair[0];turn=pair[1];index++;
                    string folder=Path.Combine(output,"step"+index);
                    current=new Sample(thread,turn,folder,logs,pid);
                    current.State("watching");
                }
                current?.Line(true,line);
            } catch(JsonException) {} catch(Exception e) when(e is IOException or UnauthorizedAccessException){
                stopped=true;
                try { Stop(); } catch(IOException) {} catch(UnauthorizedAccessException) {}
            }
        }
    }
}
