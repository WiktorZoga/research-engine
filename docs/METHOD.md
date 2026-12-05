# Method

The method follows [Danus](https://github.com/frenzymath/Danus) and
[Pharos](https://github.com/frenzymath/Pharos).

- **Main does mathematics as well as coordination.** It reads the problem and
  what is known, works small cases, and chooses two or three routes that differ
  in mechanism. Each researcher gets a question, the reason it matters, what has
  already failed, and what counts as an answer.
- **Researchers own one question at a time.** They answer with a proof, a
  checked counterexample or a precise obstruction. They read theorems in the
  primary source and check their hypotheses. Computations run in an isolated
  sandbox without network access.
- **Every proof is reviewed at a fixed version.** A researcher registers a
  finished proof, which is stored with its hash. The Verifier, in a separate
  session, reconstructs the argument, recomputes finite claims with its own code
  and answers `Pass`, `Gaps` or `Fail`. A revision is a new version and needs a
  new review. A proof may depend only on results that passed.
- **Knowledge accumulates in plain files.** `CONTEXT.md` holds the current state
  in a form Main can read in ten minutes, and `knowledge/` holds the full record.
  The event journal records versions, verdicts and dependencies.

<p align="center">
  <img src="assets/review-loop.svg" alt="A proof is submitted as a hashed version, checked by the Verifier, and either recorded or returned with findings for a new version.">
</p>

A model review is evidence, not a formal proof. Research Engine can import a
certificate from an independent Lean verifier ([VERIFIER.md](VERIFIER.md)).
Results meant for publication still need human review.

## Reports

Reports and OVERVIEW.md are written as mathematics for a human reader: the
model and definitions, theorems with their proofs or decisive steps, the status
of each result, what failed and why, and what remains open. The last part of
every window is kept for writing them, and an optional Scientific Writer can
draft them for Main. See [Operations](OPERATIONS.md#reports).

## Roles and skills

The working procedures are short Agent Skills in [`rengine/skills`](../rengine/skills):
`math-research`, `math-prove`, `math-literature`, `math-experiment`,
`math-review` and `research-report`. Each session's role is a file in
[`rengine/roles`](../rengine/roles): Main, researcher, Verifier and the Lab
Assistant.

## The dashboard

The dashboard at <http://localhost:8099> is read-only. It shows every project in
the lab, its reports, results with their reviews, sources, experiments and the
state of each session. Reports render Markdown with TeX, and a `result` link
opens the exact proof version it cites.
