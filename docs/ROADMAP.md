# Roadmap

Only step 5 is implemented. Each step should use what Claude Code
already provides before adding orchestration of our own, and each one ends with
`scripts/claude-permissions/check.py` and one live window on an approved budget.

## Today

A project has four persistent Claude Code sessions in Herdr: Main, two
researchers and a Verifier (`PEERS` in `rengine/native.py`). One `--model`
applies to the whole window, and reasoning effort is Claude Code's default. The
team shares one SendMessage allowance and one deadline. The Lab Assistant sits
outside the projects.

## 1. Model and effort per role

Claude Code takes `--model` and `--effort` per session, so this needs no new
mechanism. A team table in `project.toml` would give the defaults, and
`rengine open --model` would still override the model for a window.

```toml
[team.main]
model = "opus"
effort = "high"

[team.researcher]
model = "sonnet"
effort = "medium"

[team.verifier]
model = "opus"
effort = "high"
```

## 2. An optional Consultant for Main

Claude Code subagents are defined with `--agents` and run in a fresh context
each time the parent calls them. Main would get a `consultant` subagent on a
stronger model, for example `fable`, with read-only tools (Read, Glob, Grep).
Main calls it to choose a strategy, when it is stuck, or to weigh a possible
breakthrough, and passes the context the consultant needs. There is no extra
session to keep alive. A hook like the SendMessage guard can cap calls per
window, because a stronger model uses quota quickly. The guard that admits only
the Writer today is where that check belongs.

A model outside Claude Code needs its own provider account and credentials. That
conflicts with running on a subscription without paid credits, so it waits.

## 3. A fresh context for each review

The Verifier keeps one session per window. To referee each submission from a
clean context, the Verifier would get a `referee` subagent through `--agents`:
the subagent reads only the exported version, checks it and returns findings,
and the Verifier writes the review and recomputes finite claims as it does now.
Subagents run under the parent session's permission settings, so the isolation
stays as it is; the permission check must confirm this before a live window.

## 4. Any number of researchers and verifiers

This one needs code. `PEERS` becomes a list generated from the team table
(`researcher-1` … `researcher-N`, `verifier-1` … `verifier-M`), with a worktree,
settings and a Herdr tab for each. Role texts already name peers through the
context, so they change little. The message allowance should grow with the team.
With several verifiers, Main can send a revision to a verifier that did not see
the first version.

Before adding sessions, researchers could use subagents for parallel subproblems
in their own worktree and sandbox. That needs only the Agent tool and the
subagent guard opened for them.

## 5. The Scientific Writer

Done: `[team.writer]` gives Main a read-only Writer subagent, described in
[Operations](OPERATIONS.md#reports). Its use of the Agent tool is the pattern
for the Consultant and the referee above.

## Suggested order

1, then 2, then 3. They are configuration plus small changes, and together they
give the target team except the extra sessions. Step 4 follows once the larger
team clearly helps.
