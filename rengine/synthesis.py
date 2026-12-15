"""Publish Markdown reports with the research window recorded in the journal."""
from pathlib import Path
import re
import time
import tomllib

from .project import load
from .store import atomic, digest


def report_language_instruction(root):
    config, _ = load(root)
    language = config.get("report_language")
    return f"Write the user-facing report in {language.strip()}." if language else ""


def exemplar_instruction(root):
    """The project's own example of a good report, if project.toml names one."""
    path = Path(root) / "project.toml"
    exemplar = tomllib.loads(path.read_text()).get("report_exemplar") if path.is_file() else None
    return (f"\nThe project's report exemplar is {exemplar}: read it before writing, and match its standard "
            "of exposition (precise definitions, stated theorems, proofs, statuses), not its content or length."
            if exemplar else "")


def explanation_path(started):
    return f"explain/window-{int(started)}.md"


def explanation_instruction(root, started):
    """Every window ends with a page its owner can read without being an expert."""
    config, _ = load(root)
    language = (config.get("explain_language") or config.get("report_language") or "").strip()
    return (f"\nBefore you publish the window report, write {explanation_path(started)}"
            + (f" in {language}" if language else "") + ": the window in plain words, as the research-report "
            "skill describes. The report is refused without it.")


def require_explanation(root, started):
    path = Path(root) / explanation_path(started)
    text = path.read_text().strip() if path.resolve() == path and path.is_file() else ""
    title, _, body = text.partition("\n")
    if not title.startswith("# ") or not 200 <= len(body.strip()) <= 4000:
        raise ValueError(f"First write {explanation_path(started)}: a '# Title' and 200 to 4000 characters that "
                         "explain the window in plain words, as the research-report skill describes")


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


def publish_markdown(store, path, started=None, revises=None):
    body = path.read_text().strip()
    first, _, remainder = body.partition("\n")
    if not first.startswith("# ") or not first[2:].strip() or not remainder.strip() or len(body) > 64000:
        raise ValueError("Write a report of up to 64000 characters with a Markdown title and body")
    title = first[2:].strip()[:500]
    markdown = digest(body)
    artifact = store.artifact("reports/published", markdown)
    identifier = digest([markdown, started])

    def publish(state):
        if revises is not None and not any(item.get("record", {}).get("id") == revises
                                           and item["record"].get("kind") == "report" for item in state.memory):
            raise ValueError("--revises names no published report")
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
        if revises is not None:
            record["revises"] = revises
        return {"kind": "memory", "category": "knowledge", "goal": "main", "text": title, "record": record}

    store.commit(publish)
    return identifier
