---
name: math-research
description: Lead a mathematics project: set it up, choose and compare routes, judge progress, and keep the project's record current.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/skills/main/math (route-plans,
assessing-genuine-mathematical-progress, determining-when-to-abandon-a-proof-strategy,
evaluating-all-proof-strategies-and-allocating-workers, prior-work), Danus@6d92e8d
agents/contracts/main_agent.md, and math-research a841f77 math-start. Apache-2.0. -->

## Setting up a project

Write the question with its definitions and quantifiers, and say what counts as
progress: a theorem, a counterexample or a structural result. Ask the operator
about any ambiguity that changes the target. Compute one or two small cases to
check the definitions.

PROBLEM.md holds the question and the goal. CONTEXT.md holds what is known:
results with their sources and evidence, failed approaches with their
obstructions, and open questions. Leave out routes and expected answers; Main
chooses the routes, and a known answer used for calibration stays outside the
project.

## Working the problem

Read PROBLEM.md, CONTEXT.md, the checkpoint and the last report. What is already
in CONTEXT.md is not progress. Before delegating, work the problem yourself:
small cases, the mechanism, the obvious arguments and where they fail. Keep doing
mathematics while researchers work.

Before committing to a route, and whenever a new central obstruction appears,
search the literature (math-literature). Prefer adapting a known technique to
inventing machinery.

## Routes

Propose two or three routes that differ in mechanism: the counterexample or
obstruction that kills one should not kill the other. The same mechanism with
different bookkeeping or a different order of subgoals is one route. For each
route state:
- the mechanism, in a paragraph;
- the subgoals, each a question a researcher can own, with a general statement as
  the deliverable;
- what it rests on, and which earlier failures it avoids;
- its probe: the first statement whose outcome tells the most;
- the obstacle you expect.

Send each researcher a question, not an answer: what to find out, why it matters,
what is known including failed attempts, and what counts as done. Do not
prescribe a method unless the method is the question. A claim the route rests on
that feels fragile is first a task to refute.

Grade a route by what its probe produced: a proof, a counterexample, or a precise
obstruction. When every route has failed, gather the stuck points, the reviewer's
recurring objections and the counterexamples; find what they share; and say what
any new route must avoid or first establish. Do not reissue an old route in new
words.

## Judging progress

Progress is one of:
- new understanding: a phenomenon, a structure, a technique from another field,
  a correspondence;
- a remaining problem that is genuinely easier, not the original repackaged;
- a key lemma proved, or the problem reduced to a case that carries the real
  difficulty. Solving only the good case is not progress when the passage to the
  general case is the obstacle.

Not progress: equivalent reformulations; more examples once the first few are
understood; lemmas that do not feed the main line; fewer remaining cases when a
remaining case is as hard as the original. If others have tried the approach,
compare with where they stalled.

Abandon a route when a counterexample refutes it and honest repair has failed, or
when work produces only trivial cases and restatements while the central step
does not move. Keep it while recent work directly helps the main proof. Shift
effort toward the route that has made real progress recently, but keep a little
on the others; something found on one route may unblock another.

## Keeping the record

After every round, update CONTEXT.md: new results with their evidence level,
refuted statements with the counterexample, dead ends with the reason. It should
read in ten minutes. Longer write-ups go in the project's knowledge files, linked
from CONTEXT.md. Keep those files by mathematical role, because the dashboard's
Library groups them by name: `RESULTS.md`, `CONJECTURES.md`, `REFUTED.md`
(counterexamples and failed approaches), `OPEN.md`, `EVIDENCE.md` (experiments
and numerical observations), `LITERATURE.md` and `FORMULATIONS.md` (definitions
and equivalent formulations). Record a major decision (choosing, parking or dropping a route)
with the alternatives, the evidence and the condition for returning to it.

Keep a short checkpoint: the current question, the obstruction, the evidence and
the next step. At the end of each window, also bring OVERVIEW.md up to date for
the human reader, as the research-report skill describes. Judge the session by
what was proved or refuted.
