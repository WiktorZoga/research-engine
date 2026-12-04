import hashlib
import sys
import time
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from rengine.cli import main
from rengine.project import create
from rengine.store import Store, digest, encode
from rengine.verify import accept, lean_check, request

from rengine.lean_kit import install as install_lean_kit


class VerificationTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "project"
        create(self.project, "Toy")
        self.store = Store(self.project)
        content = {"statement": "For each natural number n, 0 + n = n.",
                   "proof": "Apply the defining equation of addition.", "deps": []}
        self.target = digest(content)
        self.store.commit(lambda _: {"kind": "claim", "node": {"id": self.target,
                                      "content": content, "family": "human"}})

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.DEVNULL, text=True).strip()

    def commit(self, *files):
        self.git("add", *files)
        self.git("-c", "user.name=Test Owner", "-c", "user.email=owner@example.invalid",
                 "commit", "-qm", "test fixture")
        return self.git("rev-parse", "HEAD")

    def test_interrupted_publish(self):
        before = self.store.snapshot().events
        marker = self.root / "staged"
        code = """
from pathlib import Path
import sys
import time
from unittest.mock import patch
from rengine.store import Store

def wait_before_publish(*args):
    Path(sys.argv[2]).touch()
    time.sleep(20)

with patch("rengine.store.os.replace", side_effect=wait_before_publish):
    Store(sys.argv[1]).commit(lambda _: {"kind": "memory", "goal": "toy", "text": "partial"})
"""
        with subprocess.Popen([sys.executable, "-c", code, self.project, marker]) as child:
            try:
                deadline = time.monotonic() + 5
                while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(marker.exists())
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
        self.assertEqual(self.store.snapshot().events, before)
        self.store.commit(lambda _: {"kind": "memory", "goal": "toy", "text": "recovered"})
        self.assertEqual(self.store.snapshot().memory[-1]["text"], "recovered")

    @unittest.skipUnless(shutil.which("openssl") and shutil.which("git"), "OpenSSL and Git required")
    def test_certificate_import_and_forgery(self):
        self.git("init", "-q")
        (self.root / "Solution.lean").write_text("-- synthetic solution fixture\n")
        solution_commit = self.commit("Solution.lean")
        req = request(self.root, "fixture", solution_commit, "Solution.lean")
        local_request = self.root / "request.json"
        local_request.write_bytes(encode(req))
        private = self.root / "private.pem"
        public = self.root / "owner.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                        "ec_paramgen_curve:prime256v1", "-out", private], check=True)
        subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
        spec_sha = "a" * 64
        valid = {"format": 2, "verdict": "PROVED", "reason": "COMPARATOR_ACCEPTED",
                 "platform": "Linux", "architecture": "aarch64", "mode": "sandboxed-comparator",
                 "solution_sha256": req["solution_sha256"], "specification_hash": "PASS",
                 "dependency_pins": "PASS", "compilation": "PASS", "kernel": "PASS",
                 "specification_comparison": "PASS", "axiom_audit": {"status": "PASS"},
                 "expected_specification_sha256": spec_sha, "specification_sha256": spec_sha}
        record_path = self.root / "record.json"
        sig = self.root / "record.sig"
        record_path.write_bytes(encode(valid))
        payload = encode({"target": self.target, "request": req, "fidelity": "pass",
                          "record_sha256": hashlib.sha256(record_path.read_bytes()).hexdigest()})
        subprocess.run(["openssl", "dgst", "-sha256", "-sign", private, "-out", sig],
                       input=payload, check=True)
        committed = self.commit("record.json", "record.sig")
        for changed in (
            {"architecture": "x86_64"}, {"format": 3}, {"mode": "trusted-local-diagnostics"},
            {"solution_sha256": "b" * 64}, {"kernel": "FAIL"}, {"timestamp": "tampered"},
        ):
            with self.subTest(changed=changed):
                record_path.write_bytes(encode({**valid, **changed}))
                tampered = self.commit("record.json")
                with self.assertRaises(ValueError):
                    accept(self.store, self.target, req, self.root, tampered, "record.json",
                           "record.sig", public)
                self.assertEqual(self.store.snapshot().status(self.target), "informal")
        main(["cert", str(self.project), "import", self.target, str(local_request), str(self.root),
              committed, "record.json", "record.sig", str(public)])
        self.assertEqual(self.store.snapshot().status(self.target), "certified")

    def test_existing_lima_driver_can_read_queue_envelope(self):
        self.git("init", "-q")
        (self.root / "Solution.lean").write_text("-- transport fixture\n")
        solution_commit = self.commit("Solution.lean")
        response = subprocess.check_output(
            [sys.executable, "-m", "rengine.cli", "cert", self.project, "request",
             self.root, "fixture", solution_commit, "Solution.lean", "--lima-queue"], text=True
        )
        canonical = json.loads(response)
        path, = (self.root / "certification" / "queue").glob("*.json")
        envelope = json.loads(path.read_text())
        self.assertEqual(envelope["request_id"], path.stem)
        self.assertEqual({key: envelope[key] for key in canonical}, canonical)
        self.assertNotIn("request_id", canonical)
        self.assertEqual(self.store.snapshot().status(self.target), "informal")

    @unittest.skipUnless(shutil.which("lake"), "Lean/Lake required")
    def test_real_lean_adapter(self):
        support = install_lean_kit(self.root / "lean-kit")
        fixture = support / "tests/proof-integrity"
        runner = support / "scripts/math-verify"
        frozen = self.root / "frozen.json"
        expected = subprocess.check_output(
            [runner, "freeze", fixture / "Challenge.lean", frozen,
             "--problem", "fixture", "--theorem", "integrity_demo",
             "--statement", "For each natural number n, 0 + n = n.", "--no-axioms"],
            text=True).strip()
        lean_check(self.store, self.target, runner, frozen, fixture / "Honest.lean", expected)
        self.assertEqual(self.store.snapshot().status(self.target), "informal")
        lean_check(self.store, self.target, runner, frozen, fixture / "Honest.lean",
                   expected, fidelity=True)
        self.assertEqual(self.store.snapshot().status(self.target), "lean_local")
        lean_check(self.store, self.target, runner, frozen, fixture / "Sorry.lean",
                   expected, fidelity=True)
        self.assertEqual(self.store.snapshot().status(self.target), "lean_local")
        self.assertFalse(self.store.snapshot().evidence[self.target][-1]["passed"])
