"""The second-family reviewer, driven by fixture executables instead of a model."""
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

from rengine import crossreview, native, researcher, supervised
from rengine.dashboard_model import lab
from rengine.project import create, team
from rengine.store import Store

AGENT = textwrap.dedent('''
    import pathlib, sys
    prompt = sys.stdin.read()
    packets = list(pathlib.Path.cwd().glob("*.input.md"))
    assert "# Pass" in prompt and packets[0].name in prompt and "CLAIM" not in prompt
    assert len(packets) == 1 and "## Candidate" in packets[0].read_text()
    reply = pathlib.Path(__file__).with_name("reply.txt").read_text()
    pathlib.Path(sys.argv[1]).write_text(reply)
''')


class CrossReviewTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.project = root / "parity"
        create(self.project, "# Parity\n\nProve a fact about even squares.")
        subprocess.run(["git", "-C", self.project, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.project, "add", "."], check=True)
        subprocess.run(["git", "-C", self.project, "-c", "user.name=Fixture", "-c",
                        "user.email=test@example.invalid", "commit", "-qm", "Define the problem"], check=True)
        self.agent = root / "agent" / "agent.py"
        self.agent.parent.mkdir()
        self.agent.write_text(AGENT)
        self.reply("Reading the packet.\n# Gaps\n\nStep 2 assumes $k$ is an integer without saying so.\n")
        self.configure()
        self.store = Store(self.project)
        native.prepare(self.store, "fixture", 10, 4, False)
        worktree = researcher.workspace(self.store, "researcher-1")
        proof = worktree / "Proof.md"
        proof.write_text("## Statement\n\nThe square of an even integer is a multiple of four.\n\n"
                         "## Proof\n\nWrite $n=2k$. Then $n^2=4k^2$.")
        self.claim = researcher.submit(self.store, "researcher-1", proof, [], [])
        verdict = worktree / f"{self.claim}.md"
        verdict.write_text("# Pass\n\nChecked the factorization.")
        supervised.record(self.store, self.claim, verdict, "Verifier")

    def reply(self, text):
        self.agent.with_name("reply.txt").write_text(text)

    def configure(self, calls=2):
        with (self.project / "project.toml").open("a") as config:
            config.write(f'\n[team.cross_reviewer]\nname = "Codex"\ncalls = {calls}\n'
                         f'command = ["{sys.executable}", "{self.agent}", "{{output}}"]\n')

    def test_the_packet_holds_cited_results_and_scripts_but_not_the_verifiers_runs(self):
        def run(researcher, name, source):
            self.store.commit(lambda _: {"kind": "memory", "category": "experiment", "goal": "main", "at": 1,
                                         "researcher": researcher, "text": "squares", "experiment": {
                                             "script": name, "source": source, "stdout": "ok", "seed": 0,
                                             "outcome": "ok"}})
        run("researcher-1", "squares.py", "print('author')")
        run("verifier", "squares.py", "print('verifier')")
        proof = researcher.workspace(self.store, "researcher-1") / "Cites.md"
        proof.write_text("## Statement\n\nSixteen is a multiple of four.\n\n## Proof\n\n"
                         f"Sixteen is the square of the even integer four, so by {self.claim[:8]} it is a "
                         "multiple of four. Checked by `squares.py` and `lost.py`.")
        claim = researcher.submit(self.store, "researcher-1", proof, [], [])
        packet = self.project.parent / f"{claim}.input.md"
        supervised.export(self.store, claim, packet)
        text = packet.read_text()
        self.assertIn(f"Cited, not declared as a dependency: {self.claim}", text)
        self.assertIn("print('author')", text)
        self.assertNotIn("print('verifier')", text)
        self.assertTrue(text.rstrip().endswith("## Named but not in this packet\n\n- lost.py"))

    def test_records_its_verdict_next_to_the_verifier(self):
        result = crossreview.run(self.store, self.claim)
        self.assertEqual(result, {"claim": self.claim, "reviewer": "Codex", "verdict": "gaps"})
        state = self.store.snapshot()
        self.assertEqual(supervised.latest_by_reviewer(state, self.claim), {"Verifier": "pass", "Codex": "gaps"})
        self.assertFalse(supervised.has_current_pass(state, self.claim))
        [row] = lab(self.store, state, agent_rows=[])["claims"]
        self.assertEqual((row["verdict"], row["reviewers"]), ("gaps", {"Verifier": "pass", "Codex": "gaps"}))
        [notes] = [item for item in supervised.reviews(state, self.claim) if item["reviewer"] == "Codex"]
        self.assertTrue(notes["text"].startswith("Step 2 assumes"))

    def test_agreement_is_cross_checked_and_calls_are_capped(self):
        self.reply("# Pass\n\nEvery step checked.\n")
        crossreview.run(self.store, self.claim)
        self.assertTrue(supervised.has_current_pass(self.store.snapshot(), self.claim))
        self.reply("# Pass\n\nChecked again.\n")
        crossreview.run(self.store, self.claim)
        with self.assertRaisesRegex(ValueError, "used its 2 cross reviews"):
            crossreview.run(self.store, self.claim)

    def test_outside_a_window_only_the_owner_runs_it(self):
        native.stop(self.store)
        with self.assertRaisesRegex(ValueError, "No window is open"):
            crossreview.run(self.store, self.claim)
        self.assertEqual(crossreview.run(self.store, self.claim, outside_window=True)["verdict"], "gaps")

    def test_a_reply_without_a_verdict_records_nothing(self):
        self.reply("I could not decide.\n")
        with self.assertRaisesRegex(ValueError, "no # Pass"):
            crossreview.run(self.store, self.claim)
        self.assertEqual(list(supervised.latest_by_reviewer(self.store.snapshot(), self.claim)), ["Verifier"])

    def test_a_failing_or_missing_agent_records_nothing(self):
        def fail(*args, **kwargs):
            return subprocess.CompletedProcess(args, 3, "", "not logged in")
        with self.assertRaisesRegex(ValueError, "exit code 3: not logged in"):
            crossreview.run(self.store, self.claim, runner=fail)

        def missing(*args, **kwargs):
            raise FileNotFoundError(2, "No such file", "codex")
        with self.assertRaisesRegex(ValueError, "codex is not installed"):
            crossreview.run(self.store, self.claim, runner=missing)
        self.assertEqual(list(supervised.latest_by_reviewer(self.store.snapshot(), self.claim)), ["Verifier"])

    def test_attempts_that_fail_count_against_the_allowance(self):
        started = []

        def slow(*args, **kwargs):
            started.append(args)
            raise subprocess.TimeoutExpired("codex", 1)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "did not answer"):
                crossreview.run(self.store, self.claim, runner=slow)
        with self.assertRaisesRegex(ValueError, "used its 2 cross reviews"):
            crossreview.run(self.store, self.claim, runner=slow)
        self.assertEqual(len(started), 2)

    def test_main_may_ask_but_not_outside_the_window(self):
        rules = native.settings(self.store, "main", "w")["permissions"]
        self.assertTrue(any(" cross *" in rule for rule in rules["allow"]))
        self.assertTrue(any("--outside-window" in rule for rule in rules["deny"]))
        verifier = native.settings(self.store, "verifier", "w")["permissions"]
        self.assertFalse(any(" cross " in rule for rule in verifier["allow"]))


class ConfigurationTest(unittest.TestCase):
    def check(self, entry):
        return team({"team": {"cross_reviewer": entry}})["cross_reviewer"]

    def test_defaults_and_rejections(self):
        self.assertEqual(self.check({"name": "Codex", "command": ["codex", "exec", "-"]}),
                         {"name": "Codex", "command": ["codex", "exec", "-"], "calls": 6, "timeout_minutes": 20})
        for entry in ({"name": "Verifier", "command": ["codex"]},
                      {"name": "Codex", "command": "codex exec"},
                      {"name": "Codex", "command": ["codex", "-o", "x{output}"]},
                      {"name": "Codex", "command": ["{output}"]},
                      {"name": "Codex"},
                      {"name": "Codex", "command": ["codex"], "model": "gpt"}):
            with self.assertRaises(ValueError):
                self.check(entry)


if __name__ == "__main__":
    unittest.main()
