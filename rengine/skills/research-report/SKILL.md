---
name: research-report
description: Write a report that tells a mathematician what the project established, where it is stuck, and what deserves attention next.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/contracts/reporter.md and
agents/skills/reporter, Danus@6d92e8d agents/skills/human-summary/REPORT_WRITER_PROMPT.md. Apache-2.0. -->

Read the latest checkpoints, proofs, reviews, experiments and CONTEXT.md. Write
in the language the operator uses.

1. **Question and motivation.** What was asked and why it matters.
2. **Known before.** Relevant prior results, including those supplied at the
   start, with sources.
3. **New results.** Each with its statement, the idea of its proof, and its
   evidence level: computation (with its domain), unreviewed proof, model review,
   or independent certification.
4. **Conjectures.** The evidence for each, its range, and any failed
   generalization.
5. **Failed approaches.** Only those whose obstruction changed a decision.
6. **Open questions and the next step.**

Explain the mechanism of each result with a small example or the decisive step.
Introduce notation before using it. For a partial result give the strongest
statement established and the missing inference. Keep known, new, conjectured
and open apart. Cut repetition and praise; keep an identifier only where the
reader needs it to check something. Leave sessions, models and timings out, or
put them in a short appendix.

The report is good when someone returning after a week can repeat the main
claims, see why they hold, and choose the next mathematical step.
