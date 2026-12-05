"""One local Herdr workstation for Research Engine."""
from http.client import HTTPConnection, HTTPException
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import time

from . import native
from .store import Store, digest

SESSION = "research-lab"
LABEL = "Research Lab"
PORT = 8099


def command(session):
    return ["herdr", "--session", session]


def call(session, *args):
    output = subprocess.check_output([*command(session), *args], text=True,
                                     stderr=subprocess.PIPE, timeout=5)
    response = json.loads(output)
    if "result" not in response:
        raise ValueError(f"Herdr refused {' '.join(args[:2])}")
    return response["result"]


def agents(session=SESSION):
    try:
        return call(session, "agent", "list")["agents"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return []


def agent_details(store, agent_rows):
    expected = {native.peer_name(store, peer): peer for peer in native.PEERS}
    observed = {}
    for row in agent_rows:
        name = row.get("terminal_title_stripped")
        pane = row.get("pane_id")
        if name not in expected or row.get("agent") != "claude" or not isinstance(pane, str) or not re.fullmatch(r"w[0-9A-Z]+:p[0-9A-Z]+", pane):
            continue
        peer = expected[name]
        status = row.get("agent_status", "unknown")
        if status not in {"idle", "working", "blocked", "done"}:
            status = "unknown"
        observed[peer] = {"status": status, "pane": pane}
    return observed


def assistant(agent_rows):
    """The Lab Assistant's Herdr status, or None when it is not open."""
    for row in agent_rows:
        if row.get("terminal_title_stripped") == native.ASSISTANT and row.get("agent") == "claude":
            status = row.get("agent_status")
            return {"status": status if status in {"idle", "working", "blocked", "done"} else "unknown"}
    return None


def workspace_list(session):
    try:
        return call(session, "workspace", "list")["workspaces"]
    except (OSError, ValueError, subprocess.SubprocessError):
        # The named daemon owns the panes independently of the attaching terminal.
        subprocess.Popen([*command(session), "server"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(40):
        try:
            return call(session, "workspace", "list")["workspaces"]
        except (ValueError, subprocess.CalledProcessError):
            time.sleep(0.1)
    raise ValueError(f"Herdr session {session} did not start")


def ensure_workspace(session, workspaces, label, directory, tabs):
    matches = [row for row in workspaces if row["label"] == label]
    if len(matches) > 1:
        raise ValueError(f"Duplicate Herdr workspace: {label}")
    if not matches:
        opened = call(session, "workspace", "create", "--label", label, "--cwd", str(directory), "--no-focus")
        workspace = opened["workspace"]["workspace_id"]
        call(session, "tab", "rename", opened["tab"]["tab_id"], tabs[0])
    else:
        workspace = matches[0]["workspace_id"]
    existing = call(session, "tab", "list", "--workspace", workspace)["tabs"]
    panes = call(session, "pane", "list", "--workspace", workspace)["panes"]
    by_tab = {row["tab_id"]: row for row in panes}
    result = {}
    for label in tabs:
        found = [row for row in existing if row["label"] == label]
        if len(found) > 1 or (found and found[0]["pane_count"] != 1):
            raise ValueError(f"Expected exactly one pane in the {label} tab")
        result[label] = (by_tab[found[0]["tab_id"]] if found else
                         call(session, "tab", "create", "--workspace", workspace, "--label", label,
                              "--cwd", str(directory), "--no-focus")["root_pane"])
    return workspace, result


def dashboard_id(root, session):
    return digest([str(root), session])


def dashboard_ready(root, session):
    connection = HTTPConnection("127.0.0.1", PORT, timeout=1)
    try:
        connection.request("GET", "/api/projects")
        response = connection.getresponse()
        return response.status == 200 and json.load(response).get("dashboard_id") == dashboard_id(root, session)
    except (OSError, ValueError, HTTPException):
        return False
    finally:
        connection.close()


def launch(args):
    root = args.root.expanduser().resolve()
    project = args.project.expanduser().resolve() if args.project else None
    if project and (project.parent != root or not (project / "project.toml").is_file()):
        raise ValueError("Choose a project directly under --root")
    model_settings = (args.model, args.minutes, args.messages)
    start_models = any(value is not None for value in model_settings) or args.resume or args.criterion is not None
    if start_models and (not project or any(value is None for value in model_settings)):
        raise ValueError("Use --project, --model, --minutes and --messages together")
    if args.criterion is not None and not args.criterion.strip():
        raise ValueError("Use a nonempty stopping criterion")
    root.mkdir(parents=True, exist_ok=True)
    session = args.session
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", session):
        raise ValueError("Invalid Herdr session name")
    workspaces = workspace_list(session)
    central, panes = ensure_workspace(session, workspaces, LABEL, root,
                                     ("Dashboard", "Terminal", "Assistant") if session == SESSION else ("Dashboard", "Terminal"))

    def run(pane, *values):
        subprocess.run([*command(session), "pane", "run", pane["pane_id"],
                        sys.executable, "-m", "rengine.cli", *values], check=True)

    with socket.socket() as connection:
        connection.settimeout(0.35)
        occupied = connection.connect_ex(("127.0.0.1", PORT)) == 0
    if occupied:
        if not dashboard_ready(root, session):
            raise ValueError(f"Port {PORT} already belongs to a different service or lab")
    else:
        run(panes["Dashboard"], "dashboard", str(root), "--herdr-session", session)
        for _ in range(40):
            if dashboard_ready(root, session):
                break
            time.sleep(0.1)
        else:
            raise ValueError("The dashboard did not start. Inspect the Dashboard tab in Herdr.")
    if session == SESSION and not native.assistant_running() and not panes["Assistant"].get("agent"):
        # The daily lab keeps one Assistant with Remote Control; it resumes its last conversation.
        run(panes["Assistant"], "assistant", "--root", str(root))
    target = central
    if project:
        labels = {label: peer for peer, (label, _) in native.PEERS.items()}
        target, peers = ensure_workspace(session, workspaces, f"{LABEL} · {project.name}",
                                         project, tuple(labels))
        if start_models:
            if any(row.get("agent") for row in peers.values()):
                raise ValueError("Some project panes already have agents. Open them or end them before starting a new window.")
            window = native.prepare(Store(project), args.model, args.minutes, args.messages, args.resume,
                                    criterion=args.criterion)
            for peer in ("researcher-1", "researcher-2", "verifier", "main"):
                label, _ = native.PEERS[peer]
                run(peers[label], "lab", str(project), "native-session", peer, window["id"])
    print(f"Dashboard: http://localhost:{PORT} · Herdr: {session}"
          + (f" · Remote Control: {native.ASSISTANT}" if session == SESSION else ""), flush=True)
    if not args.no_attach:
        call(session, "workspace", "focus", target)
        os.execvp("herdr", command(session))
