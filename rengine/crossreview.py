"""A second review of an exact proof version by a model from another family.

The reviewer is an external command-line agent, such as `codex exec` or
`gemini -p`, configured in [team.cross_reviewer] of project.toml. It reads the
exported review packet in an empty directory and replies with a Markdown review
that starts with # Pass, # Gaps or # Fail. Its verdict is recorded as a
supervised review under its own name: evidence, never certification.
"""
from importlib.resources import files
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time

from . import native, supervised
from .contracts import instructions_for
from .project import team_of

HEADING = re.compile(r"^#\s*(pass|gaps|fail)\s*$", re.IGNORECASE | re.MULTILINE)


def config(root):
    entry = team_of(root).get("cross_reviewer")
    if not entry:
        raise ValueError("Add a [team.cross_reviewer] table with name and command to project.toml")
    return entry


def prompt():
    skill = files("rengine").joinpath("skills", "math-review", "SKILL.md").read_text(encoding="utf-8")
    body = skill.split("-->", 1)[1].strip() if "-->" in skill else skill
    return instructions_for("native_cross_reviewer") + "\n\n## Review procedure\n\n" + body + "\n"


def used(state, name, since):
    return sum(1 for item in supervised.reviews_all(state)
               if item["reviewer"] == name and (item.get("at") or 0) >= since)


def allowance(store, entry, outside_window, now):
    """Inside an open window, calls count against [team.cross_reviewer] calls.

    Outside a window only the owner runs a cross review, after approving it, and says so.
    """
    window = native.budget(store)
    open_window = bool(window) and not window.get("stopped") and now < window.get("deadline", 0)
    if open_window:
        if used(store.snapshot(), entry["name"], window["started"]) >= entry["calls"]:
            raise ValueError(f"{entry['name']} has used its {entry['calls']} cross reviews in this window")
        return
    if not outside_window:
        raise ValueError("No window is open. The owner may run a cross review with --outside-window "
                         "after approving its use of the reviewer's quota")


def argv(command, workdir, packet, output):
    values = {"{workdir}": str(workdir), "{packet}": str(packet), "{output}": str(output)}
    return [values.get(part, part) for part in command]


def review_text(raw):
    """The review from its verdict heading on; agents sometimes say a line first."""
    match = HEADING.search(raw or "")
    if not match:
        raise ValueError("The cross reviewer's reply has no # Pass, # Gaps or # Fail line")
    text = raw[match.start():].strip()
    heading, _, notes = text.partition("\n")
    notes = notes.strip() or "No findings written."
    return f"# {match.group(1).capitalize()}\n\n{notes[:24000]}\n"


def run(store, claim, *, outside_window=False, runner=subprocess.run, now=time.time):
    entry = config(store.root)
    allowance(store, entry, outside_window, now())
    with TemporaryDirectory(prefix="rengine-cross-review-") as directory:
        workdir = Path(directory)
        packet = workdir / f"{claim}.input.md"
        output = workdir / "reply.md"
        supervised.export(store, claim, packet)
        try:
            result = runner(argv(entry["command"], workdir, packet, output), input=prompt(), cwd=workdir,
                            capture_output=True, text=True, timeout=entry["timeout_minutes"] * 60)
        except FileNotFoundError as error:
            raise ValueError(f"Cannot start the cross reviewer: {error.filename} is not installed") from error
        except subprocess.TimeoutExpired as error:
            raise ValueError(f"The cross reviewer did not answer within {entry['timeout_minutes']} minutes") from error
        if result.returncode:
            raise ValueError(f"The cross reviewer failed with exit code {result.returncode}: "
                             + (result.stderr or "").strip()[-1000:])
        raw = output.read_text(encoding="utf-8", errors="replace") if "{output}" in entry["command"] else result.stdout
        review = workdir / f"{claim}.md"
        review.write_text(review_text(raw), encoding="utf-8")
        supervised.record(store, claim, review, entry["name"])
        return {"claim": claim, "reviewer": entry["name"],
                "verdict": review.read_text().splitlines()[0][2:].lower()}
