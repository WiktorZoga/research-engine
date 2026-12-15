"""Read-only projections of the journal for the dashboard views.

Every function takes a State snapshot and returns plain data. Nothing here
writes to the project. Times come from the journal: an event without its own
timestamp inherits the previous one and is marked approximate.
"""
from collections import Counter
from . import dashboard_activity as activity, attempts, herdr, native, inspection, knowledge, supervised

REVIEW_KINDS = {"verifier", "reviewer"}
FORMAL_KINDS = {"lean", "certificate", "formal_proposal", "formal_draft"}


def actor(event, lane=None):
    execution = event.get("execution", {})
    return {"lane": lane or execution.get("executor") or event.get("lane"),
            "model": execution.get("model") or event.get("model"),
            "family": execution.get("family") or event.get("family"),
            "backend": execution.get("backend") or event.get("backend")}


class Journal:
    """One ordered pass over the events, keeping times and attribution."""

    def __init__(self, state):
        self.state = state
        self.entries = []
        self.claims = {}
        self.evidence_times = {}
        self.retractions = {}
        self.experiments = []
        clock, approximate = None, True
        for index, event in enumerate(state.events):
            if "at" in event:
                clock, approximate = event["at"], False
            else:
                approximate = True
            self.visit(index, event, clock, approximate)

    def visit(self, index, event, at, approximate, parent=None):
        kind = event["kind"]
        when = {"at": at, "approximate": approximate, "sequence": index}
        if kind in {"result", "package_import", "research_tool"}:
            for effect in event.get("effects", []):
                self.visit(index, effect, at, approximate, parent=event)
            return
        if kind == "claim":
            node = event["node"]
            source = parent or event
            info = {**when, "number": len(self.claims) + 1,
                    "researcher": source.get("reported_author") or source.get("researcher"),
                    "model": source.get("reported_execution", source.get("execution", {})).get("model")}
            self.claims.setdefault(node["id"], info)
            self.entries.append({**when, "type": "claim", "claim": node["id"],
                                 "researcher": info["researcher"], "model": info["model"]})
            return
        if kind in REVIEW_KINDS | FORMAL_KINDS or kind == "experiment":
            self.evidence_times[id(event)] = when
            entry = {**when, "type": kind, "claim": event["target"],
                     **({"passed": event.get("passed")} if "passed" in event else {})}
            if kind in REVIEW_KINDS:
                entry.update(verdict=event["review"]["verdict"], **actor(event))
            self.entries.append(entry)
            if kind == "experiment":
                self.experiments.append({**when, "event": event, "claim": event["target"]})
            return
        if kind in {"refute", "retract", "recheck"}:
            self.retractions.setdefault(event["target"], []).append({**when, "kind": kind,
                                                                    "reason": event["reason"]})
            self.entries.append({**when, "type": kind, "claim": event["target"],
                                 "text": event["reason"]})
            return
        if kind == "memory":
            category = event["category"]
            if manifest := event.get("experiment") or event.get("manifest"):
                self.experiments.append({**when, "event": manifest, "claim": None,
                                         "researcher": event.get("researcher")})
            if category in {"researcher_assignment", "supervised_review", "experiment", "direction", "dead_end", "attempt"}:
                self.entries.append({**when, "type": "memory", "category": category,
                                     "text": event.get("text", ""), "researcher": event.get("researcher"),
                                     "claim": event.get("target")})


def review_row(event, when=None):
    review = event.get("review", {})
    return {"kind": event["kind"], "passed": event["passed"], "verdict": review.get("verdict"),
            "errors": review.get("errors", []), "gaps": review.get("gaps", []),
            "sources": event.get("sources", []),
            **actor(event), **(when or {})}


def windows(state, budget=None):
    return activity.windows(state, knowledge.notebook(state)["reports"], budget)


