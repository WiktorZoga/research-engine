# Roadmap

Steps 1 to 5 are implemented, each with Claude Code's own mechanisms: per-session
`--model` and `--effort`, subagents defined with `--agents`, and hooks before
`SendMessage` and `Agent`. The team is configured in `project.toml`
([Operations](OPERATIONS.md#the-team)). Each change ends with
`scripts/claude-permissions/check.py` and, before relying on it, one live
window on an approved budget.

## Done

1. **Model and effort per role.** `[team.main]`, `[team.researcher]` and
   `[team.verifier]` set `model` and `effort`; `rengine open --model` overrides
   the models for one window.
2. **A Consultant for Main.** `[team.consultant]` gives Main a read-only
   subagent, for example on `fable`, called on demand. The `Agent` hook caps its
   calls per window.
3. **A fresh context for each review.** `[team.referee]` gives each verifier a
   read-only subagent that referees one exported version from a fresh context;
   the verifier recomputes and records the verdict.
4. **Any number of researchers and verifiers.** `[team] researchers` (1 to 6)
   and `verifiers` (1 to 3); each session has its own worktree, settings and
   Herdr tab. Main sends a revision to a verifier that did not see the first
   version.
5. **The Scientific Writer.** `[team.writer]`, a read-only subagent of Main that
   drafts short notes, window reports and syntheses. A report window opens Main
   alone to write from the record.

6. **A reviewer from another model family.** `[team.cross_reviewer]` runs a
   command-line agent such as `codex exec` on an exported proof version and
   records its verdict next to the Verifier's
   ([Operations](OPERATIONS.md#cross-review)).

## Next

- **Live validation.** One window with a Consultant, a referee and the Writer,
  to see whether they improve the work enough to justify the quota.
- **Researcher subagents.** Researchers could split a subproblem into a
  subagent inside their own worktree; the hook already confines subagents to
  their caller's permissions.
- **Live validation of the cross reviewer.** One window with
  `[team.cross_reviewer]` on the Codex CLI, signed in with a ChatGPT plan rather
  than an API key, to see how often it disagrees with the Verifier.
