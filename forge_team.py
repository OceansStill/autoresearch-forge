"""Local, opt-in coordination for independently evolving projects and papers."""

from contextlib import nullcontext
import json
import os
from pathlib import Path

from forge_team_shared import (
    FILE,
    MODES,
    actor_key,
    current,
    label,
    now,
    read,
    relative,
    signature,
    transaction,
    visible,
)
from forge_team_view import MILESTONES, audit, board, changes, lines, observe

STATUSES = (
    "hypothesis",
    "observation",
    "development",
    "confirmed",
    "audited",
    "warning",
    "refuted",
    "withdrawn",
)


def register(commands):
    parser = commands.add_parser(
        "team", help="Coordinate local research sessions, runs and manuscript versions"
    )
    parser.set_defaults(handler=run, write=False)
    parser.add_argument(
        "--root", type=Path, default=os.environ.get("FORGE_WORKSPACE", ".")
    )
    parser.add_argument(
        "--as",
        dest="actor",
        metavar="NAME",
        help="Local member view, defaults to the bound conversation",
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--record",
        metavar="CASE",
        help="Record returned updates or policy references in a usage case",
    )
    actions = parser.add_subparsers(dest="action")
    actions.add_parser(
        "board", help="Read tracked files and pending updates without changing state"
    )
    actions.add_parser("inbox", help="Read all pending events and upstream changes")
    actions.add_parser(
        "audit",
        help="Trace changed inputs, superseded evidence and shared sample files",
    )

    def write(name, help_text):
        cmd = actions.add_parser(name, help=help_text)
        cmd.set_defaults(write=True)
        return cmd

    join = write("register", "Register local research directories for a session")
    join.add_argument("name")
    join.add_argument("projects", nargs="+")
    join.add_argument(
        "--bind", action="store_true", help="Remember the hash of CODEX_THREAD_ID"
    )
    bind = write("bind", "Bind this conversation to the selected member")
    bind.add_argument(
        "--stdin",
        action="store_true",
        help="Read one existing conversation ID from standard input instead",
    )
    update = write("update", "Record progress or change sharing mode")
    update.add_argument("--add-project", action="append", default=[])
    for cmd in (join, update):
        cmd.add_argument("--mode", choices=MODES)
        for option in ("stage", "focus", "model", "attention"):
            cmd.add_argument("--" + option)
        cmd.add_argument(
            "--watch",
            action="append",
            default=[],
            metavar="FILE",
            help="Track this workspace-relative artifact or future milestone",
        )
        cmd.add_argument(
            "--track-run",
            action="append",
            default=[],
            metavar="DIR",
            help="Observe existing run files without reserving or dispatching",
        )
    write("sync", "Acknowledge local file changes and notify peers to inspect them")
    publish = write("publish", "Share a scoped observation, correction or warning")
    publish.add_argument("text")
    publish.add_argument(
        "--kind",
        choices=(
            "finding",
            "literature",
            "design",
            "hypothesis",
            "review",
            "decision",
            "method",
        ),
        default="finding",
    )
    publish.add_argument("--status", choices=STATUSES, required=True)
    publish.add_argument("--run", help="A run registered by this member")
    publish.add_argument("--supersedes", metavar="EVENT")
    for option in ("depends", "sample", "source"):
        publish.add_argument("--" + option, action="append", default=[])
    ack = write("ack", "Record how a peer update was used")
    ack.add_argument("event")
    ack.add_argument("decision", choices=("read", "adopted", "deferred", "rejected"))
    ack.add_argument("--note", default="")
    decision = write(
        "resolve", "Record a reasoned decision about named drafts without editing them"
    )
    decision.add_argument("outcome", choices=("keep", "merge", "separate", "defer"))
    decision.add_argument("versions", nargs="+", metavar="AUTHOR/VERSION")
    decision.add_argument("--reason", required=True)
    import forge_team_runs
    import forge_manuscripts
    import forge_claims
    import forge_field
    import forge_synthesis

    forge_field.add_commands(actions)
    forge_claims.add_commands(actions)
    forge_synthesis.add_commands(actions)

    forge_team_runs.add_commands(actions)
    forge_manuscripts.add_commands(actions)


def _text(text):
    text = " ".join(text.split())
    if not text or len(text) > 1000:
        raise ValueError("Provide a short, nonempty update up to 1000 characters")
    return text


def _event(state, actor, kind, text, status="observation", **data):
    member = state["members"][actor]
    member["updated"] = now()
    scope = member["mode"]
    if ("version" in data or "versions" in data) and scope != "integration":
        scope = "independent"
    elif scope == "integration" and "version" not in data and "versions" not in data:
        scope = "collaborative"
    event = dict(
        id=f"e{len(state['events']) + 1}",
        time=member["updated"],
        actor=actor,
        kind=kind,
        scope=scope,
        text=_text(text),
        status=status,
        **data,
    )
    state["events"].append(event)
    return event


