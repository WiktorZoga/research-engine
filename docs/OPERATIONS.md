# Operations

## Sessions

`rengine open` starts the Herdr session `research-lab` and the dashboard at
`http://localhost:8099`. Return to a running session with
`herdr --session research-lab`.

| Goal | Command |
| --- | --- |
| Open the sessions and dashboard without models | `rengine open --project PROJECT` |
| Start | `rengine open --project PROJECT --model MODEL --minutes N --messages N [--criterion TEXT]` |
| Resume earlier conversations | the same with `--resume` |
| State | `rengine status PROJECT` |
| Stop | `rengine stop PROJECT` |
| Latest report | `rengine report PROJECT --latest` |

`--messages` is a shared SendMessage limit for the whole team; notification
requests and failed sends count too. Closing the Herdr client leaves the
sessions running. `rengine stop` closes the message window and stops the
project's research processes; the conversations remain available to resume.

Before a start, check `/model` and `/usage` in Claude Code. Working within a
subscription needs available quota and paid usage credits turned off.
`rengine doctor . --accounts` shows the login type without sending a prompt.

## Project files

| File | Content |
| --- | --- |
| `PROBLEM.md` | The question and goal; its hash is pinned in `project.toml` |
| `CONTEXT.md` | Current knowledge for Main, readable in ten minutes |
| `knowledge/` | Full write-ups: results, literature, failures, open questions |
| `CHECKPOINT.md` | State of the round; each researcher keeps one in its worktree |
| `proofs/`, `reports/published/` | Snapshots of submitted proofs and published reports |
| `events/` | Journal: proof versions, reviews pinned to versions, dependencies, experiments |

Mathematical knowledge is kept in Markdown. The journal stores only what review
needs: which version of a proof was submitted, the verdict it received, and what
it depends on.

## Literature

```toml
[tools]
literature = true
matlas = true
openalex = true
public_research = true          # the topic and context may be disclosed
# public_queries = ["..."]      # in a private project: approved queries
```

In a private project only queries listed in `public_queries` are sent; known
public paper identifiers can be looked up without them. Reading PDFs needs
`poppler-utils`. Notes in `knowledge/*.md` appear under **Library**.

## Reports

Main publishes a report with `rengine report PROJECT --publish REPORT.md`; it
appears under **Reports**. Setting `report_language = "Polish"` (or another
language) before the first section of `project.toml` makes Main write reports in
that language.

## Recording a round

Main updates the context and checkpoint and tells the operator which files to
commit. The operator commits the project changes, including `proofs/`,
`reports/published/` and `events/`. Researchers keep their own checkpoints and
notes in separate Git worktrees.
