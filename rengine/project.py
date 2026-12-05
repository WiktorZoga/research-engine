import hashlib
import re
from pathlib import Path
import tomllib

from . import __version__
from .skills import install


def create(root, problem):
    root = Path(root)
    if not problem.strip():
        raise ValueError("Expected a nonempty problem")
    root.mkdir(exist_ok=False, parents=True)
    for name in ("events", "runtime", "proofs", "reports", "knowledge", "experiments"):
        (root / name).mkdir()
    (root / ".gitignore").write_text("runtime/\n")
    (root / "PROBLEM.md").write_text(problem)
    (root / "CONTEXT.md").write_text("# Research context\n\n")
    (root / "GUIDANCE.md").write_text("")
    sha = hashlib.sha256(problem.encode()).hexdigest()
    (root / "project.toml").write_text(f'problem_sha256 = "{sha}"\nengine_version = "{__version__}"\n')
    install(root)


def load(root):
    problem = (root / "PROBLEM.md").read_bytes()
    config = tomllib.loads((root / "project.toml").read_text())
    if hashlib.sha256(problem).hexdigest() != config.get("problem_sha256"):
        raise ValueError("PROBLEM.md hash mismatch")
    pinned = config.get("engine_version")
    if pinned is not None and pinned != __version__:
        raise ValueError(f"Project pins rengine {pinned}; installed version is {__version__}")
    language = config.get("report_language")
    if language is not None and (not isinstance(language, str) or not language.strip() or not language.isprintable()):
        raise ValueError("Set report_language to a language name")
    policy = config.get("tools", {})
    if (not isinstance(policy, dict)
            or any(type(policy[key]) is not bool for key in policy.keys() & {
                "literature", "matlas", "openalex", "public_research"})
            or not isinstance(policy.get("public_queries", []), list)
            or len(policy.get("public_queries", [])) > 40
            or any(not isinstance(query, str) or not 1 <= len(query) <= 2000 or query != query.strip()
                   for query in policy.get("public_queries", []))):
        raise ValueError("Expected boolean literature switches and a list of public queries")
    team = config.get("team", {})
    model = team.get("writer", {}).get("model", "inherit") if isinstance(team, dict) and isinstance(team.get("writer", {}), dict) else None
    if model is None or not isinstance(model, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.\[\]-]{0,63}", model):
        raise ValueError("Set [team.writer] model to a Claude model name or inherit")
    return config, problem.decode()
