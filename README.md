# AutoMe

**What happens when the autocomplete suggestion becomes the next prompt?**

Claude drafts an answer. Its suggested follow-up goes to Codex for review. Codex predicts the next question for Claude. You can approve, replace or stop each handoff. GPT checks the goal after three turns, and the run ends by turn six.

[**Download the interactive demo**](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html) · [Windows plugin](docs/Desktop.md) · [Direct relay](relay/README.md) · [T3 setup](t3-autome/README.md)

![Sample AutoMe run showing the Claude worker, Codex reviewer, autocomplete handoffs and the GPT decision at turns three and six](docs/replay.gif)

### Try it in a minute

Save [AutoMe.html](https://github.com/xsploit/AutoMe/releases/latest/download/AutoMe.html), open it in your browser and press **Play**. Select a turn to see its answer, suggested follow-up and who receives it. The example is fictional. It runs offline without accounts or API calls.

To watch a real T3 run, open the same file in desktop Edge or Chrome. Choose **Follow run folder** and select a single session under `t3-autome/runs/`. The viewer reads local JSON files as they appear. It cannot post a message or approve a turn.

### Choose a starting point

| Component | What it does | Sends prompts? |
| --- | --- | --- |
| [Desktop reader](docs/Desktop.md) | Reads a visible gray suggestion with Windows OCR. Run `AutoMe.cmd`. | No |
| [Codex plugin](plugins/autome) | Watches one selected turn using a Stop hook and the local reader. | No |
| [Relay](relay) | Observes the desktop client's matching prediction request and response in a separate profile. | No |
| [Guided mode](guided) | Checks the native draft against a music planning goal before allowing up to two follow-ups. | Yes, including the initial goal in preview mode |
| [T3 workflow](t3-autome) | Alternates Claude and Codex with a separate GPT supervisor. | Yes, with approval at each handoff by default |

The Windows tools use the installed apps and your normal accounts. A live session can consume provider quota. The plugin and relay are independent of the T3 workflow.

### Where the predictions come from

The desktop reader sees what the app displays. The relay looks for a `thread/sample` response tied to the desktop's `composer_predictions` request and an unsuppressed desktop decision. T3 uses Claude Code's `prompt_suggestion` event and requests a separate Codex `thread/sample` bound to the completed turn. T3 predictions can differ from the desktop's gray text.

An absent, repeated or flagged prediction stops automatic forwarding. There is no fallback prompt. The public workflow is for text-only work. A prediction is a guess about what you might want, and it carries no permission to act.

### Verification

Run these from the repository root. The simulations use fixtures and send no prompts.

```powershell
node --test t3-autome/test.mjs
python -B guided/test_guided.py
python -B tests/test_setup.py
```

For the offline viewer test use Python Playwright with Edge and run `python tests/viewer.py`. The [desktop](docs/Desktop.md) and [relay](relay/README.md) guides cover local integration tests. These tools depend on version-specific Windows UI, logs and provider interfaces. The public workflow has been tested in simulation. A new live cross-provider run was not part of this release.
