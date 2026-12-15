# Architecture

Each project is its own Git repository. `PROBLEM.md`, with its hash pinned in
`project.toml`, fixes the question. Mathematical knowledge lives in
`CONTEXT.md` and `knowledge/`. Snapshots of submitted proofs go to `proofs/` and
published reports to `reports/published/`. The `events/` journal points to these
snapshots by hash and records reviews, dependencies, computations and literature
reads. Older records that carry their content inline remain readable. Locks,
session worktrees and process state live in the ignored `runtime/`.

| Modules | Responsibility |
| --- | --- |
| `cli.py`, `project.py` | Commands; creating and configuring a project |
| `native.py`, `herdr.py`, `researcher.py`, `supervised.py`, `prechecks.py` | Claude Code sessions in Herdr, their permissions and message limit; worktrees, assignments, submissions (rejecting empty proofs) and reviews |
| `roles/`, `skills/`, `skills.py`, `contracts.py` | Session and subagent roles, and the research skills installed into projects ([index](../skills/README.md)) |
| `store.py`, `inspection.py` | Event journal, proof graph and read views |
| `tools.py`, `literature.py`, `matlas.py`, `openalex.py`, `knowledge.py`, `bm25.py` | Literature gateway with its query policy; recorded sources |
| `experiments.py`, `sandbox.py` | Isolated computation in Python or C |
| `attempts.py`, `retrospective.py` | What was tried and why it stopped; how the last windows went |
| `synthesis.py` | Report publication |
| `dashboard.py`, `dashboard_model.py`, `dashboard_activity.py`, `dashboard_static/` | Read-only dashboard on loopback |
| `verify.py`, `lean_kit.py`, `lean_support/` | Local Lean checks and import of signed certificates |
| `health.py` | `rengine doctor` |

In the [diagram](assets/architecture.svg), the **Global Memory** is the
Markdown a human and Main read: `CONTEXT.md`, `OVERVIEW.md` and `knowledge/`.
The **Fact Graph** is the journal in `events/` with the snapshots it points to:
proof versions, reviews pinned to versions, dependencies, experiments,
literature reads and imported Lean certificates.

## Dashboard API

All routes are GET on loopback. `/api/projects` lists the projects; each
project's views are under `/api/p/{project}/…`. The `revision` field of a
response is the number of journal events read.

| Route | Content |
| --- | --- |
| `/lab` | The sessions, their status, assignments and checkpoints; the window budget; each result's latest supervised verdict, reviewer and window; the windows read from published reports and the current budget |
| `/window/latest`, `/window/{n}` | One window: each agent's task, latest act and counts; what needs attention; every recorded act. Built from the journal, so past windows read the same on any machine; live status needs Herdr and the window budget |
| `explain/` in the project | `overview.md`, `window-N.md` and `<full claim id>.md`: a `# Title` and plain words for a reader who is not an expert. The Overview, the results list and the result page show them; they are no evidence, and an explanation belongs to one exact version |
| `/attempts` | Recorded attempts, and the rows of `knowledge/REFUTED.md` |
| `/history` | Recent events and the public SendMessage lines |
| `/notebook` | Reports: `title`, `body` (Markdown with TeX), `window`, `author`, `revises` |
| `/library` | `knowledge/*.md` cards by role, and the literature sources |
| `/note/{name}` | One note from `knowledge/` |
| `/knowledge`, `/knowledge/{kind}/{id}` | Recorded techniques, results and applications |
| `/claim/{id}` | An exact proof version, its reviews and dependencies |
| `/experiment/{n}` | Script, scope, method and result of a computation |
| `/file/{path}` | A file under `figures/`, `evidence/`, `experiments/` or `knowledge/` that a report links to |

The dashboard does not read terminal contents or transcripts.

[Operations](OPERATIONS.md) · [Security](SECURITY.md) ·
[Development](../skills/research-development/SKILL.md)
