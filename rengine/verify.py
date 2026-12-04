"""Owner-operated entry points for the independent verification contract."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from tempfile import TemporaryDirectory

from .store import encode

SHA256 = re.compile(r"[a-f0-9]{64}")
COMMIT = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")


def committed_blob(repository, commit, path):
    relative = PurePosixPath(path)
    if (not COMMIT.fullmatch(commit) or relative.is_absolute() or ".." in relative.parts
            or not relative.parts or ":" in path):
        raise ValueError("Expected a full commit ID and a repository-relative path")
    resolved = subprocess.check_output(
        ["git", "-C", str(repository), "rev-parse", "--verify", f"{commit}^{{commit}}"],
        timeout=15).decode().strip()
    if resolved != commit:
        raise ValueError("Expected a commit object ID")
    return subprocess.check_output(
        ["git", "-C", str(repository), "cat-file", "blob", f"{commit}:{path}"], timeout=15)


def request(repository, challenge, commit, solution):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", challenge):
        raise ValueError("Invalid challenge ID")
    return {"challenge_id": challenge, "solution_path": solution, "solution_commit": commit,
            "solution_sha256": hashlib.sha256(committed_blob(repository, commit, solution)).hexdigest()}


def lima_queue(repository, request_data):
    """Emit the transport envelope expected by math-research's certify-mac."""
    request_id = (f"{request_data['challenge_id']}-{request_data['solution_commit'][:12]}-"
                  f"{request_data['solution_sha256'][:12]}")
    return Path(repository) / "certification" / "queue" / f"{request_id}.json", {
        "format": 1, "request_id": request_id, **request_data,
    }


def certificate_payload(target, request_data, record_bytes):
    """Canonical bytes signed by the verifier owner after fidelity review."""
    return encode({"target": target, "request": request_data,
                   "record_sha256": hashlib.sha256(record_bytes).hexdigest(),
                   "fidelity": "pass"})


def accept(store, target, request_data, repository, commit, record_path, signature_path, owner_key):
    record_bytes = committed_blob(repository, commit, record_path)
    signature = committed_blob(repository, commit, signature_path)
    record = json.loads(record_bytes)
    if set(request_data) != {"challenge_id", "solution_path", "solution_commit", "solution_sha256"}:
        raise ValueError("Invalid request fields")
    if (not SHA256.fullmatch(request_data["solution_sha256"])
            or not COMMIT.fullmatch(request_data["solution_commit"])):
        raise ValueError("Invalid solution reference")
    if not isinstance(record, dict):
        raise ValueError("Expected a verification record object")
    required = {"format": 2, "verdict": "PROVED", "reason": "COMPARATOR_ACCEPTED",
                "platform": "Linux", "architecture": "aarch64", "mode": "sandboxed-comparator",
                "solution_sha256": request_data["solution_sha256"], "specification_hash": "PASS",
                "dependency_pins": "PASS", "compilation": "PASS", "kernel": "PASS",
                "specification_comparison": "PASS"}
    spec_sha = record.get("specification_sha256", "")
    audit = record.get("axiom_audit")
    if (type(record.get("format")) is not int or any(record.get(k) != v for k, v in required.items())
            or not isinstance(spec_sha, str) or not SHA256.fullmatch(spec_sha)
            or record.get("expected_specification_sha256") != spec_sha
            or not isinstance(audit, dict) or audit.get("status") != "PASS"):
        raise ValueError("Record fails independent comparator acceptance")
    record_sha = hashlib.sha256(record_bytes).hexdigest()
    payload = certificate_payload(target, request_data, record_bytes)
    with TemporaryDirectory(prefix="rengine-certificate-") as directory:
        staged = Path(directory) / "signature"
        staged.write_bytes(signature)
        check = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(owner_key),
                                "-signature", str(staged)], input=payload,
                               capture_output=True, timeout=15)
        if check.returncode:
            raise ValueError("Owner signature or fidelity binding is invalid")

    def build(state):
        if any(e.get("record_sha256") == record_sha for e in state.evidence.get(target, [])):
            return None
        return {"kind": "certificate", "target": target, "record_sha256": record_sha,
                "request": request_data, "record_commit": commit, "record_path": record_path,
                "signature_path": signature_path, "fidelity": "pass"}
    store.commit(build)


def lean_check(store, target, runner, frozen, solution, expected, *, fidelity=False, timeout=120):
    """Run the owner's unchanged local verifier on operator-reviewed sources."""
    if target not in store.snapshot().nodes:
        raise ValueError("Unknown claim")
    if not SHA256.fullmatch(expected):
        raise ValueError("Expected the owner-provided SHA-256")
    runner, frozen, solution = (Path(path).resolve(strict=True) for path in (runner, frozen, solution))
    solution_sha = hashlib.sha256(solution.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="rengine-lean-") as directory:
        record_dir = Path(directory) / "record"
        argv = [str(runner), "verify", str(frozen), str(solution), "--trusted-local",
                "--expect", expected, "--record-dir", str(record_dir)]
        check = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        record_path = record_dir / "record.json"
        record = json.loads(record_path.read_bytes()) if record_path.exists() else {}
    passed = (check.returncode == 1 and record.get("format") == 2
              and record.get("mode") == "trusted-local-diagnostics"
              and record.get("verdict") == "UNTRUSTED"
              and record.get("reason") == "LOCAL_DIAGNOSTICS_PASSED"
              and record.get("solution_sha256") == solution_sha)
    event = {"kind": "lean", "target": target, "passed": passed,
             "solution_sha256": solution_sha, "fidelity": fidelity,
             "verdict": record.get("verdict"), "reason": record.get("reason"),
             "kernel": record.get("kernel"),
             "specification_comparison": record.get("specification_comparison")}
    store.commit(lambda _: event)
    return event
