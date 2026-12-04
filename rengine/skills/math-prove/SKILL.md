---
name: math-prove
description: Prove, refute or repair a mathematical claim, and resume interrupted work, leaving a proof a referee can check or a precise gap.
---
<!-- Adapted from frenzymath/Pharos@745be07 agents/skills/worker (obtain-immediate-conclusions,
construct-toy-examples, construct-counterexamples, propose-subgoal-decomposition-plans,
direct-proving, identify-key-failures, verify-proof), Danus@6d92e8d agents/contracts/worker.md,
and math-research a841f77 math-prove, math-resume, math-formalize. Apache-2.0. -->

Choose the next step from the state of the problem; there is no fixed order.

**Start.** State the exact claim and hypotheses. Read CONTEXT.md and your notes
for earlier attempts; if you retry a failed mechanism, say what is different.
Write down what follows directly from the definitions, and mark which of those
consequences look fragile.

**Examples.** Work out small and special cases that satisfy every hypothesis.
See where each hypothesis is used and what makes the conclusion true.

**Counterexamples.** When a claim feels fragile or you are stuck, try to make
the hypotheses hold and the conclusion fail. Look for standard obstructions and
pathological constructions. Test also at sizes where local or frozen structure
has room to misbehave; small cases often hide the failure. Failing to find a
counterexample is evidence, not proof. A checked counterexample is a result.

**Plans.** Once the examples and failures constrain the problem, write two or
three decompositions that differ in their key ingredient. Carry one plan through
before diagnosing it. When a known theorem is close, adapt its proof, not just
its statement. If it needs an extra hypothesis, find where its method uses that
hypothesis and where it breaks for you; do not just try to force your object to
satisfy it.

**When stuck.** First ask whether the subgoal is false or too strong. After two
genuine attempts, write the stuck point down precisely and move on. When all
plans fail, list their stuck points, find what they share, and plan again from
that. A precise obstruction is a result.

**Depth.** When a direction supports sustained work, stay with it for hours and
aim for one substantial result that resolves a real obstacle. Keep routine steps
inside the proof they support, not as separate claims. Submit for review a
lemma you will build on before building on it.

## Writing the proof

Write it so a referee with no context can check every step:
- define every symbol; state every quantifier and the range of every parameter;
- cite each dependency precisely: a reviewed result of the project, or a source
  with version and theorem number whose hypotheses you checked;
- never cite PROBLEM.md or CONTEXT.md as the justification of a step;
- no "clearly", "standard argument" or "as above"; no assumption that a reduction
  was done elsewhere unless you cite where;
- say which parts were known before.

The statement must be self-contained. If the proof is incomplete, state the
strongest result it proves and name the first missing inference.

Answer every review finding with a revised version, critical errors first. A fix
may need a different route, not a local patch.

## Resuming

Read your checkpoint, notes and the latest review or assignment. Find the last
justified step and the next unresolved inference; if a review found gaps, start
there. If you change route, first write down why the old one stopped. Before you
stop, leave a checkpoint that names the exact next step and points to the
current proof, notes and review.

## Lean

When the project formalizes a claim, write the informal and formal statements
side by side and check their fidelity with the operator before proving. Use the
project's pinned toolchain, attack the hardest lemma early, and fix the first
error before later ones. Local Lean checks are not certification; the owner
freezes the challenge and the independent verifier decides.
