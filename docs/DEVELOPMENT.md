# Development

## Install

The README installs the command with `uv tool`. To update from the same checkout
without changing the version:

```bash
uv tool install --force --no-cache --python 3.12 --with-requirements requirements-lock.txt .
```

A running dashboard keeps its old code; restart it as described in
[Operations](OPERATIONS.md#the-lab).

In a virtual environment, install `requirements-lock.txt` and then
`python -m pip install --no-deps .`. For an important project, record the engine
commit next to the version pin in `project.toml`.

## Tests

```bash
python -m unittest discover -s tests -v
scripts/validate-clean-clone.sh "$PWD"     # after changing installation or package resources
npm ci --prefix dashboard-assets
npm exec --prefix dashboard-assets -- playwright install chromium
npm test --prefix dashboard-assets
```

Browser tests need the assets from `scripts/install-dashboard-assets.sh`. Tests
use stand-in clients and never call a model. Cases that need local tools
(bubblewrap, Lean, poppler) report a skip when the tool is missing.

`scripts/claude-permissions/check.py` runs the whole research cycle through the
installed Claude Code with each session's real settings and working directory,
with a scripted stand-in for the model, and checks that every role command is
allowed and that isolation still refuses the rest. Run it with the installed
engine's Python after changing roles, command forms or settings.

[LIVE_ACCEPTANCE.md](LIVE_ACCEPTANCE.md) describes a short end-to-end run with a
real model. Run it only after the operator has approved the account, model and
budget.

## Roles and skills

Session roles are in `rengine/roles/native_*.md` and are appended to the
client's system prompt together with the startup context. Project skills are in
`rengine/skills`; `rengine skills PROJECT` installs them into the project's
`.agents/skills` and `.claude/skills`. When you change a skill, add the previous
file's hash to `PREVIOUS` in `rengine/skills.py` so existing projects can
upgrade. [SKILL_SOURCES.md](SKILL_SOURCES.md) lists the sources and licenses;
each file adapted from upstream names its source in a header.

## Diagrams

The figures in `docs/assets` are generated from `docs/assets/src/build.py`, which
writes HTML sources in the format of
[diagram-design](https://github.com/cathrynlavery/diagram-design) (MIT). Export
them to SVG with that skill's `scripts/export_svg.py --system-fonts`, and check
them with its `self_check.py` and `verify_geometry.py`.
