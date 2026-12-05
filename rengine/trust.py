"""Claude Code's workspace trust for a project, checked and accepted through Claude Code's own dialog.

Claude Code asks once per Git repository: the answer is stored for the repository's root, and
it covers the root's subfolders and the researchers' worktrees. Trust given to a folder above
the repository does not reach into it. So each new project, being its own repository, needs one
answer. Without it every session of a window would wait at the dialog while the window's time
runs, which is why a window checks first.

Only the dialog itself is driven here: Claude Code starts with no prompt, so no model is called,
and quits as soon as the dialog has been answered or found absent.
"""
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import subprocess
import time

from .native import AUTH_OVERRIDES

DIALOG = "Itrustthisfolder"          # the dialog's accept option, spaces removed
SELECTED = "❯Yes,Itrustthisfolder"  # the accept option under the cursor
READY = "shift+tabtocycle"           # the input box's status line, spaces removed
ESCAPES = re.compile(r"\x1b\[[0-9;?<>=]*[A-Za-z]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][A-Z0-9]|\x1b[=>78]")


def repository(path):
    """The root whose answer Claude Code uses: the main checkout of the Git repository holding
    path, also for a worktree, or None outside Git."""
    try:
        common = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if common.returncode != 0:
        return None
    return Path(common.stdout.strip()).parent


def recorded(path):
    """Whether Claude Code's configuration holds an accepted answer that covers path: on the path or
    a folder above it, but inside a repository no higher than the repository's root."""
    path = Path(path).resolve()
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
    try:
        projects = json.loads(config.read_text()).get("projects", {})
    except (OSError, ValueError, AttributeError):
        return False
    root = repository(path)
    folders = [path, *path.parents]
    if root is not None and (root == path or root in path.parents):
        folders = folders[:folders.index(root) + 1]
    return any(isinstance(projects.get(str(folder)), dict) and projects[str(folder)].get("hasTrustDialogAccepted")
               for folder in folders)


def dialog(path, accept=False, env=None, timeout=45):
    """Start interactive Claude Code in path with no prompt and read its first screen.

    Returns "trusted" when it opens without asking, "asks" when it shows the trust dialog, or
    "accepted" when it asked and accept=True answered "Yes, I trust this folder". Claude Code
    is stopped in every case before any prompt could be sent.
    """
    if env is None:
        env = {key: value for key, value in os.environ.items() if key not in AUTH_OVERRIDES}
    env = {**env, "TERM": "xterm-256color"}
    argv = ["claude", "--setting-sources", "", "--strict-mcp-config"]
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.chdir(path)
            os.execvpe(argv[0], argv, env)
        finally:
            os._exit(127)
    import fcntl
    import termios
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 45, 140, 0, 0))
    screen, answered, outcome, shown, moved = b"", False, None, 0.0, 0.0
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([fd], [], [], 0.5)
            if ready:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                screen += chunk
            text = re.sub(r"\s", "", ESCAPES.sub("", screen.decode("utf-8", "replace")))
            if not answered and DIALOG in text:
                if not accept:
                    outcome = "asks"
                    break
                if not shown:
                    shown = time.monotonic()
                if text[text.rfind("❯"):].startswith(SELECTED):
                    os.write(fd, b"\r")       # Enter only while the accept option is under the cursor
                    answered, screen = True, b""
                elif time.monotonic() > max(shown + 1.5, moved + 2):
                    os.write(fd, b"\x1b[B")   # Down; never a lone Escape, which would cancel
                    moved = time.monotonic()
            elif READY in text:
                outcome = "accepted" if answered else "trusted"
                break
    finally:
        stop(pid)
        os.close(fd)
    if outcome is None:
        raise RuntimeError(f"Claude Code showed neither its input box nor its trust dialog in {path}")
    return outcome


def stop(pid):
    """Terminate Claude Code, then kill it if it lingers, and reap it."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
        for _ in range(30):
            try:
                if os.waitpid(pid, os.WNOHANG)[0]:
                    return
            except ChildProcessError:
                return
            time.sleep(0.1)


def require(project, env=None):
    """Refuse a window that would wait at the trust dialog, before its clock starts."""
    if dialog(project, env=env) == "asks":
        raise ValueError(f"Claude Code would ask whether to trust {project}, and the window's time would run "
                         f"while it waits. Approve the project once with: rengine trust {project}")
