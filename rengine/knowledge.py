"""Literature tools, saved mathematical knowledge and projections of the project journal."""
import re
import time
from threading import Event

from jsonschema import Draft202012Validator

from . import literature, researcher, synthesis, tools
from .project import load
from .store import LADDER, State, digest, rank

DISCOVERY = {"arxiv": "literature", "matlas": "theorem_search",
             "references": "citations", "citing": "citations", "related": "citations"}


def run_tool(store, name, args, *, public=False, researcher_name=None):
    profile = researcher.profile(store, researcher_name) if researcher_name else {}
    config, _ = load(store.root)
    policy = config.get("tools", {})
    state = store.snapshot()
    cached = name in {"article", "article_pdf"} and tools.cached_article(
        state, args["id"], "pdf" if name == "article_pdf" else "html")
    if not cached:
        if not public:
            raise ValueError("This operation sends a public identifier or query. Use --public to proceed.")
        if name in {"literature", "theorem_search"} and not tools.public_query(name, args["query"], policy):
            raise ValueError("The query is outside the project's approved public search scope")
    else:
        policy = {**policy, "literature": True}
    answer, effects = tools.execute(state, policy, name, args, Event())
    if not cached:
        receipt = {"source": answer["source"]} if answer.get("source") else answer
        store.commit(lambda current: {
            "kind": "research_tool", "at": time.time(), "name": name, "arguments": args,
            "goal": profile.get("goal", ""), "researcher": researcher_name,
            "answer": receipt, "effects": [effect for effect in effects if effect not in current.memory],
        })
    return answer


def discover(store, via, query, **options):
    query = query.strip()
    args = {"id": query, "relation": via} if DISCOVERY[via] == "citations" else {"query": query}
    return run_tool(store, DISCOVERY[via], args, **options)


def article(store, identifier, format, offset, page, **options):
    if page is not None and (format != "pdf" or offset):
        raise ValueError("A physical page requires PDF format and no text offset")
    answer = run_tool(store, "article_pdf" if format == "pdf" else "article",
                      {"id": identifier, "offset": offset}, **options)
    if "error" in answer:
        return answer
    material = tools.cached_article(store.snapshot(), answer["source"]["id"], format)
    if page is None:
        text = material["text"]
        end = offset + 8000
        return {"source": answer["source"], "text": text[offset:end],
                "next": end if end < len(text) else None,
                **({"sections": list(material["sections"])} if material.get("sections") and not offset else {})}
    pages = material["text"].split("\f")
    if not 1 <= page <= len(pages) or not pages[page - 1].strip():
        raise ValueError("That physical PDF page is unavailable in the extracted text")
    return {"source": answer["source"], "page": page, "text": pages[page - 1]}


def schema(required, optional=None):
    return {**tools.fields(required), "properties": {**required, **(optional or {})}}


TITLE = tools.text(500)
BODY = tools.text(24000)
SHORT = tools.text(1200)
ID = tools.text(240)
KEY = tools.KEY


def array(item, limit=32):
    return {"type": "array", "items": item, "maxItems": limit}


CITE = tools.fields({"source": ID, "result": KEY})
EVIDENCE = {"anyOf": [CITE, tools.fields({"claim": KEY}), tools.fields({"memory": KEY})]}
LOCATION = schema({"label": tools.text(240), "quote": SHORT},
                  {"section": SHORT, "page": {"type": "integer", "minimum": 1}})
SCHEMAS = {
    "literature_note": schema({"title": TITLE, "source": ID, "body": BODY}, {"cites": array(CITE)}),
    "result": schema({"source": ID, "location": LOCATION, "statement": tools.text(4000), "assumptions": array(SHORT)},
                     {"body": BODY}),
    "technique": schema({"title": TITLE, "body": BODY},
                        {"cites": array(CITE), "assumptions": array(SHORT)}),
    "application": schema({
        "basis": KEY, "gap": SHORT, "body": BODY, "outcome": {"enum": ["used", "rejected", "open"]},
        "hypotheses": array(tools.fields({"assumption": SHORT, "justification": BODY})),
    }, {"claim": KEY}),
    "insight": schema({"title": TITLE, "text": BODY,
                       "type": {"enum": ["heuristic", "mechanism", "analogy", "warning", "conjecture-intuition"]}},
                      {"evidence": array(EVIDENCE)}),
    "exposition": schema({"claim": KEY, "plain": BODY, "significance": BODY,
                          "idea": {"type": "array", "items": BODY, "minItems": 1, "maxItems": 16},
                          "limits": BODY}, {"example": BODY, "evidence": array(EVIDENCE)}),
    "report": schema({"title": TITLE, "body": BODY,
                      "window": tools.fields({"from": {"type": "number", "minimum": 0},
                                             "to": {"type": "number", "minimum": 0}})},
                     {"cites": array(CITE), "proved": array(KEY), "insights": array(KEY),
                      "dead_ends": array(tools.fields({"text": BODY, "memory": KEY})),
                      "next_steps": array(BODY)}),
}


