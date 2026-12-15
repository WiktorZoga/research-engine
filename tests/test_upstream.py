"""Regressions based on Pharos integration tests and active role dispatch."""
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from rengine import literature, matlas
from rengine.store import State
from rengine.tools import execute


class UpstreamTest(unittest.TestCase):
    def test_matlas_upstream_normalization(self):
        payload = [{"title": "T", "theorem": "For every n", "arxiv_id": "2601.00001",
                    "theorem_id": "thm1", "extra": False}, "drop this"]
        with patch("rengine.matlas.fetch", return_value=json.dumps(payload).encode()) as fetch:
            result = matlas.search("  theorem  ", Event())
        self.assertEqual(result["query"], "theorem")
        self.assertEqual(result["count"], 1)
        self.assertEqual(set(result["results"][0]), set(matlas.RESULT_FIELDS))
        self.assertEqual(fetch.call_args.args[0:2], ("leansearch.net", "/thm/search"))

    def test_matlas_empty_failure_and_bad_shape_are_not_absence(self):
        with patch("rengine.matlas.fetch", side_effect=OSError("network unavailable")) as fetch:
            self.assertEqual(matlas.search(" ", Event())["error"], "empty query")
            fetch.assert_not_called()
            self.assertIn("error", matlas.search("lemma", Event()))
        with patch("rengine.matlas.fetch", return_value=b"{}"):
            self.assertIn("JSON list", matlas.search("lemma", Event())["error"])

    def test_theorem_search_requires_explicit_permission(self):
        with patch("rengine.tools.matlas.search") as search:
            answer, effects = execute(State([]), {"matlas": True}, "theorem_search", {"query": "private"}, Event())
            self.assertIn("error", answer)
            self.assertEqual(effects, [])
            search.assert_not_called()

    def test_pdf_extraction_records_format_and_hash(self):
        class FixturePath(Path):
            def is_file(self):
                return True

        def emit(_command, _timeout, _stop, report, **_):
            report(b"Primary source text")
            return "ok"

        with patch("rengine.literature.Path", FixturePath):
            with patch("rengine.literature.fetch", return_value=b"%PDF-1.6\n"), patch(
                    "rengine.literature.command", return_value=["fixture"]), patch(
                    "rengine.literature.capture", side_effect=emit):
                item = literature.article_pdf("2601.00001v2", Event())
        self.assertEqual(item["format"], "pdf")
        self.assertEqual(item["text"], "Primary source text")
        self.assertEqual(len(item["source_sha256"]), 64)
