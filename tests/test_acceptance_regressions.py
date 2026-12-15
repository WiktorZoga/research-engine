"""Regressions from the 2026-12-05 live acceptance run.

In that run the sessions wrote rengine commands with a relative project name, a shell
variable or chained with other commands. None matched the allow rules, so Claude Code
refused them, and the agents gave up: the Verifier could not recompute, Main could not
publish. The Skill tool also reported every project skill as unknown, and a revised
proof with a `## Scope` section before `## Statement` was rejected with an unclear error.

The retest showed one more cause: Claude Code refuses any shell command that names a path
outside the session's working directories, so a worktree session can never spell out the
project path. Those sessions now name the project as `.`.
"""
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from rengine import native, researcher
from rengine.cli import session_project
from rengine.store import Store, read_proof


def allowed(store, peer, command):
    rules = native.settings(store, peer, "window")["permissions"]["allow"]
    return any(fnmatchcase(command, rule[5:-1]) for rule in rules if rule.startswith("Bash("))


def role_commands(text):
    commands = []
    for raw in re.findall(r"`(rengine [^`]+)`", text):
        command = re.sub(r"\s*\[[^\]]*\]", "", raw)
        command = re.sub(r"(\w+)(\|\w+)+", r"\1", command).replace("…", "QUERY")
        commands.append(command)
    return commands


class AcceptanceRegressionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name).resolve() / "finite-trees"
        self.project.mkdir()
        self.store = Store(self.project)

    def test_every_role_command_is_written_in_an_allowed_form(self):
        for peer in native.peers(self.store):
            text = native.role_text(self.store, peer)
            self.assertNotIn("PROJECT", text)
            commands = role_commands(text)
            self.assertTrue(commands, peer)
            for command in commands:
                with self.subTest(peer=peer, command=command):
                    self.assertTrue(allowed(self.store, peer, command))

    def test_commands_refused_in_the_runs_now_have_an_allowed_form(self):
        root = str(self.project)
        script = "verify_trees.py \"all labelled graphs n<=7: connected acyclic implies >=2 leaves\" --method exact"
        # First run: a project name. Retest: the absolute path, outside the Verifier's worktree.
        self.assertFalse(allowed(self.store, "verifier", f"rengine researcher finite-trees experiment verifier --own-worktree {script}"))
        self.assertFalse(allowed(self.store, "verifier", f"rengine researcher {root} experiment verifier --own-worktree {script}"))
        self.assertTrue(allowed(self.store, "verifier", f"rengine researcher . experiment verifier --own-worktree {script}"))
        self.assertIn("rengine researcher . experiment verifier --own-worktree", native.role_text(self.store, "verifier"))
        self.assertNotIn(root, native.role_text(self.store, "researcher-1"))
        # Main works in the project root and keeps the literal path.
        self.assertFalse(allowed(self.store, "main", "rengine researcher $P assign researcher-1 \"Prove it\""))
        self.assertTrue(allowed(self.store, "main", f"rengine report {root} --publish REPORT.md"))
        self.assertIn(f"rengine report {root} --publish REPORT.md", native.role_text(self.store, "main"))
        # Isolation is unchanged: other roles still cannot publish, and nobody gets arbitrary Python.
        self.assertFalse(allowed(self.store, "verifier", f"rengine report {root} --publish REPORT.md"))
        self.assertFalse(allowed(self.store, "verifier", "rengine report . --publish REPORT.md"))
        self.assertFalse(allowed(self.store, "researcher-1", "python3 -I verify_trees.py 0"))
        # Final run: Main told researcher-1 to register its proof, which its role refused, and
        # Claude Code forbids Main to run an action a peer was refused. Researchers now submit.
        self.assertTrue(allowed(self.store, "researcher-1", "rengine researcher . submit researcher-1 --markdown two-leaves.md"))
        self.assertFalse(allowed(self.store, "researcher-1", "rengine researcher . submit researcher-2 --markdown two-leaves.md"))
        self.assertFalse(allowed(self.store, "verifier", "rengine researcher . submit verifier --markdown review.md"))

    def test_dot_from_a_session_worktree_names_its_project(self):
        problem = self.project.parent / "problem.md"
        problem.write_text("Leaves of finite trees.")
        project = self.project.parent / "lab-project"
        subprocess.run([sys.executable, "-m", "rengine.cli", "new", project, problem], check=True, capture_output=True)
        git = ["git", "-C", project, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "Define problem"], check=True)
        store = Store(project)
        native.prepare(store, "fixture", 10, 4, False)
        worktree = researcher.workspace(store, "verifier")
        self.assertTrue((worktree / "project.toml").is_file())
        self.assertEqual(session_project(worktree), project.resolve())
        self.assertEqual(session_project(project), project.resolve())
        result = subprocess.run([sys.executable, "-m", "rengine.cli", "researcher", ".", "feedback", "verifier"],
                                cwd=worktree, capture_output=True, text=True, timeout=20,
                                env={**os.environ, "PYTHONPATH": str(Path(native.__file__).parents[1])})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_sessions_read_skills_as_files(self):
        source = Path(native.__file__).read_text()
        self.assertIn('tools = "Read,Write,Edit,Glob,Grep,ListAgents,SendMessage,Bash"', source)
        self.assertIn(".agents/skills/NAME/SKILL.md", source)

    def test_scope_before_statement_gets_an_actionable_error(self):
        statement = ("Let $T=(V,E)$ be a finite simple connected acyclic graph with $|V|\\ge 2$. "
                     "Then $T$ has at least two leaves.")
        proof = "Take a longest path; a second neighbour of an endpoint extends it or closes a cycle."
        scope = "This claim is only the lower bound."
        revision = (f"# Every finite tree has two leaves\n\n## Scope\n{scope}\n\n"
                    f"## Statement\n{statement}\n\n## Proof\n{proof}\n")
        with self.assertRaisesRegex(ValueError, "Put scope or remarks inside the Statement"):
            read_proof(revision)
        fixed = f"# Every finite tree has two leaves\n\n## Statement\n{scope}\n\n{statement}\n\n## Proof\n{proof}\n"
        self.assertEqual(read_proof(fixed), (f"{scope}\n\n{statement}", proof))


