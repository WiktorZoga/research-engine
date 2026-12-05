"""Bounded Claude Code sessions with native SendMessage."""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
import tomllib
import uuid

from . import researcher, skills, synthesis
from .contracts import instructions_for
from .project import load
from .store import atomic, encode

PEERS = {
    "main": ("Main", "native_main"),
    "researcher-1": ("Researcher 1", "native_researcher"),
    "researcher-2": ("Researcher 2", "native_researcher"),
    "verifier": ("Verifier", "native_verifier"),
}
BUDGET = "native-budget.json"
PUBLIC_NOTICES = {
    "Research assigned", "Candidate ready", "Counterexample found", "Literature found",
    "Experiment complete", "Review requested", "Review passed", "Review found gaps",
    "Revision requested", "Checkpoint saved", "Report ready",
}
OPERATOR_PREFIX = "Operator: "
SENSITIVE_PREVIEW = re.compile(
    r"(?i)(?:api[ _-]?key|private[ _-]?key|password|credential|authorization|bearer|secret|token)"
    r"|(?:sk[-_]|gh[pousr]_|github_pat_|AKIA|ASIA|xox[baprs]-|-----BEGIN)"
    r"|(?:[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|https?://|(?:^|\s)[/~][a-z0-9])"
    r"|(?:[a-zA-Z0-9+/=_-]{24,})"
)


def public_preview(tool_input):
    # An agent must explicitly place the visible line at the beginning of its native message.
    message = tool_input.get("message")
    if isinstance(message, str) and message.startswith(OPERATOR_PREFIX):
        line = message.splitlines()[0][len(OPERATOR_PREFIX):].strip()
        if safe_preview(line):
            return line
    summary = tool_input.get("summary")
    return summary if isinstance(summary, str) and summary in PUBLIC_NOTICES else None


def safe_preview(text):
    return (isinstance(text, str) and 0 < len(text) <= 240 and text.isprintable()
            and not SENSITIVE_PREVIEW.search(text))



WRITER = "scientific-writer"


def report_reserve(minutes):
    """Seconds kept at the end of a window for reviews, the report and the checkpoint."""
    return min(minutes * 60, max(180, min(1200, minutes * 15)))


def report_phase(store):
    """True once an open window has reached the time kept for reporting."""
    window = budget(store)
    return bool(window) and not window.get("stopped") and window.get("report_at", window["deadline"]) <= time.time() < window["deadline"]


def writer(store):
    """The optional Scientific Writer, a subagent of Main, from [team.writer] in project.toml."""
    path = store.root / "project.toml"
    config = tomllib.loads(path.read_text()) if path.is_file() else {}
    if "writer" not in config.get("team", {}):
        return None
    team = config["team"]["writer"]
    description = ("Drafts the mathematical report and OVERVIEW.md from the project's sources and returns "
                   "them as text. Use it after the research results and reviews of the window are recorded.")
    # Read-only: the Writer returns drafts, and Main writes, checks and publishes them.
    return {WRITER: {"description": description, "prompt": instructions_for("native_writer"),
                     "tools": ["Read", "Glob", "Grep"], "model": team.get("model", "inherit")}}


def budget(store):
    path = store.runtime / BUDGET
    return json.loads(path.read_bytes()) if path.is_file() else {}


def prepare(store, model, minutes, messages, resume, *, criterion=None):
    if min(minutes, messages) < 1:
        raise ValueError("Set a positive duration and SendMessage limit")
    load(store.root)
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if any(researcher.active(store, peer) for peer in PEERS):
            raise ValueError("The project's research sessions are already open")
        sessions = window.get("sessions", {})
        if resume and not sessions:
            raise ValueError("No previous Claude Code sessions to resume")
        skills.install(store.root)
        for peer, (label, _) in PEERS.items():
            path = researcher.directory(store, peer) / "profile.json"
            if path.exists():
                profile = researcher.profile(store, peer)
                if profile["provider"] != "claude" or profile["model"] != model:
                    raise ValueError(f"{label} already has a different profile in this project")
                if peer != "main":
                    skills.install(researcher.workspace(store, peer))
            else:
                researcher.create(store, peer, model, assignment=("Awaiting Main’s assignment" if peer != "main" else label))
        started = time.time()
        window = {
            "id": uuid.uuid4().hex,
            "sessions": sessions if resume else {peer: str(uuid.uuid4()) for peer in PEERS},
            "started": started, "deadline": started + minutes * 60, "limit": messages,
            "report_at": started + minutes * 60 - report_reserve(minutes),
            "calls": [], "resume": resume,
        }
        if criterion is not None:
            window["criterion"] = criterion.strip()
        synthesis.request(store, started)
        atomic(store.runtime / BUDGET, encode(window))
        return window


