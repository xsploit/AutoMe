# One prompt, then autocomplete

Give Claude or Codex a goal. AutoMe reads Claude Code's streamed `prompt_suggestion` event or requests `thread/sample` for the completed Codex turn. A valid suggestion becomes the next prompt unchanged. A prediction is a guess about what you want and carries no permission to act.

## Run from the repository root

For an interactive coding loop, run `node start.mjs` or double-click **AutoMe.cmd** on Windows. Choose verified coding, paired review or a solo provider. The launcher asks before starting a live run. For verification, supply your trusted checker path. The [clock example](#verification-rounds) uses `examples/check-clock.mjs`. For explicit turn limits, existing input files or discussion without code, use the commands below.

Use Node.js 22 or newer. Install and sign in to the CLI for the provider you choose. The standalone runner needs no npm packages or T3 installation. Live runs use your provider accounts. The Windows setup expects native executables. Set `AUTOME_CLAUDE` or `AUTOME_CODEX` to an absolute executable path if the command is outside PATH. The standalone runner also recognizes paths saved by the T3 installer.

```powershell
# Claude predicts its own follow-up and continues in the same session
node loop.mjs "Build a tiny JavaScript date formatter" --provider claude --code

# Codex predicts its own follow-up and resumes the same thread
node loop.mjs "Build a tiny JavaScript date formatter" --provider codex --code

# Claude writes, Codex reviews, Claude revises
node loop.mjs "Build a tiny JavaScript date formatter" --provider review --code --turns 3

# Discuss a question without saving any generated project files
node loop.mjs "Plan a first visit to a tool library" --provider codex
```

**The standalone runner sends follow-ups automatically.** It defaults to three total turns, including the initial goal. You can choose one to six turns. A missing or repeated suggestion, flagged action, interrupted provider or reached cap stops the run. The wording filter is conservative and cannot reliably detect every risky or irrelevant request. Press Ctrl+C to exit or create a file named STOP in the printed run folder to stop between turns. A submitted turn may finish.

In solo mode the same provider receives its own predictions. In review mode the next provider receives the exact suggestion and the previous turns as context. The reviewer also receives the current project files. Choose the [T3 workflow](../t3-autome/README.md) for approvals or an additional GPT supervisor.

## Verification rounds

Choose `--provider verify` for a standalone Claude → local test → Codex cycle. This implies coding mode. The default is six provider turns, or three complete rounds. Use `--turns 2` or `--turns 4` for a shorter run. You can still supply `--file` inputs.

```powershell
node loop.mjs "Write clock.json with a JavaScript regex string named pattern matching only valid 24-hour HH:MM times." --provider verify --check examples/check-clock.mjs
```

1. Claude writes a snapshot. AutoMe gives its contents to your checker. A missing revision holds the run.
2. Codex reviews the same source against the original goal and the check result. A valid Claude Code `prompt_suggestion` goes to Codex verbatim. If Claude is silent, the review uses the original goal. A flagged or repeated Claude draft is withheld and blocks further edits.
3. A passing check and a Codex `PASS` complete the run. `STOP` ends it. Otherwise, only a valid, fresh Codex `thread/sample` tied to the review can start another revision. Claude receives this exact text as the next user message. Test evidence and review findings travel separately as context. A missing, structured, repeated or flagged Codex prediction holds the run. No generated commands are executed.
4. Watch the printed folder in AutoMe.html. Each `check-N.json` records the checker and snapshot hashes, pass flag and evidence. The following Codex turn stores the verdict. `result.json` names the latest snapshot. Create `STOP` there to stop between steps. Verification exits 0 for COMPLETE, 2 for HELD, CAP or STOP, and 1 on errors.

### Writing a checker

Use a trusted local `.mjs` file you control, outside the generated snapshots. AutoMe starts it directly with Node in your working directory, with a limited environment and no shell. Its standard input is UTF-8 JSON of the form `{"files":[{"path":"clock.json","text":"..."}]}`. It should exit 0 and print exactly one JSON value such as `{"passed":false,"detail":"24:00 must be rejected"}`. Include specific failures in the detail string (1–3,000 characters). A nonzero exit, invalid response, 30-second timeout or output exceeding 16 KiB stops verification as an error.

The checker runs with your local permissions. Treat generated files as untrusted data. The [clock example](../examples/check-clock.mjs) tests a regex against 10,010 short inputs and never imports generated modules. Use a separate sandbox if your checker must run generated code. AutoMe shares the result text with the models, so keep it limited to test evidence. The checker checksum covers only the entry `.mjs` file. Keep imported helpers and fixtures stable throughout the run.

The recorded exercise ran with Claude Code 2.1.357 and the Codex desktop app's bundled CLI 0.180.0-alpha.5 on Windows. An older Codex CLI on PATH failed to complete a review here. Set `AUTOME_CODEX` to the full path of a compatible executable if needed. Predictions and outcomes vary per run.

## Where the code goes

With `--code`, the worker returns complete text files in named Markdown blocks. AutoMe validates their paths, writes a fresh project snapshot under `t3-autome/runs/<session>/project-<turn>/`, and gives the next turn the current files. The console prints the latest snapshot path. A turn with no file blocks produces no revision. In review mode only the worker can produce a revision.

To start with existing files, specify each file deliberately. Paths are relative to the directory where you run the command. Use forward slashes.

```powershell
node loop.mjs "Add an empty input case" --provider review --code --file src/format.js --file tests/format.js
```

The selected source and generated code are sent to the chosen providers. AutoMe supports up to 32 UTF-8 files totaling 48,000 bytes. Relative names may contain letters, digits, hyphens, underscores and dots. Hidden files, links, parent traversal and absolute paths are excluded. The runner never overwrites the originals, executes generated code, installs dependencies or commits changes. Inspect and test the snapshot yourself before adopting it.

Open AutoMe.html, choose **Follow run folder**, and select the printed session directory to watch completed turns. Files stay on disk until you remove the run directory. Provider histories are separate.

## Reusable pieces

| Piece | Responsibility |
| --- | --- |
| [start.mjs](../start.mjs) | Interactive direct loop launcher |
| [loop.mjs](../loop.mjs) | Standalone loop, limits, stop conditions and console output |
| [worker.mjs](../t3-autome/worker.mjs) | Claude stream, session checks, role selection and turn records |
| [verify.mjs](../t3-autome/verify.mjs) | Trusted checker protocol, snapshot binding and structured Codex review |
| [codex.mjs](../t3-autome/codex.mjs) | Codex app-server turns, thread resume and bound autocomplete |
| [project.mjs](../t3-autome/project.mjs) | Source input, path checks and versioned snapshots |
| [autome-guided.ts](../t3-autome/autome-guided.ts) | Optional T3 approvals and GPT supervision |
| [AutoMe.html](../AutoMe.html) | Offline examples and local turn viewer |

Claude Code must support print mode, streamed JSON, prompt suggestions, safe mode and system prompt files. Codex must support app-server thread sampling with the expected turn ID. Verification also uses a turn-specific output schema. Set `AUTOME_CODEX_MODEL` for a specific available model.
