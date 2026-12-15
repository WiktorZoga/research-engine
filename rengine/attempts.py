"""What was tried on a question, how it ended, and when it would be worth another try.

An attempt is the author's own account, recorded in the journal. It is not evidence for or
against a statement: a proof still needs a review and a refutation still needs a checked
counterexample.
"""
import re
import time

from .store import rank

OUTCOMES = {"proved": "The question has an answer: a proof was submitted",
            "refuted": "The statement is false: a counterexample was found",
            "blocked": "The method failed at a named obstacle",
            "open": "Stopped before the method was decided"}
FIELDS = {"Question": "question", "Method": "method", "Outcome": "outcome",
          "Obstacle": "obstacle", "Retry when": "retry"}
LAYOUT = ("Use five sections in this order: '## Question', '## Method', '## Outcome' (one of "
          + ", ".join(OUTCOMES) + "), '## Obstacle', '## Retry when'. Each needs text of at most 2000 "
          "characters; write 'None' where there is nothing to say.")


def read(text):
    parts = re.split(r"^## +(.+?)[ \t]*$", text.strip(), flags=re.MULTILINE)
    if parts[0].strip() or parts[1::2] != list(FIELDS):
        raise ValueError(LAYOUT)
    row = {FIELDS[name]: body.strip() for name, body in zip(parts[1::2], parts[2::2])}
    row["outcome"] = row["outcome"].lower().rstrip(".")
    if row["outcome"] not in OUTCOMES or any(not 1 <= len(value) <= 2000 for value in row.values()):
        raise ValueError(LAYOUT)
    if row["outcome"] == "blocked" and any(row[key].lower().rstrip(".") == "none" for key in ("obstacle", "retry")):
        raise ValueError("A blocked attempt names its obstacle and what would make it worth another try")
    return row


def record(store, name, path, claims=()):
    row = read(path.read_text())

    def build(state):
        if unknown := [claim for claim in claims if claim not in state.nodes]:
            raise ValueError(f"Unknown result {unknown[0]}")
        if row["outcome"] == "proved" and not claims:
            raise ValueError("Name the submitted proof with --claim CLAIM")
        asked = latest_question(state, name)
        event = {"kind": "memory", "category": "attempt", "goal": "main", "researcher": name,
                 "text": row["question"], "attempt": {**row, "claims": list(claims),
                                                      "asked_at": asked["at"] if asked else None}}
        if any(item["category"] == "attempt" and item["attempt"] == event["attempt"]
               and item["researcher"] == name for item in state.memory):
            return None
        return {**event, "at": time.time()}

    store.commit(build)


def latest_question(state, name):
    return next((item for item in reversed(state.memory) if item["category"] == "researcher_assignment"
                 and item.get("researcher") == name), None)


def unanswered(state, name):
    """The researcher's last question if nothing says how it ended: no attempt and no submission since.

    Questions from before attempts were recorded carry no criterion and are left alone.
    """
    asked = latest_question(state, name)
    if not asked or "\nDone when: " not in asked["text"]:
        return None
    ended = any(item["category"] == "attempt" and item["researcher"] == name and item["at"] >= asked["at"]
                for item in state.memory)
    ended = ended or any(event["kind"] == "claim" and event.get("researcher") == name
                         and event.get("at", 0) >= asked["at"] for event in state.events)
    return None if ended else asked["text"]


def rows(state):
    """Recorded attempts, newest first."""
    return [{**item["attempt"], "researcher": item["researcher"], "at": item["at"]}
            for item in reversed(state.memory) if item["category"] == "attempt"]


def earlier(root):
    """Failures written in knowledge/REFUTED.md: each table row under its heading."""
    path = root / "knowledge" / "REFUTED.md"
    if path.resolve() != path or not path.is_file():
        return []
    found, heading, columns = [], "", None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            heading, columns = line.lstrip("# ").strip(), None
        elif line.startswith("|"):
            # A pipe inside TeX is written \| or inside $…$; only the others separate cells.
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|(?=(?:[^$]*\$[^$]*\$)*[^$]*$)", line.strip())[1:-1]]
            if columns is None:
                columns = cells
            elif not all(re.fullmatch(r":?-+:?", cell) for cell in cells) and len(cells) == len(columns):
                found.append({"title": cells[0], "section": heading,
                              "details": [[name, cell] for name, cell in zip(columns[1:], cells[1:]) if cell]})
        else:
            columns = None
    return found


def related(store, state, question, limit=5):
    """Attempts and recorded failures closest to a question by their words; a lead, not a verdict."""
    documents = rows(state) + earlier(store.root)
    return rank(question, documents, limit)


def brief(found):
    """Related attempts in a few lines each, for a session that is about to start."""
    lines = []
    for item in found:
        if "title" in item:
            text = item["title"] + "".join(f" {name}: {value}" for name, value in item["details"])
            lines.append(f"- [knowledge/REFUTED.md] {text}"[:600])
        else:
            lines.append((f"- [{item['outcome']}] {item['question']} Method: {item['method']} "
                          f"Obstacle: {item['obstacle']} Retry when: {item['retry']}")[:900])
    return lines
