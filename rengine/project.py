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
    exemplar = config.get("report_exemplar")
    if exemplar is not None and (not isinstance(exemplar, str) or not EXEMPLAR.fullmatch(exemplar)
                                 or ".." in exemplar.split("/") or not (root / exemplar).is_file()):
        raise ValueError("Set report_exemplar to the path of a Markdown file in the project")
    team(config)
    return config, problem.decode()


EXEMPLAR = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}\.md")
MODEL = re.compile(r"[a-z0-9][a-z0-9.\[\]-]{0,63}")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ROLES = ("main", "researcher", "verifier")
# Optional subagents: who may call each, and its calls per window unless [team.NAME] calls says otherwise.
SUBAGENTS = {"writer": ("main", 2), "consultant": ("main", 2), "referee": ("verifier", 6)}


def team(config):
    """The research team from project.toml: sizes, model and effort per role, optional subagents."""
    raw = config.get("team", {})
    if not isinstance(raw, dict) or raw.keys() - {"researchers", "verifiers", *ROLES, *SUBAGENTS}:
        raise ValueError("[team] takes researchers, verifiers and the tables "
                         + ", ".join(f"[team.{name}]" for name in (*ROLES, *SUBAGENTS)))

    def count(key, default, top):
        value = raw.get(key, default)
        if type(value) is not int or not 1 <= value <= top:
            raise ValueError(f"Set [team] {key} to a whole number from 1 to {top}")
        return value

    result = {"researchers": count("researchers", 2, 6), "verifiers": count("verifiers", 1, 3),
              "roles": {}, "subagents": {}}
    for name in (*ROLES, *SUBAGENTS):
        entry = raw.get(name)
        if entry is None:
            continue
        keys = {"model", "effort"} | ({"calls"} if name in SUBAGENTS else set())
        if not isinstance(entry, dict) or entry.keys() - keys:
            raise ValueError(f"[team.{name}] takes " + ", ".join(sorted(keys)))
        model, effort = entry.get("model"), entry.get("effort")
        if model is not None and (not isinstance(model, str) or not MODEL.fullmatch(model)):
            raise ValueError(f"Set [team.{name}] model to a Claude model name or alias")
        if effort is not None and effort not in EFFORTS:
            raise ValueError(f"Set [team.{name}] effort to one of {', '.join(EFFORTS)}")
        if name in ROLES:
            result["roles"][name] = {"model": model, "effort": effort}
            continue
        caller, default = SUBAGENTS[name]
        calls = entry.get("calls", default)
        if type(calls) is not int or not 1 <= calls <= 40:
            raise ValueError(f"Set [team.{name}] calls to a whole number from 1 to 40")
        result["subagents"][name] = {"model": model or "inherit", "effort": effort, "calls": calls, "caller": caller}
    window = config.get("window", {})
    minutes = window.get("report_minutes") if isinstance(window, dict) else False
    if (not isinstance(window, dict) or window.keys() - {"report_minutes"}
            or (minutes is not None and (type(minutes) not in (int, float) or not 0 <= minutes <= 240))):
        raise ValueError("Set [window] report_minutes to a number of minutes from 0 to 240")
    result["report_minutes"] = minutes
    return result


def team_of(root):
    """The team of a project, read without the checks that need PROBLEM.md."""
    path = Path(root) / "project.toml"
    return team(tomllib.loads(path.read_text()) if path.is_file() else {})
