# AutoMe for Codex

The plugin adds a skill for starting direct Claude and Codex loops, reading their results and stopping a selected session. It registers no automatic hooks. Installing it starts no conversations.

Keep the [AutoMe checkout](../../) with Node.js 22+ and your signed-in provider CLIs. From the checkout root, install the local marketplace and skill.

```powershell
codex plugin marketplace add "$PWD"
codex plugin add autome@autome-local
```

If you installed an older version, remove it with `codex plugin remove autome@autome-local` before adding the new version. If the marketplace already points to this checkout, skip the marketplace command. Restart the client if needed for skill discovery.

The skill uses the runner in your checkout. Work from that folder, tell Codex its path, or set `AUTOME_HOME` to the checkout directory before starting Codex. The direct runner also works independently of this plugin.

Try “Use AutoMe to show the offline replay” to inspect the recording without sending a model prompt through AutoMe. For a live run, ask “Use AutoMe to run the verified clock exercise with the bundled checker.” This sends real prompts and can use up to six provider turns. See [loop controls](../../docs/Loops.md) for other modes.

To verify the installation procedure without changing your profile, run `python -B verify.py` from the checkout. Set `AUTOME_TEST_CLI` to the full path of your Codex executable if necessary.
