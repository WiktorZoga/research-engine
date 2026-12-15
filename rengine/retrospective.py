"""How the last windows went, so that the team can propose changes to its own instructions.

Only counts from the journal. What they mean, and any change to GUIDANCE.md, is for people.
"""
import time

from . import dashboard_activity, dashboard_model, knowledge, native


def windows(store, state, last=5):
    reports = knowledge.notebook(state)["reports"]
    acts = dashboard_activity.entries(state, dashboard_model.Journal(state), reports)
    spans = dashboard_activity.windows(state, reports, native.budget(store), time.time())
    return [{"window": span["number"], "minutes": round((span["to"] - span["from"]) / 60),
             **dashboard_activity.process(state, [act for act in acts if span["from"] <= act["at"] <= span["to"]])}
            for span in spans[-last:]]
