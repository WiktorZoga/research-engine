"""Publish Markdown reports with the research window recorded in the journal."""
import re
import time

from .project import load
from .store import atomic, digest


def report_language_instruction(root):
    config, _ = load(root)
    language = config.get("report_language")
    return f"Write the user-facing report in {language.strip()}." if language else ""


def request(store, started):
    store.commit(lambda state: {"kind": "memory", "category": "report_request", "goal": "main",
                                "researcher": None, "text": "Session report awaiting synthesis",
                                "since_revision": len(state.events), "at": started, "reserved": None})


def pending(state, reports):
    return [{"id": digest(row), "researcher": row.get("researcher"), "from": row["at"],
             "since_revision": row["since_revision"], "status": "pending"}
            for row in state.memory if row["category"] == "report_request"
            and not any(report["window"]["from"] <= row["at"] <= report["window"]["to"]
                        and report["author"]["researcher"] == row.get("researcher") for report in reports)]


def publish_markdown(store, path, started=None):
    body = path.read_text().strip()
    first, _, remainder = body.partition("\n")
    if not first.startswith("# ") or not first[2:].strip() or not remainder.strip() or len(body) > 64000:
        raise ValueError("Write a report of up to 64000 characters with a Markdown title and body")
    title = first[2:].strip()[:500]
    markdown = digest(body)
    artifact = store.artifact("reports/published", markdown)
    identifier = digest([markdown, started])

    def publish(state):
        if any(key not in state.nodes for key in re.findall(r"\]\(claim:([a-f0-9]{64})\)", body)):
            raise ValueError("Report links to an unknown candidate")
        if any(item.get("record", {}).get("id") == identifier for item in state.memory):
            return None
        artifact.parent.mkdir(parents=True, exist_ok=True)
        atomic(artifact, body.encode())
        end = time.time()
        record = {"kind": "report", "id": identifier, "title": title, "markdown": markdown,
                  "author": {"researcher": None, "model": None}, "goal": "main", "at": end,
                  "window": {"from": started or end, "to": end}}
        return {"kind": "memory", "category": "knowledge", "goal": "main", "text": title, "record": record}

    store.commit(publish)
    return identifier