def claim_rows(state, journal, spans=None):
    spans = windows(state) if spans is None else spans
    rows = []
    dependents = {}
    for key, node in state.nodes.items():
        for dep in node["content"]["deps"]:
            dependents.setdefault(dep, []).append(key)
    for row in inspection.claims(state):
        key = row["id"]
        meta = journal.claims.get(key, {})
        reviews = [review_row(item, journal.evidence_times.get(id(item))) for item in row["proof_review"]]
        latest = supervised.latest_by_reviewer(state, key)
        rows.append({
            "id": key, "number": meta.get("number"), "statement": row["statement"],
            "has_proof": bool(row["proof"]), "status": row["status"],
            "needs_review": row["needs_review"],
            "suspect": row["suspect"], "unsettled": row["unsettled_dependencies"],
            "deps": row["deps"], "dependents": dependents.get(key, []),
            "model": meta.get("model"),
            "researcher": meta.get("researcher"), "family": row["author_family"],
            "at": meta.get("at"), "approximate": meta.get("approximate", True),
            "reviews": [{key: review[key] for key in ("kind", "passed", "verdict", "model",
                                                       "family")} for review in reviews],
            "supervised": [item["review"]["verdict"] for item in row.get("supervised_reviews", [])],
            "verdict": supervised.combined(latest), "reviewers": latest,
            "window": activity.window_of(spans, meta.get("at")),
            "experiments": len(row["experiments"]),
            "formal": [item["kind"] for item in row["formal_evidence"]],
            "refutation": (row["refutation"] or {}).get("reason"),
            "retraction": next((item["reason"] for item in reversed(journal.retractions.get(key, []))
                                if item["kind"] == "retract"), None),
        })
    return rows


def claim_detail(state, journal, key):
    if key not in state.nodes:
        return None
    row = next(row for row in claim_rows(state, journal) if row["id"] == key)
    node = state.nodes[key]
    evidence = state.assessment(key)
    numbers = {claim: meta["number"] for claim, meta in journal.claims.items()}
    return {
        **row, "proof": node["content"]["proof"],
        "definitions": node["content"].get("definitions", {}),
        "references": node["content"].get("references", []),
        "reviews": [review_row(item, journal.evidence_times.get(id(item)))
                    for item in evidence["proof_review"]],
        "experiments": [experiment_row(item, journal.evidence_times.get(id(item), {}), numbers)
                        for item in evidence["experiments"]],
        "formal": [{key: value for key, value in item.items() if key != "target"}
                   for item in evidence["formal_evidence"]],
        "supervised_reviews": supervised.reviews(state, key),
        "history": [item for item in journal.entries if item.get("claim") == key],
        "provenance": {"claim_id": key, "statement_id": evidence["statement_id"],
                       "family": node["family"], "execution": node.get("execution")},
    }


def experiment_row(event, when, numbers, **extra):
    return {"scope": event.get("scope", ""), "method": event.get("method"), "seed": event.get("seed"),
            "outcome": event.get("outcome"), "supports": event.get("passed"),
            "source": event.get("source", ""), "language": event.get("language", "python"), "stdout": event.get("stdout", ""),
            "source_sha256": event.get("source_sha256"),
            "claim": event.get("target"), "claim_number": numbers.get(event.get("target")),
            "at": when.get("at"), "approximate": when.get("approximate", True), **extra}


def experiments(journal):
    numbers = {claim: meta["number"] for claim, meta in journal.claims.items()}
    rows = []
    for item in journal.experiments:
        when = {"at": item["at"], "approximate": item["approximate"]}
        rows.append(experiment_row(item["event"], when, numbers,
                                   researcher=item.get("researcher"),
                                   recorded_by="host" if item["claim"] else "agent"))
    for index, row in enumerate(rows):
        row["index"] = index
    return rows



def citations(state, journal):
    cited = {}
    for key, node in state.nodes.items():
        for ref in node["content"].get("references", []):
            base = ref["arxiv_id"].rsplit("v", 1)[0]
            cited.setdefault(base, set()).add(journal.claims[key]["number"])
    return {source: sorted(numbers) for source, numbers in cited.items()}


def overview_text(store):
    """OVERVIEW.md: the human-facing account of the problem that Main keeps current."""
    path = store.root / "OVERVIEW.md"
    if path.resolve() != path or not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as stream:
        return stream.read(200000)


