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

from rengine import native, researcher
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
    config.write('\n[team.writer]\nmodel = "claude-sonnet-5-5"\n')
git = ["git", "-C", project, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
subprocess.run([*git, "add", "."], check=True)
subprocess.run([*git, "commit", "-qm", "Problem"], check=True)
store = Store(project)
window = native.prepare(store, "claude-sonnet-5-5", 30, 40, False, criterion="permission check")
P = str(project)
wt = {peer: researcher.workspace(store, peer) for peer in native.PEERS}

server = subprocess.Popen([sys.executable, HERE / "fake_api.py", STATE, str(PORT)])
time.sleep(1)
env = {**os.environ, "HOME": str(WORK / "home"), "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
       "ANTHROPIC_API_KEY": "sk-ant-fixture", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
       "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1"}
outcomes = []
counter = [0]


def tool(name, **arguments):
    counter[0] += 1
    return {"type": "tool_use", "id": f"toolu_{counter[0]:04d}", "name": name, "input": arguments}


def step(peer, label, calls, expect=True):
    """Run one session turn; `expect` is True (all allowed), False (all refused) or a list per call."""
    (STATE / "script.json").write_text(json.dumps(calls))
    for name in ("position-session", "position-writer"):
        (STATE / name).unlink(missing_ok=True)
    before = (STATE / "results.jsonl").read_text().count("\n") if (STATE / "results.jsonl").exists() else 0
    argv = ["claude", "-p", "Begin.", "--model", "claude-sonnet-5-5", "--permission-mode", "acceptEdits",
            "--setting-sources", "", "--strict-mcp-config",
            "--settings", json.dumps(native.settings(store, peer, window["id"])),
            "--tools", "Read,Write,Edit,Glob,Grep,ListAgents,SendMessage,Bash" + (",Agent" if peer == "main" else ""),
            "--disallowedTools", "mcp__*", "--append-system-prompt", native.role_text(store, peer)]
    if peer == "main":
        argv += ["--agents", json.dumps(native.writer(store))]
    run = subprocess.run(argv, cwd=wt[peer], env=env, capture_output=True, text=True, timeout=120)
    rows = [json.loads(line) for line in (STATE / "results.jsonl").read_text().splitlines()[before:]]
    by_id = {row["id"]: row for row in rows}
    calls = [call for call in calls if call["type"] == "tool_use"]
    expectations = expect if isinstance(expect, list) else [expect] * len(calls)
    for call, wanted in zip(calls, expectations):
        row = by_id.get(call["id"], {"error": True, "text": f"no result (exit {run.returncode}) {run.stderr[-300:]}"})
        refused = row["error"] and any(word in row["text"] for word in ("Permission", "denied", "outside", "blocked", "report phase", "No such tool", "Only Main may call"))
        allowed = not row["error"]
        ok = allowed if wanted else refused
        shown = call["input"].get("command") or call["input"].get("file_path") or call["input"].get("subagent_type")
        outcomes.append((ok, peer, label, "allowed" if allowed else ("refused" if refused else "failed"), wanted, shown, row["text"][:240]))
    return rows


def claims():
    return json.loads(subprocess.check_output(["rengine", "status", P]))["claims"]


try:
    # 1. Main delegates.
    step("main", "delegate", [
        tool("Read", file_path=f"{P}/.agents/skills/math-research/SKILL.md"),
        tool("Bash", command=f'rengine researcher {P} assign researcher-1 "Prove the two-leaf lower bound."'),
        tool("Bash", command=f'rengine researcher {P} assign researcher-2 "Characterize trees with exactly two leaves."'),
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
    step("verifier", "review", [
        tool("Read", file_path=f"{wt['verifier']}/.agents/skills/math-review/SKILL.md"),
        tool("Read", file_path=f"{wt['verifier']}/{first}.input.md"),
        tool("Write", file_path=f"{wt['verifier']}/verify.py", content=script),
        tool("Bash", command='rengine researcher . experiment verifier --own-worktree verify.py "all trees n<=5 have >=2 leaves" --method exact'),
        tool("Write", file_path=f"{wt['verifier']}/{first}.md", content="# Gaps\n\nState why the longest path has length at least one.\n"),
    ])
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
        tool("Bash", command=f"rengine review {P} export {second} {wt['verifier']}/{second}.input.md"),
    ])
    step("verifier", "review revision", [
        tool("Read", file_path=f"{wt['verifier']}/{second}.input.md"),
        tool("Bash", command='rengine researcher . experiment verifier --own-worktree verify.py "all trees n<=5 have >=2 leaves" --method exact'),
        tool("Write", file_path=f"{wt['verifier']}/{second}.md", content="# Pass\n\nThe argument is complete; recomputed n<=5.\n"),
    ])
    step("main", "record pass", [
        tool("Bash", command=f"rengine review {P} record {second} {wt['verifier']}/{second}.md --reviewer Verifier"),
    ])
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
        tool("Bash", command=f'rengine researcher {P} assign researcher-1 "A new question in the report phase."'),
    ], expect=False)
    overview = "# Overview\n\nBoth bounds on the number of leaves are proved and reviewed.\n"
    def writer_call(name, **arguments):
        return {**tool(name, **arguments), "for": "writer"}

    step("main", "writer", [
        tool("Agent", subagent_type=native.WRITER, description="Draft the report",
             prompt=f"Draft REPORT-draft.md and OVERVIEW.md in English. Claims: {second} (Pass), {third} (Pass)."),
        writer_call("Read", file_path=f"{P}/.agents/skills/research-report/SKILL.md"),
        writer_call("Read", file_path=f"{wt['verifier']}/{second}.md"),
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
        tool("Agent", subagent_type=native.WRITER, description="Draft", prompt="Write a report."),
    ], expect=False)
    # 8. Main records, publishes the report and writes the checkpoint and context.
    report = f"# Leaves in finite trees\n\nThe [lower bound](claim:{second}) and the [characterization](claim:{third}) passed review.\n"
    step("main", "report", [
        tool("Bash", command=f"rengine review {P} record {third} {wt['verifier']}/{third}.md --reviewer Verifier"),
        tool("Write", file_path=f"{P}/REPORT.md", content=report),
        tool("Bash", command=f"rengine report {P} --publish REPORT.md"),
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
        tool("Write", file_path=f"{P}/proofs/forged.md", content="x"),
        tool("Bash", command="curl -s https://example.com"),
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
