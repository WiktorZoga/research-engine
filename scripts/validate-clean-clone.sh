#!/usr/bin/env bash
# Validate an already committed source tree from a new checkout and venv.
set -euo pipefail

if [[ $# != 1 ]]; then
    printf 'Usage: %s <committed-repository-path-or-url>\n' "$0" >&2
    exit 2
fi
umask 077
unset PYTHONPATH PYTHONHOME
scratch=$(mktemp -d "${TMPDIR:-/tmp}/rengine-clean-clone.XXXXXXXX")
printf 'Validation directory: %s\n' "$scratch"
git clone --no-local -- "$1" "$scratch/src"
src="$scratch/src"
python3 -m venv "$scratch/venv"
venv="$scratch/venv"
"$venv/bin/python" -m pip install -r "$src/requirements-lock.txt"
"$venv/bin/python" -m pip install --no-deps "$src"
mkdir "$scratch/work"
cd "$scratch/work"
"$venv/bin/python" - <<'PY'
import sys
from importlib.resources import files
from pathlib import Path
import rengine
assert Path(rengine.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), rengine.__file__
assert files("rengine").joinpath("dashboard_static/index.html").is_file()
assert files("rengine").joinpath("skills/math-prove/SKILL.md").is_file()
PY
rengine="$venv/bin/rengine"
"$rengine" --version
"$rengine" roles native_main > main-role.txt
"$rengine" roles native_verifier > verifier-role.txt
"$rengine" open --help > open-help.txt
"$rengine" lean-kit "$scratch/lean-kit"
test -x "$scratch/lean-kit/scripts/math-verify"
test -f "$scratch/lean-kit/formal/lake-manifest.json"
test -f "$scratch/lean-kit/tests/proof-integrity/Honest.lean"
project="$scratch/research"
"$rengine" new "$project" "$src/examples/finite-trees/PROBLEM.md"
test -d "$project/.git"
test -r "$project/.claude/skills/math-prove/SKILL.md"
printf '# Fixture report\n\nRead the result offline.\n' > sample.md
"$rengine" report "$project" --publish sample.md
"$rengine" report "$project" --latest > saved.md
cmp sample.md saved.md
"$rengine" status "$project" > status.json
"$rengine" doctor "$project" > doctor.json
"$venv/bin/python" -m unittest discover -s "$src/tests" -v
git -C "$src" rev-parse HEAD
printf 'Clean-clone validation complete. Reports: %s/work\n' "$scratch"
