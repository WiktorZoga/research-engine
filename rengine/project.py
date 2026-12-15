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
    plain = config.get("explain_language")
    if plain is not None and (not isinstance(plain, str) or not plain.strip() or not plain.isprintable()):
        raise ValueError("Set explain_language to a language name")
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
    if (not isinstance(raw, dict)
            or raw.keys() - {"researchers", "verifiers", *ROLES, *SUBAGENTS, "cross_reviewer"}):
        raise ValueError("[team] takes researchers, verifiers and the tables "
                         + ", ".join(f"[team.{name}]" for name in (*ROLES, *SUBAGENTS, "cross_reviewer")))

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
    if "cross_reviewer" in raw:
        result["cross_reviewer"] = cross_reviewer(raw["cross_reviewer"])
    window = config.get("window", {})
    minutes = window.get("report_minutes") if isinstance(window, dict) else False
    if (not isinstance(window, dict) or window.keys() - {"report_minutes", "computation_seconds"}
            or (minutes is not None and (type(minutes) not in (int, float) or not 0 <= minutes <= 240))):
        raise ValueError("Set [window] report_minutes to a number of minutes from 0 to 240")
    result["report_minutes"] = minutes
    # A session's Bash call lasts at most ten minutes, so a longer computation would be lost.
    seconds = window.get("computation_seconds", 30)
    if type(seconds) is not int or not 10 <= seconds <= 540:
        raise ValueError("Set [window] computation_seconds to a whole number from 10 to 540")
    result["computation_seconds"] = seconds
    return result


REVIEWER_NAME = re.compile(r"[A-Z][A-Za-z0-9 ._-]{0,39}")
PLACEHOLDERS = ("{workdir}", "{packet}", "{output}")


def cross_reviewer(entry):
    """A command-line agent of another model family that reviews exported proof versions."""
    keys = {"name", "command", "calls", "timeout_minutes"}
    if not isinstance(entry, dict) or entry.keys() - keys or not {"name", "command"} <= entry.keys():
        raise ValueError("[team.cross_reviewer] takes name, command, calls and timeout_minutes; "
                         "name and command are required")
    name, command = entry["name"], entry["command"]
    if not isinstance(name, str) or not REVIEWER_NAME.fullmatch(name) or name.lower().startswith("verifier"):
        raise ValueError("Set [team.cross_reviewer] name to a short capitalised name such as Codex, "
                         "other than Verifier")
    if (not isinstance(command, list) or not 1 <= len(command) <= 40
            or any(not isinstance(part, str) or not part or "\n" in part or len(part) > 400 for part in command)
            or command[0] in PLACEHOLDERS
            or any(placeholder in part and part != placeholder for part in command for placeholder in PLACEHOLDERS)):
        raise ValueError("Set [team.cross_reviewer] command to a list of arguments; a placeholder "
                         "such as {output} must be a whole argument")
    calls, timeout = entry.get("calls", 6), entry.get("timeout_minutes", 20)
    if type(calls) is not int or not 1 <= calls <= 40:
        raise ValueError("Set [team.cross_reviewer] calls to a whole number from 1 to 40")
    if type(timeout) is not int or not 1 <= timeout <= 120:
        raise ValueError("Set [team.cross_reviewer] timeout_minutes to a whole number from 1 to 120")
    return {"name": name, "command": command, "calls": calls, "timeout_minutes": timeout}


def team_of(root):
    """The team of a project, read without the checks that need PROBLEM.md."""
    path = Path(root) / "project.toml"
    return team(tomllib.loads(path.read_text()) if path.is_file() else {})
