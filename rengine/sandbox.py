"""Minimal per-invocation filesystem boundary, inspired by math-research's Pharos jail."""
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import time


def command(work, argv):
    wrapper = shutil.which("bwrap")
    if wrapper is None:
        raise RuntimeError("bubblewrap is required")
    args = [wrapper, "--die-with-parent", "--unshare-user", "--unshare-pid",
            "--unshare-ipc", "--unshare-uts", "--unshare-net", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--dir", "/home", "--dir", "/home/agent",
            "--ro-bind", str(work), "/work", "--chdir", "/work"]
    for path in ("/usr", "/bin", "/lib", "/lib64"):
        if Path(path).exists():
            args += ["--ro-bind", path, path]
    # The pinned WSL bubblewrap does not support --clearenv.
    return [*args, "--", "/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "HOME=/home/agent", "LANG=C.UTF-8", *argv]


def capture(argv, timeout, stop, on_chunk, *, environment=None):
    """Bound wall time and give the caller a chance to halt on streamed signals."""
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", **(environment or {})}
    with selectors.DefaultSelector() as selector:
        with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=env, start_new_session=True) as child:
            selector.register(child.stdout, selectors.EVENT_READ)
            deadline = time.monotonic() + timeout
            size = 0
            try:
                while True:
                    if stop.is_set():
                        return "cancelled"
                    if time.monotonic() >= deadline:
                        return "timeout"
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
