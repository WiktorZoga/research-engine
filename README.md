# Research Engine

A team of Claude Code sessions that works on a mathematics problem, reviews
every proof at the exact version submitted, and keeps what it learns in Git.

<p align="center">
  <img src="docs/assets/architecture.svg" width="760" alt="The mathematician works through the Lab Assistant with Main. Main sends questions to N researchers and exact proof versions to M verifiers, and may consult an optional Consultant and Writer. Verifiers may use a fresh Referee. Researchers submit proofs to the Fact Graph; Main keeps the Global Memory. Both live in the project's Git repository, which receives optional Lean certificates and feeds the reports and the dashboard.">
</p>

## Get started

Clone the repository, open it in Claude Code or Codex, and ask:

> Install Research Engine and help me start a project on my problem.

The agent follows [research-setup](skills/research-setup/SKILL.md): it checks
the machine (Linux or WSL 2, with Herdr and a Claude subscription), installs
the engine, writes the problem with you and opens the lab. Research starts only
on a budget you approve.

## More

- [Skills](skills/README.md): what you, your agent and the research sessions follow
- [Method](docs/METHOD.md) · [Operations](docs/OPERATIONS.md) ·
  [Security](docs/SECURITY.md) · [Architecture](docs/ARCHITECTURE.md) ·
  [Lean certification](docs/VERIFIER.md) · [Roadmap](docs/ROADMAP.md)

## Acknowledgements and license

Research Engine builds on [Danus](https://github.com/frenzymath/Danus) and
[Pharos](https://github.com/frenzymath/Pharos) by FrenzyMath, which build on
[Rethlas](https://github.com/frenzymath/Rethlas). Their methods shape the roles
and skills; [NOTICE](NOTICE) lists every adapted file.

[Apache License 2.0](LICENSE). Adapted Danus and Pharos material remains
Copyright 2026 FrenzyMath under the same license.
