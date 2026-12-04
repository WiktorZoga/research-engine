# Lean certification

A Verifier review is a model's judgement. A formal certificate comes from a Lean
verifier that runs on a host the research sessions cannot reach and is signed by
its owner.

## The Lean kit

The wheel contains a frozen kit: `math-verify`, `lean-bundle`,
`LocalAudit.lean`, Lean and Mathlib pins, and integrity tests. It needs no other
checkout. Extract it into a new directory as the operator. The kit is a copy of
the package's resources, so record the package version and artifact hash with
the pins.

```bash
rengine lean-kit "$HOME/research-lean-kit-0.1.0"
KIT="$HOME/research-lean-kit-0.1.0"
elan toolchain install "$(cat "$KIT/formal/lean-toolchain")"
python "$KIT/tests/proof-integrity/run.py" --trusted-local
```

For Mathlib projects, build the pinned dependencies inside the kit:

```bash
(cd "$KIT/formal" && lake build @mathlib/Mathlib)
```

This fetches the sources and builds them from the bundled manifest; no cache is
distributed. Do not update the manifest when reproducing an existing record. The
verifier checks the HEAD of every package and that checkouts are clean. For a
new project, choose the toolchain and manifest and freeze them before reviewing
the formal statement's fidelity.

## The independent host

The owner needs a separate trusted Linux **aarch64** machine with Python 3.12+,
Git, OpenSSL, the pinned Lake and working bubblewrap isolation. Install a checked
wheel or pinned commit there and prepare a second kit, independent of the one on
the research host. Do not give agents write access to the kit, the registry of
verified challenges or the key. Before real results, run
`python "$KIT/tests/proof-integrity/run.py"` on that host and check the verdict of
every fixture. The local `--trusted-local` run does not certify.

1. **Freeze the challenge.** The owner compares the mathematical meaning of the
   challenge with the target and freezes it with the right axiom policy:
   `"$KIT/scripts/math-verify" freeze Challenge.lean frozen.json --problem ID --theorem NAME --statement 'exact statement'`
   (add `--mathlib` if needed). The output SHA-256 goes into the owner's
   registry. Submitting the challenge itself, with its stub, must give
   `UNPROVED`; if it does not, stop and check the declarations, pins and runner.
2. **Request.** The project commits the solution, and the operator writes a
   request:
   `rengine cert PROJECT request SOLUTION_REPO CHALLENGE_ID FULL_SOLUTION_COMMIT SOLUTION_PATH > request.json`.
   On the verifier host, extract the solution bytes from that commit, compare
   their SHA-256 with the request, and confirm the challenge ID and claim ID
   against the registry. Run no code from the candidate repository outside the
   verifier.
3. **Verify.**
   `"$KIT/scripts/math-verify" verify frozen.json Solution.lean --expect "$EXPECTED" --record-dir RECORD_DIR`,
   with `EXPECTED` from the owner's registry and a new record directory. Check
   `PROVED / COMPARATOR_ACCEPTED`, compilation and kernel replay, the goal
   comparison, pins, solution hash and axiom policy. Keep the logs.
4. **Sign.** The owner prints the attestation bytes with
   `rengine cert . payload CLAIM_ID request.json RECORD_DIR/record.json > payload.json`,
   signs them with
   `openssl dgst -sha256 -sign OWNER_PRIVATE.pem -out record.sig payload.json`,
   and commits the record and signature. The public key reaches the operator
   through the owner's own channel.
5. **Import.**
   `rengine cert PROJECT import CLAIM_ID request.json RECORD_REPO RECORD_COMMIT RECORD_PATH SIGNATURE_PATH TRUSTED_OWNER_PUBLIC.pem`
   reads both files from that commit, binds the signature to the exact claim ID
   and request, and checks the full comparator record. It rejects local results,
   altered bytes and unknown record formats.

The research project keeps its Lean files, requests and the provenance of
accepted records. The private key, the registry and the verifier host's
configuration stay with the owner, outside the research checkout.

## Queue transport

`rengine cert PROJECT request … --lima-queue > request.json` also writes a
transport envelope to `SOLUTION_REPO/certification/queue/` for owners who
deliver solutions to the verifier through a queue. Keep `request.json` for
signing and import. The envelope and an unsigned returned record do not raise
the evidence level.
