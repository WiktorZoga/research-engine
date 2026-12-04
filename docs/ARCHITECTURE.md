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
| `roles/`, `skills/`, `skills.py`, `contracts.py` | Session roles and the research skills installed into projects |
| `store.py`, `inspection.py` | Event journal, proof graph and read views |
| `tools.py`, `literature.py`, `matlas.py`, `openalex.py`, `knowledge.py`, `bm25.py` | Literature gateway with its query policy; recorded sources |
| `experiments.py`, `sandbox.py` | Isolated computation |
| `synthesis.py` | Report publication |
| `dashboard.py`, `dashboard_model.py`, `dashboard_static/` | Read-only dashboard on loopback |
| `verify.py`, `lean_kit.py`, `lean_support/` | Local Lean checks and import of signed certificates |
| `health.py` | `rengine doctor` |

[Operations](OPERATIONS.md) · [Security](SECURITY.md) · [Dashboard API](FRONTEND_CONTRACT.md)
