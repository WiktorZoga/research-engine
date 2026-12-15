"""Bounded Claude Code sessions with native SendMessage."""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib
import uuid

from . import researcher, skills, synthesis
from .contracts import instructions_for
from .project import load, team_of
from .store import atomic, encode

PEER = re.compile(r"main|researcher-[1-6]|verifier(?:-[2-3])?")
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



def role(peer):
    return "main" if peer == "main" else peer.split("-")[0]


def label(peer):
    """Main, Researcher 1, Verifier, Verifier 2: the label of a session in Herdr and in its name."""
    name, _, number = peer.partition("-")
    return f"{name.capitalize()} {number}".strip()


def peers(store, window=None):
    """The sessions of a window, or of the configured team: Main, then researchers, then verifiers."""
    if window and "peers" in window:
        return list(window["peers"])
    team = team_of(store.root)
    return (["main"] + [f"researcher-{n}" for n in range(1, team["researchers"] + 1)]
            + ["verifier" if n == 1 else f"verifier-{n}" for n in range(1, team["verifiers"] + 1)])


# The optional subagents: the name in project.toml, the agent type Claude Code sees, and the role text.
SUBAGENT_TYPES = {"writer": "scientific-writer", "consultant": "consultant", "referee": "referee"}
SUBAGENT_DESCRIPTIONS = {
    "writer": ("Drafts a mathematical report or OVERVIEW.md from the project's records and returns it as "
               "text. Use it once the results and reviews it should cover are recorded."),
    "consultant": ("A stronger mathematician to consult on strategy: choosing a route, getting unstuck, "
                   "or weighing a possible breakthrough. Give it the question and the files it should read."),
    "referee": ("Referees one exported candidate from a fresh context and returns findings. Give it only "
                "the path of the CLAIM.input.md, never your own view."),
}


def report_reserve(minutes, report_minutes=None):
    """Seconds kept at the end of a window for reviews, the report and the checkpoint."""
    if report_minutes is None:
        # A quarter of the window, at most twenty minutes.
        report_minutes = min(20, minutes / 4)
    return round(min(minutes, report_minutes) * 60)


def report_phase(store):
    """True once an open window has reached the time kept for reporting."""
    window = budget(store)
    return bool(window) and not window.get("stopped") and window.get("report_at", window["deadline"]) <= time.time() < window["deadline"]


def subagents(store, peer):
    """The --agents definitions of the subagents this session may call, from project.toml."""
    result = {}
    for name, entry in team_of(store.root)["subagents"].items():
        if entry["caller"] != role(peer):
            continue
        prompt = instructions_for(f"native_{name}")
        if name == "writer":
            prompt += synthesis.exemplar_instruction(store.root)
        # Read-only: a subagent returns text, and its caller checks and records what it uses.
        definition = {"description": SUBAGENT_DESCRIPTIONS[name], "prompt": prompt,
                      "tools": ["Read", "Glob", "Grep"], "model": entry["model"]}
        if entry["effort"]:
            definition["effort"] = entry["effort"]
        result[SUBAGENT_TYPES[name]] = definition
    return result


def budget(store):
    path = store.runtime / BUDGET
    return json.loads(path.read_bytes()) if path.is_file() else {}


def plan(store, model=None, *, report=False):
    """Model and effort of each session, and the subagent allowances, as a window would use them."""
    team = team_of(store.root)
    sessions = {}
    for peer in (["main"] if report else peers(store)):
        entry = team["roles"].get(role(peer), {})
        chosen = model or entry.get("model")
        if not chosen:
            raise ValueError(f"Give --model or set [team.{role(peer)}] model in project.toml")
        sessions[peer] = {"model": chosen, "effort": entry.get("effort")}
    roles = {role(peer) for peer in sessions}
    agents = {SUBAGENT_TYPES[name]: {"caller": entry["caller"], "calls": entry["calls"], "model": entry["model"]}
              for name, entry in team["subagents"].items() if entry["caller"] in roles}
    return {"sessions": sessions, "agents": agents, "report_minutes": team["report_minutes"]}


