import hashlib
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from .sandbox import MACOS, capture, command


def run_python(store, target, script, *, seed, scope, method, supports=False):
    if target not in store.snapshot().nodes:
        raise ValueError("Unknown claim")
    path = Path(script)
    if path.stat().st_size > 16000:
        raise ValueError("Experiment script exceeds 16000 bytes")
    result = run_agent_python(path.read_text(), seed=seed, scope=scope, method=method, stop=Event())
    manifest = {**result, "kind": "experiment", "target": target,
                "passed": supports and result["outcome"] == "ok"}
    store.commit(lambda _: manifest)
    return manifest


def run_agent_python(source, *, seed, scope, method, stop, seconds=30):
    """Run untrusted code under both a resource scope and the no-network jail.

    Inspired by Pharos@745be07 pharos/orchestration/compute.py.
    Copyright 2026 FrenzyMath, Apache-2.0. No degraded autonomous fallback.
    """
    if len(source.encode()) > 16000 or not 1 <= len(scope.strip()) <= 2000 or not 0 <= seed < 2**32:
        raise ValueError("Expected a script up to 16000 bytes, a scope, and an unsigned 32-bit seed")
    systemd = shutil.which("systemd-run")
    prlimit = shutil.which("prlimit")
    if not MACOS and (not systemd or not prlimit):
        raise ValueError("Autonomous compute requires systemd-run and prlimit")
    # Use one task group's hard limits, including descendants. The host can add
    # a shared limit to the slice to bound independently supervised projects.
    limits = {"memory_bytes": 512 * 1024**2, "seconds": seconds, "tasks": 16,
              "cpu_percent": 100, "file_bytes": 1024**2}
    if MACOS:  # seatbelt allows one process and no writes; capture watches its memory
        limits |= {"tasks": 1, "file_bytes": 0}
    prefix = [] if MACOS else [prlimit, f"--fsize={limits['file_bytes']}", "--core=0", "--"]
    argv = [*prefix, os.path.realpath(sys._base_executable) if MACOS else "/usr/bin/python3",
            "-I", "-u", "-c",
            "import runpy, sys; print(sys.version); sys.argv = sys.argv[1:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')",
            "/work/experiment.py", str(seed)]
    with TemporaryDirectory(prefix="rengine-agent-compute-") as directory:
        work = Path(directory)
        (work / "experiment.py").write_text(source)
        jail = command(work, argv)
        isolated = jail if MACOS else [systemd, "--user", "--scope", "--quiet", "--collect",
                    "--slice=rengine-compute.slice",
                    "-p", f"MemoryMax={limits['memory_bytes']}", "-p", "MemorySwapMax=0",
                    "-p", f"CPUQuota={limits['cpu_percent']}%", "-p", f"TasksMax={limits['tasks']}",
                    "--", *jail]
        output = bytearray()

        def collect(chunk):
            output.extend(chunk[:max(0, 16384 - len(output))])
            return len(output) >= 16384

        outcome = capture(isolated, limits["seconds"], stop, collect,
                          memory=limits["memory_bytes"] if MACOS else None,
                          environment={key: os.environ[key]
                                       for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
                                       if key in os.environ})
    return {"scope": scope, "method": method, "seed": seed, "source": source, "limits": limits,
            "outcome": "output_limit" if outcome == "signal" else outcome,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "stdout": output.decode(errors="replace"),
            "stdout_sha256": hashlib.sha256(output).hexdigest(),
            "command": argv if MACOS else argv[1:]}
