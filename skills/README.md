# Skills

Research Engine is driven through Agent Skills. Claude Code and Codex load the
skills below from `.agents/skills` when this repository is open.

## For you and your agent

| Skill | Use it to |
| --- | --- |
| [research-setup](research-setup/SKILL.md) | install the engine, write a problem with the user, create a project and open the lab |
| [research-ops](research-ops/SKILL.md) | agree a budget, start, stop and resume research or report windows, read the results |
| [research-development](research-development/SKILL.md) | change and test the engine |

## For the research sessions

These are installed into every project and followed by Main, the researchers,
the verifiers and the Writer. Their source is
[`rengine/skills`](../rengine/skills).

| Skill | Procedure | Adapted from |
| --- | --- | --- |
| [math-research](../rengine/skills/math-research/SKILL.md) | lead a project: routes, progress, the record | Pharos 745be07 `agents/skills/main/math`; the Danus 6d92e8d main-agent contract |
| [math-prove](../rengine/skills/math-prove/SKILL.md) | prove, refute or repair a claim | Pharos `agents/skills/worker`; the Danus worker contract; the [Lean Proof Methodology](https://github.com/leanprover/skills/blob/7d3da0282e7b724b07620e45cf212f2e05e19334/skills/lean-proof/SKILL.md) |
| [math-literature](../rengine/skills/math-literature/SKILL.md) | find and read the literature behind a step | Pharos `search-math-results`, `prior-work`, `check-referenced-statements` |
| [math-experiment](../rengine/skills/math-experiment/SKILL.md) | run a reproducible computation | Pharos `compute` |
| [math-review](../rengine/skills/math-review/SKILL.md) | referee a proof independently | the Pharos and Danus verifier contracts; Pharos `agents/skills/verify` |
| [research-report](../rengine/skills/research-report/SKILL.md) | write reports and OVERVIEW.md as mathematics | the Pharos reporter; Danus `human-summary/REPORT_WRITER_PROMPT.md` |

Pharos, Danus and the Lean Proof Methodology are licensed under Apache-2.0, and
each skill names its sources in a header. The session roles that use these
skills are in [`rengine/roles`](../rengine/roles).