def prepare(store, model, minutes, messages, resume, *, criterion=None, report=None, report_minutes=None):
    """Record an approved window. A report window opens Main alone, already in the report phase."""
    if minutes < 1 or messages < (0 if report else 1):
        raise ValueError("Set a positive duration and SendMessage limit")
    load(store.root)
    team = plan(store, model, report=report is not None)
    if report_minutes is None:
        report_minutes = team["report_minutes"]
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if any(researcher.active(store, peer) for peer in team["sessions"]):
            raise ValueError("The project's research sessions are already open")
        sessions = window.get("sessions", {})
        if resume and not all(peer in sessions for peer in team["sessions"]):
            raise ValueError("No previous Claude Code sessions to resume")
        skills.install(store.root)
        for peer, chosen in team["sessions"].items():
            if (researcher.directory(store, peer) / "profile.json").exists():
                researcher.set_model(store, peer, chosen["model"])
                if peer != "main":
                    skills.install(researcher.workspace(store, peer))
            else:
                researcher.create(store, peer, chosen["model"],
                                  assignment=("Awaiting Main’s assignment" if peer != "main" else "Main"))
        started = time.time()
        deadline = started + minutes * 60
        window = {
            "id": uuid.uuid4().hex, "peers": list(team["sessions"]),
            "sessions": ({peer: sessions[peer] for peer in team["sessions"]} if resume
                         else {peer: str(uuid.uuid4()) for peer in team["sessions"]}),
            "effort": {peer: chosen["effort"] for peer, chosen in team["sessions"].items() if chosen["effort"]},
            "started": started, "deadline": deadline, "limit": messages,
            "report_at": started if report is not None else deadline - report_reserve(minutes, report_minutes),
            "calls": [], "agents": {kind: {key: entry[key] for key in ("caller", "calls")}
                                    for kind, entry in team["agents"].items()},
            "agent_calls": [], "resume": resume,
        }
        if criterion is not None:
            window["criterion"] = criterion.strip()
        if report is not None:
            window["report"] = report.strip()
        synthesis.request(store, started)
        atomic(store.runtime / BUDGET, encode(window))
        return window


def window_open(window, grace=0):
    return bool(window) and not window.get("stopped") and time.time() < window["deadline"] + grace


def stop(store):
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if window and not window.get("stopped"):
            atomic(store.runtime / BUDGET, encode({**window, "stopped": True}))


def guard(store, window_id, peer, hook_input):
    """Admit a SendMessage or subagent call only inside the approved window and its allowances."""
    tool = hook_input.get("tool_name")
    if tool not in {"SendMessage", "Agent"}:
        raise ValueError("Expected a native SendMessage or Agent hook")
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if window.get("id") != window_id or not window_open(window):
            raise ValueError("The approved research window has ended")
        if hook_input.get("session_id") != window["sessions"].get(peer):
            raise ValueError("This session is outside the approved research window")
        tool_input = hook_input.get("tool_input", {})
        at = time.time()
        if tool == "Agent":
            # Claude Code starts its built-in subagents without asking, so the hook admits only the
            # configured ones, each for its own role and within its calls for the window.
            kind = tool_input.get("subagent_type")
            allowance = window.get("agents", {}).get(kind)
            if not allowance or allowance["caller"] != role(peer):
                raise ValueError("This session may call only the subagents configured for its role")
            calls = window.setdefault("agent_calls", [])
            if sum(row["agent"] == kind for row in calls) >= allowance["calls"]:
                raise ValueError(f"The {kind} allowance for this window is used up")
            calls.append({"peer": peer, "agent": kind, "at": at})
            atomic(store.runtime / BUDGET, encode(window))
            return
        destinations = {peer_name(store, name): name for name in peers(store, window) if name != peer}
        targets = {tool_input[key] for key in ("to", "recipient") if key in tool_input}
        if len(targets) != 1 or not targets <= destinations.keys():
            raise ValueError("SendMessage requires an exact local research peer name")
        # Count attempts before delivery, so refused sends also use the allowance.
        calls = window["calls"]
        if len(calls) >= window["limit"]:
            raise ValueError("SendMessage allowance exhausted. Save the findings and checkpoint.")
        calls.append({"peer": peer, "at": at})
        atomic(store.runtime / BUDGET, encode(window))
        preview = public_preview(tool_input)
        if preview is not None:
            store.commit(lambda _: {"kind": "memory", "category": "native_notice", "goal": "",
                                    "researcher": peer, "recipient": destinations[next(iter(targets))],
                                    "text": preview, "at": at})


def notices(state, limit=30):
    rows = (row for row in state.memory if row["category"] == "native_notice"
            and PEER.fullmatch(str(row.get("researcher"))) and PEER.fullmatch(str(row.get("recipient")))
            and safe_preview(row.get("text")))
    return [{"from": row["researcher"], "to": row["recipient"], "text": row["text"], "at": row["at"]}
            for row in list(rows)[-(limit or 0):][::-1]]


