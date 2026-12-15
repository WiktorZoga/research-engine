import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from rengine import attempts, dashboard_model, native, researcher, retrospective, synthesis
from rengine.store import Store


class LabTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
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
                                text=True, capture_output=True, timeout=60)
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
        self.explain()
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
        with patch("rengine.researcher.run_agent", return_value={"outcome": "ok"}) as runner:
            researcher.experiment(self.store, "researcher-1", path, seed=7, scope="Multiply", method="exact", own_worktree=True)
            self.assertEqual(runner.call_args.args[0], path.read_text())
            self.assertEqual(runner.call_args.kwargs["seed"], 7)
            self.assertEqual(runner.call_args.kwargs["seconds"], 30)
            self.configure("[window]\ncomputation_seconds = 300\n")
            researcher.experiment(self.store, "researcher-1", path, seed=7, scope="Multiply", method="exact", own_worktree=True)
            self.assertEqual(runner.call_args.kwargs["seconds"], 300)
            self.assertIn("timeout of 330000 milliseconds",
                          " ".join(native.launch_argv(self.store, "researcher-1", self.window)))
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
        self.assertEqual(agents["scientific-writer"]["model"], "opus")
        self.assertEqual(agents["scientific-writer"]["tools"], ["Read", "Glob", "Grep"])
        self.assertIn("never present an unreviewed or Gaps", agents["scientific-writer"]["prompt"])
        allow = json.loads(argv[argv.index("--settings") + 1])["permissions"]["allow"]
        self.assertIn("Agent(scientific-writer)", allow)
        self.assertNotIn("Agent", native.settings(self.store, "researcher-1", window["id"])["permissions"]["allow"])
        self.assertFalse(researcher.active(self.store, "main"), error)

    def test_a_session_ends_at_the_deadline_even_without_a_timeout_command(self):
        fixture = self.root / "claude"
        fixture.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n")
        fixture.chmod(0o755)
        window = native.budget(self.store)
        window["deadline"] = time.time() + 2
        with patch("rengine.native.require_subscription"), patch("rengine.native.budget", return_value=window), \
                patch("rengine.native.launch_argv", return_value=[str(fixture)]), \
                patch("rengine.native.shutil.which", return_value=None):
            began = time.monotonic()
            self.assertNotEqual(native.session(self.store, "main", window["id"]), 0)
        self.assertLess(time.monotonic() - began, 9)

    def test_the_report_phase_stops_new_research_questions(self):
        self.assertEqual([native.report_reserve(minutes) for minutes in (5, 60, 240)], [75, 900, 1200])
        self.assertEqual([native.report_reserve(10, 1), native.report_reserve(5, 0), native.report_reserve(5, 9)], [60, 0, 300])
        self.cli("researcher", self.project, "assign", "researcher-1", "Before the report phase.",
                 "--done", "A proof or a counterexample.")
        self.assertTrue(researcher.assignment(self.store.snapshot(), "researcher-1").endswith(
            "Done when: A proof or a counterexample."))
        self.cli("researcher", self.project, "assign", "researcher-1", "No criterion.", success=False)
        path = self.store.runtime / native.BUDGET
        window = json.loads(path.read_text())
        path.write_text(json.dumps({**window, "report_at": time.time() - 1, "deadline": time.time() + 60}))
        self.assertTrue(native.report_phase(self.store))
        refused = subprocess.run([sys.executable, "-m", "rengine.cli", "researcher", self.project, "assign",
                                  "researcher-1", "A new question."], capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("report phase", refused.stderr)
        self.cli("researcher", self.project, "assign", "verifier", "Review the registered candidate.")


    def test_a_session_finds_the_engine_even_when_it_is_not_on_the_path(self):
        (self.root / "rengine").touch()
        with patch("rengine.native.sys.executable", str(self.root / "python")), patch.dict("os.environ", {"PATH": "/usr/bin"}):
            argv = native.client_command("role", "name", "opus", "context")
        self.assertEqual(argv[argv.index("claude") - 1], f"PATH={self.root}:/usr/bin")

    def test_a_session_does_not_inherit_the_claude_session_that_opened_the_window(self):
        with patch.dict("os.environ", {"CLAUDECODE": "1", "CLAUDE_CODE_SIMPLE": "1", "CLAUDE_CONFIG_DIR": "/config"}):
            argv = native.client_command("role", "name", "opus", "context")
        self.assertIn("CLAUDE_CODE_SIMPLE", argv)
        self.assertNotIn("CLAUDE_CONFIG_DIR", argv)

    def explain(self):
        path = self.project / synthesis.explanation_path(self.window["started"])
        path.parent.mkdir(exist_ok=True)
        path.write_text("# Nic nowego\n\n" + "To okno nie przyniosło nowego wyniku. " * 8)

    def attempt(self, outcome="blocked", obstacle="The induction needs a rectangle of width two.", retry="A width-two base case is proved."):
        path = researcher.workspace(self.store, "researcher-1") / "attempt.md"
        path.write_text("\n\n".join(["## Question", "Does parity extend to rectangles?", "## Method", "Induction on the width.",
                                    "## Outcome", outcome, "## Obstacle", obstacle, "## Retry when", retry]))
        return path

    def test_a_question_ends_in_the_record_before_the_next_one_and_is_recalled(self):
        assign = ("researcher", self.project, "assign", "researcher-1")
        self.cli(*assign, "Does parity extend to rectangles?", "--done", "A proof or a counterexample.")
        self.cli(*assign, "Another question.", "--done", "A proof.", success=False)
        with self.assertRaisesRegex(ValueError, "names its obstacle"):
            attempts.record(self.store, "researcher-1", self.attempt(retry="None"))
        with self.assertRaisesRegex(ValueError, "--claim"):
            attempts.record(self.store, "researcher-1", self.attempt("proved"))
        with self.assertRaisesRegex(ValueError, "five sections"):
            attempts.read("## Question\nOnly this")
        self.cli("researcher", self.project, "attempt", "researcher-1", "--markdown", self.attempt())
        self.cli("researcher", self.project, "attempt", "researcher-1", "--markdown", self.attempt())
        self.assertEqual(len(attempts.rows(self.store.snapshot())), 1)
        self.cli(*assign, "Does parity extend to rectangles of width two?", "--done", "A proof.")
        recalled = researcher.feedback(self.store, "researcher-1")["tried_before"]
        self.assertIn("Retry when: A width-two base case is proved.", recalled[0])
        process = retrospective.windows(self.store, self.store.snapshot())[-1]
        self.assertEqual((process["questions"], process["questions_with_an_end"]), (2, 1))

    def test_failures_in_the_notes_are_recalled_and_tex_bars_do_not_split_cells(self):
        (self.project / "knowledge" / "REFUTED.md").write_text(
            "# Refuted\n\n## 1. Routes\n\n| Statement | Why |\n| :-- | --- |\n| Parity of $P(A|K)$ on rectangles | A \\| B at width 3 |\n")
        self.assertEqual(attempts.earlier(self.project), [{"title": "Parity of $P(A|K)$ on rectangles", "section": "1. Routes",
                                                          "details": [["Why", "A \\| B at width 3"]]}])
        self.assertTrue(attempts.related(self.store, self.store.snapshot(), "parity of rectangles"))

    def test_a_window_report_waits_for_the_plain_explanation(self):
        config = self.project / "project.toml"
        config.write_text('explain_language = "Polish"\n' + config.read_text())
        report = self.project / "REPORT.md"
        report.write_text("# Report\n\nNothing new.")
        self.cli("report", self.project, "--publish", report, success=False)
        path = self.project / synthesis.explanation_path(self.window["started"])
        self.assertIn(f"write {synthesis.explanation_path(self.window['started'])} in Polish",
                      " ".join(native.launch_argv(self.store, "main", self.window)))
        self.explain()
        self.cli("report", self.project, "--publish", report)
        self.assertEqual(dashboard_model.window_detail(self.store, self.store.snapshot(), agent_rows=[])["plain"]["title"], "Nic nowego")

    def test_the_operators_guidance_reaches_every_session_and_no_session_edits_it(self):
        (self.project / "GUIDANCE.md").write_text("Try the smallest case first.")
        for peer in ("main", "researcher-1", "verifier"):
            self.assertIn("Try the smallest case first.", " ".join(native.launch_argv(self.store, peer, self.window)))
            self.assertIn("Edit(./GUIDANCE.md)", native.settings(self.store, peer, self.window["id"])["permissions"]["deny"])

    def configure(self, text):
        config = self.project / "project.toml"
        config.write_text(config.read_text() + "\n" + text)

    def test_the_team_table_sets_sessions_models_efforts_and_subagent_allowances(self):
        self.configure('[team]\nresearchers = 3\nverifiers = 2\n[window]\nreport_minutes = 1.5\n'
                       '[team.main]\nmodel = "opus"\neffort = "high"\n[team.researcher]\nmodel = "sonnet"\n'
                       '[team.verifier]\nmodel = "opus"\neffort = "xhigh"\n'
                       '[team.consultant]\nmodel = "fable"\ncalls = 1\n[team.referee]\nmodel = "opus"\n')
        window = native.prepare(self.store, None, 10, 4, False)
        self.assertEqual(window["peers"], ["main", "researcher-1", "researcher-2", "researcher-3", "verifier", "verifier-2"])
        self.assertEqual(window["deadline"] - window["report_at"], 90)
        self.assertEqual(window["effort"], {"main": "high", "verifier": "xhigh", "verifier-2": "xhigh"})
        self.assertEqual(researcher.profile(self.store, "researcher-3")["model"], "sonnet")
        self.assertEqual(researcher.profile(self.store, "verifier-2")["model"], "opus")
        self.assertEqual(native.label("verifier-2"), "Verifier 2")
        self.assertEqual(window["agents"], {"consultant": {"caller": "main", "calls": 1},
                                            "referee": {"caller": "verifier", "calls": 6}})
        self.assertIn("Agent(referee)", native.settings(self.store, "verifier-2", window["id"])["permissions"]["allow"])
        self.assertIn("rengine researcher . submit researcher-3 --markdown *",
                      " ".join(native.settings(self.store, "researcher-3", window["id"])["permissions"]["allow"]))
        self.assertIn("experiment verifier-2 --own-worktree", native.role_text(self.store, "verifier-2"))

        def call(peer, kind):
            native.guard(self.store, window["id"], peer, {"tool_name": "Agent", "session_id": window["sessions"][peer],
                                                         "tool_input": {"subagent_type": kind, "prompt": "Read PROBLEM.md"}})
        call("main", "consultant")
        with self.assertRaisesRegex(ValueError, "allowance for this window is used up"):
            call("main", "consultant")
        for peer, kind in (("researcher-1", "consultant"), ("main", "referee"), ("main", "general-purpose"),
                           ("verifier", "Explore")):
            with self.assertRaisesRegex(ValueError, "only the subagents configured"):
                call(peer, kind)
        call("verifier-2", "referee")
        native.guard(self.store, window["id"], "main", {
            "tool_name": "SendMessage", "session_id": window["sessions"]["main"],
            "tool_input": {"to": native.peer_name(self.store, "verifier-2"), "message": "Review it."}})
        path = self.store.runtime / native.BUDGET
        path.write_text(json.dumps({**json.loads(path.read_text()), "deadline": time.time() - 1}))
        with self.assertRaisesRegex(ValueError, "window has ended"):
            call("verifier", "referee")

    def test_a_window_needs_a_model_for_every_role(self):
        self.configure('[team.main]\nmodel = "opus"\n')
        with self.assertRaisesRegex(ValueError, r"\[team.researcher\] model"):
            native.prepare(self.store, None, 10, 4, False)
        self.configure('[team.wrtier]\nmodel = "opus"\n')
        with self.assertRaisesRegex(ValueError, r"\[team\] takes"):
            native.prepare(self.store, "sonnet", 10, 4, False)

    def test_a_report_window_opens_main_alone_in_the_report_phase(self):
        self.configure('report_exemplar = "CONTEXT.md"\n[team.writer]\nmodel = "opus"\ncalls = 1\n')
        window = native.prepare(self.store, "fixture", 5, 0, False, report="A synthesis of the record.")
        self.assertEqual(window["peers"], ["main"])
        self.assertEqual(window["agents"], {"scientific-writer": {"caller": "main", "calls": 1}})
        self.assertTrue(native.report_phase(self.store))
        self.cli("researcher", self.project, "assign", "researcher-1", "A question.", "--done", "A proof.", success=False)
        prompt = native.subagents(self.store, "main")["scientific-writer"]["prompt"]
        self.assertIn("report exemplar is CONTEXT.md", prompt)
        self.assertIn("synthesis", prompt)

    def test_the_lab_shows_no_running_window_after_its_deadline(self):
        rows = [{"agent": "claude", "terminal_title_stripped": native.peer_name(self.store, "main"),
                 "agent_status": "idle", "pane_id": "w1:p2"}]
        summary = lambda: dashboard_model.summary(self.store, self.store.snapshot(), agent_rows=rows)
        self.assertEqual(summary()["campaign"]["state"], "running")
        path = self.store.runtime / native.BUDGET
        path.write_text(json.dumps({**json.loads(path.read_text()), "deadline": time.time() - 1}))
        self.assertEqual(summary()["campaign"]["state"], "idle")
        self.assertEqual(summary()["sessions_working"], [])
        path.write_text(json.dumps({**json.loads(path.read_text()), "stopped": True}))
        self.assertEqual(summary()["campaign"]["state"], "idle")
        path.write_text(json.dumps({**json.loads(path.read_text()), "deadline": time.time() + 60}))
        self.assertEqual(summary()["campaign"]["state"], "stopped")

    def test_trust_given_above_a_repository_does_not_reach_into_it(self):
        from rengine import trust
        config = self.root / "claude-config"
        config.mkdir()
        worktree = self.project / "runtime" / "researchers" / "verifier-3" / "worktree"
        self.git("worktree", "add", "-q", "--detach", worktree, "HEAD")
        (self.root / "plain").mkdir()
        answers = lambda *folders: (config / ".claude.json").write_text(json.dumps(
            {"projects": {str(folder): {"hasTrustDialogAccepted": True} for folder in folders}}))
        with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(config)}):
            self.assertFalse(trust.recorded(self.project))
            answers(self.root)
            self.assertTrue(trust.recorded(self.root / "plain"))
            self.assertFalse(trust.recorded(self.project))
            self.assertFalse(trust.recorded(worktree))
            answers(self.project)
            self.assertTrue(trust.recorded(self.project))
            self.assertTrue(trust.recorded(worktree))
            self.assertEqual(trust.repository(worktree), self.project.resolve())

    def test_a_window_is_refused_at_the_trust_dialog_before_its_clock_starts(self):
        fixture = Path(__file__).parent / "fixtures" / "claude_trust_dialog.py"
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        (bin_dir / "claude").symlink_to(fixture)
        state, keys = self.root / "accepted", self.root / "keys"
        before = (self.store.runtime / native.BUDGET).read_text()
        with patch.dict(os.environ, {"PATH": f"{bin_dir}:{os.environ['PATH']}", "TRUST_FIXTURE_STATE": str(state),
                                     "TRUST_FIXTURE_KEYS": str(keys)}):
            refused = subprocess.run([sys.executable, "-m", "rengine.cli", "open", "--root", self.root, "--project", self.project,
                                      "--minutes", "5", "--messages", "4", "--criterion", "c", "--no-attach"],
                                     text=True, capture_output=True, timeout=60)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn(f"rengine trust {self.project}", refused.stdout + refused.stderr)
            self.assertEqual((self.store.runtime / native.BUDGET).read_text(), before)
            self.assertFalse(keys.exists())
            self.assertIn('"asks"', self.cli("trust", self.project, "--check"))
            self.assertIn('"accepted"', self.cli("trust", self.project))
            self.assertEqual(keys.read_bytes(), b"\x1b[B\r")
            self.assertIn('"trusted"', self.cli("trust", self.project, "--check"))
            self.cli("trust", self.root, success=False)

    def test_a_report_published_after_the_window_starts_its_own_report_unless_it_revises_one(self):
        report = self.root / "report.md"
        report.write_text("# Research report\n\nNothing was proved.")
        self.explain()
        first = self.cli("report", self.project, "--publish", report)
        path = self.store.runtime / native.BUDGET
        path.write_text(json.dumps({**json.loads(path.read_text()), "stopped": True}))
        report.write_text("# Research report\n\nNothing was proved, and nothing was refuted.")
        later = self.cli("report", self.project, "--publish", report)
        report.write_text("# Research report\n\nNothing was proved; one approach was refuted.")
        revision = self.cli("report", self.project, "--publish", report, "--revises", first)
        self.cli("report", self.project, "--publish", report, "--revises", "f" * 64, success=False)
        from rengine import knowledge
        rows = {row["id"]: row for row in knowledge.notebook(self.store.snapshot())["reports"]}
        self.assertEqual(rows[first]["window"]["from"], self.window["started"])
        self.assertNotEqual(rows[later]["window"]["from"], self.window["started"])
        self.assertEqual(rows[revision]["revises"], first)


class AssistantStatusTest(unittest.TestCase):
    def test_lab_summary_reports_the_assistant_apart_from_projects(self):
        from rengine import dashboard, herdr
        row = {"agent": "claude", "terminal_title_stripped": native.ASSISTANT, "agent_status": "blocked", "pane_id": "w3:p3"}
        self.assertEqual(herdr.assistant([row]), {"status": "blocked"})
        self.assertEqual(herdr.assistant([{**row, "agent_status": "strange"}]), {"status": "unknown"})
        self.assertIsNone(herdr.assistant([{**row, "terminal_title_stripped": "Main"}]))
        with tempfile.TemporaryDirectory() as folder, patch("rengine.herdr.agents", return_value=[row]):
            self.assertEqual(dashboard.Lab(folder).summary()["assistant"], {"status": "blocked"})
