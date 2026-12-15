"""Persistent Git worktrees and Markdown candidates for the interactive team.

Worktree pattern adapted from math-research at cccaa17. Submissions carry
reported provenance and remain candidates independently of the client used.
"""
import json
from pathlib import Path
import re
import subprocess
import time
from threading import Event

from . import attempts, skills, supervised
from .experiments import run_agent
from .prechecks import run_prechecks
from .project import team_of
from .store import LADDER, atomic, digest, encode, read_proof

ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,119}")


def directory(store, name):
    if not ID.fullmatch(name):
        raise ValueError("Invalid researcher name")
    return store.runtime / "researchers" / name


def create(store, name, model, assignment):
    if not ID.fullmatch(model):
        raise ValueError("Expected an explicit model ID or alias")
    folder = directory(store, name)
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    worktree = workspace(store, name)
    if name != "main":
        if not worktree.exists():
            subprocess.run(["git", "-C", store.root, "worktree", "add", "--detach", worktree, "HEAD"],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        skills.install(worktree)
        checkpoint = worktree / "CHECKPOINT.md"
        if not checkpoint.exists():
            checkpoint.write_text("# Research checkpoint\n\n")
    row = {"name": name, "goal": "main", "provider": "claude", "model": model,
           "worktree": str(worktree), "assignment": assignment}
    atomic(folder / "profile.json", encode(row))
    return row


def profile(store, name):
    return json.loads((directory(store, name) / "profile.json").read_bytes())


def set_model(store, name, model):
    """A window may choose another model for a session; earlier submissions keep the model they recorded."""
    if not ID.fullmatch(model):
        raise ValueError("Expected an explicit model ID or alias")
    row = profile(store, name)
    if row["provider"] != "claude":
        raise ValueError(f"{name} has a profile for another client")
    atomic(directory(store, name) / "profile.json", encode({**row, "model": model}))


def profiles(store):
    return [profile(store, path.parent.name) for path in sorted((store.runtime / "researchers").glob("*/profile.json"))]


def workspace(store, name):
    return store.root if name == "main" else directory(store, name) / "worktree"


def active(store, name):
    try:
        with store.lock(f"researcher-{name}.lock", blocking=False):
            return False
    except BlockingIOError:
        return True


def assignment(state, name):
    return next((entry["text"] for entry in reversed(state.memory)
                 if entry["category"] == "researcher_assignment" and entry.get("researcher") == name), None)


def assign(store, name, task):
    row = profile(store, name)
    if not task.strip() or len(task) > 16000:
        raise ValueError("Expected a nonempty assignment of up to 16000 characters")
    store.commit(lambda state: None if assignment(state, name) == task else {
        "kind": "memory", "category": "researcher_assignment", "goal": row["goal"],
        "researcher": name, "text": task, "at": time.time()})


def checkpoint(store, state, name):
    path = workspace(store, name) / "CHECKPOINT.md"
    if path.resolve() == path and path.is_file():
        with path.open(encoding="utf-8", errors="replace") as stream:
            text = stream.read(6000).strip()
        if text and text != "# Research checkpoint":
            return {"text": text, "at": path.stat().st_mtime}
    return next((entry for entry in reversed(state.memory)
                 if entry["category"] == "direction" and entry.get("researcher") == name), None)


def usable(state, claim):
    return claim in state.nodes and all(
        not state.excluded(key) and not state.assessment(key)["needs_review"]
        and (state.status(key) in LADDER[3:] or supervised.has_current_pass(state, key))
        for key in {claim} | state.ancestors(claim))


def submit(store, name, path, dependencies, applications):
    from .knowledge import proof_references

    row = profile(store, name)
    body = path.read_text().strip() + "\n"
    statement, proof = read_proof(body)
    if run_prechecks(statement, proof):
        raise ValueError("Submitted result does not meet minimum proof requirements")
    if len(dependencies) > 24 or len(set(dependencies)) != len(dependencies) or len(applications) > 16:
        raise ValueError("Use up to 24 distinct proof dependencies and 16 applications")
    markdown = digest(body)
    artifact = store.artifact("proofs", markdown)
    claim = None

    def publish(state):
        nonlocal claim
        if any(not usable(state, dep) for dep in dependencies):
            raise ValueError("Dependencies must be current reviewed proofs")
        refs = proof_references(state, applications)
        known = {(ref["arxiv_id"], ref["result"]) for ref in refs}
        if set(re.findall(r"\]\(source:([^#)\s]+)#([^\s)]+)\)", proof)) - known:
            raise ValueError("Declare the saved application for each source-result link")
        content = {"deps": sorted(dependencies), **({"references": refs} if refs else {})}
        claim = digest({**content, "statement": statement, "proof": proof})
        if claim in state.nodes:
            return None
        artifact.parent.mkdir(exist_ok=True)
        atomic(artifact, body.encode())
        return {"kind": "claim", "at": time.time(), "researcher": name,
                "reported_execution": {"backend": row["provider"], "model": row["model"]},
                "node": {"id": claim, "content": content, "family": "external-unverified", "markdown": markdown}}

    store.commit(publish)
    return claim


def feedback(store, name):
    row = profile(store, name)
    state = store.snapshot()
    claims = dict.fromkeys(item["claim"] if item["kind"] == "package_import" else item["node"]["id"]
                           for item in state.events
                           if (item["kind"] == "package_import" and item["reported_author"] == name)
                           or (item["kind"] == "claim" and item.get("researcher") == name))
    question = assignment(state, name) or row["assignment"]
    return {"assignment": question,
            "tried_before": attempts.brief(attempts.related(store, state, question)) if assignment(state, name) else [],
            "claims": [{"claim": key, "status": state.status(key),
                        "statement": state.nodes[key]["content"]["statement"],
                        **state.assessment(key), "supervised_reviews": supervised.reviews(state, key)} for key in claims]}


def experiment(store, name, script, *, seed, scope, method, own_worktree=False):
    profile(store, name)
    script = script.resolve()
    folder = workspace(store, name) if own_worktree else store.root
    language = {".py": "python", ".c": "c"}.get(script.suffix)
    if not language or not script.is_relative_to(folder):
        raise ValueError("An experiment needs a Python script or a C program inside its workspace")
    if script.stat().st_size > 16000:
        raise ValueError("Experiment script exceeds 16000 bytes")
    result = run_agent(script.read_text(), language, seed=seed, scope=scope, method=method, stop=Event(),
                       seconds=team_of(store.root)["computation_seconds"])
    store.commit(lambda _: {"kind": "memory", "goal": "main", "category": "experiment",
                            "researcher": name, "text": scope,
                            "experiment": {**result, "script": script.name}, "at": time.time()})
    return result
