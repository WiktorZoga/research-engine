#!/usr/bin/env python3
"""Exercise the gate on reviewed fixtures. Full verification requires Linux and bwrap."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent
ROOT = FIXTURES.parents[1]
TOOL = str(ROOT / "scripts/math-verify")
CASES = {
    "Honest": ("PROVED", "COMPARATOR_ACCEPTED"),
    "Sorry": ("UNPROVED", "ADMITTED_PROOF"),
    "Axiom": ("UNTRUSTED", "UNAPPROVED_AXIOM"),
    "Weakened": ("SPEC_MISMATCH", "DECLARATION_MISMATCH"),
    "MeaningChanged": ("SPEC_MISMATCH", "DECLARATION_MISMATCH"),
    "HarmlessHelper": ("PROVED", "COMPARATOR_ACCEPTED"),
    "NativeDecide": ("UNTRUSTED", "UNAPPROVED_AXIOM"),
    "IllTyped": ("CHECK_ERROR", "COMPARATOR_FAILED"),
}


def test_native_classifier(classify):
    cases = (
        (1, "error: Illegal axiom detected: 'sorryAx'", "UNPROVED", "ADMITTED_PROOF", "PASS"),
        (1, "error: Illegal axiom detected: 'helper''", "UNTRUSTED", "UNAPPROVED_AXIOM", "PASS"),
        (1, "error: Const does not match between challenge and target 'Claim'",
         "SPEC_MISMATCH", "DECLARATION_MISMATCH", "PASS"),
        (1, "error: Lean default exited with 1", "CHECK_ERROR", "KERNEL_REPLAY_FAILED", "PASS"),
        (1, "Your solution is okay!", "CHECK_ERROR", "COMPARATOR_FAILED", "UNKNOWN"),
        (1, "error: Child exited with 1", "CHECK_ERROR", "COMPARATOR_FAILED", "UNKNOWN"),
        (2, "error: could not read the configuration", "CHECK_ERROR", "COMPARATOR_START_FAILED", "NOT_RUN"),
    )
    for rc, line, verdict, reason, compilation in cases:
        record = {"compilation": "NOT_RUN", "axiom_audit": {"status": "NOT_RUN"}}
        assert classify(record, rc, line)[:2] == (verdict, reason), (line, record)
        assert record["compilation"] == compilation, record
    print("Native failure classifier passed with simulated Lake 4.36 exit codes and diagnostics.")


def test_timeout(run, output):
    record = {"commands": []}
    try:
        run(record, output, output, os.environ, "timed-out",
            [sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.1)
    except subprocess.TimeoutExpired:
        command, = record["commands"]
        assert command["outcome"] == "TIMED_OUT" and command["exit"] is None, record
        assert set(command["logs"]) == {"stdout", "stderr"}, record
    else:
        raise AssertionError("The test command should have timed out.")
    print("Command timeout preserves logs and records no exit code.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trusted-local", action="store_true")
    mode.add_argument("--paranoid", action="store_true")
    args = parser.parse_args()
    verifier = runpy.run_path(TOOL)
    test_native_classifier(verifier["gate_result"])

    scratch = ROOT / ".scratch"
    scratch.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="proof-integrity-", dir=scratch))
    print(f"Evidence directory: {output}", flush=True)
    test_timeout(verifier["run"], output)
    frozen = output / "frozen.json"
    spec_hash = subprocess.check_output(
        [TOOL, "freeze", str(FIXTURES / "Challenge.lean"), str(frozen),
         "--problem", "proof-integrity-fixture", "--theorem", "integrity_demo",
         "--statement", "For each natural number n, 0 + n = n.", "--no-axioms"],
        text=True,
    ).strip()

    def verify(spec, name, record_name, flag=None, *, expected_hash=spec_hash, tool=TOOL, env=None):
        record_dir = output / record_name
        argv = [sys.executable, str(tool), "verify", str(spec), str(FIXTURES / f"{name}.lean"),
                "--expect", expected_hash, "--record-dir", str(record_dir)]
        if flag:
            argv.append(flag)
        result = subprocess.run(argv, check=False, capture_output=True, text=True, env=env)
        assert (record_dir / "record.json").is_file(), result.stderr
        assert not (record_dir / "record.json.tmp").exists()
        record = json.loads((record_dir / "record.json").read_text())
        assert record["format"] == 2, record
        assert result.returncode == (0 if record["verdict"] == "PROVED" else 1), result
        for command in record["commands"]:
            for log in command["logs"].values():
                assert hashlib.sha256((record_dir / log["path"]).read_bytes()).hexdigest() == log["sha256"]
        return record

    tampered = output / "tampered.json"
    tampered.write_bytes(frozen.read_bytes().replace(b"0 + n", b"n + 0"))
    mismatch = verify(tampered, "Honest", "tampered")
    assert (mismatch["verdict"], mismatch["reason"]) == ("SPEC_MISMATCH", "SPEC_HASH_MISMATCH"), mismatch
    assert mismatch["specification_hash"] == "FAIL" and not mismatch["commands"], mismatch
    assert mismatch["specification_comparison"] == "NOT_RUN", mismatch
    print("Frozen edit: SPEC_MISMATCH before executing Lean")

    malformed = output / "malformed.json"
    malformed.write_bytes(b'{"format": 1}')
    invalid = verify(malformed, "Honest", "malformed", expected_hash=hashlib.sha256(malformed.read_bytes()).hexdigest())
    assert invalid["reason"] == "INVALID_FROZEN_SPEC" and not invalid["commands"], invalid

    isolated = output / "isolated-verifier"
    (isolated / "scripts").mkdir(parents=True)
    (isolated / "formal").mkdir()
    copied_tool = shutil.copyfile(TOOL, isolated / "scripts/math-verify")
    isolated_pin = isolated / "formal/lean-toolchain"
    isolated_pin.write_text("leanprover/lean4:wrong-version\n")
    wrong_pins = verify(frozen, "Honest", "wrong-pins", tool=copied_tool)
    assert wrong_pins["reason"] == "DEPENDENCY_PINS_MISMATCH" and not wrong_pins["commands"], wrong_pins
    assert wrong_pins["dependency_pins"] == "FAIL" and wrong_pins["specification_comparison"] == "NOT_RUN"
    shutil.copyfile(ROOT / "formal/lean-toolchain", isolated_pin)
    env = {**os.environ, "PATH": str(isolated)}
    env.pop("ELAN_HOME", None)
    missing = verify(frozen, "Honest", "missing-lake", "--trusted-local", tool=copied_tool, env=env)
    assert (missing["verdict"], missing["reason"]) == ("CHECK_ERROR", "COMMAND_START_FAILED"), missing
    assert missing["compilation"] == "NOT_RUN" and missing["commands"][-1]["outcome"] == "START_ERROR", missing
    assert missing["commands"][-1]["exit"] is None and set(missing["commands"][-1]["logs"]) == {"stdout", "stderr"}
    print("Invalid frozen JSON, pin mismatch, and missing Lake classified without a proof verdict.")

    flag = "--trusted-local" if args.trusted_local else "--paranoid" if args.paranoid else None
    for name, (expected, reason) in CASES.items():
        record = verify(frozen, name, name, flag)
        if record["verdict"] == "NOT_RUN":
            assert not args.trusted_local, record
            assert record["reason"] in {"UNSUPPORTED_PLATFORM", "SANDBOX_UNAVAILABLE"}, record
            print(f"Trusted suite NOT_RUN: {record['detail']}")
            return 2
        local_pass = args.trusted_local and expected == "PROVED"
        if local_pass:
            expected, reason = "UNTRUSTED", "LOCAL_DIAGNOSTICS_PASSED"
        if name == "IllTyped" and args.trusted_local:
            reason = "SOLUTION_BUILD_FAILED"
        assert (record["verdict"], record["reason"]) == (expected, reason), record
        assert record["specification_hash"] == record["dependency_pins"] == "PASS", record
        if expected == "CHECK_ERROR":
            assert record["compilation"] == ("FAIL" if args.trusted_local else "UNKNOWN"), record
        elif expected == "PROVED" or local_pass:
            assert record["compilation"] == "PASS", record
            assert record["kernel"] == record["axiom_audit"]["status"] == "PASS", record
        elif expected == "SPEC_MISMATCH":
            assert record["compilation"] == "PASS", record
            assert record["specification_comparison"] == "FAIL", record
            assert record["axiom_audit"]["status"] == "NOT_RUN", record
        else:
            assert record["compilation"] == "PASS", record
            assert record["axiom_audit"]["status"] == "FAIL", record
            axiom = record["axiom_audit"]["rejected_axiom"]
            expected_axiom = {"Sorry": "sorryAx", "Axiom": "shortcut", "NativeDecide": "native_decide"}
            assert expected_axiom[name] in axiom, record
        print(f"{name}: {expected} ({record['detail']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