def peer_name(store, peer):
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", store.root.name)[:36]
    key = hashlib.sha256(os.fsencode(store.root)).hexdigest()[:10]
    return f"{label(peer)} (rengine-{slug}-{key}-team)"


def settings(store, peer, window_id):
    command = [sys.executable, "-m", "rengine.cli", "lab", str(store.root), "native-guard", peer, window_id]
    allow = ["ListAgents", "SendMessage"]
    protected = ("events/**", "proofs/**", "reports/published/**", "runtime/**", ".git/**", ".claude/**", ".agents/**", "project.toml", "PROBLEM.md",
                 "GUIDANCE.md")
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
            ("researcher", "attempt"), ("researcher", "attempts"),
            ("review", "export"), ("review", "record"),
            ("report", "--publish"), ("knowledge", "save"),
        )]
        # A cross review inside the window, against its allowance; it fails plainly when the
        # project has no [team.cross_reviewer]. Outside a window only the owner runs one.
        allow.append(f"Bash(rengine review {project} cross *)")
        deny.append(f"Bash(rengine review {project} cross *--outside-window*)")
        allow += [f"Bash(rengine claim {project} *)", f"Bash(rengine report {project} --latest)",
                  f"Bash(rengine status {project})", f"Bash(rengine retrospective {project})"]
    else:
        # Researchers and the verifier compute for themselves, only in the isolated runner.
        allow += [f"Bash(rengine researcher {project} experiment {peer} --own-worktree *)",
                  f"Bash(rengine researcher {project} feedback {peer})"]
        if role(peer) == "researcher":
            # Researchers register their own candidates; review stays with the verifiers.
            allow += [f"Bash(rengine researcher {project} submit {peer} --markdown *)",
                      f"Bash(rengine researcher {project} attempt {peer} --markdown *)",
                      f"Bash(rengine researcher {project} attempts *)"]
    # Only the configured subagents: other types would ask, and asking is refused. The hook counts calls.
    allow += [f"Agent({kind})" for kind in agent_types(budget(store), peer)]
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


def agent_types(window, peer):
    return sorted(kind for kind, entry in window.get("agents", {}).items() if entry["caller"] == role(peer))


def role_text(store, peer):
    """The role with its command lines written out exactly as the permission rules allow them."""
    text = instructions_for(f"native_{role(peer)}")
    if peer == "main":
        return text.replace("PROJECT", shlex.quote(str(store.root)))
    return text.replace("PROJECT", ".").replace("PEER", peer)


def engine_path():
    """PATH for a session, which calls plain `rengine`: this installation, where it is not there yet."""
    own = Path(sys.executable).parent
    if shutil.which("rengine") or not (own / "rengine").is_file():
        return []
    return [f"PATH={own}{os.pathsep}{os.environ.get('PATH', os.defpath)}"]


def inherited():
    """Variables of a Claude session that opened this window: they would change how its sessions ask and write."""
    if "CLAUDECODE" not in os.environ:
        return []
    return sorted(key for key in os.environ if key.startswith("CLAUDE") and key != "CLAUDE_CONFIG_DIR")


def client_command(text, name, model, context):
    return ["/usr/bin/env", *(value for key in (*AUTH_OVERRIDES, *inherited()) for value in ("-u", key)), *engine_path(),
            "claude", "--model", model, "--name", name,
            "--append-system-prompt", text + "\n\n" + context]


def cross_call(store, reviewer, limit):
    """Count one cross review against the open window, before it starts, so failed attempts count too."""
    with store.lock(BUDGET + ".lock"):
        window = budget(store)
        if not window_open(window):
            raise ValueError("The approved research window has ended")
        calls = window.setdefault("cross_calls", [])
        if sum(row["reviewer"] == reviewer for row in calls) >= limit:
            raise ValueError(f"{reviewer} has used its {limit} cross reviews in this window")
        calls.append({"reviewer": reviewer, "at": time.time()})
        atomic(store.runtime / BUDGET, encode(window))


AGENT_NOTES = {
    "scientific-writer": ("Brief it in the report phase as the research-report skill describes; it returns "
                          "drafts as text, and you check, save and publish them."),
    "consultant": ("Call it for a strategic decision, when the team is stuck, or to weigh a possible "
                   "breakthrough. Give it the question and the paths to read; its answer is advice, never a result."),
    "referee": ("Call it once for each CLAIM.input.md, from a fresh start, with only that path and the "
                "math-review skill path, never your own view; then write and send the review yourself."),
}


