# Operations

## The lab

`rengine open` opens the whole lab: the Herdr session `research-lab`, one
dashboard at `http://localhost:8099` for every project under
`~/research-projects`, and the **Research Lab** workspace with three tabs:
Dashboard (its server), Terminal and Assistant. Each project opened with
`--project` gets its own workspace with a tab for Main, each researcher and each
verifier.
Running the command again reuses what is already running and starts no model
window. Return to the lab with `herdr --session research-lab`.

The **Lab Assistant** is a Claude Code session with Remote Control, named
`Research Lab Assistant`. Open it on a phone from Claude → Code on the same
account. It reads the lab's state, starts, stops and resumes windows and passes
goals to a project's Main; it does not do the research. It runs in auto mode,
and routine work needs no confirmation: reading, `rengine status`, `rengine
usage`, `rengine trust-check`, editing project.toml, GUIDANCE.md and START.md, and
committing and pushing a project to its own repository. A window starts once
the operator approves its budget in the conversation. Trusting a project,
typing into a session's pane, other `claude` commands, force-pushing, resetting
and deleting always ask. Claude Code applies ask rules before allow rules, so
these asks never cover the routine commands. The research sessions keep their
own settings; the Assistant's do not reach them.

After a restart, `rengine open` starts the Herdr server, the dashboard and the
Assistant again; the Assistant continues its last conversation and appears
again under the same name on the phone. Project files, the journal and the
conversations of the research sessions are kept, but no research window resumes
until the operator starts one with `--resume`.

The dashboard keeps running the code it started with. After updating
Research Engine, stop it with Ctrl-C in the Dashboard tab and run `rengine open`
again.

## On a Mac

A window also runs on macOS, with Herdr, Claude Code and `rengine` on the PATH.
There `sandbox-exec` confines each computation instead of bubblewrap: one
process, no network, no writes, no files outside the system and its script. The
engine stops it at the time limit or when it passes 512 MB, which it measures
several times a second, so a short overshoot is possible. `rengine doctor`
checks the sandbox. PDF reading needs `pdftotext` (`brew install poppler`).
Lean certification still needs the separate Linux verifier.
`scripts/claude-permissions/check.py` runs a whole research cycle with a scripted
model, so it shows that a window works on this machine without using the subscription.

## A first project

The [research-setup](../skills/research-setup/SKILL.md) skill walks an agent
through this with you. Write a `PROBLEM.md` with the question, its definitions
and what would count as progress. If earlier work exists, add a `CONTEXT.md` with what is proved, what
failed and why, and the relevant literature. Do not put directions or expected
answers into either file.

```bash
project="$HOME/research-projects/finite-trees"
rengine new "$project" examples/finite-trees/PROBLEM.md
git -C "$project" add . && git -C "$project" commit -m "Record the problem"
rengine open --project "$project"
```

The project gets a Herdr workspace with one tab per session. Start a research
window with an explicit budget:

```bash
rengine open --project "$project" --model opus --minutes 60 --messages 16 \
  --criterion "Stop after one new result has been reviewed, or report the exact obstruction."
```

To have Main write reports in another language, set it in `project.toml`, for
example `report_language = "Polish"`.

## Sessions

| Goal | Command |
| --- | --- |
| Open the sessions and dashboard without models | `rengine open --project PROJECT` |
| Start a research window | `rengine open --project PROJECT --minutes N --messages N [--model MODEL] [--criterion TEXT] [--report-minutes N]` |
| Write from the record, without the team | `rengine open --project PROJECT --minutes N --report "WHAT TO WRITE" [--model MODEL]` |
| Resume earlier conversations | the same with `--resume` |
| State | `rengine status PROJECT` |
| Stop | `rengine stop PROJECT` |
| Latest report | `rengine report PROJECT --latest` |

`--messages` is a shared SendMessage limit for the whole team; notification
requests and failed sends count too. `rengine open` prints the window it
opened: each session with its model and effort, the subagent allowances and the
report phase.

A window starts only in a project Claude Code already trusts, because the clock
would run while a session waits at the trust dialog. Claude Code asks once per
Git repository and stores the answer for its root; the answer covers the
project's subfolders and every researcher's and verifier's worktree, but trust
given to the lab folder above does not reach into a project. Approve a new
project once, after creating it:

