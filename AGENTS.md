# Research Engine

To install it, start a project or run research, follow the skills in
[skills/](skills/README.md): research-setup, research-ops and
research-development. Detail is in [docs/](docs/).

- Roles live in `rengine/roles`; research skills in `rengine/skills`, which are
  installed into projects; this repository's own skills in `skills/`.
- Never start a model window without a budget the user approved in the
  conversation. Use fixture executables in automated tests.
- Keep the review boundary: a model review is evidence; only the independent
  Lean verifier certifies.
- Keep provider credentials, signing keys and verifier registries outside the
  engine and project repositories, and private research out of this one.
- Keep upstream provenance in source headers and NOTICE.
- Run `python -m unittest discover -s tests -v` before handoff.