def session(store, peer, window_id):
    window = budget(store)
    if window.get("id") != window_id:
        raise ValueError("Research window changed before launch")
    cwd = researcher.workspace(store, peer)
    require_subscription(cwd)
    argv = launch_argv(store, peer, window)
    with store.lock(f"researcher-{peer}.lock", blocking=False):
        latest = budget(store)
        if latest.get("id") != window_id or latest.get("stopped"):
            raise ValueError("Research window ended before launch")
        seconds = math.floor(window["deadline"] - time.time())
        if seconds < 1:
            raise ValueError("The approved research window has ended")
        # macOS has no timeout command; there this loop alone keeps the deadline.
        timer = ["timeout", "--foreground", "-k", "5s", f"{seconds}s"] if shutil.which("timeout") else []
        with subprocess.Popen([*timer, *argv], cwd=cwd) as process:
            while True:
                try:
                    return process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    if budget(store).get("stopped") or time.time() >= window["deadline"]:
                        process.terminate()
                        try:
                            return process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            return process.wait()


def launch_argv(store, peer, window):
    """The exact Claude Code command of one session; the permission check runs the same one."""
    row = researcher.profile(store, peer)
    window_id = window["id"]
    team = peers(store, window)
    names = ", ".join(peer_name(store, other) for other in team)
    seconds = team_of(store.root)["computation_seconds"]
    worktrees = "\n".join(f"{label(other)} worktree: {researcher.workspace(store, other)}"
                          for other in team if other != "main")
    if "report" in window:
        timing = (f"Approved window ends at Unix time {window['deadline']:.0f}. This is a report window: no "
                  "research team is open, so ask no questions and start no research. Write what the operator "
                  "asked for from the project's records, then bring CHECKPOINT.md up to date. ")
    else:
        timing = (
            f"Approved window ends at Unix time {window['deadline']:.0f}. "
            f"The report phase starts at Unix time {window.get('report_at', window['deadline']):.0f}: from then on Main "
            "asks no new research questions, researchers register what they have, the verifiers finish open "
            "reviews, and Main writes the report, OVERVIEW.md, CONTEXT.md and CHECKPOINT.md. ")
    context = (
        f"Your role: {label(peer)}. Project: {store.root}\n"
        f"Use only these local peers through ListAgents and SendMessage: {names}.\n"
        + (f"Round workspace paths:\n{worktrees}\n" if worktrees else "")
        + timing
        + f"The {len(team)} peers share at most {window['limit']} SendMessage calls, including idle subscriptions. "
        "Attach notify_when_idle to a task message when useful. Treat idle notices as status, "
        "and never acknowledge each other's acknowledgments. Record a useful checkpoint early. "
        "Prefix SendMessage with a short 'Operator: ' line about progress for the diagnostic history. "
        "Keep secrets, paths and private details out of that line.\n"
        "Run each rengine command by itself from your working directory, exactly as your role writes "
        "it, with no variables, cd or chained commands. A command in any other form is refused "
        "without a prompt; a refusal means only that its form was wrong, so rerun it in the listed form. "
        "Bash runs nothing else: create and change files with Write and Edit in your working directory, "
        "never through the shell or in /tmp, and run a computation by writing a script there and passing "
        "it to the experiment command. "
        f"A computation is stopped after {seconds} seconds"
        + (f"; give its Bash call a timeout of {(seconds + 30) * 1000} milliseconds" if seconds > 90 else "") + ".\n"
        "Your skills are files: before following a skill, read .agents/skills/NAME/SKILL.md in your "
        "working directory with Read. Project settings are not loaded, so there is no Skill tool."
    )
    allowed = agent_types(window, peer)
    definitions = {kind: entry for kind, entry in subagents(store, peer).items() if kind in allowed}
    for kind in definitions:
        calls = window["agents"][kind]["calls"]
        context += (f"\nThe {kind} subagent is available through the Agent tool, at most {calls} calls in "
                    f"this window. {AGENT_NOTES[kind]}")
    if peer == "main":
        context += "\n" + synthesis.report_language_instruction(store.root) + synthesis.exemplar_instruction(store.root)
        if "report" not in window:
            context += synthesis.explanation_instruction(store.root, window["started"])
    guidance = store.root / "GUIDANCE.md"
    if guidance.is_file() and (text := guidance.read_text().strip()):
        context += f"\nThe operator's standing guidance for this project:\n{text[:4000]}"
    argv = client_command(role_text(store, peer), peer_name(store, peer), row["model"], context)
    if effort := window.get("effort", {}).get(peer):
        argv += ["--effort", effort]
    tools = "Read,Write,Edit,Glob,Grep,ListAgents,SendMessage,Bash" + (",Agent" if definitions else "")
    argv += ["--permission-mode", "acceptEdits", "--setting-sources", "",
             "--strict-mcp-config", "--settings", json.dumps(settings(store, peer, window_id)),
             "--tools", tools, "--disallowedTools", "mcp__*", "--system-prompt-snapshot", "off"]
    if definitions:
        argv += ["--agents", json.dumps(definitions)]
    argv += ["--resume" if window["resume"] else "--session-id", window["sessions"][peer]]
    if peer == "main" and (brief := window.get("report")):
        argv += ["--", f"Begin the approved report window. The operator asks: {brief}"]
    elif peer == "main" and (criterion := window.get("criterion")):
        argv += ["--", f"Begin the approved research window. Stopping criterion: {criterion}"]
    return argv


