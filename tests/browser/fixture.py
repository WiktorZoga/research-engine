"""A small laboratory with a real journal, Markdown proof and local literature."""
from pathlib import Path
import subprocess
import sys

from rengine import native, researcher, supervised, synthesis
from rengine.project import create
from rengine.store import Store

root = Path(sys.argv[1])
project = root / "parity"
create(project, "# Parity\n\nProve a fact about even squares.")
create(root / "empty", "# Open problem\n")
subprocess.run(["git", "-C", project, "init", "-q"], check=True)
subprocess.run(["git", "-C", project, "add", "."], check=True)
subprocess.run(["git", "-C", project, "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                "commit", "-qm", "Define the problem"], check=True)
store = Store(project)
native.prepare(store, "fixture", 10, 4, False)
peer = "researcher-1"
researcher.assign(store, peer, "Check the even square identity.")
worktree = researcher.workspace(store, peer)
(worktree / "CHECKPOINT.md").write_text("# Checkpoint\n\nThe argument handles negative integers.\n")
proof = worktree / "Proof.md"
proof.write_text("## Statement\n\nThe square of an even integer is a multiple of four.\n\n"
                 "## Proof\n\nWrite $n=2k$. Then $n^2=4k^2$.")
claim = researcher.submit(store, peer, proof, [], [])
review = worktree / f"{claim}.md"
review.write_text("# Pass\n\nChecked the factorization.")
supervised.record(store, claim, review, "Verifier")
attempt = worktree / "attempt.md"
attempt.write_text("## Question\n\nIs every even square divisible by $8$?\n\n## Method\n\nFactor $n^2=4k^2$.\n\n## Outcome\n\n"
                   "blocked\n\n## Obstacle\n\nFor odd $k$ the factor $k^2$ is odd.\n\n## Retry when\n\nThe question is restricted to even $k$.\n")
researcher.attempts.record(store, peer, attempt, [])
(project / "explain").mkdir()
(project / "explain" / f"window-{int(native.budget(store)['started'])}.md").write_text(
    "# Even squares come in fours\n\nAn even number is a pair of equal halves, so its square splits into four equal blocks.\n")
(project / "PROCESS.md").write_text("# Proposals\n\nAsk for the smallest case first.\n")
report = project / "REPORT.md"
report.write_text(f"# Parity report\n\nThe [result](claim:{claim}) follows from $n^2=4k^2$.\n")
synthesis.publish_markdown(store, report, native.budget(store)["started"])
# A corrected version published after the window revises the first; a report that only shares
# its title is a separate report.
first = synthesis.publish_markdown(store, report, native.budget(store)["started"])
report.write_text(f"# Parity report\n\nThe [result](claim:{claim}) follows from $n^2=4k^2$, for every integer $n$.\n")
synthesis.publish_markdown(store, report, None, first)
report.write_text("# Parity report\n\nA later window found nothing new.\n")
synthesis.publish_markdown(store, report, None)
(project / "knowledge" / "LITERATURE.md").write_text("# Baseline results\n\nWrite $n=2k$.\n")
(project / "knowledge" / "REFUTED.md").write_text("# Refuted statements\n\nOdd squares are not even.\n\n## Closed routes\n\n"
    "| Statement | Why it fails |\n| --- | --- |\n| $|n|$ odd gives an even square | $n=3$ |\n")
(project / "OVERVIEW.md").write_text("# Overview\n\nEvery even square is divisible by $4$.\n")
