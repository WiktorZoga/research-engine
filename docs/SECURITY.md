# Security

## Research sessions

Main, the researchers and the verifiers are interactive Claude Code sessions.
When `rengine open` receives a model and a budget, the launcher:
- removes environment variables that override the login, and requires a
  subscription login;
- ignores user settings, claude.ai connectors and MCP servers;
- enables only `Read`, `Write`, `Edit`, `Glob`, `Grep`, `ListAgents`,
  `SendMessage` and `Bash`, without the built-in WebSearch and WebFetch, and
  the `Agent` tool for a role with a configured subagent;
- uses Claude Code tool settings to block reads and writes outside the
  session's working directories;
- allows in `Bash` only the `rengine` commands intended for the role and
  refuses other commands without prompting.

Main works in the project's root directory. The researchers and the Verifier
have separate worktrees, which share Git objects and refs. Keep keys and
registries that need protection on a separate account or host. Prompts and the
files a session reads are sent to the model provider.

A hook before each SendMessage enforces the shared message limit. The first line
of a message, prefixed `Operator: `, may appear on the dashboard. The hook
rejects previews longer than 240 characters, along with previews that match
patterns for credentials, addresses and absolute paths.

A second hook checks every `Agent` call. Claude Code starts its built-in
subagents without asking, so the hook admits only the subagents configured for
the caller's role (Main's `scientific-writer` and `consultant`, a verifier's
`referee`), within the window's deadline and each subagent's call allowance.
These subagents have `Read`, `Glob` and `Grep` and run in the caller's process
under its permission settings, so they read only what the caller may read and
end with it. They cannot write files, run commands, message peers or publish.

## Literature

The `rengine knowledge` gateway connects only to fixed HTTPS hosts, without
redirects or service keys. In a private project a text query must match an
entry in `public_queries` exactly; free queries are allowed only with
`public_research = true`. Poppler extracts PDF text in a sandbox without
network or credentials. Source content is untrusted, and sharing copies requires
a license that permits it. [arXiv terms of use](https://info.arxiv.org/help/api/tou.html)

## Computation

An experiment script runs in bubblewrap without network, credentials or access
to the journal, inside a systemd user-scope cgroup that limits CPU, memory and
processes, and under a time limit. If the isolation cannot be created, the
script does not run. A shared limit for all computations can be set with the
[rengine-compute.slice](../scripts/rengine-compute.slice) unit in
`~/.config/systemd/user/`. `rengine doctor .` checks network isolation and user
scopes.

On macOS the jail is a `sandbox-exec` profile that allows one process, no
network and no writes, and the engine watches its memory. A C program is compiled
in the same jail, where the compiler may also start its linker and write next
to the source; the compiled program then runs under the usual limits.

`lean-check` runs a trusted runner with host access. Give it only sources the
operator has checked.

## Certification

A Verifier review is a model's judgement. A certificate is issued by the
verifier owner on an independent host: the owner freezes the challenge, runs the
Lean comparator and signs the record with a key whose private part never leaves
that host. The importer reads the record and signature from Git objects and
binds the signature to the exact version of the statement, the request and the
check results. The owner's public key is the root of trust; keep it out of the
sessions' reach. Procedure: [VERIFIER.md](VERIFIER.md).

A local user who can write to the project is inside the trust boundary.

## Dashboard

The dashboard listens only on loopback and serves only GET requests. It serves
scripts and fonts locally. It shows proofs and project notes, so access to the
port is access to the research material.