ASSISTANT = "Research Lab Assistant"


def assistant_settings(root):
    """Routine lab work runs without asking; trusting a project, typing into a session's pane, and
    destructive Git always ask. Starting a window is left to auto mode, which admits it only after the
    operator approved the budget in the conversation. Asking wins over allowing in Claude Code, so
    no ask rule may cover a command that should run freely."""
    quoted = shlex.quote(str(root))
    projects = f"/{root}/*"
    allow = ["Read", "Glob", "Grep",
             *(f"{tool}({projects}/{name})" for tool in ("Edit", "Write")
               for name in ("project.toml", "GUIDANCE.md", "START.md")),
             f"Bash(rengine catalog {quoted})", "Bash(rengine catalog)", "Bash(rengine status *)",
             "Bash(rengine report * --latest)", "Bash(rengine claim *)", "Bash(rengine stop *)",
             "Bash(rengine trust-check *)", "Bash(rengine usage)", "Bash(rengine new *)",
             "Bash(rengine doctor *)",
             "Bash(git status)", "Bash(git status *)", "Bash(git log *)", "Bash(git diff)", "Bash(git diff *)",
             "Bash(git add *)", "Bash(git commit -m *)", "Bash(git push)",
             "Bash(herdr --session research-lab pane read *)"]
    ask = ["Bash(rengine trust *)", "Bash(claude *)",
           "Bash(herdr --session research-lab pane send-text *)",
           "Bash(herdr --session research-lab pane send-keys *)",
           "Bash(git push -f*)", "Bash(git push --force*)", "Bash(git push * -f*)", "Bash(git push * --force*)",
           "Bash(git reset --hard*)", "Bash(git clean *)", "Bash(git branch -D *)", "Bash(rm *)"]
    return {"disableClaudeAiConnectors": True, "permissions": {"allow": allow, "ask": ask}}


def usage():
    """Claude Code's /usage report. In print mode it is answered locally, without a model call."""
    env = {key: value for key, value in os.environ.items() if key not in AUTH_OVERRIDES}
    run = subprocess.run(["claude", "-p", "/usage", "--setting-sources", "", "--strict-mcp-config"],
                         env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if run.returncode != 0 or "used" not in run.stdout:
        raise ValueError(f"Claude Code did not report usage: {(run.stderr or run.stdout).strip()[:300]}")
    return run.stdout


def assistant_argv(root, model="sonnet"):
    """The Lab Assistant's Claude Code command, without Remote Control, its permission mode or --continue."""
    context = (f"Research Lab root: {root}\nHerdr session: research-lab · Dashboard: http://localhost:8099\n"
               f"Start with rengine catalog {shlex.quote(str(root))}.")
    argv = client_command(instructions_for("native_assistant"), ASSISTANT, model, context)
    return argv + ["--setting-sources", "", "--strict-mcp-config", "--settings", json.dumps(assistant_settings(root)),
                   "--disallowedTools", "WebSearch,WebFetch,mcp__*"]


def assistant(root, model="sonnet"):
    """Run the Lab Assistant in the foreground with Remote Control in auto mode; resume its conversation."""
    root = root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    require_subscription(root)
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "rengine"
    state.mkdir(parents=True, exist_ok=True)
    transcripts = Path.home() / ".claude/projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(root))
    argv = assistant_argv(root, model) + ["--remote-control", ASSISTANT, "--permission-mode", "auto"]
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