def _bind(state, actor, thread=None):
    if thread is None:
        thread = os.environ.get("CODEX_THREAD_ID")
    if not thread:
        raise ValueError(
            "No CODEX_THREAD_ID. Use team --as NAME for an explicit local view."
        )
    if state["bindings"].get(actor_key(thread)) not in (None, actor):
        raise ValueError(
            "Conversation already bound. Use --as NAME for a one-off view."
        )
    state["bindings"][actor_key(thread)] = actor


def _configure(args, root, state, actor):
    if args.action == "register":
        if actor in state["members"]:
            raise ValueError("Member already registered. Use update.")
        projects = args.projects
        state["members"][actor] = dict(
            projects=[],
            mode="collaborative",
            stage="registered",
            focus="",
            attention="",
            model="",
            watch={},
        )
        if args.bind:
            _bind(state, actor)
    else:
        projects = args.add_project
    member = state["members"][actor]
    if member["mode"] == "independent" and args.mode in (
        "collaborative",
        "integration",
    ):
        member.update(
            stage="registered", focus="", attention="", model="", watch={}, tracked=[]
        )
    for item in projects:
        path = relative(root, item)
        if not path.is_dir() or path.is_relative_to(root / ".forge-local"):
            raise ValueError("Expected a research directory")
        name = str(path.relative_to(root))
        for row in state["members"].values():
            for other in row["projects"]:
                if path.is_relative_to(root / other) or (root / other).is_relative_to(
                    path
                ):
                    raise ValueError(
                        f"Overlapping project ownership: {other}. Use separate working directories."
                    )
        member["projects"].append(name)
    member["project"] = member["projects"][0]
    for key in ("mode", "focus", "stage", "attention", "model"):
        value = getattr(args, key)
        if value is not None:
            member[key] = _text(value) if value else ""
    for directory in args.track_run:
        folder = relative(root, directory)
        if not folder.is_dir() or folder.is_relative_to(root / ".forge-local"):
            raise ValueError("Expected a run directory")
        if directory not in member.setdefault("tracked", []):
            member["tracked"].append(directory)
        args.watch.extend(str(Path(directory) / key) for key in MILESTONES)
    for value in args.watch:
        if value not in member["watch"]:
            member["watch"][value] = observe(root, value)
    _event(state, actor, "progress", member["stage"] or "updated")
    return member


def _publish(args, root, state, actor):
    events = {e["id"]: e for e in state["events"]}
    for key in args.depends + ([args.supersedes] if args.supersedes else []):
        if key not in events or not visible(state, actor, events[key]):
            raise ValueError(f"Unknown or unavailable event: {key}")
        if "version" in events[key] or "versions" in events[key]:
            raise ValueError("Link an original record instead of a version notice")
    if args.supersedes:
        if events[args.supersedes]["actor"] != actor or any(
            e.get("supersedes") == args.supersedes for e in events.values()
        ):
            raise ValueError("Only supersede your own latest record")
    if args.run and state["runs"].get(args.run, {}).get("actor") != actor:
        raise ValueError(
            "Link a registered run you own. Reference other work via --depends."
        )
    if args.status not in ("hypothesis", "warning", "withdrawn") and not args.source:
        raise ValueError("Link supporting material with --source FILE")
    if args.status == "withdrawn" and not args.supersedes:
        raise ValueError("Specify the withdrawn event with --supersedes")
    if (
        args.status in ("confirmed", "audited")
        and args.run
        and state["runs"][args.run]["status"] != "completed"
    ):
        raise ValueError("Check the run before recording a confirmation or audit")
    if args.status in ("confirmed", "audited") and args.run:
        from forge_claims import inspect_run

        record = inspect_run(root, state, args.run)
        if (
            record["issues"]
            or record["audit"] != "PASS"
            or record["support"] != "yes"
            or set(record["assessments"].values()) != {"supported"}
        ):
            raise ValueError(
                "Check individual findings. Use development or observation for provisional or mixed reports"
            )
    sources = {path: signature(root, path) for path in args.source + args.sample}
    return _event(
        state,
        actor,
        args.kind,
        args.text,
        args.status,
        sources=sources,
        samples=args.sample,
        run=args.run,
        supersedes=args.supersedes,
        depends=args.depends,
    )


