# AutoMe

**Give Claude or Codex one prompt. AutoMe takes the provider's autocomplete and sends it back as your next prompt.**

AutoMe reads Claude Code's `prompt_suggestion` event and requests Codex's `thread/sample` directly from the app server. It forwards accepted suggestions word for word. The main loop runs in a terminal with no desktop window, screen access or simulated typing.

[**Watch the recorded loop**](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html) · [Run your own](docs/Loops.md) · [Codex plugin](plugins/autome) · [T3 workflow](t3-autome)

## Claude builds, Codex verifies

In this recorded run, Claude's first clock validator passed **1,450 of 10,010** cases. Codex reviewed the failures. Its actual prediction, “apply the fix and run the tests”, became Claude's next prompt. The revision passed **10,010 of 10,010** cases and Codex approved it. AutoMe stopped at turn four.

![A recorded four-turn loop showing code, both providers' suggestions, local test results and the final Codex verdict](docs/replay.gif)

## Start a direct loop

Use Node.js 22+ and sign in to the CLI for each provider you want to use. Live loops consume provider quota and send follow-ups automatically. On Windows, double-click **AutoMe.cmd** to choose a loop and enter your goal. You can also use `node start.mjs` from the checkout.

To try the verified example, use both CLIs and the bundled clock checker.

```powershell
node loop.mjs "Make a 24 hour clock validator. Put the JavaScript regex in clock.json under pattern. First do a simple HH:MM shape check, then use test results to fix the valid hour and minute ranges." --provider verify --check examples/check-clock.mjs
```

AutoMe runs the local checker you choose on each snapshot and gives Codex the source and test results. Only a passing check **and** a Codex PASS finish successfully. Each new revision needs a valid Codex autocomplete. Three rounds maximum. [Use your own checker](docs/Loops.md#verification-rounds).

### Run without a checker

Choose one command. Each defaults to three turns including the original prompt.

```powershell
node loop.mjs "Build a small CSV parser" --provider claude --code
node loop.mjs "Build a small CSV parser" --provider codex --code
node loop.mjs "Build a small CSV parser" --provider review --code
```

With `--code`, each new revision goes into a separate local folder. These three modes save code without executing it. Without that flag the loop is conversational. Use [T3](t3-autome/README.md) if you want to approve each step or have GPT decide whether to continue after three turns.

## Watch it work

Save [AutoMe.html](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html), open it in your browser and press **Play**. Select a turn to see its answer, prediction and handoff. The default clock replay uses a real run with identifiers omitted. **Review demo** and **Solo coding demo** use fictional examples. All three run offline without accounts or API calls.

To watch a real standalone or T3 run, open the same file in desktop Edge or Chrome. Choose **Follow run folder** and select a single session under `t3-autome/runs/`. The viewer reads local JSON files as they appear. It cannot post a message or approve a turn.

## How predictions work

Claude Code emits suggestions as part of its streamed response. AutoMe asks the Codex app server to predict the next user message for a specific completed turn. This is a separate request from the one the desktop composer makes, so the wording can differ. The [optional relay](relay) observes the desktop client's own prediction request and response.

AutoMe checks for missing, repeated or flagged suggestions before forwarding. If Claude is silent in verification mode, Codex can still check the revision against the original goal. Only a valid Codex prediction can start the next revision. Create a file called `STOP` in the printed session folder to stop between steps.

## Optional integrations

- The [Codex plugin](plugins/autome) adds a skill for starting, checking and stopping direct loops from your checkout.
- The [T3 workflow](t3-autome) adds manual approvals and a GPT supervisor.
- The [Windows relay](relay) reads one desktop prediction without sending a prompt. [Guided planning](guided) uses that relay in a separate desktop session for short music-planning conversations.

## Tests

Run these from the checkout. They use fixtures and send no prompts.

```powershell
node --test t3-autome/test.mjs tests/loop.test.mjs tests/verify.test.mjs tests/start.test.mjs
python -B guided/test_guided.py
python -B tests/test_setup.py
```

Use Python Playwright with Edge for `python -B tests/viewer.py`. To verify plugin discovery in a temporary Codex profile, run `python -B verify.py` with a compatible Codex CLI. See [relay tests](relay/README.md) for the optional Windows integration.
