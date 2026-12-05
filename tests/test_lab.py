import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from rengine import dashboard_model, native, researcher
from rengine.store import Store


class LabTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.project = self.root / "project"
        problem = self.root / "problem.md"
        problem.write_text("A parity problem.")
        self.cli("new", self.project, problem)
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Define problem")
        self.store = Store(self.project)
        self.window = native.prepare(self.store, "fixture", 10, 2, False)

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-m", "rengine.cli", *map(str, args)],
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout.strip()

    def git(self, *args):
        subprocess.run(["git", "-C", self.project, *args], check=True)

    def submit(self, body, *extra):
        markdown = self.root / "candidate.md"
        markdown.write_text(body)
        return self.cli("researcher", self.project, "submit", "researcher-1", "--markdown", markdown, *extra)

    def test_markdown_proof_report_and_review_survive_restart(self):
        body = "# Parity\n\n## Statement\n\nEven squares are divisible by four.\n\n## Proof\n\nWrite an even integer as twice an integer and expand."
        claim = self.submit(body)
        self.assertEqual(self.submit(body), claim)
        snapshot = self.root / f"{claim}.input.md"
        self.cli("review", self.project, "export", claim, snapshot)
        self.assertIn("Write an even integer", snapshot.read_text())
        review = self.root / f"{claim}.md"
        dependent = "## Statement\n\nFour times a square is even.\n\n## Proof\n\nUse the even square of twice the base."
        self.assertFalse(researcher.usable(self.store.snapshot(), claim))
        review.write_text("# Pass\n\nThe argument covers negative integers.")
        self.cli("review", self.project, "record", claim, review, "--reviewer", "Verifier")
        self.assertTrue(researcher.usable(self.store.snapshot(), claim))
        other = self.submit(dependent, "--dep", claim)
        record = json.loads(self.cli("claim", self.project, other))
        self.assertEqual(record["status"], "informal")
        self.assertEqual(record["deps"], [claim])
        review.write_text("# Gaps\n\nExplain the reduction modulo four.")
        self.cli("review", self.project, "record", claim, review, "--reviewer", "Verifier")
        self.assertFalse(researcher.usable(self.store.snapshot(), other))
        report = self.root / "report.md"
        report.write_text(f"# Report\n\nChecked the [result](claim:{claim}).")
        identifier = self.cli("report", self.project, "--publish", report)
        self.assertEqual(self.cli("report", self.project, "--publish", report), identifier)
        self.assertEqual(self.cli("report", self.project, "--latest"), report.read_text())
        event_files = list((self.project / "events").glob("*.json"))
        self.assertTrue(all("Write an even integer" not in file.read_text() for file in event_files))
        self.assertTrue(all("Checked the" not in file.read_text() for file in event_files))
        node = self.store.snapshot().nodes[claim]
        self.store.artifact("proofs", node["markdown"]).write_text("Edited evidence")
        with self.assertRaisesRegex(ValueError, "Proof Markdown has changed"):
            self.store.snapshot()

    def test_native_guard_counts_messages_and_uses_actual_herdr_status(self):
        def message(peer, target, text):
            return {"tool_name": "SendMessage", "session_id": self.window["sessions"][peer],
                    "tool_input": {"to": native.peer_name(self.store, target), "message": text}}

        with self.assertRaisesRegex(ValueError, "outside the approved"):
            native.guard(self.store, self.window["id"], "main", {**message("main", "verifier", "hi"), "session_id": "wrong"})
        native.guard(self.store, self.window["id"], "main", message("main", "verifier", "Operator: Candidate ready.\nPrivate body"))
        native.guard(self.store, self.window["id"], "verifier", message("verifier", "main", "Operator: sk-fixture-key"))
        with self.assertRaisesRegex(ValueError, "allowance exhausted"):
            native.guard(self.store, self.window["id"], "main", message("main", "verifier", "hi"))
        self.assertEqual([row["text"] for row in native.notices(self.store.snapshot())], ["Candidate ready."])
        actual = [{"agent": "claude", "terminal_title_stripped": native.peer_name(self.store, "main"),
                   "agent_status": "working", "pane_id": "w1:p2"}]
        self.assertEqual(dashboard_model.summary(self.store, self.store.snapshot(), agent_rows=actual)["sessions_working"], ["main"])
        self.assertEqual(dashboard_model.summary(self.store, self.store.snapshot(), agent_rows=[])["sessions_working"], [])
        worktree = researcher.workspace(self.store, "researcher-1")
        (worktree / "CHECKPOINT.md").write_text("Check parity before extending the claim.")
        self.assertEqual(researcher.checkpoint(self.store, self.store.snapshot(), "researcher-1")["text"],
                         "Check parity before extending the claim.")
        path = worktree / "check.py"
        path.write_text("print(3 * 7)\n")
        with patch("rengine.researcher.run_agent_python", return_value={"outcome": "ok"}) as runner:
            researcher.experiment(self.store, "researcher-1", path, seed=7, scope="Multiply", method="exact", own_worktree=True)
            self.assertEqual(runner.call_args.args[0], path.read_text())
            self.assertEqual(runner.call_args.kwargs["seed"], 7)
            with self.assertRaisesRegex(ValueError, "inside its workspace"):
                researcher.experiment(self.store, "researcher-2", path, seed=7, scope="Multiply", method="exact", own_worktree=True)

    def test_main_receives_criterion_and_stop_terminates_only_the_window(self):
        fixture = self.root / "claude"
        fixture.write_text(f"#!{sys.executable}\n"
            "import json, sys, time\n"
            "if sys.argv[1:3] == ['auth', 'status']:\n"
            "    print(json.dumps({'loggedIn': True, 'authMethod': 'claude.ai'}))\n"
            "else:\n"
            "    print(json.dumps(sys.argv[1:]), flush=True)\n"
            "    time.sleep(30)\n")
        fixture.chmod(0o755)
        config = self.project / "project.toml"
        config.write_text('report_language = "Polish"\n' + config.read_text() + '\n[team.writer]\nmodel = "opus"\n')
        window = native.prepare(self.store, "fixture", 10, 2, True, criterion="One reviewed lemma")
        self.assertEqual(window["sessions"], self.window["sessions"])
        env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}"}
        with subprocess.Popen([sys.executable, "-m", "rengine.cli", "lab", self.project, "native-session", "main", window["id"]],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as peer:
            deadline = time.monotonic() + 5
            while not researcher.active(self.store, "main") and peer.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(researcher.active(self.store, "main"))
            self.cli("stop", self.project)
            output, error = peer.communicate(timeout=8)
        argv = json.loads(output)
        self.assertEqual(argv[-2:], ["--", "Begin the approved research window. Stopping criterion: One reviewed lemma"])
        context = argv[argv.index("--append-system-prompt") + 1]
        self.assertIn("Write the user-facing report in Polish", context)
        self.assertIn("The report phase starts at Unix time", context)
        self.assertIn("never through the shell or in /tmp", context)
        self.assertIn(",Agent", argv[argv.index("--tools") + 1])
        agents = json.loads(argv[argv.index("--agents") + 1])
        self.assertEqual(agents[native.WRITER]["model"], "opus")
        self.assertEqual(agents[native.WRITER]["tools"], ["Read", "Glob", "Grep"])
        self.assertIn("never present an unreviewed or Gaps", agents[native.WRITER]["prompt"])
        allow = json.loads(argv[argv.index("--settings") + 1])["permissions"]["allow"]
        self.assertIn(f"Agent({native.WRITER})", allow)
        self.assertNotIn("Agent", native.settings(self.store, "researcher-1", window["id"])["permissions"]["allow"])
        self.assertFalse(researcher.active(self.store, "main"), error)

    def test_the_report_phase_stops_new_research_questions(self):
        self.assertEqual([native.report_reserve(minutes) for minutes in (5, 60, 240)], [180, 900, 1200])
        self.cli("researcher", self.project, "assign", "researcher-1", "Before the report phase.")
        path = self.store.runtime / native.BUDGET
        window = json.loads(path.read_text())
        path.write_text(json.dumps({**window, "report_at": time.time() - 1, "deadline": time.time() + 60}))
        self.assertTrue(native.report_phase(self.store))
        refused = subprocess.run([sys.executable, "-m", "rengine.cli", "researcher", self.project, "assign",
                                  "researcher-1", "A new question."], capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("report phase", refused.stderr)
        self.cli("researcher", self.project, "assign", "verifier", "Review the registered candidate.")


class AssistantStatusTest(unittest.TestCase):
    def test_lab_summary_reports_the_assistant_apart_from_projects(self):
        from rengine import dashboard, herdr
        row = {"agent": "claude", "terminal_title_stripped": native.ASSISTANT, "agent_status": "blocked", "pane_id": "w3:p3"}
        self.assertEqual(herdr.assistant([row]), {"status": "blocked"})
        self.assertEqual(herdr.assistant([{**row, "agent_status": "strange"}]), {"status": "unknown"})
        self.assertIsNone(herdr.assistant([{**row, "terminal_title_stripped": "Main"}]))
        with tempfile.TemporaryDirectory() as folder, patch("rengine.herdr.agents", return_value=[row]):
            self.assertEqual(dashboard.Lab(folder).summary()["assistant"], {"status": "blocked"})