def saved(state):
    return {item["record"]["id"]: item["record"] for item in state.memory if "record" in item}


def sources(state):
    catalog = {}
    for item in state.memory:
        if source := item.get("source"):
            identifier = source["id"]
            catalog[identifier] = {**catalog.get(identifier, {}), **source}
        if lead := item.get("lead"):
            identifier = lead["arxiv_id"]
            source = catalog.setdefault(identifier, {"id": identifier, "title": lead.get("title", ""),
                                                     "url": f"https://arxiv.org/abs/{identifier}"})
            hints = source.setdefault("leads", {})
            hints[lead.get("theorem_id", "")] = lead.get("theorem", "")
        if material := item.get("article"):
            identifier = material["id"]
            source = catalog.setdefault(identifier, {"id": identifier, "url": material["url"]})
            format = material.get("format", "html")
            source.setdefault("texts", {})[format] = {key: material[key] for key in
                                                      ("url", "source_sha256", "truncated") if key in material}
            source["inspected"] = True
        if graph := item.get("citation_graph"):
            source = catalog.setdefault(graph["work"]["id"], graph["work"].copy())
            source.setdefault("relations", {})[graph["relation"]] = [
                candidate["id"] for candidate in graph["citations"]]
    for source in catalog.values():
        if literature.VERSIONED_ID.fullmatch(source["id"]):
            source["version"] = source["id"].rsplit("v", 1)[-1]
        source.setdefault("inspected", False)
        source["results"] = []
    for record in saved(state).values():
        if record["kind"] == "result":
            catalog[record["source"]]["results"].append(record)
        if record["kind"] == "literature_note":
            catalog[record["source"]]["note"] = {key: record[key] for key in ("id", "body", "author", "at")}
    return catalog


def normal(text):
    return " ".join(text.split())


def locate(state, source, location):
    """Bind the quotation to retrieved bytes and, for PDF, a physical page."""
    if not literature.VERSIONED_ID.fullmatch(source):
        raise ValueError("A sourced theorem needs an exact arXiv version")
    page = location.get("page")
    format = "pdf" if page else "html"
    material = tools.cached_article(state, source, format)
    if not material or not material.get("source_sha256"):
        raise ValueError(f"Retrieve the versioned {format} source before saving a result")
    text = material["text"]
    section = location.get("section", "").strip()
    anchor = None
    if page:
        pages = text.split("\f")
        text = pages[page - 1] if page <= len(pages) else ""
    elif section in material.get("sections", {}):
        start, end = material["sections"][section]
        text = text[start:end]
        anchor = "#" + section
    elif len(section) >= 4 and normal(section) in normal(text):
        text = normal(text).split(normal(section), 1)[1][:30_000]
    else:
        raise ValueError("Use the HTML section ID or its exact heading")
    quote = normal(location["quote"])
    text = normal(text)
    nearby = text.casefold()
    start = text.find(quote)
    label = normal(location["label"]).casefold()
    if not label or len(quote) < 12 or start < 0 or label not in nearby[
            max(0, start - 5000):start + len(quote) + 5000]:
        raise ValueError("The quotation and theorem label do not match the extracted passage")
    return {**location, "source": source, "format": format, "source_sha256": material["source_sha256"],
            **({"anchor": anchor} if anchor else {})}


def evidence(state, records, references):
    checked = []
    for reference in references:
        if "source" in reference:
            result = records.get(reference["result"], {})
            if result.get("kind") != "result" or result["source"] != reference["source"]:
                raise ValueError("Citation needs a saved result from the stated source")
            reference = {**reference, "locator": result["locator"]}
        elif "claim" in reference and reference["claim"] not in state.nodes:
            raise ValueError("Unknown evidence claim")
        elif "memory" in reference and not any(digest(row) == reference["memory"] for row in state.memory):
            raise ValueError("Unknown evidence note")
        checked.append(reference)
    return checked