if __name__ == "__main__":
    unittest.main()


class LabAssistantTest(unittest.TestCase):
    def test_assistant_uses_remote_control_resumes_and_runs_once(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = Path(directory.name)
        root = home / "research-projects"
        fixture = home / "bin" / "claude"
        fixture.parent.mkdir()
        fixture.write_text(f"#!{sys.executable}\n"
            "import json, sys, time\n"
            "if sys.argv[1:3] == ['auth', 'status']:\n"
            "    print(json.dumps({'loggedIn': True, 'authMethod': 'claude.ai'}))\n"
            "else:\n"
            "    print(json.dumps(sys.argv[1:]), flush=True)\n"
            "    time.sleep(float(__import__('os').environ.get('HOLD', '0')))\n")
        fixture.chmod(0o755)
        env = {**os.environ, "HOME": str(home), "XDG_STATE_HOME": str(home / "state"),
               "PATH": f"{fixture.parent}:{os.environ['PATH']}",
               "PYTHONPATH": str(Path(native.__file__).parents[1])}
        command = [sys.executable, "-m", "rengine.cli", "assistant", "--root", str(root)]
        first = json.loads(subprocess.run(command, env=env, capture_output=True, text=True, timeout=20, check=True).stdout)
        self.assertEqual(first[first.index("--remote-control") + 1], native.ASSISTANT)
        self.assertNotIn("--continue", first)
        settings = json.loads(first[first.index("--settings") + 1])["permissions"]
        # Starting a window is left to auto mode, which needs the operator's approval in the conversation;
        # granting trust always asks, and checking it never does.
        self.assertEqual(first[first.index("--permission-mode") + 1], "auto")
        self.assertFalse(any(rule.startswith("Bash(rengine open") for rule in settings["allow"] + settings["ask"]))
        self.assertIn("Bash(rengine trust *)", settings["ask"])
        self.assertIn("Bash(rengine trust-check *)", settings["allow"])
        self.assertFalse(any(rule in ("Bash", "Bash(*)") for rule in settings["allow"]))
        transcripts = home / ".claude/projects" / re.sub(r"[^a-zA-Z0-9]", "-", str(root.resolve()))
        transcripts.mkdir(parents=True)
        (transcripts / "earlier.jsonl").write_text("{}\n")
        with subprocess.Popen(command, env={**env, "HOLD": "5"}, stdout=subprocess.PIPE, text=True) as running:
            self.assertIn("--continue", json.loads(running.stdout.readline()))
            second = subprocess.run(command, env=env, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("already running", second.stderr)
            running.kill()
