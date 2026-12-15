from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rengine import dashboard_model
from rengine.dashboard import handler_for
from rengine.project import create
from rengine.store import Store, digest

@contextmanager
def serving(store, assets):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(store, assets))
    with server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


def status_of(url):
    try:
        with urlopen(url, timeout=5):
            return 200
    except HTTPError as error:
        error.close()
        return error.code


class DashboardTest(unittest.TestCase):
    def test_reads_real_journal_and_rejects_foreign_hosts_and_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "demo"
            create(project, "Fixture")
            store = Store(project)
            with serving(store, project) as url:
                self.assertEqual(get(url + "/api/lab")["claims"], [])
                with urlopen(url, timeout=5) as response:
                    self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
                    self.assertNotIn(b"cdn.jsdelivr.net", response.read())
                for request, status in (
                    (Request(url, headers={"Host": "foreign.example"}), 403),
                    (Request(url + "/api/lab", method="POST"), 501),
                    (Request(url + "/api/lab", method="PUT"), 501),
                ):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(request, timeout=5)
                    error.exception.close()
                    self.assertEqual(error.exception.code, status)

    def test_static_files_are_whitelisted(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "demo"
            create(project, "Fixture")
            with serving(Store(project), project) as url:
                for path in ("/static/app.js", "/static/views.js", "/static/ui.js", "/static/lab.js",
                             "/static/reader.js", "/static/team.js", "/static/graph.js", "/static/standing.js", "/static/style.css"):
                    self.assertEqual(status_of(url + path), 200, path)
                for path in ("/static/../dashboard.py", "/static/%2e%2e/dashboard.py", "/static/index.html",
                             "/static/missing.js", "/vendor/type/../../etc/passwd", "/api/claim/zz",
                             "/api/paper/..%2Fsecret", "/api/experiment/99"):
                    self.assertEqual(status_of(url + path), 404, path)

    def test_lab_folder_scopes_project_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            create(root / "alpha", "Alpha")
            create(root / "beta", "Beta")
            (root / "alpha/knowledge/LITERATURE.md").write_text("# Sources\n")
            (root / "alpha/knowledge/private.md").symlink_to(root / "beta/PROBLEM.md")
            with serving(root, root) as url:
                self.assertEqual([item["slug"] for item in get(url + "/api/projects")["projects"]], ["alpha", "beta"])
                self.assertEqual(get(url + "/api/p/alpha/library")["notes"],
                                 [{"name": "LITERATURE.md", "title": "Sources", "summary": "", "shelf": "literature"}])
                self.assertEqual(get(url + "/api/p/beta/library")["notes"], [])
                self.assertEqual(get(url + "/api/p/alpha/note/LITERATURE.md")["body"], "# Sources\n")
                for path in ("private.md", "../PROBLEM.md", "nested%2fprobe.md"):
                    self.assertEqual(status_of(url + "/api/p/alpha/note/" + path), 404)

    def test_reports_reach_figures_evidence_and_code_but_nothing_else(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "alpha"
            create(project, "Alpha")
            (project / "figures").mkdir()
            (project / "figures" / "gap.png").write_bytes(b"\x89PNG\r\n")
            (project / "evidence").mkdir()
            (project / "evidence" / "PROOF.md").write_text("# Proof\n")
            (project / "experiments" / "exact").mkdir(parents=True)
            (project / "experiments" / "exact" / "count.py").write_text("print(1)\n")
            (project / "evidence" / "page.html").write_text("<script></script>")
            (project / "evidence" / "link.md").symlink_to(project / "project.toml")
            (root / "secret.md").write_text("outside")
            with serving(root, root) as url:
                with urlopen(url + "/api/p/alpha/file/figures/gap.png") as response:
                    self.assertEqual(response.headers["Content-Type"], "image/png")
                with urlopen(url + "/api/p/alpha/file/evidence/PROOF.md") as response:
                    self.assertEqual(response.headers["Content-Type"], "text/plain; charset=utf-8")
                    self.assertEqual(response.read(), b"# Proof\n")
                self.assertEqual(status_of(url + "/api/file/experiments/exact/count.py"), 200)
                for path in ("evidence/page.html", "evidence/link.md", "project.toml", "evidence/../project.toml",
                             "evidence/%2e%2e/%2e%2e/secret.md", "figures/missing.png", "journal/x.md"):
                    self.assertEqual(status_of(url + f"/api/p/alpha/file/{path}"), 404, path)

    def test_single_project_is_a_lab_of_one(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "solo"
            create(project, "Solo")
            with serving(project, project) as url:
                lab = get(url + "/api/projects")
                self.assertTrue(lab["single"])
                self.assertEqual([item["slug"] for item in lab["projects"]], ["solo"])
                self.assertEqual(get(url + "/api/p/solo/lab")["project"]["name"], get(url + "/api/lab")["project"]["name"])

    def test_older_journal_keeps_proof_and_review_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "old"
            create(project, "A previously checked proof")
            store = Store(project)
            content = {"statement": "Even squares are divisible by four", "proof": "Expand the even square.", "deps": []}
            key = digest(content)
            store.commit(lambda _: {"kind": "result", "at": 100, "status": "ok", "job": "legacy",
                "effects": [{"kind": "claim", "node": {"id": key, "content": content, "family": "author"}},
                            {"kind": "verifier", "target": key, "passed": True, "family": "reviewer",
                             "review": {"verdict": "pass", "errors": [], "gaps": []}}]})
            store.commit(lambda _: {"kind": "recheck", "target": key, "reason": "Read again"})
            state = store.snapshot()
            self.assertTrue(dashboard_model.history(state)["events"][0]["approximate"])
            with serving(store, project) as url:
                claim = get(f"{url}/api/claim/{key}")
                self.assertEqual(claim["proof"], content["proof"])
                self.assertEqual(claim["status"], "agent_verified")


class ResultFilterTest(unittest.TestCase):
    def test_explanations_belong_to_the_project_or_one_exact_result(self):
        import subprocess
        import sys
        from rengine.dashboard_model import explanation
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-m", "tests.browser.fixture", directory], check=True,
                           cwd=Path(__file__).resolve().parents[1])
            root = Path(directory).resolve() / "parity"
            store = Store(root)
            self.assertIsNone(explanation(store, "overview"))
            claim = next(iter(store.snapshot().nodes))
            (root / "explain").mkdir(exist_ok=True)
            (root / "explain" / f"{claim}.md").write_text("# Even squares\n\nFour divides them.\n\nWhy: factor it.\n")
            (root / "explain" / f"{claim[:8]}.md").write_text("# A prefix names no exact version\n")
            row = dashboard_model.lab(store, store.snapshot(), agent_rows=[])["claims"][0]
            self.assertEqual(row["plain"], {"title": "Even squares", "summary": "Four divides them."})
            self.assertEqual(explanation(store, claim)["body"], "Four divides them.\n\nWhy: factor it.")

    def test_claims_carry_latest_verdict_and_window(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-m", "tests.browser.fixture", directory], check=True,
                           cwd=Path(__file__).resolve().parents[1])
            store = Store(Path(directory) / "parity")
            lab = dashboard_model.lab(store, store.snapshot(), agent_rows=[])
            [claim] = lab["claims"]
            self.assertEqual((claim["verdict"], claim["reviewers"], claim["window"]), ("pass", {"Verifier": "pass"}, 1))
            [window] = lab["windows"]
            self.assertEqual(window["number"], 1)
            self.assertEqual(window["results"], 1)
            self.assertEqual(window["verdicts"], {"pass": 1, "gaps": 0, "fail": 0, "none": 0})

    def test_a_window_shows_each_agent_and_what_needs_attention(self):
        import subprocess
        import sys
        from rengine import native, researcher
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-m", "tests.browser.fixture", directory], check=True,
                           cwd=Path(__file__).resolve().parents[1])
            store = Store(Path(directory) / "parity")
            budget = native.budget(store)
            rows = [{"agent": "claude", "terminal_title_stripped": native.peer_name(store, peer),
                     "agent_status": status, "pane_id": "w1:p1"}
                    for peer, status in (("main", "blocked"), ("researcher-1", "working"))]

            def read(number=None, after=60):
                state = store.snapshot()
                return dashboard_model.activity.window_detail(
                    store, state, dashboard_model.Journal(state), dashboard_model.knowledge.notebook(state)["reports"],
                    number, agents=rows, herdr_session="research-lab", now=budget["started"] + after)
            data = read()
            self.assertTrue(data["window"]["open"])
            agents = {row["name"]: row for row in data["agents"]}
            self.assertEqual(list(agents), ["main", "researcher-1", "researcher-2", "verifier"])
            self.assertEqual(agents["researcher-1"]["counts"]["results"], 1)
            self.assertEqual(agents["researcher-1"]["task"]["text"], "Check the even square identity.")
            self.assertEqual(agents["verifier"]["last"]["verdict"], "pass")
            self.assertEqual(data["attention"], [{"kind": "blocked", "agent": "main"}])
            self.assertEqual(data["waiting"], [])
            self.assertIsNone(read(9))

            # Quiet for longer than the limit, with most messages used.
            path = store.runtime / native.BUDGET
            path.write_text(json.dumps({**budget, "deadline": budget["started"] + 7200,
                                        "calls": [{"peer": "main", "at": budget["started"]}] * 4}))
            kinds = [row["kind"] for row in read(after=3600)["attention"]]
            self.assertEqual(kinds, ["blocked", "quiet", "messages"])

            # Another machine has the journal but neither the budget nor the sessions.
            path.unlink()
            elsewhere = read()
            self.assertEqual((elsewhere["window"]["open"], elsewhere["messages"]), (False, None))
            self.assertEqual({row["name"] for row in elsewhere["agents"]}, {"main", "researcher-1", "verifier"})

    def test_a_window_without_a_report_is_listed_and_flagged(self):
        spans = dashboard_model.activity.windows(None, [], {"started": 10, "deadline": 70}, now=100)
        self.assertEqual(spans, [{"from": 10, "to": 70, "reported": False, "open": False, "number": 1}])
        flags = dashboard_model.activity.attention(spans[0], [], ["claim"], {}, None, 100)
        self.assertEqual(flags, [{"kind": "report"}, {"kind": "reviews", "count": 1}])

    def test_overlapping_report_windows_merge(self):
        state = type("State", (), {})()
        reports = [{"window": {"from": 10, "to": 50}}, {"window": {"from": 10, "to": 70}},
                   {"window": {"from": 60, "to": 90}}, {"window": {"from": 200, "to": 260}},
                   {"window": {"from": 300, "to": 300}}, {"window": None}]
        original = dashboard_model.knowledge.notebook
        dashboard_model.knowledge.notebook = lambda _: {"reports": reports}
        try:
            spans = dashboard_model.windows(state)
        finally:
            dashboard_model.knowledge.notebook = original
        self.assertEqual(spans, [
            {"from": 10, "to": 90, "reported": True, "open": False, "number": 1},
            {"from": 200, "to": 260, "reported": True, "open": False, "number": 2}])
        self.assertEqual(dashboard_model.activity.window_of(spans, 230), 2)
        self.assertIsNone(dashboard_model.activity.window_of(spans, 150))