def validate_record(state, draft):
    kind = draft.get("kind")
    content = {key: value for key, value in draft.items() if key != "kind"}
    if kind not in SCHEMAS:
        raise ValueError(f"Expected a knowledge record of type {', '.join(SCHEMAS)}")
    error = next(Draft202012Validator(SCHEMAS[kind]).iter_errors(content), None)
    if error:
        raise ValueError(f"Invalid {kind} record: {error.message}")
    if any(isinstance(value, str) and not value.strip() for value in content.values()):
        raise ValueError("Knowledge record fields must contain text")
    records = saved(state)
    if "source" in content and content["source"] not in sources(state):
        raise ValueError("Unknown source. Retrieve public metadata or the versioned text first.")
    if content.get("claim") is not None and content["claim"] not in state.nodes:
        raise ValueError("Unknown project claim")
    if "cites" in content:
        content["cites"] = evidence(state, records, content["cites"])
    if "evidence" in content:
        content["evidence"] = evidence(state, records, content["evidence"])
    if kind == "result":
        content["locator"] = locate(state, content["source"], content.pop("location"))
        content["status"] = "unreviewed"
    elif kind == "application":
        basis = records.get(content["basis"], {})
        if basis.get("kind") not in {"result", "technique"}:
            raise ValueError("An application needs a saved theorem or technique")
        assumptions = {row["assumption"] for row in content["hypotheses"]}
        expected = set(basis.get("assumptions", []))
        if len(assumptions) != len(content["hypotheses"]) or assumptions - expected or (
                content["outcome"] == "used" and assumptions != expected):
            raise ValueError("A used result needs one justification for every recorded assumption")
        content["status"] = "unreviewed"
        if basis["kind"] == "result":
            content["cites"] = evidence(state, records, [{"source": basis["source"], "result": basis["id"]}])
    elif kind == "insight":
        content["confidence"] = "speculative"
    elif kind == "exposition":
        content.update({"revision": 1, "status": "unreviewed"})
    elif kind == "report":
        window = content["window"]
        if not window["from"] <= window["to"] <= time.time() + 1:
            raise ValueError("Report needs an ordered UTC timestamp window ending by now")
        if any(key not in state.nodes or state.excluded(key) or state.assessment(key)["needs_review"]
               or state.status(key) not in LADDER[3:] for key in content.get("proved", [])):
            raise ValueError("Report proved entries need currently reviewed or certified results")
        if any(records.get(key, {}).get("kind") != "insight" for key in content.get("insights", [])):
            raise ValueError("Report references an unknown insight")
        evidence(state, records, [{"memory": item["memory"]} for item in content.get("dead_ends", [])])
    return {"kind": kind, **content}


def save(store, draft, researcher_name=None):
    profile = researcher.profile(store, researcher_name) if researcher_name else {}
    author = {"researcher": researcher_name, "model": profile.get("model")}
    goal = profile.get("goal", "")
    identifier = None

    def publish(state):
        nonlocal identifier
        record = validate_record(state, draft)
        identifier = digest({"record": record, "goal": goal, "author": author})
        if identifier in saved(state):
            return None
        record.update({"id": identifier, "author": author, "goal": goal, "at": time.time()})
        text = next(record[key] for key in ("title", "statement", "gap", "plain", "text") if key in record)
        return {"kind": "memory", "category": "knowledge", "goal": goal, "researcher": researcher_name,
                "text": text, "record": record}

    store.commit(publish)
    return identifier


# The Library groups knowledge notes by their mathematical role, read from the file name.
SHELVES = (
    ("results", ("RESULT", "THEOREM", "LEMMA")),
    ("conjectures", ("CONJECTUR", "HYPOTHES")),
    ("refuted", ("REFUT", "COUNTEREX", "FAIL", "ATTEMPT", "DEAD")),
    ("open", ("OPEN", "QUESTION", "DIRECTION")),
    ("evidence", ("EVIDENCE", "EXPERIMENT", "NUMERIC", "COMPUTATION")),
    ("literature", ("LITERATURE", "SOURCE", "BIBLIO", "REFERENCE")),
    ("definitions", ("FORMULATION", "DEFINITION", "NOTATION", "GLOSSARY")),
)


def shelf(name):
    stem = name.removesuffix(".md").upper()
    if stem == "README":
        return "guide"
    return next((key for key, words in SHELVES if any(word in stem for word in words)), "other")


def note_card(path):
    with path.open(encoding="utf-8", errors="replace") as stream:
        text = stream.read(20000)
    lines = text.strip().splitlines()
    title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else path.stem
    body = "\n".join(lines[1:] if lines and lines[0].startswith("# ") else lines).strip()
    summary = body.split("\n\n", 1)[0].strip() if body else ""
    return {"name": path.name, "title": title[:300], "summary": summary[:600], "shelf": shelf(path.name)}


