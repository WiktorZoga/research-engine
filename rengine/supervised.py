"""An independent model review of an exact proof version."""
import re
import time

from .store import atomic, digest


CITED = re.compile(r"\b[0-9a-f]{8,64}\b")
SCRIPT = re.compile(r"[\w-]+\.(?:py|c|lean)\b")


def cited(state, claim):
    """Results the text names by id without declaring them as dependencies."""
    content = state.nodes[claim]["content"]
    found = set()
    for prefix in CITED.findall(f"{content['statement']}\n{content['proof'] or ''}"):
        match = [key for key in state.nodes if key.startswith(prefix)]
        if len(match) == 1:
            found.add(match[0])
    return found - state.ancestors(claim) - {claim}


def scripts(state, text):
    """The newest recorded run of each script the text names, and the names with no run.

    The Verifier's own runs stay out: a second reviewer must not see its work.
    """
    runs = {}
    for item in state.memory:
        name = item["category"] == "experiment" and item["experiment"].get("script")
        if name and item.get("researcher") != "verifier":
            runs[name] = item["experiment"]
    names = sorted(set(SCRIPT.findall(text)))
    return {name: runs[name] for name in names if name in runs}, [name for name in names if name not in runs]


def fenced(text):
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence}\n{text.rstrip()}\n{fence}"


def export(store, claim, path):
    state = store.snapshot()
    node = state.nodes[claim]["content"]
    if not node["proof"] or state.excluded(claim):
        raise ValueError("Choose a current candidate with a proof")
    if path.name != f"{claim}.input.md":
        raise ValueError("Name the review packet CLAIM.input.md")
    sections = [f"# Review of {claim}"]
    dependencies = sorted(state.ancestors(claim))
    others = sorted(cited(state, claim))
    for key in [claim, *dependencies, *others]:
        node = state.nodes[key]["content"]
        sections.extend(["## Candidate" if key == claim else
                         f"## {'Dependency' if key in dependencies else 'Cited, not declared as a dependency:'} {key}",
                         f"### Statement\n\n{node['statement']}", f"### Proof\n\n{node['proof'] or 'None recorded.'}"])
        if node.get("definitions"):
            sections.append("### Definitions\n\n" + "\n".join(
                f"- {name} — {definition}" for name, definition in node["definitions"].items()))
        if node.get("references"):
            sections.append("### External references\n\n" + "\n".join(
                f"- {reference}" for reference in node["references"]))
    runs, missing = scripts(state, "\n".join(
        f"{state.nodes[key]['content']['statement']}\n{state.nodes[key]['content']['proof'] or ''}"
        for key in [claim, *dependencies]))
    for name, run in runs.items():
        sections.extend([f"## Script {name}", f"Run with seed {run['seed']}, outcome {run['outcome']}.",
                         f"### Source\n\n{fenced(run['source'])}", f"### Output\n\n{fenced(run['stdout'])}"])
    if missing:
        sections.append("## Named but not in this packet\n\n" + "\n".join(f"- {name}" for name in missing))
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
