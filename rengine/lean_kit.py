"""Extract the pinned Lean and verifier resources to an operator-owned directory."""

from importlib.resources import files
from pathlib import Path
import shutil

KIT_FILES = (
    "NOTICE",
    "formal/lean-toolchain",
    "formal/lakefile.toml",
    "formal/lake-manifest.json",
    "formal/verification/LocalAudit.lean",
    "scripts/lean-bundle",
    "scripts/math-verify",
)


def resources():
    return files("rengine").joinpath("lean_support")


def install(destination):
    destination = Path(destination).resolve()
    resource = resources()
    fixtures = [item.name for item in resource.joinpath("tests", "proof-integrity").iterdir()
                if item.name.endswith(".lean") or item.name == "run.py"]
    if "run.py" not in fixtures:
        raise ValueError("Missing Lean proof-integrity runner")
    paths = (*KIT_FILES, *(f"tests/proof-integrity/{name}" for name in sorted(fixtures)))
    destination.mkdir()
    try:
        for relative in paths:
            src = resource.joinpath(*relative.split("/"))
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with src.open("rb") as reader, target.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
            if relative.startswith("scripts/"):
                target.chmod(0o755)
    except Exception:
        shutil.rmtree(destination)
        raise
    return destination
