<p align="center">
  <img src="docs/assets/logo.svg" width="72" alt="">
</p>

<h1 align="center">Research Engine</h1>

<p align="center">
  A small team of Claude Code sessions that works on a mathematics problem,<br>
  with independent review of every proof and a Git record of what was learned.
</p>

Research Engine runs a research team in [Herdr](https://herdr.dev). **Main**
sets the strategy and works on the problem itself, two **researchers** prove,
read the literature and compute, and a **Verifier** referees each finished proof
at the exact version submitted. Everything they establish, and everything that
failed, stays as Markdown in the project's Git repository. A **Lab Assistant**
lets you follow and steer the lab from your phone.

It extends [Danus](https://github.com/frenzymath/Danus) and
[Pharos](https://github.com/frenzymath/Pharos) by FrenzyMath to interactive
Claude Code sessions on one Linux or WSL 2 machine. The project is in early
development.

<p align="center">
  <img src="docs/assets/architecture.svg" alt="The operator, through the Lab Assistant, gives Main a goal and budget. Main directs two researchers and sends each finished proof, frozen at one version, to an independent Verifier. Results, reviews and reports live in the project repository and are shown on a read-only dashboard.">
</p>

<p align="center">
  <img src="docs/assets/dashboard-report.png" width="800" alt="The dashboard's Reports view shows a worked proof that a finite tree has exactly two leaves if and only if it is a path.">
</p>

## Install

You need Linux or WSL 2, Python 3.12+, Git, [uv](https://docs.astral.sh/uv/),
Node.js 22.12+, [Herdr](https://herdr.dev) and
[Claude Code](https://code.claude.com) signed in with a subscription.

```bash
git clone https://github.com/WiktorZoga/research-engine.git
cd research-engine
uv tool install --python 3.12 --with-requirements requirements-lock.txt .
scripts/install-dashboard-assets.sh
rengine doctor .
```

Computations run in a sandbox that needs bubblewrap and systemd user scopes;
`poppler-utils` reads PDFs and Lean enables formal checks. If the shell cannot
find `rengine`, run `uv tool update-shell`.

## Quickstart

```bash
project=~/research-projects/finite-trees
rengine new "$project" examples/finite-trees/PROBLEM.md
git -C "$project" add . && git -C "$project" commit -m "Record the problem"
rengine open --project "$project"
```

This opens the lab: one Herdr session with a workspace for the project, the
dashboard at <http://localhost:8099> and the Lab Assistant. No model starts
until you start a research window with a budget, from the Assistant or with
`rengine open --model … --minutes … --messages …`. The team, a model and
effort for each role, and the optional Consultant, referee and Writer are set
in `project.toml` ([Operations](docs/OPERATIONS.md#the-team)).

## Documentation

- [Method](docs/METHOD.md): how the team works and how proofs are reviewed
- [Operations](docs/OPERATIONS.md): the lab, the Assistant, windows, project files
- [Security](docs/SECURITY.md): what each session and tool can reach
- [Architecture](docs/ARCHITECTURE.md) and [Development](docs/DEVELOPMENT.md)
- [Lean certification](docs/VERIFIER.md) · [Roadmap](docs/ROADMAP.md)

## Acknowledgements

Research Engine builds on Danus and Pharos by FrenzyMath, which build in turn
on [Rethlas](https://github.com/frenzymath/Rethlas). Their methods shape the
roles and skills, and adapted components include BM25 retrieval, proof
prechecks, the Matlas theorem-search client and the dashboard's read-projection
design. [NOTICE](NOTICE) and [docs/SKILL_SOURCES.md](docs/SKILL_SOURCES.md)
list each adapted file and its source.

## License

[Apache License 2.0](LICENSE). Adapted Danus and Pharos material remains
Copyright 2026 FrenzyMath under the same license.
