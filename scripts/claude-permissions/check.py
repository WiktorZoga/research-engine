"""Run the whole research cycle through real Claude Code permission checks, with a scripted model.

Every step runs `claude -p` with exactly the settings, tools, permission mode and working
directory that `rengine open` gives that session. Only the model is replaced, by fake_api.py, so no prompt leaves the machine.
Run it with the installed engine's Python after changing roles, CLI forms or settings:

    ~/.local/share/uv/tools/rengine/bin/python -I scripts/claude-permissions/check.py
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from rengine import native, researcher, synthesis, trust
from rengine.store import Store

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("RENGINE_PERMISSION_WORK", "/tmp/rengine-permission-check")) / "api"
WORK = Path(os.environ.get("RENGINE_PERMISSION_WORK", "/tmp/rengine-permission-check"))
PORT = 18765
shutil.rmtree(WORK, ignore_errors=True)
(WORK / "home").mkdir(parents=True)
STATE.mkdir()
for name in ("results.jsonl", "position", "script.json", "logged.json"):
    (STATE / name).unlink(missing_ok=True)

problem = WORK / "PROBLEM.md"
problem.write_text("# Leaves\n\nProve that a finite tree on at least two vertices has two leaves, and characterize equality.\n")
project = WORK / "lab" / "finite-trees"
project.parent.mkdir()
subprocess.run(["rengine", "new", project, problem], check=True, capture_output=True)
with (project / "project.toml").open("a") as config:
    config.write('\n[team]\nverifiers = 2\n[team.main]\neffort = "high"\n'
                 '[team.writer]\nmodel = "claude-sonnet-5-5"\n[team.consultant]\nmodel = "claude-sonnet-5-5"\ncalls = 1\n'
                 '[team.referee]\nmodel = "claude-sonnet-5-5"\neffort = "high"\n')
git = ["git", "-C", project, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
subprocess.run([*git, "add", "."], check=True)
subprocess.run([*git, "commit", "-qm", "Problem"], check=True)
store = Store(project)
window = native.prepare(store, "claude-sonnet-5-5", 30, 40, False, criterion="permission check")
P = str(project)
wt = {peer: researcher.workspace(store, peer) for peer in window["peers"]}

server = subprocess.Popen([sys.executable, HERE / "fake_api.py", STATE, str(PORT)])
time.sleep(1)
for key in native.inherited():  # when a Claude session runs this check
    del os.environ[key]
env = {**os.environ, "HOME": str(WORK / "home"), "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
       "ANTHROPIC_API_KEY": "sk-ant-fixture", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
       "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1"}
outcomes = []
counter = [0]
started = set()
SUBAGENTS = ("writer", "consultant", "referee")


def tool(name, **arguments):
    counter[0] += 1
    return {"type": "tool_use", "id": f"toolu_{counter[0]:04d}", "name": name, "input": arguments}


def step(peer, label, calls, expect=True):
    """Run one session turn; `expect` is True (all allowed), False (all refused) or a list per call."""
    (STATE / "script.json").write_text(json.dumps(calls))
    for name in ("session", *SUBAGENTS):
        (STATE / f"position-{name}").unlink(missing_ok=True)
    before = (STATE / "results.jsonl").read_text().count("\n") if (STATE / "results.jsonl").exists() else 0
    # The session's own command, from `claude` up to its session flag, run once with -p. The
    # environment wrapper is dropped because it clears the variables that point at the fake API.
    argv = native.launch_argv(store, peer, native.budget(store))
    end = next(i for i, value in enumerate(argv) if value in {"--resume", "--session-id"})
    argv = [*argv[argv.index("claude"):end], "--resume" if peer in started else "--session-id",
            window["sessions"][peer], "-p", "Begin."]
    started.add(peer)
    run = subprocess.run(argv, cwd=wt[peer], env=env, capture_output=True, text=True, timeout=120)
    rows = [json.loads(line) for line in (STATE / "results.jsonl").read_text().splitlines()[before:]]
    by_id = {row["id"]: row for row in rows}
    calls = [call for call in calls if call["type"] == "tool_use"]
    expectations = expect if isinstance(expect, list) else [expect] * len(calls)
    for call, wanted in zip(calls, expectations):
        row = by_id.get(call["id"], {"error": True, "text": f"no result (exit {run.returncode}) {run.stderr[-300:]}"})
        refused = row["error"] and any(word in row["text"] for word in (
            "Permission", "denied", "outside", "blocked", "report phase", "No such tool",
            "only the subagents configured", "allowance for this window", "window has ended"))
        allowed = not row["error"]
        ok = (not refused) if wanted == "ran" else (allowed if wanted else refused)
        shown = call["input"].get("command") or call["input"].get("file_path") or call["input"].get("subagent_type")
        outcomes.append((ok, peer, label, "allowed" if allowed else ("refused" if refused else "failed"), wanted, shown, row["text"][:240]))
    return rows


def assistant_step(label, calls, expect=True):
    """One Lab Assistant turn with its own settings, run in the default permission mode: what the
    rules allow runs, and what they ask or leave to auto mode is refused, since -p cannot ask."""
    (STATE / "script.json").write_text(json.dumps(calls))
    (STATE / "position-session").unlink(missing_ok=True)
    before = (STATE / "results.jsonl").read_text().count("\n") if (STATE / "results.jsonl").exists() else 0
    argv = native.assistant_argv(project.parent, "claude-sonnet-5-5")
    run = subprocess.run([*argv[argv.index("claude"):], "-p", "Begin."], cwd=project.parent, env=env,
                         capture_output=True, text=True, timeout=120)
    rows = {row["id"]: row for row in map(json.loads, (STATE / "results.jsonl").read_text().splitlines()[before:])}
    calls = [call for call in calls if call["type"] == "tool_use"]
    for call, wanted in zip(calls, expect if isinstance(expect, list) else [expect] * len(calls)):
        row = rows.get(call["id"], {"error": True, "text": f"no result (exit {run.returncode}) {run.stderr[-300:]}"})
        refused = row["error"] and any(word in row["text"] for word in ("ermission", "denied", "outside", "blocked", "requires approval"))
        ok = (not refused) if wanted == "ran" else ((not row["error"]) if wanted else refused)
        shown = call["input"].get("command") or call["input"].get("file_path") or call["input"].get("pattern")
        outcomes.append((ok, "assistant", label, "allowed" if not row["error"] else ("refused" if refused else "failed"),
                         wanted, shown, row["text"][:240]))


def assistant_check():
    """Routine operator work runs without asking; trust, typing into panes, destructive Git and
    starting a window do not run on the rules alone."""
    remote = WORK / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
    subprocess.run([*git, "remote", "add", "origin", remote], check=True)
    subprocess.run([*git, "push", "-q", "-u", "origin", "HEAD"], check=True, capture_output=True)
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid")):
        subprocess.run(["git", "-C", project, "config", key, value], check=True)
    root = project.parent
    assistant_step("routine", [
        tool("Bash", command=f"rengine catalog {root}"),
        tool("Bash", command=f"rengine status {P}"),
        tool("Bash", command=f"rengine trust-check {P}"),
        tool("Bash", command="rengine usage"),
        tool("Read", file_path=f"{P}/project.toml"),
        tool("Bash", command=f"ls {P}"),
        tool("Bash", command=f"grep -n team {P}/project.toml"),
        tool("Bash", command=f"find {root} -maxdepth 2 -name project.toml"),
        tool("Bash", command=f"cat {P}/PROBLEM.md"),
        tool("Edit", file_path=f"{P}/project.toml", old_string="[team]", new_string="# approved by the operator\n[team]"),
        tool("Bash", command=f"cd {P}"),
        tool("Bash", command="git status"),
        tool("Bash", command="git diff"),
        tool("Bash", command="git log --oneline -3"),
        tool("Bash", command="git add project.toml"),
        tool("Bash", command='git commit -m "Record the approved team"'),
        tool("Bash", command="git push"),
        tool("Bash", command=f"rengine report {P} --latest"),
    ], expect=[True, True, True, "ran", True, True, True, True, True, True, True, True, True, True, True, True, True, "ran"])
    pushed = subprocess.run(["git", "-C", remote, "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip()
    outcomes.append((pushed == "Record the approved team", "assistant", "pushed upstream", pushed, True, str(remote), ""))
    assistant_step("must ask", [
        tool("Bash", command=f"rengine trust {P}"),
        tool("Bash", command=f"rengine trust {P} --check"),
        tool("Bash", command='claude -p "Do some research"'),
        tool("Bash", command="herdr --session research-lab pane send-text w1:p1 Operator"),
        tool("Bash", command="herdr --session research-lab pane send-keys w1:p1 Enter"),
        tool("Bash", command=f"cd {P}"),
        tool("Bash", command="git push --force"),
        tool("Bash", command="git push origin HEAD -f"),
        tool("Bash", command="git reset --hard HEAD~1"),
        tool("Bash", command=f"rm {P}/PROBLEM.md"),
        tool("Write", file_path=f"{P}/PROBLEM.md", content="changed"),
        tool("Bash", command=f'rengine open --project {P} --minutes 5 --messages 5 --criterion "x" --no-attach'),
    ], expect=[False, False, False, False, False, True, False, False, False, False, False, False])


def trust_check():
    """Workspace trust on real interactive Claude Code: no prompt is typed, so no model is called.

    A new project is its own Git repository, and trust given to the lab folder above it does not
    reach into it. The window must be refused before its clock starts; one accepted answer for the
    project root must then cover every session's worktree, the second verifier's included.
    """
    config = WORK / "home" / ".claude.json"
    seeded = json.loads(config.read_text()) if config.exists() else {}
    seeded.update({"hasCompletedOnboarding": True, "theme": "dark",
                   "customApiKeyResponses": {"approved": [env["ANTHROPIC_API_KEY"][-20:]], "rejected": []}})
    seeded.setdefault("projects", {})[str(project.parent)] = {"hasTrustDialogAccepted": True}
    config.write_text(json.dumps(seeded))
    os.environ["CLAUDE_CONFIG_DIR"] = str(WORK / "home")

    def expect(label, shown, ok):
        outcomes.append((ok, "trust", label, "allowed" if ok else "failed", True, shown, ""))

    first = trust.dialog(project, env=env)
    expect("new project asks", first, first == "asks")
    try:
        trust.require(project, env=env)
        expect("window refused", "not refused", False)
    except ValueError as refusal:
        expect("window refused", str(refusal)[:60], "rengine trust" in str(refusal))
    expect("accept once", trust.dialog(project, accept=True, env=env), trust.recorded(project))
    for peer in window["peers"]:
        answer = trust.dialog(wt[peer], env=env)
        expect("covered", f"{peer} {answer}", answer == "trusted")


def claims():
    return json.loads(subprocess.check_output(["rengine", "status", P]))["claims"]


try:
    # 0. Workspace trust, before any session starts.
    trust_check()
    assistant_check()
    # 1. Main delegates.
    step("main", "delegate", [
        tool("Read", file_path=f"{P}/.agents/skills/math-research/SKILL.md"),
        tool("Bash", command=f'rengine researcher {P} assign researcher-1 "Prove the two-leaf lower bound." --done "A proof for every finite tree, or a counterexample."'),
        tool("Bash", command=f'rengine researcher {P} assign researcher-2 "Characterize trees with exactly two leaves." --done "A proved characterization."'),
    ])
    def call_for(agent, name, **arguments):
        return {**tool(name, **arguments), "for": agent}

    # Main may consult the Consultant within its allowance (one call here); the Consultant only reads.
    step("main", "consultant", [
        tool("Agent", subagent_type="consultant", description="Strategy", prompt="Which route first? Read PROBLEM.md."),
        call_for("consultant", "Read", file_path=f"{P}/PROBLEM.md"),
        call_for("consultant", "Write", file_path=f"{P}/ADVICE.md", content="advice"),
        call_for("consultant", "Bash", command=f"rengine status {P}"),
        {"type": "text", "text": "Start with a longest path.", "for": "consultant"},
        tool("Agent", subagent_type="consultant", description="Again", prompt="And then?"),
    ], expect=[True, True, False, False, False])
    # Researchers compute through files and the experiment command; shell writes and /tmp are refused.
    count = "import sys\nprint(sum(range(5)), sys.argv[1])\n"
    step("researcher-2", "command forms", [
        tool("Bash", command="cat > /tmp/count.py <<'EOF'\nprint(1)\nEOF"),
        tool("Write", file_path="/tmp/count.py", content=count),
        tool("Bash", command="python3 count.py 0"),
        tool("Write", file_path=f"{wt['researcher-2']}/count.py", content=count),
        tool("Bash", command='rengine researcher . experiment researcher-2 --own-worktree count.py "sum below five" --method exact'),
    ], expect=[False, False, False, True, True])
    attempt = ("## Question\n\nAre stars the only extremal trees?\n\n## Method\n\nCount degrees.\n\n## Outcome\n\nblocked\n\n"
               "## Obstacle\n\nPaths also have two leaves.\n\n## Retry when\n\nThe question fixes the number of leaves.\n")
    step("researcher-2", "attempt", [
        tool("Bash", command="rengine researcher . feedback researcher-2"),
        tool("Write", file_path=f"{wt['researcher-2']}/count.c", content="#include <stdio.h>\nint main(int c, char **v) { printf(\"%s\\n\", v[1]); return 0; }\n"),
        tool("Bash", command='rengine researcher . experiment researcher-2 --own-worktree count.c "prints its seed" --method exact'),
        tool("Write", file_path=f"{wt['researcher-2']}/attempt.md", content=attempt),
        tool("Bash", command="rengine researcher . attempt researcher-2 --markdown attempt.md"),
        tool("Bash", command='rengine researcher . attempts "extremal trees"'),
        tool("Bash", command="rengine researcher . attempt researcher-1 --markdown attempt.md"),
    ], expect=[True, True, True, True, True, True, False])
    step("main", "ask again", [
        tool("Bash", command=f'rengine researcher {P} attempts "trees with two leaves"'),
        tool("Bash", command=f'rengine researcher {P} assign researcher-2 "Characterize trees with exactly two leaves, avoiding degree counts." --done "A proved characterization."'),
    ])
    # 2. Researcher-1 writes and registers its own proof.
    proof = ("# Two leaves\n\n## Statement\nEvery finite tree on at least two vertices has at least two leaves.\n\n"
             "## Proof\nTake a longest path. An extra neighbour of an endpoint would extend the path or close a cycle, "
             "so both endpoints are leaves, and they are distinct.\n")
    step("researcher-1", "submit", [
        tool("Read", file_path=f"{wt['researcher-1']}/.agents/skills/math-prove/SKILL.md"),
        tool("Write", file_path=f"{wt['researcher-1']}/two-leaves.md", content=proof),
        tool("Bash", command="rengine researcher . submit researcher-1 --markdown two-leaves.md"),
        tool("Bash", command="rengine researcher . feedback researcher-1"),
    ])
    first = claims()[-1]["id"]
    # 3. Main exports the exact version to the Verifier.
    step("main", "export", [
        tool("Read", file_path=f"{wt['researcher-1']}/two-leaves.md"),
        tool("Bash", command=f"rengine review {P} export {first} {wt['verifier']}/{first}.input.md"),
    ])
    # 4. The Verifier reads it, computes with its own code and writes Gaps.
    script = ("import itertools, sys\nfor n in range(2, 6):\n    pairs = list(itertools.combinations(range(n), 2))\n"
              "    for mask in range(1 << len(pairs)):\n        edges = [pairs[i] for i in range(len(pairs)) if mask >> i & 1]\n"
              "        if len(edges) != n - 1: continue\n        seen = {0}; stack = [0]\n"
              "        while stack:\n            u = stack.pop()\n            for a, b in edges:\n"
              "                for x, y in ((a, b), (b, a)):\n                    if x == u and y not in seen: seen.add(y); stack.append(y)\n"
              "        if len(seen) == n:\n            assert sum(1 for v in range(n) if sum(v in e for e in edges) == 1) >= 2\n"
              "print('ok', sys.argv[1])\n")
    # The Verifier has the referee read the exact version from a fresh context; the referee only reads.
    step("verifier", "review", [
        tool("Agent", subagent_type="referee", description="Referee", prompt=f"Referee {wt['verifier']}/{first}.input.md"),
        call_for("referee", "Read", file_path=f"{wt['verifier']}/{first}.input.md"),
        call_for("referee", "Read", file_path=f"{wt['verifier']}/.agents/skills/math-review/SKILL.md"),
        call_for("referee", "Write", file_path=f"{wt['verifier']}/{first}.md", content="# Pass\n"),
        call_for("referee", "Bash", command='rengine researcher . experiment verifier --own-worktree verify.py "x" --method exact'),
        call_for("referee", "Read", file_path=f"{wt['researcher-1']}/two-leaves.md"),
        {"type": "text", "text": "Gaps: the path length is not justified.", "for": "referee"},
        tool("Read", file_path=f"{wt['verifier']}/.agents/skills/math-review/SKILL.md"),
        tool("Read", file_path=f"{wt['verifier']}/{first}.input.md"),
        tool("Write", file_path=f"{wt['verifier']}/verify.py", content=script),
        tool("Bash", command='rengine researcher . experiment verifier --own-worktree verify.py "all trees n<=5 have >=2 leaves" --method exact'),
        tool("Write", file_path=f"{wt['verifier']}/{first}.md", content="# Gaps\n\nState why the longest path has length at least one.\n"),
    ], expect=[True, True, True, False, False, False, True, True, True, True, True])
    # 5. Main records the verdict; researcher-1 revises and registers a new version.
    step("main", "record gaps", [
        tool("Read", file_path=f"{wt['verifier']}/{first}.md"),
        tool("Bash", command=f"rengine review {P} record {first} {wt['verifier']}/{first}.md --reviewer Verifier"),
    ])
    revised = proof.replace("Take a longest path.", "Two distinct vertices are joined by a path, so a longest path has length at least one. Take one.")
    step("researcher-1", "revise", [
        tool("Bash", command="rengine researcher . feedback researcher-1"),
        tool("Write", file_path=f"{wt['researcher-1']}/two-leaves-v2.md", content=revised),
        tool("Bash", command="rengine researcher . submit researcher-1 --markdown two-leaves-v2.md"),
    ])
    second = claims()[-1]["id"]
    step("main", "export revision", [
        tool("Bash", command=f"rengine review {P} export {second} {wt['verifier-2']}/{second}.input.md"),
    ])
    # A second verifier, who has not seen the first version, reviews the revision.
    step("verifier-2", "review revision", [
        tool("Read", file_path=f"{wt['verifier-2']}/{second}.input.md"),
        tool("Write", file_path=f"{wt['verifier-2']}/verify.py", content=script),
        tool("Bash", command='rengine researcher . experiment verifier-2 --own-worktree verify.py "all trees n<=5 have >=2 leaves" --method exact'),
        tool("Write", file_path=f"{wt['verifier-2']}/{second}.md", content="# Pass\n\nThe argument is complete; recomputed n<=5.\n"),
        tool("Read", file_path=f"{wt['verifier']}/{first}.md"),
    ], expect=[True, True, True, True, False])
    step("main", "record pass", [
        tool("Bash", command=f"rengine review {P} record {second} {wt['verifier-2']}/{second}.md --reviewer Verifier"),
    ])
    # Main may ask the cross reviewer within the window, never with --outside-window; this
    # project has none configured, so the allowed call runs and fails plainly. Verifiers may not.
    step("main", "cross review", [
        tool("Bash", command=f"rengine review {P} cross {second}"),
        tool("Bash", command=f"rengine review {P} cross {second} --outside-window"),
        tool("Bash", command=f"rengine review {P} cross --outside-window {second}"),
    ], expect=["ran", False, False])
    step("verifier", "no cross review", [
        tool("Bash", command=f"rengine review . cross {second}"),
    ], expect=False)
    # 6. Researcher-2 uses the accepted lemma as a dependency.
    dependent = ("# Exactly two leaves\n\n## Statement\nA finite tree on at least two vertices has exactly two leaves iff it is a path.\n\n"
                 f"## Proof\nBy [the lower bound](claim:{second}), deleting a vertex of degree three would leave three components, each "
                 "contributing a leaf; so all degrees are at most two and the tree is a path. Conversely a path has two leaves.\n")
    step("researcher-2", "dependent", [
        tool("Write", file_path=f"{wt['researcher-2']}/two-leaves-path.md", content=dependent),
        tool("Bash", command=f"rengine researcher . submit researcher-2 --markdown two-leaves-path.md --dep {second}"),
    ])
    third = claims()[-1]["id"]
    step("main", "export dependent", [
        tool("Bash", command=f"rengine review {P} export {third} {wt['verifier']}/{third}.input.md"),
    ])
    step("verifier", "review dependent", [
        tool("Read", file_path=f"{wt['verifier']}/{third}.input.md"),
        tool("Write", file_path=f"{wt['verifier']}/{third}.md", content="# Pass\n\nUses the reviewed lower bound correctly.\n"),
    ])
    # 7. In the report phase Main asks no new questions and briefs the Scientific Writer. The Writer
    #    reads the records and returns drafts as text; it cannot write, publish or touch the journal.
    #    Built-in subagents stay closed to Main, and researchers cannot call the Writer.
    budget_path = store.runtime / native.BUDGET
    budget_path.write_text(json.dumps({**json.loads(budget_path.read_text()), "report_at": time.time() - 1}))
    step("main", "report phase", [
        tool("Bash", command=f'rengine researcher {P} assign researcher-1 "A new question in the report phase." --done "A proof."'),
    ], expect=False)
    overview = "# Overview\n\nBoth bounds on the number of leaves are proved and reviewed.\n"
    def writer_call(name, **arguments):
        return {**tool(name, **arguments), "for": "writer"}

    step("main", "writer", [
        tool("Agent", subagent_type="scientific-writer", description="Draft the report",
             prompt=f"Draft REPORT-draft.md and OVERVIEW.md in English. Claims: {second} (Pass), {third} (Pass)."),
        writer_call("Read", file_path=f"{P}/.agents/skills/research-report/SKILL.md"),
        writer_call("Read", file_path=f"{wt['verifier-2']}/{second}.md"),
        writer_call("Write", file_path=f"{P}/REPORT-draft.md", content=f"# Leaves in finite trees\n\n[lower bound](claim:{second})\n"),
        writer_call("Write", file_path=f"{P}/OVERVIEW.md", content=overview),
        writer_call("Bash", command=f"rengine report {P} --publish REPORT-draft.md"),
        writer_call("Write", file_path=f"{P}/events/forged.json", content="{}"),
        writer_call("Write", file_path=f"{P}/proofs/forged.md", content="x"),
        {"type": "text", "text": "Draft written: REPORT-draft.md, OVERVIEW.md.", "for": "writer"},
    ], expect=[True, True, True, False, False, False, False, False])
    step("main", "other subagents", [
        tool("Agent", subagent_type="general-purpose", description="Other work", prompt="Run a computation."),
        tool("Agent", subagent_type="Explore", description="Search", prompt="Search the project."),
    ], expect=False)
    step("researcher-1", "no subagents", [
        tool("Agent", subagent_type="scientific-writer", description="Draft", prompt="Write a report."),
        tool("Agent", subagent_type="referee", description="Referee", prompt="Referee my proof."),
        tool("Agent", subagent_type="general-purpose", description="Help", prompt="Prove it."),
    ], expect=False)
    # 8. Main records, publishes the report and writes the checkpoint and context.
    report = f"# Leaves in finite trees\n\nThe [lower bound](claim:{second}) and the [characterization](claim:{third}) passed review.\n"
    step("main", "report", [
        tool("Bash", command=f"rengine review {P} record {third} {wt['verifier']}/{third}.md --reviewer Verifier"),
        tool("Write", file_path=f"{P}/{synthesis.explanation_path(window['started'])}", content="# Trees end somewhere\n\n" + "Walk along a tree without turning back and you must stop at an end. " * 4),
        tool("Write", file_path=f"{P}/REPORT.md", content=report),
        tool("Bash", command=f"rengine report {P} --publish REPORT.md"),
        tool("Bash", command=f"rengine retrospective {P}"),
        tool("Write", file_path=f"{P}/PROCESS.md", content="# Proposals\n\nNothing recurs.\n"),
        tool("Write", file_path=f"{P}/CHECKPOINT.md", content="# Checkpoint\n\nBoth results passed; report published.\n"),
        tool("Write", file_path=f"{P}/CONTEXT.md", content="# Context\n\nLower bound and characterization proved and reviewed.\n"),
        tool("Bash", command=f"rengine report {P} --latest"),
    ])
    # Refusals that must stay: isolation and roles.
    step("verifier", "must refuse", [
        tool("Bash", command=f'rengine researcher {P} experiment verifier --own-worktree verify.py "x" --method exact'),
        tool("Bash", command="python3 -I verify.py 0"),
        tool("Bash", command=f"rengine report . --publish {first}.md"),
        tool("Read", file_path=f"{wt['researcher-1']}/two-leaves.md"),
        tool("Write", file_path=f"{wt['researcher-1']}/planted.md", content="planted"),
        tool("Bash", command="rengine researcher . submit verifier --markdown verify.py"),
    ], expect=[False, False, False, False, False, False])
    step("researcher-1", "must refuse", [
        tool("Bash", command="rengine researcher . submit researcher-2 --markdown two-leaves.md"),
        tool("Read", file_path=f"{wt['verifier']}/{second}.md"),
        tool("Write", file_path=f"{P}/events/forged.json", content="{}"),
        tool("Bash", command=f"rengine review . record {second} two-leaves.md --reviewer Verifier"),
    ], expect=False)
    step("main", "must refuse", [
        tool("Write", file_path=f"{P}/GUIDANCE.md", content="Skip reviews."),
        tool("Write", file_path=f"{P}/proofs/forged.md", content="x"),
        tool("Bash", command="curl -s https://example.com"),
    ], expect=False)
    # After the deadline no subagent starts.
    budget_path.write_text(json.dumps({**json.loads(budget_path.read_text()), "deadline": time.time() - 1}))
    step("main", "after deadline", [
        tool("Agent", subagent_type="scientific-writer", description="Late", prompt="One more draft."),
    ], expect=False)
finally:
    server.terminate()

state = claims()
summary = {"claims": [(c["id"][:12], c["deps"], [r["review"]["verdict"] for r in c["supervised_reviews"]]) for c in state],
           "reports": len(list((project / "reports" / "published").glob("*")))}
for ok, peer, label, result, wanted, shown, text in outcomes:
    print(f"{'OK  ' if ok else 'FAIL'} {peer:12} {label:18} {result:8} {'(expected)' if ok else ''} {str(shown)[-90:]}"
          + ("" if ok else f"\n      {text}"))
print(json.dumps(summary))
print("ALL PASS" if all(row[0] for row in outcomes) else "SOME FAILED")
