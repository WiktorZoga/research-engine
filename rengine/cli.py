import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import __version__, attempts, crossreview, dashboard, herdr, inspection, knowledge, native, researcher, retrospective, skills, supervised, synthesis, trust
from .contracts import instructions_for, role_names
from .experiments import run_python
from .health import doctor
from .lean_kit import install as install_lean_kit
from .project import create
from .store import Store, atomic, digest, encode
from .verify import accept, certificate_payload, lean_check, lima_queue, request


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def session_peer(value):
    if not native.PEER.fullmatch(value):
        raise argparse.ArgumentTypeError("Expected main, researcher-N or verifier[-N]")
    return value


def session_project(cwd):
    """`.` from a session worktree names the project that owns it.

    Researchers and the Verifier work in PROJECT/runtime/researchers/NAME/worktree. Claude Code
    refuses shell commands that name a path outside the session's working directories, so their
    commands cannot spell out the project path.
    """
    cwd = cwd.resolve()
    if cwd.name == "worktree" and cwd.parent.parent.name == "researchers" and cwd.parents[2].name == "runtime":
        project = cwd.parents[3]
        if (project / "project.toml").is_file():
            return project
    return cwd


def main(argv=None):
    cli = argparse.ArgumentParser(prog="rengine")
    cli.add_argument("--version", action="version", version=f"rengine {__version__}")
    actions = cli.add_subparsers(dest="action", required=True)

    def action(name, *arguments):
        parser = actions.add_parser(name)
        parser.add_argument("project", type=Path)
        for arg in arguments:
            parser.add_argument(arg)
        return parser

    action("new").add_argument("problem", type=Path)
    kit = actions.add_parser("lean-kit", help="Extract the optional Lean kit")
    kit.add_argument("destination", type=Path)
    roles = actions.add_parser("roles", help="List or read packaged role instructions")
    roles.add_argument("role", nargs="?")
    for name in ("status", "stop", "skills"):
        action(name)
    action("doctor").add_argument("--accounts", action="store_true")
    action("search", "query")
    action("claim", "target")
    readings = action("knowledge").add_subparsers(dest="knowledge_operation", required=True)
    discovery = readings.add_parser("discover")
    discovery.add_argument("via", choices=knowledge.DISCOVERY)
    discovery.add_argument("query")
    article = readings.add_parser("article")
    article.add_argument("identifier")
    article.add_argument("--format", choices=("html", "pdf"), default="html")
    article.add_argument("--offset", type=int, default=0)
    article.add_argument("--page", type=int)
    for request in (discovery, article):
        request.add_argument("--public", action="store_true")
        request.add_argument("--researcher")
    note = readings.add_parser("save")
    note.add_argument("file", type=Path)
    note.add_argument("--researcher")
    context = readings.add_parser("context")
    context.add_argument("gap")
    context.add_argument("--researcher", required=True)
    record_schema = readings.add_parser("schema")
    record_schema.add_argument("kind", choices=knowledge.SCHEMAS)
    readings.add_parser("library")
    readings.add_parser("notebook")
    default_root = Path.home() / "research-projects"
    helper = actions.add_parser("assistant")
    helper.add_argument("--root", type=Path, default=default_root)
    helper.add_argument("--model", default="sonnet")
    catalog = actions.add_parser("catalog")
    catalog.add_argument("root", type=Path, nargs="?", default=default_root)
    approve = action("trust")
    approve.add_argument("--check", action="store_true", help="Only report whether Claude Code would ask")
    action("trust-check")
    actions.add_parser("usage", help="Show the subscription's usage, as Claude Code's /usage reports it")
    cockpit = actions.add_parser("open", help="Open the local lab at localhost:8099 and attach Herdr")
    cockpit.add_argument("--root", type=Path, default=default_root)
    cockpit.add_argument("--session", default=herdr.SESSION)
    cockpit.add_argument("--project", type=Path)
    cockpit.add_argument("--model")
    cockpit.add_argument("--minutes", type=int)
    cockpit.add_argument("--messages", type=int)
    cockpit.add_argument("--criterion", help="Send this stopping criterion to Main as its first prompt")
    cockpit.add_argument("--report", metavar="REQUEST",
                         help="Open Main alone to write this report from the project's records")
    cockpit.add_argument("--report-minutes", type=float,
                         help="Minutes at the end of a research window kept for reviews and the report")
    cockpit.add_argument("--resume", action="store_true")
    cockpit.add_argument("--no-attach", action="store_true")
    review_ops = action("review").add_subparsers(dest="review_operation", required=True)
    export_review = review_ops.add_parser("export")
    export_review.add_argument("claim")
    export_review.add_argument("output", type=Path)
    record_review = review_ops.add_parser("record")
    record_review.add_argument("claim")
    record_review.add_argument("file", type=Path)
    record_review.add_argument("--reviewer", required=True)
    cross_review = review_ops.add_parser("cross", help="Ask the [team.cross_reviewer] agent to review one version")
    cross_review.add_argument("claim")
    cross_review.add_argument("--outside-window", action="store_true",
                              help="Run without an open window; only the owner, after approving it")
    web = action("dashboard")
    web.add_argument("--port", type=int, default=8099)
    web.add_argument("--assets", type=Path)
    web.add_argument("--herdr-session", default=herdr.SESSION)
    action("guide", "text")
    reporting = action("report")
    report_options = reporting.add_mutually_exclusive_group(required=True)
    report_options.add_argument("--latest", action="store_true")
    report_options.add_argument("--publish", type=Path, metavar="REPORT.md")
    reporting.add_argument("--revises", metavar="REPORT_ID",
                           help="Publish the report as a new version of this published report")
    action("retrospective")
    seed = action("seed", "statement")
    seed.add_argument("--proof-file", type=Path)
    seed.add_argument("--dependency", action="append", default=[])
    for name in ("refute", "retract", "recheck"):
        action(name, "target", "reason")
    experiment = action("experiment", "target", "script", "scope")
    experiment.add_argument("--method", choices=("exact", "monte_carlo", "heuristic"), required=True)
    experiment.add_argument("--seed", type=int, default=0)
    experiment.add_argument("--supports", action="store_true")
    lean = action("lean-check", "target", "runner", "frozen", "solution")
    lean.add_argument("--expect", required=True)
    lean.add_argument("--fidelity-reviewed", action="store_true")
    lab_actions = action("lab").add_subparsers(dest="lab_operation", required=True)
    lab_actions.add_parser("status")
    for mode in ("native-session", "native-guard"):
        peer = lab_actions.add_parser(mode)
        peer.add_argument("peer", type=session_peer)
        peer.add_argument("window")

    research = action("researcher").add_subparsers(dest="research_operation", required=True)
    assign = research.add_parser("assign")
    assign.add_argument("name")
    assign.add_argument("task")
    assign.add_argument("--done", help="what would settle the question; required for a researcher")
    submission = research.add_parser("submit")
    submission.add_argument("name")
    submission.add_argument("--markdown", type=Path, required=True)
    submission.add_argument("--dep", action="append", default=[])
    submission.add_argument("--application", action="append", default=[])
    research.add_parser("feedback").add_argument("name")
    attempt = research.add_parser("attempt", help="record how work on a question ended")
    attempt.add_argument("name")
    attempt.add_argument("--markdown", type=Path, required=True)
    attempt.add_argument("--claim", action="append", default=[])
    research.add_parser("attempts", help="earlier attempts close to a question").add_argument("question")
    experiment = research.add_parser("experiment")
    experiment.add_argument("name")
    experiment.add_argument("--own-worktree", action="store_true")
    experiment.add_argument("script", type=Path)
    experiment.add_argument("scope")
    experiment.add_argument("--seed", type=int, default=0)
    experiment.add_argument("--method", choices=("exact", "monte_carlo", "heuristic"), required=True)
    research.add_parser("list")
    cert = action("cert")
    operations = cert.add_subparsers(dest="operation", required=True)
    for operation, args in (
        ("request", ("repository", "challenge", "commit", "solution")),
        ("payload", ("target", "request_file", "record")),
        ("import", ("target", "request_file", "repository", "commit", "record", "signature", "owner_key")),
    ):
        parser = operations.add_parser(operation)
        for arg in args:
            parser.add_argument(arg)
        if operation == "request":
            parser.add_argument("--lima-queue", action="store_true")
    args = cli.parse_args(argv)
    try:
        return dispatch(args)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        cli.exit(1, f"rengine: {error}\n")


