# Guided planning

Run **AutoMe-Guided.cmd** from the extracted root with Python 3.10+, Windows PowerShell, the .NET 10 SDK and the Store Codex desktop app. The launcher builds the relay and opens a separate desktop profile. Keep the new window focused and leave the composer empty.

Choose a short music planning goal. The included example is “Plan a delay and reverb chain for a synth.” Pick 0, 1 or 2 automatic follow-ups. **Even 0 sends the initial goal** with a planning-only instruction. The instruction cannot enforce a sandbox. The controller stops if it detects tool use, a different chat, an ambiguous prediction, repeated wording or a conflicting draft.

This optional Windows mode requires a direct `thread/sample` response for the completed turn. Without it, the controller stops before touching the draft. It checks the native Tab draft against the relay text and rechecks the sample before sending. The relevance check uses an English sound-design vocabulary. It can hold reasonable requests or miss unexpected ones. For a direct loop without desktop controls, use the [standalone runner](../docs/Loops.md).

Press Ctrl+C in the console or create an empty STOP file in the printed run directory. A turn already submitted may finish. A held suggestion may stay in the composer. Quit the test desktop from its File menu. The run directory includes local session data. The chat remains in your account history.

Run `python -B guided/test_guided.py` for simulated checks. The tests do not launch a chat.
