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
                     "observed_models": node.get("execution", {}).get("observed_models", [])})
    return rows



def activity(store, state, *, agent_rows=None, herdr_session=herdr.SESSION):
    config_error = None
    try:
        load(store.root)
    except (OSError, ValueError, KeyError) as error:
        config_error = str(error)
    profiles = researcher.profiles(store)
    observed = herdr.agent_details(store, herdr.agents(herdr_session) if agent_rows is None else agent_rows) if profiles else {}
    window = native.budget(store)
    window_open = native.window_open(window)
    rows = []
    for profile in profiles:
        name = profile["name"]
        # Herdr keeps a pane's title after Claude Code exits, so after the window only the session
        # lock, held while the process runs, says a session is open.
        live = observed.get(name) if window_open else None
        active = bool(live) or researcher.active(store, name)
        rows.append({"name": name, "model": profile["model"], "goal": profile["goal"],
                     "assignment": researcher.assignment(state, name) or profile["assignment"],
                     "checkpoint": researcher.checkpoint(store, state, name), "session_open": active,
                     "session_status": live["status"] if live else ("unknown" if active else "closed"),
                     "herdr_session": herdr_session, "herdr_pane": live["pane"] if live else None})
    active = any(row["session_open"] for row in rows)
    # A stopped window says so until its planned end; after that the project is simply idle.
    stopped = bool(window.get("stopped")) and time.time() < window["deadline"]
    status = "stopped" if stopped else "running" if active and window_open else "idle"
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
