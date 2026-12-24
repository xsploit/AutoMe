# AutoMe

**What happens when the autocomplete suggestion becomes the next prompt?**

Start with one prompt. Claude or Codex answers and predicts what you might type next. AutoMe sends that suggestion back unchanged. Keep one model in the loop, or have Claude write code and Codex review it before the next revision.

[**Try the offline viewer**](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html) · [Run the loops](docs/Loops.md) · [Codex plugin](docs/Desktop.md) · [T3 workflow](t3-autome/README.md)

### Claude builds, Codex verifies

Open the [offline replay](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html) and press **Play**. This four-turn recording shows Claude's first validator passing 1,450 of 10,010 cases. Codex requested a revision. Its autocomplete became Claude's next prompt. All 10,010 cases passed on the second try and Codex signed off.

To run the same exercise yourself with Node.js 22+ and both CLIs signed in, use this from a checkout. It uses your provider accounts.

```powershell
node loop.mjs "Make a 24 hour clock validator. Put the JavaScript regex in clock.json under pattern. First do a simple HH:MM shape check, then use test results to fix the valid hour and minute ranges." --provider verify --check examples/check-clock.mjs
```

AutoMe runs the local checker you choose on each snapshot and gives Codex the source and test results. Only a passing check **and** a Codex PASS finish successfully. Each new revision needs a valid Codex autocomplete. Three rounds maximum. [Use your own checker](docs/Loops.md#verification-rounds).

### One model or two

From a checkout with Node.js 22+ and the selected providers signed in, choose one command. These start real runs and automatically forward up to two suggestions by default.

```powershell
node loop.mjs "Build a small CSV parser" --provider claude --code
node loop.mjs "Build a small CSV parser" --provider codex --code
node loop.mjs "Build a small CSV parser" --provider review --code
```

With `--code`, each new revision goes into a separate local folder. These three modes save code without executing it. Without that flag the loop is conversational. Use [T3](t3-autome/README.md) if you want to approve each step or have GPT decide whether to continue after three turns.

![Sample AutoMe run showing the Claude worker, Codex reviewer, autocomplete handoffs and the GPT decision at turns three and six](docs/replay.gif)

### Try it in a minute

Save [AutoMe.html](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html), open it in your browser and press **Play**. Select a turn to see its answer, prediction and handoff. The default clock replay uses a real run with identifiers omitted. **Review demo** and **Solo coding demo** use fictional examples. All three run offline without accounts or API calls.

To watch a real standalone or T3 run, open the same file in desktop Edge or Chrome. Choose **Follow run folder** and select a single session under `t3-autome/runs/`. The viewer reads local JSON files as they appear. It cannot post a message or approve a turn.

### Choose a starting point

| Component | What it does | Sends prompts? |
| --- | --- | --- |
| [Standalone loops](docs/Loops.md) | Claude alone, Codex alone, alternating review or verification with a local checker. | Yes, automatically up to the limit |
| [Desktop reader](docs/Desktop.md) | Reads a visible gray suggestion with Windows OCR. Run `AutoMe.cmd`. | No |
| [Codex plugin](plugins/autome) | Watches one selected turn using a Stop hook and the local reader. | No |
| [Relay](relay) | Observes the desktop client's matching prediction request and response in a separate profile. | No |
| [Guided mode](guided) | Checks the native draft against a music planning goal before allowing up to two follow-ups. | Yes, including the initial goal in preview mode |
| [T3 workflow](t3-autome) | Alternates Claude and Codex with a separate GPT supervisor. | Yes, with approval at each handoff by default |

The Windows tools use the installed apps and your normal accounts. A live session can consume provider quota. The plugin and relay are independent of the T3 workflow.

### Where the predictions come from

The desktop reader sees what the app displays. The relay looks for a `thread/sample` response tied to the desktop's `composer_predictions` request and an unsuppressed desktop decision. The loops use Claude Code's `prompt_suggestion` event and requests a separate Codex `thread/sample` bound to the completed turn. These predictions can differ from the desktop's gray text.

AutoMe never forwards an absent, repeated or flagged prediction. Verification still checks each revision against the original goal if Claude is silent. A prediction is a guess about what you might want, and it carries no permission to act.

### Verification

Run these from the repository root. The simulations use fixtures and send no prompts.

```powershell
node --test t3-autome/test.mjs tests/loop.test.mjs tests/verify.test.mjs
python -B guided/test_guided.py
python -B tests/test_setup.py
```

For the offline viewer test use Python Playwright with Edge and run `python tests/viewer.py`. The [desktop](docs/Desktop.md) and [relay](relay/README.md) guides cover local integration tests. These tools depend on version-specific Windows UI, logs and provider interfaces. The recorded live run used the standalone verification mode. The T3 workflow has separate simulation tests.
