"""Minimal per-invocation filesystem boundary, inspired by math-research's Pharos jail."""
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import sys
import time

MACOS = sys.platform == "darwin"
# One process, no network, no writes, and no file contents outside the system, the tool and /work.
SEATBELT = """(version 1)
(deny default)
(allow process-exec sysctl-read)
(allow file-read-metadata)
(allow file-read* (literal "/") (literal "/dev/null") (literal "/dev/random") (literal "/dev/urandom"){paths})
(allow file-write-data (literal "/dev/null"))
"""
TOOLCHAIN = Path("/Library/Developer/CommandLineTools")


def seatbelt(work, argv, build=False):
    work = Path(work).resolve()
    argv = [str(work / item[6:]) if item.startswith("/work/") else item for item in argv]
    readable = [work, "/usr/lib", "/usr/share", "/usr/bin", "/bin", "/System", "/Library/Apple",
                "/Library/Developer/CommandLineTools", "/private/var/db/dyld",
                "/opt/homebrew/Cellar", "/opt/homebrew/opt", "/opt/homebrew/lib", sys.base_prefix]
    paths = "".join(f" (subpath {json.dumps(str(path))})" for path in readable)
    profile = SEATBELT.format(paths=paths)
    if build:  # the compiler starts its linker and writes only next to the source
        profile += f"(allow process-fork)\n(allow file-write* (subpath {json.dumps(str(work))}))\n"
    return ["/usr/bin/sandbox-exec", "-p", profile, "/usr/bin/env", "-i", f"TMPDIR={work}",
            "PATH=/usr/bin:/bin", "HOME=/var/empty", "LANG=C.UTF-8", *argv]


def compiler():
    """The C compiler and its fixed options, called directly: the /usr/bin shims need more of the disk."""
    if MACOS:
        return [str(TOOLCHAIN / "usr/bin/clang"), "-isysroot", str(TOOLCHAIN / "SDKs/MacOSX.sdk")]
    return [str(Path("/usr/bin/cc").resolve())]  # Debian links it through /etc, which the jail lacks


def command(work, argv, build=False):
    """The jailed command. build lets a compiler write in the work directory; nothing else changes."""
    if MACOS:
        return seatbelt(work, argv, build)
    wrapper = shutil.which("bwrap")
    if wrapper is None:
        raise RuntimeError("bubblewrap is required")
    args = [wrapper, "--die-with-parent", "--unshare-user", "--unshare-pid",
            "--unshare-ipc", "--unshare-uts", "--unshare-net", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/home", "--dir", "/home/agent",
            "--bind" if build else "--ro-bind", str(work), "/work", "--chdir", "/work"]
    for path in ("/usr", "/bin", "/lib", "/lib64"):
        if Path(path).exists():
            args += ["--ro-bind", path, path]
    # The pinned WSL bubblewrap does not support --clearenv.
    return [*args, "--", "/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "HOME=/home/agent", "LANG=C.UTF-8", *argv]


def resident(pid):
    """Resident bytes of the jailed process, which on macOS cannot start others."""
    row = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return int(row) * 1024 if row else 0


def capture(argv, timeout, stop, on_chunk, *, environment=None, memory=None, errors=False):
    """Bound wall time and give the caller a chance to halt on streamed signals.

    memory is for macOS, which has no resource scope: the process is killed within about
    a quarter of a second of passing it. errors adds standard error to the output.
    """
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", **(environment or {})}
    with selectors.DefaultSelector() as selector:
        with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT if errors else subprocess.DEVNULL, env=env, start_new_session=True) as child:
            selector.register(child.stdout, selectors.EVENT_READ)
            deadline = time.monotonic() + timeout
            size, measured = 0, 0.0
            try:
                while True:
                    if stop.is_set():
                        return "cancelled"
                    if time.monotonic() >= deadline:
                        return "timeout"
                    if memory and time.monotonic() - measured > 0.2:
                        measured = time.monotonic()
                        if resident(child.pid) > memory:
                            return "memory_limit"
                    if not selector.select(0.05):
                        continue
                    data = os.read(child.stdout.fileno(), 65536)
                    if not data:
                        try:
                            code = child.wait(timeout=min(0.1, max(0, deadline - time.monotonic())))
                        except subprocess.TimeoutExpired:
                            continue
                        return "ok" if code == 0 else "error"
                    size += len(data)
                    if size > 2_000_000:
                        return "error"
                    if on_chunk(data):
                        return "signal"
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