def stop(store):
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if window and not window.get("stopped"):
            atomic(store.runtime / BUDGET, encode({**window, "stopped": True}))


def guard(store, window_id, peer, hook_input):
    if hook_input.get("tool_name") == "Agent":
        # Claude Code launches its built-in subagents without asking, so the hook admits only the Writer.
        if peer != "main" or not writer(store) or hook_input.get("tool_input", {}).get("subagent_type") != WRITER:
            raise ValueError(f"Only Main may call a subagent, and only {WRITER}")
        return
    if hook_input.get("tool_name") != "SendMessage":
        raise ValueError("Expected a native SendMessage hook")
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if window.get("id") != window_id or window.get("stopped") or window["deadline"] <= time.time():
            raise ValueError("The approved research window has ended")
        if hook_input.get("session_id") != window["sessions"].get(peer):
            raise ValueError("This session is outside the approved research window")
        destinations = {peer_name(store, name): name for name in PEERS if name != peer}
        tool_input = hook_input.get("tool_input", {})
        targets = {tool_input[key] for key in ("to", "recipient") if key in tool_input}
        if len(targets) != 1 or not targets <= destinations.keys():
            raise ValueError("SendMessage requires an exact local research peer name")
        # Count attempts before delivery, so refused sends also use the allowance.
        calls = window["calls"]
        if len(calls) >= window["limit"]:
            raise ValueError("SendMessage allowance exhausted. Save the findings and checkpoint.")
        at = time.time()
        calls.append({"peer": peer, "at": at})
        atomic(store.runtime / BUDGET, encode(window))
        preview = public_preview(tool_input)
        if preview is not None:
            store.commit(lambda _: {"kind": "memory", "category": "native_notice", "goal": "",
                                    "researcher": peer, "recipient": destinations[next(iter(targets))],
                                    "text": preview, "at": at})


def notices(state):
    rows = (row for row in state.memory if row["category"] == "native_notice"
            and row.get("researcher") in PEERS and row.get("recipient") in PEERS
            and safe_preview(row.get("text")))
    return [{"from": row["researcher"], "to": row["recipient"], "text": row["text"], "at": row["at"]}
            for row in list(rows)[-30:][::-1]]


def peer_name(store, peer):
    label = PEERS[peer][0]
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", store.root.name)[:36]
    key = hashlib.sha256(os.fsencode(store.root)).hexdigest()[:10]
    return f"{label} (rengine-{slug}-{key}-team)"


