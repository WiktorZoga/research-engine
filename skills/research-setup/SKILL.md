---
name: research-setup
description: Install Research Engine on this machine, create a research project from the user's problem, and open the lab. Use when someone asks to install, set up or try Research Engine, or to start research on a new problem.
---

Work from the repository root. Explain each step briefly, run what you can, and
ask before anything that needs `sudo`, changes the user's shell profile or
starts a model.

## 1. Check the machine

Research Engine needs Linux or WSL 2, Python 3.12+, Git, `uv`, Node.js 22.12+,
[Herdr](https://herdr.dev) and [Claude Code](https://code.claude.com) signed in
with a subscription. Computations need `bubblewrap` and systemd user scopes;
`poppler-utils` reads PDFs; Lean (`elan`) enables formal checks and is
optional. Check each with `command -v` or `--version`, and `claude auth status`.
List what is missing with the command that would install it, and install only
what the user approves.

## 2. Install

```bash
uv tool install --python 3.12 --with-requirements requirements-lock.txt .
scripts/install-dashboard-assets.sh
rengine doctor .
```

If the shell cannot find `rengine`, run `uv tool update-shell` and open a new
shell. `rengine doctor .` must show a network-isolated sandbox and user scopes;
read any failure to the user. To cap all computations together, offer to copy
`scripts/rengine-compute.slice` to `~/.config/systemd/user/` and run
`systemctl --user daemon-reload`.

## 3. Trust the lab folder

Projects live under `~/research-projects` (or a root the user chooses).
Claude Code asks once whether it trusts a folder. Ask the user to run `claude`
once in the lab root, accept the dialog and quit; plain subfolders inherit the
answer. Each project is its own Git repository, which the lab root's answer
does not cover, so section 4 approves each project once.

## 4. Write the problem with the user

Ask for the question, its definitions, what is already known and what would
count as progress. Draft `PROBLEM.md` from the answers: the question, the
definitions, the goal and what counts as a result. Put earlier work, if any, in
a `CONTEXT.md` with what is proved, what failed and why, and the literature.
Keep directions and expected answers out of both files; choosing routes is
Main's work. `examples/finite-trees/PROBLEM.md` is a small problem for a first
try.

```bash
rengine new ~/research-projects/NAME PROBLEM.md
git -C ~/research-projects/NAME add . && git -C ~/research-projects/NAME commit -m "Record the problem"
```

Then add `CONTEXT.md` if there is one and commit again. Settings go in the
project's `project.toml`, before its first table:
- `report_language = "Polish"` for reports in another language;
- the literature policy under `[tools]`: in a private project, list the
  approved queries in `public_queries`, or set `public_research = true` if the
  topic may be disclosed;
- the team under `[team]`: sizes, a model and effort per role, and the optional
  Consultant, referee and Writer, as
  [Operations](../../docs/OPERATIONS.md#the-team) shows. Without it the team is
  Main, two researchers and one Verifier on one model.

Finally ask the user whether Claude Code may trust the new project, and with
their yes run `rengine trust ~/research-projects/NAME`. It answers Claude
Code's own dialog once for the project; later windows, more researchers or
verifiers, and restarts need nothing more. `rengine open` refuses an untrusted
project before any clock starts.

## 5. Open the lab

`rengine open --project ~/research-projects/NAME` opens the Herdr session
`research-lab`, the dashboard at <http://localhost:8099> and the Lab Assistant,
and starts no model. The Assistant can be reached from a phone in Claude → Code
as "Research Lab Assistant".

To start research, follow research-ops: agree on the budget with the user
first.
