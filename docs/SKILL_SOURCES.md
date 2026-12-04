# Skill sources

Project skills live in `rengine/skills` and are installed into each project's
`.agents/skills` and `.claude/skills`. The operator and developer skills
(`research-ops`, `research-development`) live only in this repository's
`.agents/skills`.

| Skill | Sources |
| --- | --- |
| `math-research` | Pharos 745be07 `agents/skills/main/math` (route plans, assessing progress, abandoning a strategy, allocating workers); the Danus 6d92e8d main-agent contract; the author's earlier `math-start` procedure |
| `math-prove` | Pharos 745be07 `agents/skills/worker` (immediate conclusions, toy examples, counterexamples, decomposition plans, direct proving, key failures, verify-proof); the Danus worker contract; the author's earlier proving, resuming and formalization procedures; the [Lean Proof Methodology](https://github.com/leanprover/skills/blob/7d3da0282e7b724b07620e45cf212f2e05e19334/skills/lean-proof/SKILL.md) |
| `math-literature` | Pharos `search-math-results`, `prior-work`, `check-referenced-statements` |
| `math-experiment` | Pharos `compute` |
| `math-review` | The Pharos and Danus verifier contracts; Pharos `agents/skills/verify` |
| `research-report` | The Pharos reporter; Danus `human-summary/REPORT_WRITER_PROMPT.md` |

Pharos, Danus and the Lean Proof Methodology are licensed under Apache-2.0. Each
skill names its sources in a header.

The documentation was edited with the help of
[humanizer](https://github.com/blader/humanizer/tree/a32f24407364c74c812b43c15926d638bee1e072)
(MIT) and
[writing-clearly-and-concisely](https://github.com/obra/the-elements-of-style/tree/05fc4f0d2b97b7c042dd9949ad658568e4a1324e/skills/writing-clearly-and-concisely)
(Strunk's 1918 text, public domain). Neither is installed into projects.