def dispatch(args):
    verb = args.action
    if verb == "open":
        return herdr.launch(args)
    if verb == "dashboard":
        dashboard.serve(args.project, args.port, args.assets, herdr_session=args.herdr_session)
        return
    if verb == "assistant":
        raise SystemExit(native.assistant(args.root, args.model))
    if verb == "catalog":
        show(inspection.catalog(args.root.expanduser().resolve()))
        return
    if verb == "lean-kit":
        print(install_lean_kit(args.destination))
        return
    if verb == "roles":
        if args.role:
            print(instructions_for(args.role))
        else:
            show(role_names())
        return
    if verb == "new":
        create(args.project, args.problem.read_text())
        subprocess.run(["git", "init", "-q", args.project], check=True)
        return
    if verb in ("trust", "trust-check"):
        # trust-check never answers the dialog, so it is safe to allow without asking
        project = args.project.expanduser().resolve()
        if not (project / "project.toml").is_file() or trust.repository(project) != project:
            raise ValueError(f"{project} is not a Research Engine project at the root of its own Git repository")
        answer = verb == "trust" and not args.check
        show({"project": str(project), "claude_code": trust.dialog(project, accept=answer)})
        return
    if verb == "usage":
        print(native.usage(), end="")
        return
    if verb == "doctor":
        checks = doctor(args.project.resolve())
        if args.accounts:
            checks["accounts"] = native.accounts()
        show(checks)
        return
    if verb == "cert" and args.operation == "payload":
        sys.stdout.buffer.write(certificate_payload(
            args.target, json.loads(Path(args.request_file).read_bytes()), Path(args.record).read_bytes()))
        return
    if str(args.project) == ".":
        args.project = session_project(Path.cwd())
    if not (args.project / "project.toml").is_file():
        raise ValueError("Missing project.toml")
    store = Store(args.project)
    if verb == "knowledge":
        operation = args.knowledge_operation
        if operation in {"discover", "article"}:
            options = {"public": args.public, "researcher_name": args.researcher}
            result = (knowledge.discover(store, args.via, args.query, **options) if operation == "discover"
                      else knowledge.article(store, args.identifier, args.format, args.offset, args.page, **options))
            show(result)
            return 1 if "error" in result else 0
        if operation == "save":
            with args.file.open("rb") as stream:
                payload = stream.read(2_000_001)
            if len(payload) > 2_000_000:
                raise ValueError("Knowledge record exceeds the size limit")
            record = json.loads(payload)
            if not isinstance(record, dict):
                raise ValueError("Expected a knowledge record object")
            print(knowledge.save(store, record, args.researcher))
        elif operation == "context":
            show(knowledge.context(store, args.gap, args.researcher))
        elif operation == "schema":
            show(knowledge.SCHEMAS[args.kind])
        else:
            state = store.snapshot()
            show(knowledge.library(state, store.root) if operation == "library" else knowledge.notebook(state))
        return
    if verb == "review":
        if args.review_operation == "export":
            supervised.export(store, args.claim, args.output)
        elif args.review_operation == "cross":
            show(crossreview.run(store, args.claim, outside_window=args.outside_window))
        else:
            supervised.record(store, args.claim, args.file, args.reviewer)
        return
    if verb == "report":
        if args.publish:
            # A report published during a window, or just after it, belongs to that window.
            window = native.budget(store)
            started = window["started"] if native.window_open(window, grace=300) else None
            if started and "report" not in window and not args.revises:
                synthesis.require_explanation(store.root, started)
            print(synthesis.publish_markdown(store, args.publish, started, args.revises))
        else:
            reports = knowledge.notebook(store.snapshot())["reports"]
            if not reports:
                raise ValueError("No scientific report is available")
            print(reports[-1]["body"])
        return
    if verb == "retrospective":
        show(retrospective.windows(store, store.snapshot()))
        return
    if verb == "stop":
        native.stop(store)
        return
    if verb == "skills":
        skills.install(store.root)
        return
    if verb == "lab":
        if args.lab_operation == "native-guard":
            try:
                native.guard(store, args.window, args.peer, json.load(sys.stdin))
            except (OSError, KeyError, TypeError, ValueError) as error:
                print(str(error), file=sys.stderr)
                return 2
        elif args.lab_operation == "native-session":
            return native.session(store, args.peer, args.window)
        else:
            show(inspection.activity(store, store.snapshot()))
        return
    if verb == "researcher":
        operation = args.research_operation
        if operation == "assign":
            if args.name.startswith("researcher-") and native.report_phase(store):
                raise ValueError("The report phase has begun: ask no new research questions; collect results, "
                                 "finish reviews and write the report")
            if args.name.startswith("researcher-") and not (args.done or "").strip():
                raise ValueError('Say what would settle the question: --done "a proof of …, a counterexample, or …"')
            if args.name.startswith("researcher-") and (last := attempts.unanswered(store.snapshot(), args.name)):
                raise ValueError(f"{args.name}'s last question has no recorded end. Record an attempt for it "
                                 f"(outcome open if it was dropped), then ask again: {last[:300]}")
            researcher.assign(store, args.name, args.task + (f"\n\nDone when: {args.done.strip()}" if args.done else ""))
            if args.name.startswith("researcher-"):
                found = attempts.brief(attempts.related(store, store.snapshot(), args.task))
                print("Recorded. Closest earlier attempts:\n" + "\n".join(found) if found else "Recorded. No earlier attempt is close.")
        elif operation == "attempt":
            attempts.record(store, args.name, args.markdown, args.claim)
            print("Recorded")
        elif operation == "attempts":
            print("\n".join(attempts.brief(attempts.related(store, store.snapshot(), args.question, 8))) or "None")
        elif operation == "submit":
            print(researcher.submit(store, args.name, args.markdown, args.dep, args.application))
        elif operation == "feedback":
            show(researcher.feedback(store, args.name))
        elif operation == "experiment":
            result = researcher.experiment(store, args.name, args.script, seed=args.seed,
                                           scope=args.scope, method=args.method, own_worktree=args.own_worktree)
            show(result)
            return 0 if result["outcome"] == "ok" else 1
        else:
            show(researcher.profiles(store))
        return
    if verb == "seed":
        content = {"statement": args.statement, "deps": sorted(set(args.dependency)),
                   "proof": args.proof_file.read_text() if args.proof_file else ""}
        if not args.statement.strip():
            raise ValueError("Expected a nonempty statement")
        key = digest(content)
        store.commit(lambda state: None if key in state.nodes else {
            "kind": "claim", "node": {"id": key, "content": content, "family": "human"}})
        print(key)
    elif verb == "guide":
        with store.lock("guidance.lock"):
            path = store.root / "GUIDANCE.md"
            atomic(path, path.read_bytes() + ("\n" + args.text + "\n").encode())
    elif verb in {"refute", "retract", "recheck"}:
        store.commit(lambda _: {"kind": verb, "target": args.target, "reason": args.reason})
    elif verb == "experiment":
        result = run_python(store, args.target, args.script, seed=args.seed, scope=args.scope,
                            method=args.method, supports=args.supports)
        show(result)
        return 0 if result["outcome"] == "ok" else 1
    elif verb == "lean-check":
        result = lean_check(store, args.target, args.runner, args.frozen, args.solution, args.expect,
                            fidelity=args.fidelity_reviewed)
        show(result)
        return 0 if result["passed"] else 1
    elif verb == "cert":
        if args.operation == "request":
            request_data = request(args.repository, args.challenge, args.commit, args.solution)
            if args.lima_queue:
                path, envelope = lima_queue(args.repository, request_data)
                path.parent.mkdir(parents=True, exist_ok=True)
                atomic(path, encode(envelope) + b"\n")
                print(f"Lima queue: {path}", file=sys.stderr)
            show(request_data)
        else:
            accept(store, args.target, json.loads(Path(args.request_file).read_bytes()),
                   args.repository, args.commit, args.record, args.signature, args.owner_key)
    else:
        state = store.snapshot()
        if verb == "search":
            show(state.search(args.query))
        elif verb == "status":
            show({**inspection.activity(store, state), "claims": inspection.claims(state)})
        else:
            item = next((claim for claim in inspection.claims(state) if claim["id"] == args.target), None)
            if item is None:
                raise ValueError("Unknown claim")
            show(item)


if __name__ == "__main__":
    raise SystemExit(main())
