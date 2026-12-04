# Live acceptance test

Run only after the operator approves the account, model and budget for both
windows. Use a disposable project from [the finite-tree example](../examples/finite-trees/README.md).
Give it a dedicated Herdr session on a test environment whose loopback port
8099 is free. Do not stop or reuse a running research lab.

Proposed allocation for approval is eight minutes and ten shared SendMessage
attempts for the first window, then three minutes and three attempts for the
resume window. Use one operator-approved Claude subscription model throughout,
with paid usage credits and automatic top-ups disabled. The engine limits the
window time and message attempts. The account controls charges and token quota.
Check account settings before launch and stop at any prompt to enable paid usage.

## First window

Set `lab` and `project` as in the example and `model` to the approved model.
Run the following command and monitor it in Herdr and the dashboard.

```bash
rengine open --root "$lab" --project "$project" --session release-acceptance \
  --model "$model" --minutes 8 --messages 10 \
  --criterion 'Acceptance only. Assign each researcher one finite-tree task via SendMessage, one on the leaf bound and one on the equality case. Submit one proof, send its exact version to Verifier, record the verdict, publish an English report linked to that version and write CHECKPOINT.md. Stop new work once the report and checkpoint are saved.'
```

Check in Herdr that Main delegated to both researchers using native SendMessage.
Check that an author submitted a proof and the independent Verifier returned a
verdict for that exact candidate ID. Confirm that the verdict is attached to the
same ID in Reports, that `rengine report "$project" --latest` returns the report,
and that Sessions shows the checkpoint. A model review cannot certify a proof.

From a separate terminal, run `rengine stop "$project"` while the four sessions
are still open. Wait for Sessions to show that they closed. Read the report and
checkpoint again. If the time or message limit is reached before a check passes,
record the missing check and stop.

## Resume window

Open the same project with the same model and the second approved budget.

```bash
rengine open --root "$lab" --project "$project" --session release-acceptance \
  --model "$model" --minutes 3 --messages 3 --resume \
  --criterion 'Acceptance only. Read the saved checkpoint and report, acknowledge the reviewed candidate ID and yield without assigning new work.'
```

Confirm in Herdr that the previous conversations returned and that Main can name
the previously reviewed candidate from the saved checkpoint. Confirm the
original report and review still open from the dashboard. Stop the project again
and confirm all four sessions close. Record which checks passed, the time and
message count for each window, and any provider quota or billing prompt. Keep
the test project and raw transcripts out of the release repository.