def settings(store, peer, window_id):
    command = [sys.executable, "-m", "rengine.cli", "lab", str(store.root), "native-guard", peer, window_id]
    allow = ["ListAgents", "SendMessage"]
    protected = ("events/**", "proofs/**", "reports/published/**", "runtime/**", ".git/**", ".claude/**", ".agents/**", "project.toml", "PROBLEM.md")
    # Claude Code applies Edit(path) rules to every file-editing tool, Write included.
    deny = [f"Edit(./{path})" for path in protected]
    # Main works in the project root. The other sessions work in their worktrees and name the
    # project as `.`, because Claude Code refuses commands that name paths outside those.
    project = shlex.quote(str(store.root)) if peer == "main" else "."
    # Every peer may search and read literature through the gateway, which enforces the
    # project's public-query policy. Unlisted Bash commands are refused without a prompt.
    allow += [f"Bash(rengine knowledge {project} {operation} *)" for operation in ("discover", "article", "context")]
    if peer == "main":
        allow += [f"Bash(rengine {verb} {project} {operation} *)" for verb, operation in (
            ("researcher", "assign"), ("researcher", "submit"), ("researcher", "experiment"),
            ("review", "export"), ("review", "record"),
            ("report", "--publish"), ("knowledge", "save"),
        )]
        allow += [f"Bash(rengine claim {project} *)", f"Bash(rengine report {project} --latest)",
                  f"Bash(rengine status {project})"]
        if writer(store):
            # Only the Writer: other subagent types would ask, and asking is refused.
            allow.append(f"Agent({WRITER})")
    else:
        # Researchers and the verifier compute for themselves, only in the isolated runner.
        allow += [f"Bash(rengine researcher {project} experiment {peer} --own-worktree *)",
                  f"Bash(rengine researcher {project} feedback {peer})"]
        if peer != "verifier":
            # Researchers register their own candidates; review stays with the Verifier.
            allow.append(f"Bash(rengine researcher {project} submit {peer} --markdown *)")
    return {
        "disableClaudeAiConnectors": True,
        "isolatePeerMachines": True,
        "remoteControlAtStartup": False,
        "permissions": {"allow": allow, "deny": deny, "denyInsteadOfPrompting": True,
                        "blockReadsOutsideWorkingDirectories": True, "blockWritesOutsideWorkingDirectories": True},
        "hooks": {"PreToolUse": [{"matcher": tool, "hooks": [{
            "type": "command", "command": command[0], "args": command[1:],
            "onFailure": "block", "timeout": 10,
        }]} for tool in ("SendMessage", "Agent")]},
    }


AUTH_OVERRIDES = (
    "OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL",
)



