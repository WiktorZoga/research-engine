# Research Engine

Read [README.md](README.md) for setup, [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
for the module map and [docs/SECURITY.md](docs/SECURITY.md) before changing a
trust boundary.

- Role texts live in `rengine/roles`; research procedures in `rengine/skills`,
  which are installed into projects. Operator and developer skills live in
  `.agents/skills` of this repository.
- Use fixture executables in automated tests. Run a live model only after the
  operator has approved the environment and budget.
- Keep the review boundary: a model review is evidence; only the independent
  Lean verifier certifies.
- Keep provider credentials, signing keys and verifier registries outside the
  engine and project repositories.
- Keep upstream provenance in source headers and NOTICE.
- Run `python -m unittest discover -s tests -v` before handoff.
