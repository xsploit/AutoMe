# T3 workflow

For a single-provider loop without T3, see [standalone loops](../docs/Loops.md). This paired workflow starts manually and accepts one plain-text goal. Claude Code takes odd turns with tools disabled. The Codex app server takes even turns with a read-only sandbox. T3 asks a separate Codex agent to evaluate the goal at turn three, at turn six or sooner if a suggestion is held. A held suggestion stays held even if the supervisor recommends continuing.

## Windows setup

You need T3 Code Nightly with workflow support, Python 3.10+, Node.js, Claude Code and a native Codex CLI with app-server sampling. Sign in with both providers first. This adapter follows the T3 Nightly 20261223.6670 interface. The example uses Claude's `sonnet` alias and `gpt-6.3-astra` for the T3 supervisor. The reviewer uses the Codex default unless AUTOME_CODEX_MODEL is set. Check model availability on your account before running.

From the root of your checkout run

```powershell
python t3-autome/setup.py
```

If an executable is outside PATH, supply the full paths with `--codex`, `--claude` or `--node`. Use native .exe files. The installer creates local path files in t3-autome, a pointer under `~/.t3/autome-guided.path` and a workflow under `~/.t3/workflows/autome-guided.ts`. It refuses to overwrite a different installation and never starts a run. Keep the checkout in place. Restart T3 if discovery requires it.

## Run

This command starts a real conversation. It passes your goal, earlier answers and suggestions between providers.

```powershell
python t3-autome/start.py "Write a two-line welcome sign for a tool library." --mode each
```

To generate code and have Codex review it, add `--code`. For example, the following command lets GPT decide whether to extend the first three turns to six.

```powershell
python t3-autome/start.py "Build a small CSV parser" --mode gpt --code
```

The worker writes [versioned source snapshots](../docs/Loops.md#where-the-code-goes). The reviewer sees those files and cannot write revisions. No generated code runs automatically.

| Mode | Handoff policy |
| --- | --- |
| `each` | Default. T3 asks you to continue, replace the draft or stop. |
| `batch` | Up to three turns, then a GPT check and your approval before another batch. |
| `gpt` | GPT may approve a second batch automatically. Six turns maximum. |

T3 holds missing suggestions, repeated prompts, flagged action requests and unsupported text. A missing supervisor result ends the workflow. Checks are conservative and cannot determine intent perfectly. The supervisor receives text instructions to avoid tools. Use ordinary T3 permission controls.

Open AutoMe.html and follow a run folder to inspect progress. Approvals happen inside T3. Stop a live workflow there. Closing the viewer only ends observation.

## Local data

Each session writes prompts, completed turn records and decisions to `runs/<session>/`. A completed turn may be reused on retry. An interrupted turn without a receipt is held to avoid another potentially billable request. Provider histories are separate. Keep run folders private.

To uninstall, stop active runs and remove this workflow's copy and pointer from your T3 profile after confirming they belong to this checkout. Setup does not install any scheduled task.
