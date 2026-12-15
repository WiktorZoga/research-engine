"""What the team does in one research window, read from the journal and the live sessions.

The journal says what each session recorded, so a past window can be read on any
machine with the project. Herdr and the window budget add the live state on the
machine that runs it.
"""
from statistics import median
import time

from . import attempts, inspection, native, supervised

QUIET_MINUTES = 20
MESSAGES_LOW = 0.8


def windows(state, reports, budget=None, now=None):
    """Research windows in order: those that published reports, then the current one.

    Reports of one window share its start; the window ends at its last report.
    """
    spans = {}
    for report in reports:
        span = report.get("window") or {}
        start, end = span.get("from"), span.get("to")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end > start:
            spans[start] = max(spans.get(start, end), end)
    rows = []
    for start, end in sorted(spans.items()):
        if rows and start < rows[-1]["to"]:
            rows[-1]["to"] = max(rows[-1]["to"], end)
        else:
            rows.append({"from": start, "to": end, "reported": True, "open": False})
    if budget and "started" in budget:
        now = time.time() if now is None else now
        is_open = not budget.get("stopped") and now < budget["deadline"]
        row = next((row for row in rows if row["from"] == budget["started"]), None)
        if row is None and (not rows or budget["started"] >= rows[-1]["to"]):
            row = {"from": budget["started"], "to": min(now, budget["deadline"]), "reported": False, "open": False}
            rows.append(row)
        if row is not None and is_open:
            row.update(to=max(row["to"], now), open=True)
    for number, row in enumerate(rows, 1):
        row["number"] = number
    return rows


def window_of(spans, at):
    if at is None:
        return None
    return next((row["number"] for row in spans if row["from"] <= at <= row["to"]), None)


def first_line(text):
    return next((line.strip() for line in (text or "").splitlines()
                 if line.strip() and not line.startswith("#")), "")[:400]


def entries(state, journal, reports):
    """Every recorded act of the team, oldest first."""
    rows = [{"type": "result", "at": meta["at"], "agent": meta["researcher"], "claim": key}
            for key, meta in journal.claims.items()]
    for index, item in enumerate(journal.experiments):
        manifest = item["event"]
        rows.append({"type": "computation", "at": item["at"], "agent": item.get("researcher"), "experiment": index,
                     "text": first_line(manifest.get("scope", "")), "outcome": manifest.get("outcome")})
    for item in state.memory:
        row = {"at": item.get("at"), "agent": item.get("researcher")}
        category = item["category"]
        if category == "supervised_review":
            rows.append({**row, "type": "review", "agent": item["reviewer"].lower().replace(" ", "-"),
                         "claim": item["target"], "verdict": item["review"]["verdict"]})
        elif category == "researcher_assignment":
            rows.append({**row, "type": "task", "text": first_line(item["text"])})
        elif category == "attempt":
            rows.append({**row, "type": "attempt", "text": first_line(item["text"]), "outcome": item["attempt"]["outcome"]})
        elif category in {"direction", "dead_end"}:
            rows.append({**row, "type": "note", "text": first_line(item.get("text"))})
    rows += [{"type": "message", "at": item["at"], "agent": item["from"], "to": item["to"], "text": item["text"]}
             for item in native.notices(state, limit=None)]
    rows += [{"type": "report", "at": report.get("at"), "agent": "main", "report": report["id"], "text": report["title"]}
             for report in reports]
    return sorted((row for row in rows if row["at"]), key=lambda row: row["at"])


def process(state, acts):
    """How the work of one window went, counted from its record."""
    results = [act for act in acts if act["type"] == "result"]
    verdicts = {"pass": 0, "gaps": 0, "fail": 0, "none": 0}
    waits = []
    for act in results:
        first = min((item for item in supervised.reviews(state, act["claim"]) if item.get("at")),
                    key=lambda item: item["at"], default=None)
        verdicts[first["review"]["verdict"] if first else "none"] += 1
        if first:
            waits.append(first["at"] - act["at"])
    outcomes = {}
    for act in acts:
        if act["type"] == "computation":
            outcomes[act["outcome"]] = outcomes.get(act["outcome"], 0) + 1
    questions = [act for act in acts if act["type"] == "task" and act["agent"].startswith("researcher-")]
    ended = 0
    for act in questions:
        later = min((other["at"] for other in questions if other["agent"] == act["agent"] and other["at"] > act["at"]),
                    default=float("inf"))
        ended += any(other["type"] in {"attempt", "result"} and other["agent"] == act["agent"]
                     and act["at"] <= other["at"] <= later for other in acts)
    tried = {name: sum(act["type"] == "attempt" and act["outcome"] == name for act in acts) for name in attempts.OUTCOMES}
    return {"first_verdicts": verdicts,
            "median_review_wait_minutes": round(median(waits) / 60) if waits else None,
            "computations": outcomes, "questions": len(questions), "questions_with_an_end": ended, "attempts": tried,
            "messages": sum(act["type"] == "message" for act in acts)}


