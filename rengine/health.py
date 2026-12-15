"""Read-only deployment probes, without touching provider identities."""
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .sandbox import MACOS, command, compiler


def doctor(root):
    checks = {"git_initialized": (root / ".git" / "HEAD").is_file()}
    checks["git_directory_writable"] = os.access(root / ".git", os.W_OK)
    with TemporaryDirectory(prefix="rengine-doctor-") as directory:
        try:
            probe = subprocess.run(command(directory, ["/usr/bin/true"]), capture_output=True, timeout=5,
                                   env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
            checks["network_isolated_sandbox"] = {"ok": probe.returncode == 0,
                "detail": probe.stderr.decode(errors="replace").strip()[:1000]}
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            checks["network_isolated_sandbox"] = {"ok": False, "detail": str(error)}
    if MACOS:
        checks["user_scope"] = {"ok": True, "detail": "macOS: one process, its memory watched by the engine"}
    elif shutil.which("systemd-run"):
        try:
            probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect",
                                    "--", "/usr/bin/true"], capture_output=True, timeout=5)
            checks["user_scope"] = {"ok": probe.returncode == 0,
                                    "detail": probe.stderr.decode(errors="replace").strip()[:1000]}
        except (OSError, subprocess.TimeoutExpired) as error:
            checks["user_scope"] = {"ok": False, "detail": str(error)}
    else:
        checks["user_scope"] = {"ok": False, "detail": "systemd-run unavailable"}
    checks["tools"] = {name: shutil.which(name) for name in (
        "git", "openssl", "bwrap", "systemd-run", "prlimit", "claude",
        "elan", "lean", "lake", "pdftotext", "codex", "gemini",
    )}
    checks["tools"]["c_compiler"] = compiler()[0] if os.path.exists(compiler()[0]) else None
    return checks
