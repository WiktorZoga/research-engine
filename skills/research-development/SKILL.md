---
name: research-development
description: Change or validate Research Engine itself: code, role texts, project skills, permissions, dashboard or packaging, tested offline with fixtures.
---

Read AGENTS.md, [Architecture](../../docs/ARCHITECTURE.md) and, before touching
a trust boundary, [Security](../../docs/SECURITY.md). Never call a live model in
tests; a live window needs the user's approval of model and budget.

## Where things are

- `rengine/`: the engine. `native.py` builds each Claude Code session (settings,
  tools, hooks, subagents) and `herdr.py` opens the lab.
- `rengine/roles/native_*.md`: session and subagent roles, appended to the
  system prompt with the startup context.
- `rengine/skills/`: research skills installed into projects. When you change
  one, add the previous file's hash to `PREVIOUS` in `rengine/skills.py` so
  existing projects upgrade.
- `skills/`: operator and developer skills of this repository.
- `scripts/claude-permissions/`: the permission check against real Claude Code.

## Check a change

```bash
python -m unittest discover -s tests -v
npm ci --prefix dashboard-assets && npm test --prefix dashboard-assets   # dashboard
```

Browser tests need `scripts/install-dashboard-assets.sh` and
`npm exec --prefix dashboard-assets -- playwright install chromium` once.

After changing roles, command forms, settings or subagents, reinstall the tool
and run the permission check. It runs every role's exact session command in
`claude -p` against a scripted stand-in model, and checks that each role command
is allowed and isolation refuses the rest:

```bash
uv tool install --force --no-cache --python 3.12 --with-requirements requirements-lock.txt .
~/.local/share/uv/tools/rengine/bin/python -I scripts/claude-permissions/check.py
```

After changing installation or package resources, commit and run
`scripts/validate-clean-clone.sh "$PWD"`. A running dashboard keeps its old
code: restart it after reinstalling.

## Keep

Upstream provenance in source headers and NOTICE; the review boundary (a model
review is evidence, only the independent Lean verifier certifies); credentials,
signing keys and verifier registries outside the repositories; one architecture
diagram, `docs/assets/architecture.html`, exported to SVG with the
diagram-design skill.
