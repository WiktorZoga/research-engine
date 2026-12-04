---
name: math-literature
description: Find and read the literature behind a step, and check that a theorem's exact hypotheses hold in our setting.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/skills/worker/search-math-results,
agents/skills/main/math/prior-work, agents/skills/verify/check-referenced-statements,
and math-research a841f77 math-literature. Apache-2.0. -->

Search early, and again whenever a step might be known. First say what a useful
result would have to state, then search for it.

- Phrase queries as statements, and also by mechanism ("a compactness argument
  that survives losing X"). Search beyond the problem's own vocabulary: nearby
  variants, stronger and weaker hypotheses, other fields. Say what the transfer
  idea is.
- Follow references and citing papers of a key paper.
- A failed search is an outage, not evidence that nothing exists.
- Search for impossibility only for a mature, repeatedly failed subproblem, or
  when asked.

A hit is a lead until you have read it. Read the theorem in the primary text,
then its definitions in the paper's own context; the same words often mean
different things in different fields. Check the version and any corrigendum,
the hypotheses, quantifiers and constants. Read the proof too, for techniques
that could carry over. A partial result deserves a failure analysis: which extra
hypotheses its method needs and where it breaks without them. Read at least one
paper before rejecting a new direction.

Record each source you rely on: what it proves, where (version and theorem
number), and whether it applies here: which hypotheses hold, and which fails if
it does not. A source on the project's do-not-cite list is out whatever the
search returns.
