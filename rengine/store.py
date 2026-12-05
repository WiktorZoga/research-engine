"""Host-owned, append-only project journal."""
from copy import deepcopy
import fcntl
import hashlib
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from .bm25 import bm25_scores, tokenize

LADDER = ("hypothesis", "experimental", "informal", "agent_verified",
          "cross_reviewed", "lean_local", "certified")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def atomic(path, content):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def read_proof(text):
    body = text.strip()
    if body.startswith("# "):
        body = body.partition("\n")[2].lstrip("\n")
    match = re.fullmatch(r"## Statement[ \t]*\n(.+?)\n## Proof[ \t]*\n(.+)", body, flags=re.DOTALL)
    if not match or not all(0 < len(part.strip()) <= 32000 for part in match.groups()):
        raise ValueError("Use this layout: an optional '# Title' line, then '## Statement', then '## Proof', "
                         "each nonempty and at most 32000 characters. Put scope or remarks inside "
                         "the Statement; nothing else may precede it.")
    return tuple(part.strip() for part in match.groups())


class Store:
    def __init__(self, project):
        self.root = Path(project).resolve()
        self.journal = self.root / "events"
        self.runtime = self.root / "runtime"
        if not self.runtime.is_dir():
            self.runtime.mkdir(exist_ok=True)
        self._verified_files = {}

    @contextmanager
    def lock(self, name, *, blocking=True):
        with (self.runtime / name).open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            yield

    def snapshot(self):
        try:
            stream = (self.runtime / "journal.lock").open("rb")
        except FileNotFoundError:
            # Bootstrap the lock used by writers when opening a fresh project.
            with self.lock("journal.lock"):
                return self._snapshot()
        with stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            return self._snapshot()

    def _snapshot(self):
        events = []
        verified = {}
        for index, path in enumerate(sorted(self.journal.glob("*.json"))):
            if not path.stem.startswith(f"{index:016d}-"):
                raise ValueError(f"Journal sequence mismatch at {path}")
            stat = path.stat()
            fingerprint = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            cached = self._verified_files.get(path)
            if cached and cached[0] == fingerprint:
                event = cached[1]
            else:
                envelope = json.loads(path.read_bytes())
                event = envelope["event"]
                identifier = envelope["id"]
                if (not re.fullmatch(r"[0-9]{16}-[a-f0-9]{32}", identifier)
                        or path.stem != identifier + "-" + digest(event)):
                    raise ValueError(f"Journal checksum mismatch at {path}")
            verified[path] = (fingerprint, event)
            events.append(self.materialize(event))
        self._verified_files = verified
        return State(deepcopy(events))

    def artifact(self, folder, key):
        if not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("Invalid Markdown artifact identity")
        path = self.root / folder / f"{key}.md"
        if path.resolve() != path:
            raise ValueError(f"Expected a regular project file in {folder}")
        return path

    def materialize(self, event):
        if event["kind"] == "claim" and "markdown" in event["node"]:
            node = event["node"]
            body = self.artifact("proofs", node["markdown"]).read_text()
            if digest(body) != node["markdown"]:
                raise ValueError("Proof Markdown has changed")
            statement, proof = read_proof(body)
            return {**event, "node": {**node, "content": {**node["content"], "statement": statement, "proof": proof}}}
        if event["kind"] == "memory" and (record := event.get("record", {})).get("markdown"):
            body = self.artifact("reports/published", record["markdown"]).read_text()
            if digest(body) != record["markdown"]:
                raise ValueError("Report Markdown has changed")
            return {**event, "record": {**record, "body": body}}
        return event

    def commit(self, build):
        """Validate against the latest snapshot and publish exactly one event."""
        with self.lock("journal.lock"):
            state = self._snapshot()
            event = build(state)
            if event is None:
                return None
            state.apply(self.materialize(event))
            name = f"{len(state.events):016d}-{uuid.uuid4().hex}-{digest(event)}.json"
            atomic(self.journal / name, encode({"id": name[:49], "event": event}))
            return event


