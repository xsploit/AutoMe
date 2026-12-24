# AutoMe 0.2 · Windows desktop preview

Extract the full ZIP. Leave one desktop chat visible with the composer empty and **Show predictions** enabled. When the gray suggestion appears, double-click **AutoMe.cmd** within ten minutes. The console prints the text. This mode works without plugin installation and does not save the preview.

The companion checks desktop route and prediction logs, verifies an empty “Work with Codex” field through Windows UI Automation, and captures the app window in memory. It sends only the editor rectangle to local Windows OCR. It waits for the caret to blink off and checks the reading at two scales. It never presses Tab, changes focus, sends a message or requests a model response.

This is a reading of visible text. Both OCR passes can make the same mistake. A clipped suggestion, delayed route logs, changed window or different app version can lead to a missed or incorrect reading. Never treat a suggestion as permission. Tested on Windows PowerShell 5.1 with English OCR, Python 3.10 and the Windows Store Codex desktop app.

## Optional one-turn plugin

Requires Windows, Python 3.10+ as `python`, Codex CLI with plugin support and the desktop app with **Show predictions** on. Extract the whole archive first. In PowerShell at the extracted root, run

```powershell
codex plugin marketplace add "$PWD"
codex plugin add autome@autome-local
```

Review the installed command in **Settings → Hooks**. Codex skips untrusted hooks. Only trust it after checking the source. Reopen the app if needed for plugin discovery.

1. Ask **Use AutoMe watch for this turn** to start one local reader. **AutoMe arm** selects only an event target. The next Stop within ten minutes records the thread and turn IDs.
2. Keep the chat visible with an empty composer for several seconds after the suggestion appears. The watcher has 75 seconds after Stop. Ask **AutoMe status** to read the captured text.
3. **AutoMe cancel** removes the selection for the current chat. To uninstall, run `codex plugin remove autome@autome-local`, then `codex plugin marketplace remove autome-local`.

Watch stores one plain-text suggestion, identifiers and timing per selected thread in `%LOCALAPPDATA%\AutoMe\v1` until cancellation or rearming. AutoMe checks up to 20 recent desktop logs locally. Cancel before uninstalling to remove the saved text.

| Result | Meaning |
| --- | --- |
| native-candidate | The app logged a nonempty prediction that passed this suppression check for the selected turn. |
| suppressed | At least one matching event was suppressed. This wins even if another passed. |
| no-matching-event | No matching marker was found. Timing, sampling, app version, log rotation or settings can affect this. |
| waiting-for-stop | Still armed. If the reply already ended, check hook trust and plugin loading. |
| desktop-logs-unavailable | The expected Windows Store app logs were absent. |
| armed-for-one-stop | The observer is ready for one Stop. |
| watching-one-turn | The local reader started. Keep the desktop chat open. |
| capture-timeout | No matching readable text arrived in the watch window. Try the one-click launcher while the suggestion is visible. |
| arm-expired | No matching Stop arrived within ten minutes. Check trust, plugin loading and the Python command. |
| not-armed | No pending or saved target in this thread. |
| invalid-target | Saved identifiers failed validation. Cancel and arm again. |
| cleared | The current thread selection was removed. |

## What I verified

Run `python verify.py --require-real` from the extracted folder. It installs the plugin into a disposable profile, checks app-server hook and skill discovery and runs the installed command directly with synthetic Stop inputs and a supplied PLUGIN_ROOT. It checks historical desktop event IDs against local turn metadata in read-only mode. It leaves hook trust untouched and submits no turns.

Run `python verify_visible.py` only with a wanted suggestion visible. It compares the live reading with another capture using temporary replay of Stop and real log metadata. This checks the worker and status path. It cannot prove the desktop app will keep a watch process alive after a command exits.

The historical test cannot confirm live hook delivery, that the app supplies PLUGIN_ROOT as documented, or that the hook session ID always matches the skill thread ID on forks and resumed sessions. Those require a trusted desktop run. To verify manually, arm as above, wait until a Tab suggestion appears and check status. A matching candidate verifies event detection only.

On desktop build 26.1218.5643.0, the composer requests a sample after turn completion. The request uses `thread/sample` with the source `composer_predictions`. Desktop holds the returned text in memory. The composer renders it in an inert, accessibility-hidden element. The Windows log marker `cumberbatch_safety_decision` contains the source IDs and a suppression flag. This is an internal diagnostic format that may change. The separate experimental `thread/prediction/request` returned “not implemented yet” in the bundled runtime.

The [Codex hook contract](https://learn.chatgpt.com/docs/hooks#stop) allows a Stop hook to request another prompt before stopping. Waiting there for a post-completion prediction would block the event we need. [Plugin packaging](https://developers.openai.com/plugins/build/plugins) supports local lifecycle hooks.
