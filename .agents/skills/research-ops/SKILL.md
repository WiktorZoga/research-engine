---
name: research-ops
description: Start, stop, resume or inspect a Research Engine project and its Herdr sessions.
---
<!-- Adapted from Pharos 745be07 .agents/skills/operate. Apache-2.0. -->

Check the state before acting: `rengine status PROJECT`, and the sessions in
Herdr (`herdr --session research-lab`).

- Open the sessions and dashboard without models:
  `rengine open --project PROJECT`.
- Start, after the operator has approved the model, time and message budget:
  `rengine open --project PROJECT --model MODEL --minutes N --messages N [--criterion TEXT]`.
- Stop: `rengine stop PROJECT` closes the message window and stops the
  project's sessions. Check `status` afterwards.
- Resume earlier conversations in a new approved window: add `--resume` to the
  start command.
- Read the latest report: `rengine report PROJECT --latest`.

Before a start, check `/model` and `/usage` in the client. After an unexpected
restart, read CHECKPOINT.md and the latest report before resuming. Keep the
dashboard on loopback.