def explanation(store, name):
    """explain/NAME.md: the project in plain words, or one exact result by its full claim id."""
    path = store.root / "explain" / f"{name}.md"
    if path.resolve() != path or not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as stream:
        text = stream.read(40000).strip()
    heading, _, body = text.partition("\n") if text.startswith("# ") else ("", "", text)
    body = body.strip()
    return {"title": heading[2:].strip() or None, "summary": body.split("\n\n", 1)[0], "body": body}


def lab(store, state, *, agent_rows=None, herdr_session=herdr.SESSION):
    session = inspection.activity(store, state, agent_rows=agent_rows, herdr_session=herdr_session)
    journal = Journal(state)
    spans = windows(state, native.budget(store))
    claims = claim_rows(state, journal, spans)
    for row in claims:
        plain = explanation(store, row["id"])
        row["plain"] = plain and {"title": plain["title"], "summary": plain["summary"]}
    return {"revision": len(state.events), "project": {"name": store.root.name,
            "problem": (store.root / "PROBLEM.md").read_text()[:20000],
            "demo": (store.root / "DEMO.md").is_file(), "overview": overview_text(store),
            "plain": explanation(store, "overview")},
            "campaign": session["campaign"], "budget": session["budget"],
            "claims": claims, "researchers": session["researchers"],
            "last_at": next((row["at"] for row in reversed(journal.entries) if row["at"]), None),
            "experiments": [{key: value for key, value in row.items() if key not in {"source", "stdout"}}
                            for row in experiments(journal)],
            "citations": citations(state, journal),
            "windows": [window_row(row, claims) for row in spans]}


def window_row(span, claims):
    """What one window produced: results by their latest supervised verdict."""
    mine = [claim for claim in claims if claim["window"] == span["number"]]
    verdicts = Counter(claim["verdict"] or "none" for claim in mine)
    return {**span, "minutes": round((span["to"] - span["from"]) / 60), "results": len(mine),
            "verdicts": {key: verdicts.get(key, 0) for key in ("pass", "gaps", "fail", "none")}}


def attempts_view(store, state):
    """Recorded attempts, and the failures the project wrote down before attempts were recorded."""
    return {"revision": len(state.events), "attempts": attempts.rows(state), "earlier": attempts.earlier(store.root)}


def proposals(store):
    """PROCESS.md: changes to the team's instructions that Main proposes and only the operator adopts."""
    path = store.root / "PROCESS.md"
    if path.resolve() != path or not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as stream:
        return stream.read(20000).strip() or None


def window_detail(store, state, number=None, *, agent_rows=None, herdr_session=herdr.SESSION):
    detail = activity.window_detail(store, state, Journal(state), knowledge.notebook(state)["reports"], number,
                                  agents=agent_rows, herdr_session=herdr_session)
    if detail and detail["window"]:
        detail["plain"] = explanation(store, f"window-{int(detail['window']['from'])}")
        detail["proposals"] = proposals(store) if detail["latest"] else None
    return detail


def history(state):
    journal = Journal(state)
    return {"events": journal.entries[-100:][::-1], "notices": native.notices(state)}


def summary(store, state, *, agent_rows=None, herdr_session=herdr.SESSION):
    info = inspection.activity(store, state, agent_rows=agent_rows, herdr_session=herdr_session)
    title = next((line[2:].strip() for line in (store.root / "PROBLEM.md").read_text().splitlines()
                  if line.startswith("# ")), "")
    reports = knowledge.notebook(state)["reports"]
    row = max(reports, key=lambda report: report.get("at") or 0, default=None)
    return {"name": store.root.name, "title": title, "revision": len(state.events),
            "demo": (store.root / "DEMO.md").is_file(), "campaign": info["campaign"],
            "report": {key: row.get(key) for key in ("id", "title", "at")} if row else None,
            "last_at": next((event["at"] for event in reversed(state.events) if event.get("at")), None),
            "statuses": dict(Counter(state.status(key) for key in state.nodes)),
            "sessions_working": [row["name"] for row in info["researchers"] if row["session_status"] == "working"],
            "sessions_open": [row["name"] for row in info["researchers"] if row["session_open"]]}
