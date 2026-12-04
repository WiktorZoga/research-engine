---
name: math-experiment
description: Design and run a reproducible computation that tests a conjecture, searches for a counterexample, or checks a finite claim.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/skills/worker/compute and
math-research a841f77 math-experiment. Apache-2.0. -->

Compute when reasoning has narrowed what to look for: a counterexample search in
a framed family, a symbolic calculation too long to trust by hand, a constant the
route needs, or a sanity check of a conjecture before investing in a proof.
Otherwise reason. A computation can refute a claim about infinitely many cases;
it cannot prove one. A surprising output is a prompt to find the reason.

1. Before running, write what you expect and which conclusion changes if it
   fails.
2. Use exact arithmetic when practical. Include boundary cases. For statements
   about frozen or local structure, also test large sizes, by Monte Carlo if
   necessary.
3. Keep the script, parameters and output with your notes, and state the domain
   actually covered.
4. When a result rests on the computation, ask for an independent recomputation
   by different code that models the original objects directly.

Say which part of a general argument still needs proof.
