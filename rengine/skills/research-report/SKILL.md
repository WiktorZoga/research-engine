---
name: research-report
description: Write a mathematical exposition of what the project has established, where it is stuck and what deserves attention next, as a window report or as OVERVIEW.md.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/contracts/reporter.md and
agents/skills/reporter, Danus@6d92e8d agents/skills/human-summary/REPORT_WRITER_PROMPT.md. Apache-2.0. -->

A report is a piece of mathematics written for a mathematician, not a log of
what the agents did. If project.toml names a `report_exemplar`, read it first:
it is this project's standard of exposition, not a template for content or
length. Someone returning after a week should be able to state the
main results precisely, see why they hold and how firmly, and choose the next
mathematical step. Write in the project's report language, with TeX for
mathematics.

## Kinds of text

- **Short note.** One result, refutation or finding: the precise statement,
  the definitions it needs, the proof or its decisive step, the status and what
  it changes. A page or two.
- **Window report.** What this window changed in the mathematics. It must stand
  on its own: give the definitions and the earlier results a reader needs to
  follow the new work, but only those.
- **Synthesis.** The state of the problem across many windows, for a reader who
  has not followed them: the model, the main theorems with proofs or proof
  ideas, the mechanisms and obstructions, what failed and why, the literature,
  numerics and the open problems. It is organized by mathematics, never by
  window, and may be long when the record is.
- **OVERVIEW.md.** The current state of the problem for a human reader. The
  dashboard shows it under the problem statement, so do not repeat PROBLEM.md.
  It covers the main results, the state of knowledge, the obstructions, open
  problems, directions and recent progress. Replace outdated text instead of
  appending, keep "Recent progress" to the last few windows with dates, and link
  `knowledge/` notes for detail instead of copying them. It should be readable
  in fifteen minutes.

- **The window in plain words.** `explain/window-N.md`, at the path your startup
  context gives, for the project's owner, who is not an expert. A `# Title` that
  states the main outcome, then half a page: what we know now that we did not
  know before, why it matters for the question, what was tried and failed and
  what that taught us, and what is still unknown. Explain each idea with an
  everyday picture or a small example before naming it. No claim ids, no unexplained
  symbols, no list of activities. Say "a reviewer model found no error", not "proved", for
  a model review. If the window found nothing new, say so. When a result accepted
  in this window changes the picture, also write `explain/CLAIM.md` (its full id)
  in the same style.

## Sources and statuses

Read PROBLEM.md, CONTEXT.md, OVERVIEW.md, the relevant `knowledge/` notes,
CHECKPOINT.md, every proof registered or revised in the window, its review
files, experiment records and the previous report. Take each status from the
journal (`rengine status PROJECT`) and the reviews, never from memory.

| Status | Meaning in the text |
| --- | --- |
| Lean certificate | accepted by an independent verifier against a frozen statement |
| model review: Pass | a referee model found no error or gap; not a formal proof |
| model review: Gaps or Fail | not established; say what the review found |
| unreviewed proof | written, not yet reviewed |
| exact computation | exhaustive over a stated finite range, by recorded code |
| Monte Carlo | statistical evidence, never a proof |

A report contains no result that is not in the records. When a proof is
incomplete, give the strongest statement established and the missing step.

## What a good report contains

Use what the material supports and leave out a section that would be empty. A
short window gives a short report, but every statement in it is precise.

1. **Provenance line.** Date, the window or records it covers, and whether any
   result has had human review.
2. **Summary.** A few numbered points a reader could repeat: the question, the
   main difficulty, what is established at which status, the obstruction, and
   where things stand.
3. **Model and definitions.** Define every object and every piece of notation
   before using it, as a theorem would. Include the motivation and the
   literature, separating what was read in the primary source from leads.
4. **The smallest example** that shows the central phenomenon: a configuration,
   a computed case, a counterexample.
5. **Results.** Each as a statement with its hypotheses, set as a bold
   **Theorem.**, **Lemma.**, **Proposition.** or **Conjecture.** paragraph
   (or the report language's word for it). Then the proof, or its idea with
   the decisive step, its status with a `[result](claim:ID)` link, the review's
   findings if any, and what the result does and does not imply. A table of
   results and statuses helps when there are more than a few.
6. **Obstructions and failed approaches.** The mechanism that defeats an
   approach, and a table of refuted statements with where each fails and how
   that was established. Include only failures that change a decision.
7. **Numerical observations**, each with its range and method.
8. **Conjectures, open problems and directions.** Label directions and your
   assessment as opinions, and give each direction the evidence that would
   abandon it.
9. **Evidence levels** used in the text, if the reader may not know them.

Sessions, message counts, models and timings stay out of the body. If an
operational problem affects how to read the results, such as a computation that
could not run, say so in one sentence at the end.

## Figures and tables

Use a table, plot or diagram where it makes the mathematics easier to see: a
configuration, the shape of a function, a comparison of bounds, data from an
experiment. Plot only recorded data from code in the project, put the image in
`figures/` and link it as `![caption](figures/NAME.png)`; say in the caption
where the data come from. Small configurations can be drawn in a code block.

## Before publishing

Check that every result cited has the status the journal gives, every number
matches its source, every symbol is defined before use, nothing is upgraded and
the report agrees with CHECKPOINT.md and OVERVIEW.md. Main publishes with
`rengine report PROJECT --publish FILE`.
