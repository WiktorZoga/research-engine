# Operations

## The lab

`rengine open` opens the whole lab: the Herdr session `research-lab`, one
dashboard at `http://localhost:8099` for every project under
`~/research-projects`, and the **Research Lab** workspace with three tabs:
Dashboard (its server), Terminal and Assistant. Each project opened with
`--project` gets its own workspace with Main, both researchers and the Verifier.
Running the command again reuses what is already running and starts no model
window. Return to the lab with `herdr --session research-lab`.

The **Lab Assistant** is a Claude Code session with Remote Control, named
`Research Lab Assistant`. Open it on a phone from Claude → Code on the same
account. It reads the lab's state, starts, stops and resumes windows and passes
goals to a project's Main; it does not do the research. Starting a window,
creating a project and typing into Main's pane always ask the operator.

After a restart, `rengine open` starts the Herdr server, the dashboard and the
Assistant again; the Assistant continues its last conversation and appears
again under the same name on the phone. Project files, the journal and the
conversations of the research sessions are kept, but no research window resumes
until the operator starts one with `--resume`.

The dashboard keeps running the code it started with. After updating
Research Engine, stop it with Ctrl-C in the Dashboard tab and run `rengine open`
again.

## A first project

Write a `PROBLEM.md` with the question, its definitions and what would count as
progress. If earlier work exists, add a `CONTEXT.md` with what is proved, what
failed and why, and the relevant literature. Do not put directions or expected
answers into either file.

```bash
project="$HOME/research-projects/finite-trees"
rengine new "$project" examples/finite-trees/PROBLEM.md
git -C "$project" add . && git -C "$project" commit -m "Record the problem"
rengine open --project "$project"
```

The project gets a Herdr workspace with four tabs. The capture below shows it
before any model starts.

<p align="center">
  <img src="assets/herdr-workspace.png" width="800" alt="Herdr shows the finite-trees workspace with tabs named Main, Researcher 1, Researcher 2 and Verifier.">
</p>

Start a research window with an explicit budget:

```bash
rengine open --project "$project" --model opus --minutes 60 --messages 16 \
  --criterion "Stop after one new result has been reviewed, or report the exact obstruction."
```

To have Main write reports in another language, set it in `project.toml`, for
example `report_language = "Polish"`.

## Sessions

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
