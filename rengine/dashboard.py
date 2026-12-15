"""Loopback-only, read-only HTTP server for the dashboard.

The read projections follow the Danus 6d92e8d observability frontend.
Copyright 2026 FrenzyMath for the upstream dashboard design. Apache-2.0.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import mimetypes
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

from . import dashboard_model, herdr, knowledge
from .store import Store, encode

VENDOR = {
    "/vendor/katex.min.js": "katex/dist/katex.min.js",
    "/vendor/katex.min.css": "katex/dist/katex.min.css",
    "/vendor/markdown-it.min.js": "markdown-it/dist/browser/markdown-it.umd.min.js",
}
# Interface faces are optional. Without them the stylesheet falls back to system fonts.
TYPEFACES = {
    f"/vendor/type/{name}": f"{package}/files/{name}"
    for package, names in {
        "@fontsource-variable/ibm-plex-sans": [
            f"ibm-plex-sans-{subset}-wght-{style}.woff2"
            for subset in ("latin", "latin-ext") for style in ("normal", "italic")],
        "@fontsource-variable/source-serif-4": [
            f"source-serif-4-{subset}-opsz-{style}.woff2"
            for subset in ("latin", "latin-ext") for style in ("normal", "italic")],
        "@fontsource/ibm-plex-mono": [
            f"ibm-plex-mono-{subset}-{weight}-normal.woff2"
            for subset in ("latin", "latin-ext") for weight in ("400", "500")],
    }.items() for name in names
}
STATIC = {"/": "index.html"}
STATIC_FILE = re.compile(r"/static/([a-z][a-z0-9-]*\.(?:js|css|svg))")
FONT = re.compile(r"/vendor/fonts/(KaTeX_[a-zA-Z0-9_-]+\.(?:woff2?|ttf))")
CLAIM = re.compile(r"/api/claim/([a-f0-9]{64})")
EXPERIMENT = re.compile(r"/api/experiment/([0-9]{1,6})")
WINDOW = re.compile(r"/api/window/(latest|[0-9]{1,6})")
SLUG = r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}"
SCOPED = re.compile(rf"/api/p/({SLUG})(/.*)")
# Files a report links to: figures, written evidence and experiment code, read as
# images or plain text. Nothing outside these folders, and nothing that a browser runs.
FILE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
              **{suffix: "text/plain; charset=utf-8" for suffix in (".md", ".txt", ".json", ".py", ".c", ".h", ".lean", ".tex", ".csv", ".out", ".log")}}
_NAME = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}"
FILE = re.compile(rf"(?:/api/p/({SLUG})|/api)/file/((?:figures|evidence|experiments|knowledge)(?:/{_NAME}){{1,5}})")
FILE_LIMIT = 4 * 1024 * 1024
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
          "font-src 'self'; img-src 'self' data:; connect-src 'self'; "
          "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def asset_directory():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data / "rengine/dashboard"


class Lab:
    """The projects one dashboard shows: a single project, or every project in a folder.

    A folder is the same lab root `rengine list` reads. Nothing is stored beyond the
    project journals; the folder is scanned again on each request.
    """

    def __init__(self, path, *, herdr_session=herdr.SESSION):
        self.root = Path(path).resolve()
        self.single = (self.root / "project.toml").is_file()
        self._stores = {}
        self.herdr_session = herdr_session

    @classmethod
    def of(cls, source):
        if isinstance(source, Lab):
            return source
        if not isinstance(source, Store):
            return cls(source)
        lab = cls(source.root)
        lab._stores[source.root] = source
        return lab

    def paths(self):
        if self.single:
            return {self.root.name: self.root}
        return {path.parent.name: path.parent for path in sorted(self.root.glob("*/project.toml"))
                if re.fullmatch(SLUG, path.parent.name)}

    def store(self, slug):
        path = self.paths().get(slug)
        if path is None:
            return None
        if path not in self._stores:
            self._stores[path] = Store(path)
        return self._stores[path]

    def default(self):
        paths = self.paths()
        return self.store(next(iter(paths))) if paths else None

    def summary(self):
        projects = []
        observed = herdr.agents(self.herdr_session)
        for slug in self.paths():
            store = self.store(slug)
            try:
                projects.append({"slug": slug, **dashboard_model.summary(store, store.snapshot(), agent_rows=observed,
                                                               herdr_session=self.herdr_session)})
            except (OSError, ValueError, KeyError) as error:
                projects.append({"slug": slug, "error": type(error).__name__})
        return {"name": self.root.name if not self.single else self.root.parent.name,
                "single": self.single, "projects": projects, "assistant": herdr.assistant(observed),
                "dashboard_id": herdr.dashboard_id(self.root, self.herdr_session)}


SCIENTIFIC = {"/api/notebook": knowledge.notebook, "/api/knowledge": knowledge.index}


def knowledge_record(store, path, query):
    kind, _, identifier = path.removeprefix("/api/knowledge/").partition("/")
    revision = query.get("revision", [None])[0]
    view = query.get("view", [None])[0]
    if identifier and (revision is None or revision.isascii() and revision.isdecimal()
                       and len(revision) <= 16):
        return knowledge.show(store.snapshot(), kind, identifier,
                              revision=int(revision) if revision else None, view=view)
    return None


def project_data(store, path, query=None, *, herdr_session=herdr.SESSION):
    query = query or {}
    if path in SCIENTIFIC:
        return SCIENTIFIC[path](store.snapshot())
    if path.startswith("/api/knowledge/"):
        return knowledge_record(store, path, query)
    if path.startswith("/api/note/"):
        name = path.removeprefix("/api/note/")
        if Path(name).name == name and name.endswith(".md"):
            note = project_file(store, f"knowledge/{name}")
            if note and note.parent == store.root / "knowledge":
                return {"body": note.read_text(encoding="utf-8", errors="replace")}
        return None
    if path == "/api/library":
        return knowledge.library(store.snapshot(), store.root)
    if path == "/api/attempts":
        return dashboard_model.attempts_view(store, store.snapshot())
    if path == "/api/history":
        return dashboard_model.history(store.snapshot())
    if path == "/api/lab":
        return dashboard_model.lab(store, store.snapshot(), herdr_session=herdr_session)
    if match := WINDOW.fullmatch(path):
        number = None if match[1] == "latest" else int(match[1])
        return dashboard_model.window_detail(store, store.snapshot(), number, herdr_session=herdr_session)
    if match := CLAIM.fullmatch(path):
        state = store.snapshot()
        detail = dashboard_model.claim_detail(state, dashboard_model.Journal(state), match[1])
        return detail and {**detail, "plain": dashboard_model.explanation(store, match[1])}
    if match := EXPERIMENT.fullmatch(path):
        rows = dashboard_model.experiments(dashboard_model.Journal(store.snapshot()))
        index = int(match[1])
        return rows[index] if index < len(rows) else None
    return None


def project_file(store, name):
    root = store.root.resolve()
    folder = (root / name.split("/", 1)[0]).resolve()
    path = (root / name).resolve()
    if (path.suffix.lower() not in FILE_TYPES or not path.is_relative_to(folder) or folder != root / name.split("/", 1)[0]
            or not path.is_file() or path.stat().st_size > FILE_LIMIT):
        return None
    return path


def handler_for(source, assets):
    lab = Lab.of(source)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host", "") not in {
                f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}",
            }:
                self.send_error(403)
                return
            try:
                url = urlsplit(self.path)
                path = unquote(url.path)
                if path in STATIC:
                    file = files("rengine").joinpath("dashboard_static", STATIC[path])
                elif match := STATIC_FILE.fullmatch(path):
                    file = files("rengine").joinpath("dashboard_static", match[1])
                elif path in VENDOR:
                    file = assets / VENDOR[path]
                elif path in TYPEFACES:
                    file = assets / TYPEFACES[path]
                elif match := FONT.fullmatch(path):
                    file = assets / "katex/dist/fonts" / match[1]
                elif match := FILE.fullmatch(path):
                    store = lab.store(match[1]) if match[1] else lab.default()
                    found = store and project_file(store, match[2])
                    if not found:
                        self.send_error(404)
                        return
                    self.respond(found.read_bytes(), FILE_TYPES[found.suffix.lower()])
                    return
                elif data := self.project_data(path, parse_qs(url.query)):
                    self.respond(encode(data), "application/json; charset=utf-8")
                    return
                else:
                    self.send_error(404)
                    return
                self.respond(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            except FileNotFoundError:
                self.send_error(404)
            except (OSError, ValueError, KeyError) as error:
                self.log_error("Dashboard read failed: %s", type(error).__name__)
                self.send_error(500)

        def project_data(self, path, query):
            if path == "/api/projects":
                return lab.summary()
            if match := SCOPED.fullmatch(path):
                store = lab.store(match[1])
                return store and project_data(store, "/api" + match[2], query, herdr_session=lab.herdr_session)
            store = lab.default()
            return store and project_data(store, path, query, herdr_session=lab.herdr_session)

        def respond(self, payload, media_type):
            self.send_response(200)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Security-Policy", POLICY)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def serve(source, port, assets=None, *, herdr_session=herdr.SESSION):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid dashboard port")
    directory = (assets or asset_directory()) / "node_modules"
    if any(not (directory / asset).is_file() for asset in VENDOR.values()):
        raise ValueError("Install the local dashboard assets using scripts/install-dashboard-assets.sh")
    lab = Lab(source, herdr_session=herdr_session)
    with ThreadingHTTPServer(("127.0.0.1", port), handler_for(lab, directory)) as server:
        names = ", ".join(lab.paths())
        print(f"http://127.0.0.1:{port} · {names}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
