# Agent Replay
**Pull the plug. Keep the proof.**
A coding session can end after it writes a patch but before it verifies it. The next worker should resume from an exact checkpoint, not guess what happened or claim it passed.

## Run the proof
Python 3, standard library only. Use a new directory each time.
```sh
python3 replay.py interrupt ./demo-run  # intentionally exits 75
python3 replay.py resume ./demo-run     # three checks pass
python3 replay.py resume ./demo-run     # reuses the verified receipt
```
The small invoice-formatting issue is a synthetic fixture. The worker really exits, the separate resume process really runs the tests, and a modified file invalidates the checkpoint. Nothing is pushed or merged.

## Grok for Builders application
I’m building Agent Replay, a recovery and verification layer for coding agents. The prototype reproduces a worker stopping after a patch, resumes from a saved checkpoint, and writes a test receipt tied to the exact files. I want to make Grok Build the first live coding driver, then publish a repeatable comparison of cold restarts versus verified resumes: completion rate, duplicate work, and time to a tested patch. This prototype does not yet call Grok or open PRs.
