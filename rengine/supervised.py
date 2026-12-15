"""An independent model review of an exact proof version."""
import time

from .store import atomic, digest


def export(store, claim, path):
    state = store.snapshot()
    node = state.nodes[claim]["content"]
    if not node["proof"] or state.excluded(claim):
        raise ValueError("Choose a current candidate with a proof")
    if path.name != f"{claim}.input.md":
        raise ValueError("Name the review packet CLAIM.input.md")
    sections = [f"# Review of {claim}"]
    for key in [claim, *sorted(state.ancestors(claim))]:
        node = state.nodes[key]["content"]
        sections.extend([f"## {'Candidate' if key == claim else f'Dependency {key}'}",
                         f"### Statement\n\n{node['statement']}", f"### Proof\n\n{node['proof']}"])
        if node.get("definitions"):
            sections.append("### Definitions\n\n" + "\n".join(
                f"- {name} — {definition}" for name, definition in node["definitions"].items()))
        if node.get("references"):
            sections.append("### External references\n\n" + "\n".join(
                f"- {reference}" for reference in node["references"]))
    atomic(path, ("\n\n".join(sections) + "\n").encode())


def record(store, claim, path, reviewer):
    if path.name != f"{claim}.md" or not 1 <= len(reviewer.strip()) <= 120:
        raise ValueError("Name the review CLAIM.md and provide a reviewer")
    heading, _, notes = path.read_text().strip().partition("\n")
    verdict = heading.lower()
    notes = notes.strip()
    if verdict not in {"# pass", "# gaps", "# fail"} or not 1 <= len(notes) <= 24000:
        raise ValueError("Write # Pass, # Gaps or # Fail followed by nonempty review notes")
    review = {"verdict": verdict[2:], "gaps": [notes[:8000]] if verdict == "# gaps" else [],
              "errors": [notes[:8000]] if verdict == "# fail" else []}
    event = {"kind": "memory", "category": "supervised_review", "goal": "", "target": claim,
             "reviewer": reviewer.strip(), "review": review, "text": notes}
    identity = digest(event)

    def publish(state):
        if claim not in state.nodes or not state.nodes[claim]["content"]["proof"] or state.excluded(claim):
            raise ValueError("Choose a current candidate with a proof")
        for item in reversed(reviews(state, claim)):
            if item["reviewer"] == event["reviewer"]:
                if item.get("review_id") == identity:
                    return None
                break
        return {**event, "review_id": identity, "at": time.time()}

    store.commit(publish)


def reviews(state, claim):
    return [item for item in state.memory if item["category"] == "supervised_review"
            and item.get("target") == claim]


def reviews_all(state):
    return [item for item in state.memory if item["category"] == "supervised_review"]


def latest_by_reviewer(state, claim):
    """The newest verdict of each reviewer of a claim, in the order they first reviewed it."""
    latest = {}
    for item in reviews(state, claim):
        latest[item["reviewer"]] = item["review"]["verdict"]
    return latest


def combined(latest):
    """Fail if any reviewer's newest verdict fails, Gaps if any finds gaps, Pass if all pass."""
    verdicts = set(latest.values())
    return next((verdict for verdict in ("fail", "gaps", "pass") if verdict in verdicts), None)


def has_current_pass(state, claim):
    latest = {item["reviewer"]: item["review"]["verdict"] for item in reviews(state, claim)}
    return bool(latest) and all(verdict == "pass" for verdict in latest.values())