def library(state, root=None):
    notes = []
    if root is not None:
        for path in sorted((root / "knowledge").glob("*.md")):
            if path.resolve() == path and path.is_file() and path.stat().st_size <= 4 * 1024 * 1024:
                notes.append(note_card(path))
    return {"revision": len(state.events), "notes": notes,
            "literature": {"sources": list(sources(state).values())}}


def index(state):
    return {"revision": len(state.events), "entries": [row for row in saved(state).values()
            if row["kind"] in {"technique", "application", "insight"}]}


def notebook(state):
    reports = [reviewed(state, row) for row in saved(state).values() if row["kind"] == "report"]
    return {"revision": len(state.events), "reports": reports, "pending": synthesis.pending(state, reports)}


def reviewed(state, record):
    rows = [row for row in state.memory if row["category"] == "report_review" and row["target"] == record["id"]]
    return {**record, "status": rows[-1]["review"]["verdict"] if rows else "unreviewed",
            "reviews": [{key: row[key] for key in ("reviewer", "review", "reported_execution", "at")} for row in rows]}


def show(state, kind, identifier, *, revision=None, view=None):
    if revision is not None:
        if not 0 <= revision <= len(state.events):
            raise ValueError("Unknown journal revision")
        if revision != len(state.events):
            state = State(state.events[:revision])
    if kind == "source":
        return sources(state).get(identifier)
    if kind == "result" and identifier in state.nodes:
        claim = state.nodes[identifier]["content"]
        if view == "exposition":
            return next((reviewed(state, row) for row in reversed(list(saved(state).values()))
                         if row["kind"] == "exposition" and row["claim"] == identifier), None)
        return {"id": identifier, "status": state.status(identifier),
                **(state.assessment(identifier) if view == "evidence" else claim)}
    record = saved(state).get(identifier)
    if record and record["kind"] == kind and kind in {"exposition", "report"}:
        return reviewed(state, record)
    return record if record and record["kind"] == kind else None


def proof_references(state, applications):
    records = saved(state)
    references = []
    for identifier in applications:
        application = records.get(identifier, {})
        if application.get("kind") != "application" or application.get("outcome") != "used":
            raise ValueError("A proof reference needs a saved application marked used")
        basis = records[application["basis"]]
        if basis["kind"] != "result":
            raise ValueError("Cite the actual external theorem applied in the proof")
        location = basis["locator"]
        references.append({"arxiv_id": basis["source"], "locator": location["label"], "result": basis["id"],
                           "claimed_statement": basis["statement"], "location": location,
                           "application": identifier, "hypotheses": application["hypotheses"]})
    return references


def context(store, gap, researcher_name):
    if not 1 <= len(gap.strip()) <= 2000:
        raise ValueError("Describe one mathematical obstacle in up to 2000 characters")
    state = store.snapshot()
    profile = researcher.profile(store, researcher_name)
    scoped = [row for row in reversed(state.memory) if row.get("goal") in {"", profile["goal"]}
              and "article" not in row and "source" not in row and "citation_graph" not in row
              and "lead" not in row and not (row.get("commit") or row.get("content_hash"))
              and row["category"] not in {"researcher_assignment", "report_request", "report_review"}]
    clues = rank(gap, scoped, 6)
    checkpoint = researcher.checkpoint(store, state, researcher_name)
    records = saved(state)
    linked = {identifier for row in clues if (record := row.get("record")) for identifier in
              [record.get("basis"), *(cite.get("result") for cite in record.get("cites", []))]
              if identifier in records}
    return {
        "gap": gap, "assignment": researcher.assignment(state, researcher_name) or profile["assignment"],
        "guidance": (store.root / "GUIDANCE.md").read_text()[-2500:],
        "checkpoint": checkpoint,
        "relevant": [context_entry(row) for row in clues],
        "linked_results": [record_excerpt(records[key]) for key in sorted(linked)[:4]],
        "leads": [{key: value for key, value in row.items() if key != "abstract"}
                  for row in rank(gap, [item.get("source") or item["lead"] for item in state.memory
                                        if "source" in item or "lead" in item], 3)],
    }


def context_entry(row):
    if "record" not in row:
        return {"kind": row["category"], "id": digest(row), "text": row["text"][:1500]}
    return record_excerpt(row["record"])


def record_excerpt(record):
    return {key: record[key][:1800] if isinstance(record[key], str) else record[key] for key in
            ("kind", "id", "title", "statement", "assumptions", "locator", "body", "gap",
             "basis", "outcome", "text", "status") if key in record}
