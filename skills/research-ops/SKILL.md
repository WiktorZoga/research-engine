---
name: research-ops
description: Start, stop, resume or inspect research windows of a Research Engine project, agree their budget, and read the results. Use for running research, not for installing (research-setup) or changing the engine (research-development).
---
<!-- Adapted from Pharos 745be07 .agents/skills/operate. Apache-2.0. -->

## Look before acting

`rengine catalog` lists the projects and their state. For one project read
`rengine status PROJECT`, its `CHECKPOINT.md`, `OVERVIEW.md` and
`rengine report PROJECT --latest`. Say how firmly each statement stands:
conjecture, computation, unreviewed proof, model review or Lean certificate.
Sessions are visible in Herdr (`herdr --session research-lab`) and on the
dashboard.

## Agree the budget

No model starts without a budget the user approved in this conversation. Read
`[team]` and `[window]` in the project's `project.toml` and state it whole:
- minutes and the shared SendMessage allowance;
- each session with its model and effort (`--model` replaces every session's
  model for one window);
- each optional subagent (Consultant, referee, Writer) with its model and calls;
- the minutes kept at the end for reviews and the report (a quarter of the
  window, at most 20, unless `--report-minutes` says otherwise);
- the stopping criterion.

Remind the user to keep paid usage credits off. Never raise an approved budget
or answer an upgrade prompt.

## Run

| Goal | Command |
| --- | --- |
| Open the lab without models | `rengine open --project PROJECT` |
| Research window | `rengine open --project PROJECT --minutes N --messages N --criterion "GOAL" [--model M] [--report-minutes N]` |
| Report window: Main alone writes from the record | `rengine open --project PROJECT --minutes N --report "WHAT TO WRITE" [--model M]` |
| Continue earlier conversations | add `--resume` |
| Stop | `rengine stop PROJECT` |

`rengine open` prints the window it opened; check it against the approval.
Add `--no-attach` when the command runs from an agent. The criterion is Main's
first instruction. While a window runs, guidance for Main goes through the Lab
Assistant, which types into Main's pane; do not message researchers or
verifiers.

## After a window

Read the report and `CHECKPOINT.md`, and check `rengine status PROJECT` shows no
running session. Commit the project's changes, including `proofs/`,
`reports/published/` and `events/`. After an unexpected restart, read the
checkpoint and the latest report before resuming. Keep the dashboard on
loopback.