class State:
    def __init__(self, events):
        self.events = events
        self.nodes = {}
        self.evidence = {}
        self.terminal = {}
        self.refuted_statements = {}
        self.memory = []
        for event in events:
            self.apply(event)

    def apply(self, event):
        kind = event["kind"]
        # Historical action records remain readable. Only their evidence is replayed.
        if kind in {"result", "package_import", "research_tool"}:
            for effect in event.get("effects", []):
                self.apply(effect)
            return
        if kind in {"start", "task_export", "operator_task", "scratchpad", "strategy", "paper_plan",
                    "paper_draft", "paper_citation_audit", "paper_reference_ledger", "paper_review"}:
            return
        if kind == "claim":
            node = event["node"]
            if digest(node["content"]) != node["id"]:
                raise ValueError("Invalid node identity")
            if set(node["content"]["deps"]) - self.nodes.keys():
                raise ValueError("Missing dependency")
            self.nodes.setdefault(node["id"], node)
            return
        if kind == "memory":
            self.memory.append(event)
            return
        target = event["target"]
        if target not in self.nodes:
            raise ValueError("Unknown claim")
        if kind in {"refute", "retract", "recheck"}:
            statement = self.statement_id(target)
            if kind == "refute":
                self.refuted_statements[statement] = event
            elif kind == "retract":
                self.terminal[target] = "retracted"
            else:
                self.terminal.pop(target, None)
                self.refuted_statements.pop(statement, None)
            return
        if kind not in {"verifier", "reviewer", "experiment", "lean", "certificate", "formal_proposal", "formal_draft"}:
            raise ValueError(f"Unknown event kind {kind}")
        self.evidence.setdefault(target, []).append(event)

    def statement_id(self, target):
        content = self.nodes[target]["content"]
        return digest({"statement": content["statement"], "definitions": content.get("definitions", {})})

    def excluded(self, target):
        return target in self.terminal or self.statement_id(target) in self.refuted_statements

    def assessment(self, target):
        evidence = self.evidence.get(target, [])
        reviews = [event for event in evidence if event["kind"] in {"verifier", "reviewer"}]
        return {
            "statement_id": self.statement_id(target),
            "proof_review": reviews,
            "experiments": [event for event in evidence if event["kind"] == "experiment"],
            "formal_evidence": [event for event in evidence if event["kind"] in {"lean", "certificate", "formal_proposal", "formal_draft"}],
            "refutation": self.refuted_statements.get(self.statement_id(target)),
            "needs_review": bool(self.suspect(target)) or any(not item["passed"] for item in reviews),
            "unsettled_dependencies": [
                dep for dep in self.nodes[target]["content"]["deps"]
                if self.status(dep) in {"hypothesis", "experimental", "informal"}
            ],
        }

    def ancestors(self, target):
        pending = list(self.nodes[target]["content"]["deps"])
        seen = set()
        while pending:
            dep = pending.pop()
            if dep not in seen:
                seen.add(dep)
                pending.extend(self.nodes[dep]["content"]["deps"])
        return seen

    def suspect(self, target):
        return sorted(dep for dep in self.ancestors(target) if self.excluded(dep))

    def cross_review(self, target):
        author = self.nodes[target]["family"]
        evidence = self.evidence.get(target, [])
        first = next((item for item in evidence if item["kind"] == "verifier" and item["passed"]), None)
        if first is None or author == "external-unverified":
            return False
        return any(item["kind"] == "reviewer" and item["passed"]
                   and item["family"] not in {author, first["family"]} for item in evidence)

    def status(self, target):
        node = self.nodes[target]
        evidence = self.evidence.get(target, [])
        if self.statement_id(target) in self.refuted_statements:
            return "refuted"
        if target in self.terminal:
            return self.terminal[target]
        if any(e["kind"] == "certificate" for e in evidence):
            return "certified"
        if any(e["kind"] == "lean" and e["passed"] and e["fidelity"] for e in evidence):
            return "lean_local"
        passes = [e for e in evidence if e["kind"] == "verifier" and e["passed"]]
        if passes:
            return "cross_reviewed" if self.cross_review(target) else "agent_verified"
        if node["content"]["proof"]:
            return "informal"
        if any(e["kind"] == "experiment" and e["passed"] for e in evidence):
            return "experimental"
        return "hypothesis"

    def search(self, query, limit=10, *, scope="all"):
        documents = []
        if scope in {"all", "claims"}:
            documents.extend(self.nodes.values())
        if scope in {"all", "memory"}:
            documents.extend(self.memory)
        if scope == "all":
            documents.extend(event for events in self.evidence.values() for event in events
                             if event["kind"] in {"verifier", "reviewer", "experiment"})
        return rank(query, documents, limit)


def rank(query, documents, limit):
    scores = bm25_scores(query, [tokenize(encode(doc).decode()) for doc in documents])
    hits = sorted(zip(scores, documents), key=lambda hit: hit[0], reverse=True)
    return [doc for score, doc in hits[:limit] if score > 0]
