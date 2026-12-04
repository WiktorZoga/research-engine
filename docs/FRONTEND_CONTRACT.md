# Dashboard API

All routes are GET. With several projects, `/api/projects` lists them and each
project's views are under `/api/p/{project}/…`. The `revision` field of a
response is the number of events in the journal state that was read.

| Route | Content |
| --- | --- |
| `/api/lab` | The team in the `researchers` array: `session_status`, assignments, checkpoints, `herdr_session` and `herdr_pane`. Only `working` counts as work. |
| `/api/history` | Up to 100 recent events in `events`, and filtered SendMessage lines in `notices` |
| `/api/notebook` | Reports: `title`, `body` (Markdown with TeX), `window`, `author`, links |
| `/api/library` | Literature sources with metadata, notes and the results used (`statement`, `assumptions`, `locator`), and the notes in `knowledge/*.md` |
| `/api/note/{name}` | One note from `knowledge/` |
| `/api/knowledge`, `/api/knowledge/{kind}/{id}` | Recorded techniques, results and applications; `?revision=N&view=V` reads an exact state |
| `/api/claim/{id}` | An exact proof version, its reviews and dependencies |
| `/api/experiment/{n}` | Script, scope, method and result of a computation |
| `/api/file/{path}` | A project file under `figures/`, `evidence/`, `experiments/` or `knowledge/` that a report links to |

In reports, `claim:`, `source:` and `experiment:` links open the matching views.
The dashboard does not read terminal contents or transcripts.
