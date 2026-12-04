---
name: research-development
description: Change or validate Research Engine code, role texts, project skills or packaging using offline fixtures.
---

Read AGENTS.md, docs/ARCHITECTURE.md and, before touching a trust boundary,
docs/SECURITY.md. Test through the CLI with fixture executables; never call a
live model in tests. For a role or skill change, read the text as the model
will receive it, and add the previous skill's hash to `PREVIOUS` in
`rengine/skills.py`.

Run `python -m unittest discover -s tests -v`. After changing installation or
package resources, commit and run `scripts/validate-clean-clone.sh "$PWD"`. Keep
upstream source headers and NOTICE entries.