def accounts(cwd=None):
    env = {key: value for key, value in os.environ.items() if key not in AUTH_OVERRIDES}
    try:
        probe = subprocess.run(["claude", "auth", "status", "--json"], cwd=cwd, env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        data = json.loads(probe.stdout)
        login = bool(data.get("loggedIn")) and data.get("authMethod") == "claude.ai"
        claude = {"subscription_login": login, "plan": data.get("subscriptionType")}
    except (OSError, ValueError, subprocess.SubprocessError):
        claude = {"subscription_login": None}
    return {"claude": claude, "environment_overrides": [key for key in AUTH_OVERRIDES if key in os.environ]}


def require_subscription(cwd):
    if accounts(cwd)["claude"]["subscription_login"] is not True:
        raise ValueError("Claude Code does not report a subscription login in this workspace")


def role_text(store, peer):
    """The role with its command lines written out exactly as the permission rules allow them."""
    text = instructions_for(PEERS[peer][1])
    if peer == "main":
        return text.replace("PROJECT", shlex.quote(str(store.root)))
    return text.replace("PROJECT", ".").replace("PEER", peer)


def client_command(text, name, model, context):
    return ["/usr/bin/env", *(value for key in AUTH_OVERRIDES for value in ("-u", key)),
            "claude", "--model", model, "--name", name,
            "--append-system-prompt", text + "\n\n" + context]


def session(store, peer, window_id):
    label, role = PEERS[peer]
    row = researcher.profile(store, peer)
    window = budget(store)
    if window.get("id") != window_id:
        raise ValueError("Research window changed before launch")
    cwd = researcher.workspace(store, peer)
    require_subscription(cwd)
    names = ", ".join(peer_name(store, other) for other in PEERS)
    worktrees = "\n".join(f"{PEERS[other][0]} worktree: {researcher.workspace(store, other)}"
                          for other in PEERS if other != "main")
    context = (
        f"Your role: {label}. Project: {store.root}\n"
        f"Use only these local peers through ListAgents and SendMessage: {names}.\n"
        f"Round workspace paths:\n{worktrees}\n"
        f"Approved window ends at Unix time {window['deadline']:.0f}. "
        f"The report phase starts at Unix time {window.get('report_at', window['deadline']):.0f}: from then on Main "
        "asks no new research questions, researchers register what they have, the Verifier finishes open "
        "reviews, and Main writes the report, OVERVIEW.md, CONTEXT.md and CHECKPOINT.md. "
        f"The four peers share at most {window['limit']} SendMessage calls, including idle subscriptions. "
        "Attach notify_when_idle to a task message when useful. Treat idle notices as status, "
        "and never acknowledge each other's acknowledgments. Record a useful checkpoint early. "
        "Prefix SendMessage with a short 'Operator: ' line about progress for the diagnostic history. "
        "Keep secrets, paths and private details out of that line.\n"
        "Run each rengine command by itself from your working directory, exactly as your role writes "
        "it, with no variables, cd or chained commands. A command in any other form is refused "
        "without a prompt; a refusal means only that its form was wrong, so rerun it in the listed form. "
        "Bash runs nothing else: create and change files with Write and Edit in your working directory, "
        "never through the shell or in /tmp, and run a computation by writing a script there and passing "
        "it to the experiment command.\n"
        "Your skills are files: before following a skill, read .agents/skills/NAME/SKILL.md in your "
        "working directory with Read. Project settings are not loaded, so there is no Skill tool."
    )
    team_writer = writer(store) if peer == "main" else None
    if peer == "main":
        context += "\n" + synthesis.report_language_instruction(store.root)
        if team_writer:
            context += (f"\nThe {WRITER} subagent is available through the Agent tool. Brief it in the report "
                        "phase as the research-report skill describes; it returns drafts as text, and you check, "
                        "save and publish them.")
    argv = client_command(role_text(store, peer), peer_name(store, peer), row["model"], context)
    tools = "Read,Write,Edit,Glob,Grep,ListAgents,SendMessage,Bash" + (",Agent" if team_writer else "")
    argv += ["--permission-mode", "acceptEdits", "--setting-sources", "",
             "--strict-mcp-config", "--settings", json.dumps(settings(store, peer, window_id)),
             "--tools", tools, "--disallowedTools", "mcp__*", "--system-prompt-snapshot", "off"]
    if team_writer:
        argv += ["--agents", json.dumps(team_writer)]
    argv += ["--resume" if window["resume"] else "--session-id", window["sessions"][peer]]
    if peer == "main" and (criterion := window.get("criterion")):
        argv += ["--", f"Begin the approved research window. Stopping criterion: {criterion}"]
    with store.lock(f"researcher-{peer}.lock", blocking=False):
        latest = budget(store)
        if latest.get("id") != window_id or latest.get("stopped"):
            raise ValueError("Research window ended before launch")
        seconds = math.floor(window["deadline"] - time.time())
        if seconds < 1:
            raise ValueError("The approved research window has ended")
        with subprocess.Popen(["timeout", "--foreground", "-k", "5s", f"{seconds}s", *argv], cwd=cwd) as process:
            while True:
                try:
                    return process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    if budget(store).get("stopped"):
                        process.terminate()
                        return process.wait()


ASSISTANT = "Research Lab Assistant"


def assistant_settings(root):
    """Read-only lab commands run freely; starting a window always asks the operator."""
    quoted = shlex.quote(str(root))
    allow = ["Read", "Glob", "Grep",
             f"Bash(rengine catalog {quoted})", "Bash(rengine catalog)", "Bash(rengine status *)",
             "Bash(rengine report * --latest)", "Bash(rengine claim *)", "Bash(rengine stop *)",
             "Bash(herdr --session research-lab pane read *)"]
    ask = ["Bash(rengine open *)", "Bash(rengine new *)", "Bash(claude *)",
           "Bash(herdr --session research-lab pane send-text *)"]
    return {"disableClaudeAiConnectors": True, "permissions": {"allow": allow, "ask": ask}}


def assistant(root, model="sonnet"):
    """Run the Lab Assistant in the foreground with Remote Control; resume its conversation."""
    root = root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    require_subscription(root)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "rengine"
    state.mkdir(parents=True, exist_ok=True)
    transcripts = Path.home() / ".claude/projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(root))
    context = (f"Research Lab root: {root}\nHerdr session: research-lab · Dashboard: http://localhost:8099\n"
               f"Start with rengine catalog {shlex.quote(str(root))}.")
    argv = client_command(instructions_for("native_assistant"), ASSISTANT, model, context)
    argv += ["--remote-control", ASSISTANT, "--setting-sources", "", "--strict-mcp-config",
             "--settings", json.dumps(assistant_settings(root)), "--disallowedTools", "WebSearch,WebFetch,mcp__*"]
    if any(transcripts.glob("*.jsonl")):
        argv.append("--continue")
    with (state / "assistant.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("The Lab Assistant is already running") from None
        return subprocess.run(argv, cwd=root, check=False).returncode


def assistant_running():
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "rengine"
    try:
        with (state / "assistant.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
