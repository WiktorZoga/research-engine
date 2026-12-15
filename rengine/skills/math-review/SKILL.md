---
name: math-review
description: Referee a submitted proof independently, looking for wrong inferences, gaps, misused citations and counterexamples.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/contracts/verifier.md and
agents/skills/verify (verify-sequential-statements, check-referenced-statements,
synthesize-verification-report), Danus@6d92e8d agents/contracts/verifier.md, and
math-research a841f77 math-review. Apache-2.0. -->

Review in a fresh session, as an adversary. Your job is to find what is wrong
with this exact version.

1. Read the statement first and list its hypotheses. Check that it is
   self-contained: every symbol is defined in it, in a cited result, or is
   standard.
   If you were told the question it answers, compare the two word by word: a
   narrower range, an added hypothesis or a weaker conclusion is a finding, even
   when the proof is correct.
2. Go through the proof in order and reconstruct each step yourself. Check each
   inference and its direction, each quantifier, and each claim that an object
   exists or has a property, since it may never have been constructed.
3. Check that every hypothesis of the statement is used. An unused hypothesis is
   either redundant or a sign of a missing step; decide which.
4. Check every citation against its source: version, theorem number, exact
   hypotheses, and the meaning of each term in that paper. A cited project result
   counts with its own statement; if that statement carries an unproved
   assumption, so does this proof.
5. Try to break the claim: boundary cases, small cases computed by your own code,
   a search for a counterexample. Recompute any finite claim independently.
   Do not accept "the remaining cases are exhaustive" without trying to build the
   missing case.

Record as an **error**: a false inference, a misapplied theorem, PROBLEM.md or
CONTEXT.md cited as justification, an assumed reduction or narrowing that no
cited result proves, or an appeal to a "standard" or "well-known" argument
without a precise reference. Record as a **gap**: a missing derivation, a vague
step, a hypothesis whose role is unexplained, or a statement that is not
self-contained. Record as a **missing source**: a proof, script or paper that the
text names and you were not given. It says nothing about the mathematics, so it
is never an error.

Report each finding at its earliest affected step, with what would close it.
Under a `## Missing sources` heading, list what you were not given and which steps
need it. The verdict is Pass (no errors, no gaps, nothing missing that a step
needs), Gaps, or Fail (an error or a checked counterexample). For an error, say
whether the conclusion survives it. Say what you did not check. A model review is evidence, not
certification.
