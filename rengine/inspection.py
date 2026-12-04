"""Read projections for the dashboard and operator CLI."""
import time

from . import herdr, native, researcher, supervised
from .project import load
from .store import Store


def claims(state):
    rows = []
    submissions = {}
    for item in state.events:
        if item["kind"] == "package_import":
            claim, author = item["claim"], item["reported_author"]
        elif item["kind"] == "claim" and item.get("researcher"):
            claim, author = item["node"]["id"], item["researcher"]
        else:
            continue
        submissions.setdefault(claim, []).append({"author": author, **item.get("reported_execution", {})})
    for key, node in state.nodes.items():
        evidence = state.assessment(key)
        rows.append({"id": key, "status": state.status(key), "suspect": state.suspect(key),
                     "author_family": node["family"], "cross_review": state.cross_review(key),
                     **node["content"], **evidence, "supervised_reviews": supervised.reviews(state, key),
                     "submissions": submissions.get(key, []),
                     "observed_models": node.get("execution", {}).get("observed_models", []),
                     "fixture_review": any(item.get("execution", {}).get("backend") == "fake"
                                           for item in evidence["proof_review"] if item["passed"])})
    return rows



def activity(store, state, *, agent_rows=None, herdr_session=herdr.SESSION):
    config_error = None
    try:
        load(store.root)
    except (OSError, ValueError, KeyError) as error:
        config_error = str(error)
    profiles = researcher.profiles(store)
    observed = herdr.agent_details(store, herdr.agents(herdr_session) if agent_rows is None else agent_rows) if profiles else {}
    rows = []
    for profile in profiles:
        name = profile["name"]
        live = observed.get(name)
        active = bool(live) or researcher.active(store, name)
        rows.append({"name": name, "model": profile["model"], "goal": profile["goal"],
                     "assignment": researcher.assignment(state, name) or profile["assignment"],
                     "checkpoint": researcher.checkpoint(store, state, name), "session_open": active,
                     "session_status": live["status"] if live else ("unknown" if active else "closed"),
                     "herdr_session": herdr_session, "herdr_pane": live["pane"] if live else None})
    window = native.budget(store)
    active = any(row["session_open"] for row in rows)
    status = "stopped" if window.get("stopped") else "running" if active else "idle"
    campaign = {"active": active, "state": status, "config_error": config_error}
    budget = ({"deadline": window["deadline"], "messages_used": len(window["calls"]), "messages": window["limit"],
               "expired": bool(window.get("stopped")) or window["deadline"] <= time.time()} if window else {})
    return {"campaign_active": active, "campaign": campaign, "config_error": config_error,
            "researchers": rows, "budget": budget}


def catalog(root):
    result = []
    observed = herdr.agents()
    for path in sorted(root.glob("*/project.toml")):
        store = Store(path.parent)
        try:
            info = activity(store, store.snapshot(), agent_rows=observed)
            result.append({"name": path.parent.name, "path": str(path.parent),
                           "state": info["campaign"]["state"], "error": info["config_error"]})
        except (OSError, ValueError, KeyError) as error:
            result.append({"name": path.parent.name, "state": "error", "error": str(error)})
    return result