def _dispatch(args, root, state):
    action = args.action or "board"
    if action == "register":
        return _configure(args, root, state, label(args.name))
    actor = args.actor or current(state)
    if actor and actor not in state["members"]:
        raise ValueError("Unknown team member")
    if action == "board":
        return board(root, state, actor)
    if not actor:
        raise ValueError("Use team --as NAME or bind this conversation")
    member = state["members"][actor]
    if action == "bind":
        _bind(state, actor, args.thread)
        return {"bound": actor}
    if action == "update":
        return _configure(args, root, state, actor)
    if action == "sync":
        updated = changes(root, member)
        if not updated:
            return {"changed": []}
        for value in updated:
            member["watch"][value] = observe(root, value)
        return _event(
            state,
            actor,
            "files",
            f"{len(updated)} artifact changes to inspect",
            changed=updated,
        )
    if action == "publish":
        return _publish(args, root, state, actor)
    if action == "ack":
        event = next((e for e in state["events"] if e["id"] == args.event), None)
        if not event or actor == event["actor"] or not visible(state, actor, event):
            raise ValueError("Choose a visible peer update")
        receipt = dict(
            time=now(),
            decision=args.decision,
            note=_text(args.note) if args.note else "",
        )
        state["receipts"].setdefault(actor, {})[args.event] = receipt
        return receipt
    if action == "inbox":
        events = [e for e in state["events"] if visible(state, actor, e)]
        sent = {e["id"] for e in events if e["actor"] == actor}
        replies = {
            k: {key: r for key, r in v.items() if key in sent}
            for k, v in state["receipts"].items()
            if visible(state, actor, {"actor": k})
        }
        return dict(
            pending=[
                e
                for e in events
                if e["actor"] != actor
                and e["id"] not in state["receipts"].get(actor, {})
            ],
            sent=[e for e in events if e["actor"] == actor],
            receipts=replies,
            recheck=audit(root, state, actor),
        )
    if action == "audit":
        return audit(root, state, actor)
    if getattr(args, "field_action", False):
        import forge_field

        return forge_field.run(args, root, state, actor)
    if action == "claims":
        from forge_claims import ledger

        return ledger(root, state, actor)
    if action == "link-claim":
        from forge_claims import attach

        return attach(root, state, actor, args.version, args.claim, args.run, args.part)
    if action == "synthesize":
        from forge_synthesis import synthesize

        return synthesize(root, state, actor, args.spec)
    if action == "resolve":
        from forge_manuscripts import accessible

        versions = list(dict.fromkeys(args.versions))
        if len(versions) < 2 or not all(accessible(state, actor, v) for v in versions):
            raise ValueError("Choose at least two distinct, accessible versions")
        report = audit(root, state, actor)
        return _event(
            state,
            actor,
            "decision",
            args.reason,
            outcome=args.outcome,
            versions=versions,
            recheck={
                v: report["versions"][v] for v in versions if v in report["versions"]
            },
        )
    if getattr(args, "team_run", False):
        import forge_team_runs

        result = forge_team_runs.run(args, root, state, actor)
        if action == "finish-run" and args.pilot_plan and not args.learn_project:
            raise ValueError("Use --pilot-plan with --learn-project")
        if action == "finish-run" and args.learn_project:
            import forge_field

            if args.status != "completed":
                raise ValueError("Only a completed run can propose a new check")
            result["learning"] = forge_field.learn(
                root,
                state,
                actor,
                args.run_id,
                args.learn_project,
                plan=args.pilot_plan,
                rules=getattr(args, "sample_rules", None),
            )
        if args.write:
            event = _event(state, actor, "run", f"{action} {args.run_id}")
            if state["runs"][args.run_id].get("scope") == "independent":
                event["scope"] = "independent"
        return result
    if getattr(args, "manuscript", False):
        import forge_manuscripts

        result = forge_manuscripts.run(args, root, state, actor)
        if action in ("snapshot", "review"):
            _event(state, actor, action, result["version"], version=result["version"])
        if action in ("drafts", "compare"):
            result["recheck"] = audit(root, state, actor)
        return result
    raise ValueError("Unknown team action")


def run(args):
    root = args.root.expanduser().resolve(strict=True)
    case = getattr(args, "record", None)
    if case is not None and (
        args.write or args.action not in (None, "board", "inbox", "policies", "lessons")
    ):
        raise ValueError("Only board, inbox, policies and lessons support --record")
    if args.action == "bind":
        args.thread = input().strip() if args.stdin else None
    with transaction(root) if args.write else nullcontext(read(root)) as state:
        result = _dispatch(args, root, state)
    if case is not None:
        import forge_usage
        from forge_usage_sources import workspace, team

        view = workspace(root, args.actor)
        if not view.actor or view.state != state:
            raise ValueError("Select the current registered member and retry")
        action = args.action or "board"
        items = team(view, result, action, args.json)
        result["usage"] = forge_usage.record(view, case, "team." + action, items)
        if action == "board" and not args.json:
            forge_usage.print_record(result["usage"])
    if args.action in ("board", None) and not args.json:
        print("\n".join(lines(result)))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(
        getattr(args, "team_run", False) and not args.write and not result["allowed"]
    )


def context(project, *, design=False):
    """Attach an opt-in board to an existing project without writing a receipt."""
    root = Path(os.environ.get("FORGE_WORKSPACE", ".")).resolve()
    if not (root / FILE).is_file():
        return None
    path = project.resolve()
    state = read(root)
    owner = next(
        (
            name
            for name, m in state["members"].items()
            if any(path.is_relative_to(root / p) for p in m["projects"])
        ),
        None,
    )
    if not owner:
        return None
    actor = current(state) or owner
    if actor != owner and not visible(state, actor, {"actor": owner}):
        return None
    report = board(root, state, actor)
    if design and actor == owner:
        from forge_field import design_advice

        guidance = design_advice(root, state, actor, path.relative_to(root).as_posix())
        if guidance:
            report["design_guidance"] = guidance
    return report
