<p align="center">
  <img src="docs/assets/logo.svg" width="72" alt="">
</p>

<h1 align="center">Research Engine</h1>

<p align="center">
  A small team of Claude Code sessions that works on a mathematics problem,<br>
  with independent review of every proof and a Git record of what was learned.
</p>

Research Engine runs mathematical research as four Claude Code sessions in
[Herdr](https://herdr.dev). **Main** owns the strategy and works on the
problem itself. Two **researchers** prove, search the literature and compute.
A **Verifier** in a separate session referees each finished proof at the exact
version that was submitted. Results, failed approaches, reviews and reports are
kept as Markdown in the project's Git repository and shown on a local, read-only
dashboard.

It is an independent extension of [Danus](https://github.com/frenzymath/Danus)
and [Pharos](https://github.com/frenzymath/Pharos) by FrenzyMath, adapted to
interactive Claude Code sessions on a single Linux or WSL 2 machine. The
project is in early development.

<p align="center">
  <img src="docs/assets/architecture.svg" alt="Main directs two researchers and sends each finished proof, frozen at one version, to an independent Verifier. The dashboard reads the results, reviews and reports from the project repository.">
</p>

## How it works

The method follows Danus and Pharos.

- **Main does mathematics as well as coordination.** It reads the problem and
  what is known, works small cases, and chooses two or three routes that differ
  in mechanism. Each researcher gets a question, the reason it matters, what has
  already failed, and what counts as an answer.
- **Researchers own one question at a time.** They answer with a proof, a
  checked counterexample or a precise obstruction. They read theorems in the
  primary source and check their hypotheses. Computations run in an isolated
  sandbox without network access.
- **Every proof is reviewed at a fixed version.** A submission is stored with
  its hash. The Verifier, in a separate session, reconstructs the argument,
  recomputes finite claims with its own code and answers `Pass`, `Gaps` or
  `Fail`. A revision is a new version and needs a new review.
- **Knowledge accumulates in plain files.** `CONTEXT.md` holds the current state
  in a form Main can read in ten minutes, and `knowledge/` holds the full record.
  The event journal records versions, verdicts and dependencies.

<p align="center">
  <img src="docs/assets/review-loop.svg" alt="A proof is submitted as a hashed version, checked by the Verifier, and either recorded or returned with findings for a new version.">
</p>

A model review is evidence, not a formal proof. Research Engine can import a
certificate from an independent Lean verifier ([docs/VERIFIER.md](docs/VERIFIER.md)).
Results meant for publication still need human review.

The working procedures are short Agent Skills in [`rengine/skills`](rengine/skills)
(`math-research`, `math-prove`, `math-literature`, `math-experiment`,
`math-review`, `research-report`) and four role files in
[`rengine/roles`](rengine/roles).

## The dashboard

Reports, results with their reviews, sources and session state are shown on a
read-only dashboard at <http://localhost:8099>. Reports render Markdown with
TeX. A `result` link opens the exact proof version cited.

<p align="center">
  <img src="docs/assets/dashboard-report.png" width="800" alt="The Reports view shows a worked proof that a finite tree has exactly two leaves if and only if it is a path.">
</p>

<sub>A worked finite-tree example published as Markdown and rendered by the local dashboard.</sub>

## Requirements

- Linux or WSL 2 (keep projects on the Linux file system)
- Python 3.12+, Git, [uv](https://docs.astral.sh/uv/), Node.js 22.12+ with npm
- [Herdr](https://herdr.dev) for the workspace. Install [Claude Code](https://code.claude.com)
  and sign in with a subscription before starting a research window.
- Optional: bubblewrap and systemd user scopes for sandboxed computation,
  `poppler-utils` for reading PDFs, Lean for formal checks

## Install

```bash
git clone https://github.com/WiktorZoga/research-engine.git
cd research-engine
uv tool install --python 3.12 --with-requirements requirements-lock.txt .
scripts/install-dashboard-assets.sh
rengine doctor .
```

If the shell cannot find `rengine`, run `uv tool update-shell` and open a new terminal.

`rengine open` starts one Herdr session, `research-lab`, with a workspace for
each project, and one dashboard on `localhost:8099` that switches between
projects. Running it again reuses what is already open. It never starts or
resumes a research window by itself.

The lab's own workspace has a **Lab Assistant** tab: a Claude Code session with
Remote Control, so the operator can reach it from the Claude app on a phone
under the name *Research Lab Assistant*. It reports project status and reports,
and with the operator's approval in that conversation it creates projects,
starts or stops research windows within the approved budget, and passes
guidance to a project's Main. It does not do research and cannot raise a budget.
See [Operations](docs/OPERATIONS.md#the-lab).

## Quickstart

Write a `PROBLEM.md` with the question, its definitions, and what would count
as progress. If earlier work exists, add a `CONTEXT.md` with what is proved,
what failed and why, and the relevant literature.

```bash
project="$HOME/research-projects/finite-trees"
rengine new "$project" examples/finite-trees/PROBLEM.md
git -C "$project" add . && git -C "$project" commit -m "Record the problem"
rengine open --project "$project"
```

Herdr opens four tabs for the team. The following capture shows the workspace
before any model starts.

<p align="center">
  <img src="docs/assets/herdr-workspace.png" width="800" alt="Herdr shows the finite-trees workspace with tabs named Main, Researcher 1, Researcher 2 and Verifier.">
</p>

Check `/model` and `/usage` in Claude Code before starting a research window.
Set an explicit budget when launching it.

```bash
rengine open --project "$project" --model opus --minutes 60 --messages 16 \
  --criterion "Stop after one new result has been reviewed, or report the exact obstruction."
```

`--messages` caps the messages the four sessions may send each other.
`rengine stop "$project"` ends the window, and adding `--resume` to the start
command continues the same conversations. The latest report is at
`rengine report "$project" --latest` and under **Reports** on the dashboard.

To have Main write reports in another language, set it in `project.toml`, for
example `report_language = "Polish"`.

## Documentation

- [Operations](docs/OPERATIONS.md): sessions, project files, literature access, reports
- [Architecture](docs/ARCHITECTURE.md): modules and the project record
- [Security](docs/SECURITY.md): what each session, tool and the dashboard can reach
- [Lean certification](docs/VERIFIER.md): the independent verifier workflow
- [Development](docs/DEVELOPMENT.md): tests and changes to roles or skills

## Roadmap

- Configure the number of researchers and verifiers for each project.
- Choose the model and reasoning effort for each role.
- Give the verifier a fresh context for each submission.

A separate strategic consultant is an optional extension.

## Acknowledgements

Research Engine builds on Danus and Pharos by FrenzyMath. Both inform the
research roles and the procedures behind the skills. Adapted components include
BM25 retrieval, proof prechecks, the Matlas theorem-search client and the
dashboard's read-projection design. Danus and Pharos build in turn on
[Rethlas](https://github.com/frenzymath/Rethlas). The Lean verification kit
comes from the author's earlier research workspace. [NOTICE](NOTICE) and
[docs/SKILL_SOURCES.md](docs/SKILL_SOURCES.md) list each adapted file and its
source.

## License

[Apache License 2.0](LICENSE). Adapted Danus and Pharos material remains
Copyright 2026 FrenzyMath under the same license.
