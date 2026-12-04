import contextlib
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from rengine import cli, knowledge, literature, native, openalex
from rengine.store import Store


SOURCE = "2601.01234v2"
QUOTE = "Every finite irreducible Markov chain has finite expected hitting times."
ASSUMPTION = "The chain is finite and irreducible."


class KnowledgeTest(unittest.TestCase):
    def test_worktree_can_reopen_apply_and_report_a_source_after_restart(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "lab"
            problem = root / "problem.md"
            problem.write_text("Prove finite expected entrance into a fixed class of a finite chain.")

            def invoke(*args):
                output = StringIO()
                with contextlib.redirect_stdout(output):
                    code = cli.main([str(arg) for arg in args])
                self.assertIn(code, (0, None))
                return output.getvalue().strip()

            invoke("new", project, problem)
            with (project / "project.toml").open("a") as out:
                out.write('\n[tools]\nmax_calls = 6\nliterature = true\nmatlas = true\n'
                          'openalex = true\npublic_queries = ["finite irreducible chain hitting time"]\n')
            subprocess.run(["git", "-C", project, "add", "."], check=True)
            subprocess.run(["git", "-C", project, "-c", "user.name=Fixture", "-c",
                            "user.email=fixture@example.invalid", "commit", "-qm", "Start"], check=True)
            native.prepare(Store(project), "fixture", 10, 4, False)
            with patch("rengine.tools.literature.search") as search, contextlib.redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit):
                    invoke("knowledge", project, "discover", "arxiv", "PRIVATE: unrelated project", "--public")
                search.assert_not_called()
            with patch("rengine.tools.matlas.search",
                       return_value={"results": [{"arxiv_id": SOURCE, "theorem_id": "Theorem 4"}]}):
                result = json.loads(invoke("knowledge", project, "discover", "matlas",
                                           "finite irreducible chain hitting time", "--public", "--researcher", "researcher-1"))
                self.assertEqual(result["results"][0]["arxiv_id"], SOURCE)
            material = {"id": SOURCE, "format": "pdf", "url": f"https://arxiv.org/pdf/{SOURCE}",
                        "source_sha256": "a" * 64, "text": f"Abstract\fTheorem 4. {QUOTE}\f", "truncated": False}
            article_args = ("knowledge", project, "article", SOURCE, "--format", "pdf", "--page", 2)
            with patch("rengine.tools.literature.article_pdf", return_value=material) as download:
                self.assertIn(QUOTE, invoke(*article_args, "--public", "--researcher", "researcher-1"))
                self.assertIn(QUOTE, invoke(*article_args))
                download.assert_called_once()

            def save(kind, **fields):
                filename = root / "record.json"
                filename.write_text(json.dumps({"kind": kind, **fields}))
                return invoke("knowledge", project, "save", filename, "--researcher", "researcher-1")

            locator = {"label": "Theorem 4", "page": 2, "quote": QUOTE}
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(StringIO()):
                save("result", source=SOURCE, location={**locator, "page": 1},
                     statement=QUOTE, assumptions=[ASSUMPTION])
            theorem = save("result", source=SOURCE, location=locator,
                           statement=QUOTE, assumptions=[ASSUMPTION])
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(StringIO()):
                save("application", basis=theorem, gap="Finite hitting time", outcome="used",
                     body="Try the theorem.", hypotheses=[])
            rejected = save("application", basis=theorem, gap="Finite hitting time", outcome="rejected",
                            body="A non-target closed class falsifies the proposed reduction.",
                            hypotheses=[{"assumption": ASSUMPTION, "justification": "Irreducibility fails."}])
            application = save("application", basis=theorem, gap="Finite hitting time", outcome="used",
                               body="Restrict the chain to the finite irreducible class containing the target.",
                               hypotheses=[{"assumption": ASSUMPTION, "justification": "The class is finite and closed, "
                                            "and communication gives irreducibility on the restriction."}])
            context = json.loads(invoke("knowledge", project, "context", "finite hitting time", "--researcher", "researcher-1"))
            self.assertIn(theorem, {row["id"] for row in context["linked_results"]})
            self.assertIn(rejected, {row["id"] for row in context["relevant"]})
            with self.assertRaises(ValueError):
                knowledge.proof_references(Store(project).snapshot(), [rejected])
            proof = root / "proof.md"
            proof.write_text("## Statement\n\nThe expected hitting time within the class is finite.\n\n"
                             "## Proof\n\nTake the closed irreducible class containing the target. "
                             "The restriction is a finite irreducible chain, so the cited theorem applies.")
            claim = invoke("researcher", project, "submit", "researcher-1", "--markdown", proof, "--application", application)
            record = json.loads(invoke("claim", project, claim))
            self.assertEqual(record["status"], "informal")
            self.assertEqual(record["references"][0]["location"]["source_sha256"], "a" * 64)
            self.assertEqual(json.loads(invoke("knowledge", project, "library"))["literature"]["sources"][0]["results"][0]["id"],
                             theorem)

    def test_arxiv_backoff_is_shared_between_metadata_and_article_hosts(self):
        with TemporaryDirectory() as directory, patch("rengine.literature.rate_directory",
                                                       return_value=Path(directory)):
            reply = Mock(status=429)
            reply.getheader.return_value = "120"
            with patch("rengine.literature.http.client.HTTPSConnection") as https:
                https.return_value.getresponse.return_value = reply
                with self.assertRaisesRegex(literature.Unavailable, "HTTP 429"):
                    literature.search("id:math/0608594", Event())
                path = https.return_value.request.call_args.args[1]
                self.assertIn("id_list=math%2F0608594", path)
                with self.assertRaisesRegex(literature.Unavailable, "requested a pause"):
                    literature.fetch("arxiv.org", "/pdf/math/0608594v1", 500, Event())
                https.assert_called_once()

    def test_openalex_follows_citations_by_public_id_only(self):
        work = {"id": "https://openalex.org/W123", "display_name": "A public paper",
                "referenced_works": ["https://openalex.org/W321", "https://example.invalid/W555"]}
        related = {"id": "https://openalex.org/W321", "display_name": "An earlier proof"}
        with patch("rengine.openalex.fetch", side_effect=[json.dumps(work).encode(),
                json.dumps({"results": [related]}).encode()]) as fetch:
            with self.assertRaisesRegex(ValueError, "Expected an OpenAlex ID"):
                openalex.citations("https://example.invalid/report", "references", Event())
            self.assertEqual(openalex.citations("W123", "references", Event())["citations"][0]["id"], "W321")
            self.assertEqual(fetch.call_count, 2)
            self.assertIn("filter=openalex_id%3AW321", fetch.call_args.args[1])
