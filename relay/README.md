# AutoMe direct relay

Windows x64, the Windows Store desktop app and the x64 .NET 10 runtime are required. Build the adapter from the project root with the .NET 10 SDK using `dotnet build relay -c Release`. No installation, MCP server, screen capture, keystrokes or admin rights are required.

## Start

After building, return to the project root. Double-click **AutoMe-Relay.cmd**. A separate copy of the desktop client opens and shares your normal Codex account and local thread store. The launch creates a separate Electron profile. The CLI path override applies only to the test process tree.

**Next-turn mode** watches the first text-bearing turn/start request in that client for ten minutes. Use one chat in this window. It ignores explicit automation triggers. An app-generated turn that fits the same criteria could be selected. The relay never creates a prompt. A normal turn uses normal account allowances. Prediction is optional and may be missing. This binding has been tested with simulated protocol traffic.

**Existing-thread mode** was tested live. If you know the IDs of a local thread and its latest completed turn, use the following in PowerShell from the extracted root.

~~~powershell
.\relay\preview.ps1 -Thread <thread-uuid> -Turn <turn-uuid>
~~~

Wait until the second client finishes loading, then select the matching thread in its sidebar. The original app can keep a thread locked. Choose an idle thread if you see an active writer error. The lower-level launch.ps1 also supports opening a deep link immediately, which did not reliably trigger predictions on the test machine.

## How to stop

Choose **File → Quit ChatGPT** inside the test window. Closing the console only stops the status display. Closing a window with X can leave the desktop process in the tray. The original installation is unchanged.

## What it reads

The adapter forwards standard input, output and errors to the bundled CLI. It observes bounded JSON lines for the selected thread and turn, matches the composer_predictions thread/sample request ID against the response, and reads the suggestion field of the returned JSON. It writes the text only after the app's own log matches the source IDs, app process, time and an unsuppressed decision. This diagnostic marker can change across app builds. A positive decision does not guarantee display.

Status and the one confirmed suggestion with its thread and turn IDs are saved in the printed run folder under %LOCALAPPDATA%\AutoMe\relay. The folder can also contain a desktop profile with local app state. Keep that folder private. After quitting the test client, remove the run folder to discard its files. The relay does not write a raw protocol transcript or log input prompts. The desktop app and Codex retain their own normal histories and diagnostics.

## Tests and limitations

Tested against desktop 26.1218.5643.0 and bundled codex-cli 0.180.0-alpha.5. On the verified existing-thread run, the response supplied 165 characters. The app confirmed the same source and displayed that text. Independent OCR added a space at one line break. No chat content or account IDs are included in the release.

For a local source build use `dotnet build relay -c Release`. To reproduce the isolated protocol tests, install Python 3.10 or later and the .NET 10 SDK, set AUTOME_TEST_CLI to the absolute path to your bundled codex.exe and run `python relay/verify_relay.py`. This exercises fixtures plus a real version and initialize handshake. It sends no model requests. The app-specific prediction method is an internal interface. The general protocol is described in the [app-server documentation](https://developers.openai.com/codex/app-server/).