```bash
rengine trust ~/research-projects/NAME            # answers Claude Code's own dialog
rengine trust-check ~/research-projects/NAME      # only reports whether it would ask
```

`rengine open` runs the same check, with no model call, before the window's
clock starts, and refuses a project Claude Code would ask about.

### The team

The team is set in `project.toml`. Without a `[team]` table it is Main, two
researchers and one Verifier, all on the `--model` of the window.

```toml
[team]
researchers = 2        # 1 to 6
verifiers = 1          # 1 to 3; the second is "Verifier 2"

[team.main]
model = "opus"
effort = "high"        # low, medium, high, xhigh or max

[team.researcher]
model = "sonnet"

[team.verifier]
model = "opus"

[team.consultant]      # optional, a subagent of Main
model = "fable"
calls = 2              # per window

[team.referee]         # optional, a subagent of each verifier
model = "opus"
calls = 6

[team.writer]          # optional, a subagent of Main; see Reports
model = "opus"
calls = 2

[team.cross_reviewer]  # optional, a reviewer from another model family
name = "Codex"
command = ["codex", "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral",
           "-c", 'default_permissions="packet"',
           "-c", 'permissions.packet.filesystem={":minimal"="read","~/.local/bin"="read","~/.codex/packages"="read",":workspace_roots"={"."="read"}}',
           "-o", "{output}", "-"]
calls = 6              # per window
timeout_minutes = 20

[window]
report_minutes = 3     # default: a quarter of the window, at most 20
computation_seconds = 300  # default 30, at most 540: how long one computation may run
```

### Cross review

Every verdict otherwise comes from one model family. `[team.cross_reviewer]`
adds a second reviewer that runs as a command-line agent of another family,
such as the Codex CLI signed in with a ChatGPT plan (`codex login`), or the
Gemini CLI. `rengine review PROJECT cross CLAIM` exports that exact version to
an empty directory, sends the agent the review procedure on standard input and
records its reply, which must start with `# Pass`, `# Gaps` or `# Fail`, as a
supervised review under `name`. The engine does not confine the agent, so its
own permissions must: the Codex profile above reads the packet's directory,
system files and Codex's own installation (adjust those two paths if
`command -v codex` is elsewhere; without them Codex does not start), but not the
project, where the Verifier's verdict is. Codex's
`--sandbox read-only` is not enough, because it can read every file. Check a
profile without a model with `codex sandbox -c … -- ls PROJECT`.

Main may run it in a window, up to `calls` times; attempts that fail or time out
count too. Outside a window only the
owner runs it, with `--outside-window`, after approving the use of that
account's quota. A result counts as passed, and may be built on, only while the
newest verdict of every reviewer is Pass: a Gaps or Fail from the cross
reviewer blocks it until a revision passes both. The dashboard shows each
reviewer's verdict and a Cross-checked filter. In `command`, `{output}` is a
file the agent writes its reply to, `{packet}` the review packet and
`{workdir}` its directory; without `{output}` the reply is read from standard
output. A model review is evidence; only the independent Lean verifier
certifies.

`--model` sets one model for every session of a window and overrides the
roles' models; subagents keep theirs (`inherit` means the caller's model). The
**Consultant** is a stronger model that Main consults on strategy, when the team
is stuck, or before accepting a possible breakthrough. The **referee** reviews
each exported candidate from a fresh context; the verifier weighs its findings,
recomputes finite claims and records the verdict. With several verifiers, Main
sends a revision to one that has not seen the earlier version.

Subagents start in their caller's process, under its permission settings and
deadline, with read-only tools. A hook admits only the subagents configured for
the caller's role and refuses a call once its allowance for the window is used.
Subagent work counts against the subscription like any session. Closing the Herdr client leaves the
sessions running. `rengine stop` closes the message window and stops the
project's research processes; the conversations remain available to resume.

Before a start, check `/model` and `/usage` in Claude Code. Working within a
subscription needs available quota and paid usage credits turned off.
`rengine doctor . --accounts` shows the login type without sending a prompt.