def order(name):
    kind = name.split("-")[0]
    return ({"main": 0, "researcher": 1, "verifier": 2}.get(kind, 3), name)


def agent_rows(state, acts, live, span):
    names = {act["agent"] for act in acts if act["agent"]} | {row["name"] for row in live}
    sessions = {row["name"]: row for row in live}
    rows = []
    for name in sorted(names, key=order):
        mine = [act for act in acts if act["agent"] == name]
        session = sessions.get(name)
        # Assignments of earlier windows do not describe this one.
        task = next((item for item in reversed(state.memory) if item["category"] == "researcher_assignment"
                     and item.get("researcher") == name and span["from"] <= (item.get("at") or 0) <= span["to"]), None)
        count = lambda kind: sum(act["type"] == kind for act in mine)
        rows.append({
            "name": name, "status": session["session_status"] if session else None,
            "model": session["model"] if session else None,
            "pane": session["herdr_pane"] if session else None,
            "herdr_session": session["herdr_session"] if session else None,
            "checkpoint": session["checkpoint"] if session else None,
            "task": {"text": task["text"], "at": task["at"]} if task else None,
            "last": next((act for act in reversed(mine) if act["type"] != "task"), None),
            "counts": {"results": count("result"), "reviews": count("review"),
                       "computations": count("computation"), "messages": count("message")},
        })
    return rows


def attention(span, agents, waiting, budget, config_error, now):
    """What the operator should look at first. Each item states a recorded fact."""
    rows = []
    if config_error:
        rows.append({"kind": "config", "text": config_error})
    if span["open"]:
        for agent in agents:
            if agent["status"] == "blocked":
                rows.append({"kind": "blocked", "agent": agent["name"]})
            elif agent["status"] == "working":
                since = max(span["from"], (agent["last"] or {}).get("at") or 0, (agent["task"] or {}).get("at") or 0)
                if now - since > QUIET_MINUTES * 60:
                    rows.append({"kind": "quiet", "agent": agent["name"], "minutes": int((now - since) // 60)})
        used, limit = len(budget["calls"]), budget["limit"]
        if limit and used >= MESSAGES_LOW * limit:
            rows.append({"kind": "messages", "used": used, "limit": limit})
    elif not span["reported"]:
        rows.append({"kind": "report"})
    if waiting:
        rows.append({"kind": "reviews", "count": len(waiting)})
    return rows


def window_detail(store, state, journal, reports, number=None, *, agents=None, herdr_session=None, now=None):
    """One window: its agents, what waits for review and everything recorded in it. None if unknown."""
    now = time.time() if now is None else now
    budget = native.budget(store)
    spans = windows(state, reports, budget, now)
    if not spans:
        return {"revision": len(state.events), "window": None}
    span = spans[-1] if number is None else next((row for row in spans if row["number"] == number), None)
    if span is None:
        return None
    current = bool(budget) and budget.get("started") == span["from"]
    session = inspection.activity(store, state, agent_rows=agents, herdr_session=herdr_session) if current else None
    acts = [act for act in entries(state, journal, reports) if span["from"] <= act["at"] <= span["to"]]
    team = agent_rows(state, acts, session["researchers"] if session else [], span)
    results = [act["claim"] for act in acts if act["type"] == "result"]
    waiting = [key for key in results if not supervised.latest_by_reviewer(state, key)]
    return {"revision": len(state.events), "window": {**span, "deadline": budget["deadline"] if current else None},
            "latest": span is spans[-1], "agents": team, "waiting": waiting,
            "messages": {"used": len(budget["calls"]), "limit": budget["limit"]} if current else None,
            "attention": attention(span, team, waiting, budget, session["config_error"] if session else None, now),
            "process": process(state, acts), "events": acts[::-1]}
