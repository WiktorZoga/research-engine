"""Opt-in public metadata search. Results are citations to inspect, never verified theorems."""
import hashlib
import http.client
import fcntl
import json
import os
from email.utils import parsedate_to_datetime
from itertools import accumulate
from pathlib import Path
from tempfile import TemporaryDirectory
from html.parser import HTMLParser
import re
import shutil
import time
from urllib.parse import urlencode
from xml.etree import ElementTree

from .sandbox import MACOS, capture, command
from .store import atomic, encode

ATOM = "{http://www.w3.org/2005/Atom}"
_WORK_ID = r"(?:[a-z.-]+/\d{7}|\d{4}\.\d{4,5})"
VERSIONED_ID = re.compile(_WORK_ID + r"v[1-9]\d*")
ARXIV_ID = re.compile(_WORK_ID + r"(?:v[1-9]\d*)?")
HOSTS = {"export.arxiv.org": ("arxiv", 3), "arxiv.org": ("arxiv", 3),
         "leansearch.net": ("matlas", 1), "api.openalex.org": ("openalex", 1)}


class Unavailable(ValueError):
    """Public source failed to respond. An empty index result is a separate outcome."""


def rate_directory():
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "rengine/literature"


def fetch(host, path, limit, stop, *, payload=None, timeout=8):
    provider, interval = HOSTS[host]
    directory = rate_directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    counters = directory / f"{provider}.json"
    with (directory / f"{provider}.lock").open("a") as guard:
        deadline = time.monotonic() + 2 * timeout
        while True:
            if stop.is_set() or time.monotonic() >= deadline:
                raise Unavailable(f"{provider}: request cancelled or waiting for the shared connection")
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                stop.wait(0.1)
        now = time.time()
        state = json.loads(counters.read_bytes()) if counters.exists() else {}
        delay = max(0, state.get("next", 0) - now)
        if delay > interval + 1:
            raise Unavailable(f"{provider}: service requested a pause, retry later")
        if stop.wait(delay):
            raise Unavailable("Request cancelled")
        day = int(time.time() // 86400)
        calls = state.get("calls", 0) if state.get("day") == day else 0
        if provider == "openalex" and calls >= 40:
            raise Unavailable("OpenAlex: daily host allowance exhausted, retry tomorrow")
        state = {"next": time.time() + interval, "day": day, "calls": calls + 1}
        atomic(counters, encode(state))
        connection = http.client.HTTPSConnection(host, timeout=timeout)
        try:
            return read_reply(connection, host, path, limit, stop, payload, timeout, state)
        except (OSError, http.client.HTTPException) as error:
            raise Unavailable(f"{host}: {type(error).__name__}, retry later") from error
        finally:
            connection.close()
            state["next"] = max(state["next"], time.time() + interval)
            atomic(counters, encode(state))


def read_reply(connection, host, path, limit, stop, payload, timeout, state):
    deadline = time.monotonic() + 2 * timeout
    headers = {"User-Agent": "research-engine/0.1"}
    if payload is not None:
        headers.update({"Content-Type": "application/json", "Accept": "application/json"})
    connection.request("GET" if payload is None else "POST", path, body=payload, headers=headers)
    response = connection.getresponse()
    if response.status in {429, 503}:
        retry = response.getheader("Retry-After") or ""
        try:
            state["next"] = time.time() + int(retry) if retry.isascii() and retry.isdecimal() and len(retry) <= 8 \
                else parsedate_to_datetime(retry).timestamp()
        except (ValueError, OverflowError):
            state["next"] = time.time() + 60
    if response.status != 200:
        raise Unavailable(f"{host} returned HTTP {response.status}")
    chunks = bytearray()
    while not stop.is_set() and time.monotonic() < deadline:
        chunk = response.read1(8192)
        if not chunk:
            return bytes(chunks)
        chunks.extend(chunk)
        if len(chunks) > limit:
            raise Unavailable(f"{host}: response exceeds the size limit")
    raise Unavailable(f"{host}: response cancelled or timed out")


def parse_feed(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Unexpected XML declarations")
    root = ElementTree.fromstring(data)
    if root.tag != ATOM + "feed":
        raise ValueError("Expected an Atom feed")
    records = []
    for entry in root.findall(ATOM + "entry")[:5]:
        identifier = entry.findtext(ATOM + "id", "").partition("/abs/")[2]
        if not ARXIV_ID.fullmatch(identifier):
            raise ValueError("Invalid arXiv record")
        records.append({
            "id": identifier,
            "title": " ".join(entry.findtext(ATOM + "title", "").split())[:500],
            "authors": [author.findtext(ATOM + "name", "")[:200]
                        for author in entry.findall(ATOM + "author")[:30]],
            "abstract": " ".join(entry.findtext(ATOM + "summary", "").split())[:4000],
            "published": entry.findtext(ATOM + "published", "")[:40],
            "url": f"https://arxiv.org/abs/{identifier}",
        })
    return records


def search(query, stop):
    identifier = query.strip().removeprefix("id:")
    if ARXIV_ID.fullmatch(identifier):
        params = {"id_list": identifier, "max_results": 1}
    elif re.search(r"\b(?:all|ti|au|abs|co|jr|cat|rn|id|submittedDate|lastUpdatedDate):", query):
        params = {"search_query": query, "max_results": 5}
    else:
        terms = re.findall(r'"[^"]+"|[\w][\w-]*', query)
        if not terms:
            raise ValueError("arXiv search needs a title, subject or mathematical terms")
        params = {"search_query": " AND ".join(f"all:{term}" for term in terms), "max_results": 5}
    path = "/api/query?" + urlencode(params)
    return parse_feed(fetch("export.arxiv.org", path, 256_000, stop, timeout=15))


def versioned(identifier, stop):
    if VERSIONED_ID.fullmatch(identifier):
        return identifier
    if not ARXIV_ID.fullmatch(identifier):
        raise ValueError("Invalid arXiv ID")
    for record in search(identifier, stop):
        pinned = record["id"]
        if VERSIONED_ID.fullmatch(pinned) and pinned.rsplit("v", 1)[0] == identifier:
            return pinned
    raise Unavailable("arXiv did not return a version for this work")


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.article = False
        self.hidden = 0
        self.parts = []
        self.sections = {}
        self.section_stack = []

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            self.article = True
        if self.article and tag == "section":
            identifier = dict(attrs).get("id", "")
            self.section_stack.append((identifier, len(self.parts)))
        if tag in {"script", "style"}:
            self.hidden += 1
        if self.article and not self.hidden and tag in {"math", "img"}:
            attributes = dict(attrs)
            self.parts.append(attributes.get("alttext") or attributes.get("alt") or "")

    def handle_endtag(self, tag):
        if tag == "section" and self.section_stack:
            identifier, start = self.section_stack.pop()
            if identifier and len(identifier) <= 120 and len(self.sections) < 200:
                self.sections[identifier] = (start, len(self.parts))
        if tag == "article":
            self.article = False
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if self.article and not self.hidden and data.strip():
            self.parts.append(data.strip())


def article(identifier, stop):
    identifier = versioned(identifier, stop)
    parser = Article()
    path = f"/html/{identifier}"
    data = fetch("arxiv.org", path, 1_000_000, stop)
    parser.feed(data.decode(errors="replace"))
    parser.close()
    if not parser.parts:
        raise ValueError("No accessible HTML article")
    text = "\n".join(parser.parts)
    offsets = list(accumulate((len(part) + 1 for part in parser.parts), initial=0))
    sections = {name: [offsets[start], min(offsets[end], 100_000)]
                for name, (start, end) in parser.sections.items() if offsets[start] < 100_000}
    return {"id": identifier, "url": f"https://arxiv.org{path}", "format": "html",
            "source_sha256": hashlib.sha256(data).hexdigest(), "text": text[:100_000],
            "truncated": len(text) > 100_000, "sections": sections}

def article_pdf(identifier, stop):
    converter = Path(MACOS and shutil.which("pdftotext") or "/usr/bin/pdftotext").resolve()
    if not converter.is_file():
        raise Unavailable("Sandboxed PDF extraction requires /usr/bin/pdftotext (poppler-utils)")
    identifier = versioned(identifier, stop)
    path = f"/pdf/{identifier}"
    data = fetch("arxiv.org", path, 8_000_000, stop)
    if not data.startswith(b"%PDF-"):
        raise ValueError("Expected PDF content")
    output = bytearray()

    def collect(chunk):
        output.extend(chunk[:max(0, 400_000 - len(output))])
        return len(output) >= 400_000

    with TemporaryDirectory(prefix="rengine-arxiv-pdf-") as directory:
        work = Path(directory)
        (work / "source.pdf").write_bytes(data)
        limits = [] if MACOS else ["/usr/bin/prlimit", "--as=536870912", "--cpu=12", "--fsize=1048576",
                                   "--core=0", "--"]
        argv = [*limits, str(converter), "-enc", "UTF-8", "-layout", "/work/source.pdf", "-"]
        outcome = capture(command(work, argv), 15, stop, collect, memory=536870912 if MACOS else None)
    if outcome not in {"ok", "signal"} or not output.strip():
        raise Unavailable("PDF text extraction failed or yielded no text in the network-isolated sandbox")
    return {"id": identifier, "url": f"https://arxiv.org{path}", "format": "pdf",
            "source_sha256": hashlib.sha256(data).hexdigest(),
            "truncated": outcome == "signal", "text": output.decode(errors="replace")}