## Project files

| File | Content |
| --- | --- |
| `PROBLEM.md` | The question and goal; its hash is pinned in `project.toml` |
| `CONTEXT.md` | Current knowledge for Main, readable in ten minutes |
| `knowledge/` | Full write-ups: results, literature, failures, open questions |
| `CHECKPOINT.md` | State of the round; each researcher keeps one in its worktree |
| `proofs/`, `reports/published/` | Snapshots of submitted proofs and published reports |
| `events/` | Journal: proof versions, reviews pinned to versions, dependencies, experiments |

Mathematical knowledge is kept in Markdown. The journal stores only what review
needs: which version of a proof was submitted, the verdict it received, and what
it depends on.

## Literature

```toml
[tools]
literature = true
matlas = true
openalex = true
public_research = true          # the topic and context may be disclosed
# public_queries = ["..."]      # in a private project: approved queries
```

In a private project only queries listed in `public_queries` are sent; known
public paper identifiers can be looked up without them. Reading PDFs needs
`poppler-utils`. Notes in `knowledge/*.md` appear under **Library**.

## Reports

Reports are mathematical expositions, not activity logs. The research-report
skill sets the standard: precise definitions and statements, proofs or their
decisive step, the status of every result exactly as the journal records it,
failed approaches, literature, open questions, and tables or figures where they
help. A report covers what the material supports; a short window gives a short
report.

Every window keeps its last quarter, at most 20 minutes, for reporting, unless
`--report-minutes` or `[window] report_minutes` says otherwise. From the report
phase on, rengine refuses new questions to the researchers; the verifiers finish
open reviews and Main writes the report, OVERVIEW.md, CONTEXT.md and
CHECKPOINT.md.

A **report window** (`--report "…"`) opens Main alone, already in the report
phase, to write from the existing record: a short note on one result, a window
report, or a synthesis across many windows. The Assistant can start one when
the operator asks for an exposition without new research.

`report_exemplar = "reports/EXAMPLE.md"` in `project.toml` names a report of
this project that sets its standard of exposition. Main and the Writer read it
before writing.

`OVERVIEW.md` in the project root is the current account of the problem for a
human reader, in the report language. The dashboard's Overview shows it under
the problem statement. Main brings it up to date at the end of each window.

The optional **Scientific Writer** (`[team.writer]`) drafts reports and
OVERVIEW.md for Main. It returns drafts as text and may not invent results or
change a status; Main checks the drafts, saves them and publishes.

Main publishes a report with `rengine report PROJECT --publish REPORT.md`; it
appears under **Reports**. Versions saved in one window show as one report. A
corrected report published later joins its original only with
`--revises REPORT_ID`; reports that merely share a title stay separate. Setting `report_language = "Polish"` (or another
language) before the first section of `project.toml` makes Main write reports in
that language.

## What was tried

Every question to a researcher ends in the journal: with a submitted proof, or
with an **attempt**, a short record of the question, the method, the outcome, the
obstacle and what would make it worth another try. `rengine researcher PROJECT
assign` refuses a new question while the last one has no recorded end, and shows
the closest earlier attempts; the researcher sees them too. The tables in
`knowledge/REFUTED.md` are searched along with them. The dashboard lists both
under **Results › What was tried**. An attempt is its author's account, not
evidence.

## The end of a window

Main cannot publish a window's first report before it has written
`explain/window-N.md`, a half-page account in plain words. It opens the window's
page in the dashboard. `explain_language = "Polish"`, before the first section of
`project.toml`, sets its language; without it the report language applies.

`rengine retrospective PROJECT` counts first verdicts, waits for a review, failed
computations and questions without an end in the last five windows. Main reads
it and may propose changes to the team's instructions in `PROCESS.md`, which the
window's page shows. Only the operator adopts one, by adding a sentence to
`GUIDANCE.md`; every session started afterwards reads that file, and no research
session can edit it.

## Recording a round

Main updates the context and checkpoint and tells the operator which files to
commit. The operator commits the project changes, including `proofs/`,
`reports/published/` and `events/`. Researchers keep their own checkpoints and
notes in separate Git worktrees.
