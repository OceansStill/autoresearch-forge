"""Explicit local decision records from a frozen alternative to follow-up evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from forge_team_shared import label, read, relative, signature
from forge_team_runs import _read, _stamp
from forge_usage_impact import TAGS as IMPACT_TAGS, _document, _RESTRICTED
import forge_usage_sources as sources

ACTIONS = ("adopt", "read", "reject", "defer")
TAGS = (*IMPACT_TAGS, "other")
FEEDBACK = ("useful", "duplicate", "irrelevant", "missed", "unknown")


def _text(value):
    text = " ".join((value or "").split())
    if not text or len(text) > 1000 or not text.isprintable():
        raise ValueError(
            "Use a short nonempty description, up to 1000 printable characters"
        )
    return text


def _project(view, name):
    name = Path(name)
    if not view.access.path_allowed(name):
        raise ValueError("Choose an accessible workspace project")
    directory = relative(view.root, name)
    if not directory.is_dir():
        raise ValueError("Expected a project directory")
    owners = {
        actor
        for actor, member in view.state["members"].items()
        for path in [*member.get("projects", []), member.get("project")]
        if path
        if name.is_relative_to(Path(path))
    }
    if owners and owners != {view.actor}:
        raise ValueError("Choose the registered project owner's view")
    for file in ("question.md", "forge-plan.json"):
        if not view.access.path_allowed(name / file):
            raise ValueError("Project unavailable for usage recording")
    return dict(
        project=name.as_posix(),
        question_sha256=signature(view.root, name / "question.md"),
        plan_sha256=signature(view.root, name / "forge-plan.json"),
    )


def _proof(view, case, value, quote):
    project = case["start"]["project"]
    path = Path(value)
    sources_used = set()
    for ref in case["refs"]:
        node = view.nodes[ref]
        sources_used.update((node.get("source"), node.get("plan")))
        if ref.startswith("event:"):
            sources_used.update(view.access.events[ref[6:]].get("sources", {}))
    if (
        not path.is_relative_to(project)
        or path.suffix.lower() not in (".md", ".txt", ".json")
        or path.name in ("question.md", "forge-plan.json")
        or str(path) in sources_used
        or any(
            str(path) in row.get("files", {}) or str(path) == row["plan"]
            for row in view.state["runs"].values()
        )
        or any(str(path) in e.get("samples", ()) for e in view.state["events"])
        or _RESTRICTED.search(str(path.relative_to(project)))
        or any(p.startswith(".") for p in path.parts)
    ):
        raise ValueError("Use a separate project decision or review document")
    if view.access.status_before_read({"source": path}) != "current":
        raise ValueError("Evidence unavailable")
    local = relative(view.root, path)
    if (
        not local.is_file()
        or local.stat().st_size > 2**20
        or local.stat().st_nlink != 1
    ):
        raise ValueError("Use a small regular text record")
    raw = _read(local, _stamp(local))
    if quote not in " ".join(raw.decode("utf-8").split()):
        raise ValueError(
            "Quote the decision or observation as written in the cited file"
        )
    return dict(source=str(path), sha256=sha256(raw).hexdigest())


def _planned(view, value, *, recorded=None):
    path = Path(value)
    if (
        not view.actor
        or path.suffix != ".json"
        or _RESTRICTED.search(path.name)
        or any(p.startswith(".") for p in path.parts)
        or not view.access.path_allowed(path)
    ):
        raise ValueError("Unavailable experiment plan")
    matches = [k for k, r in view.state["runs"].items() if Path(r["plan"]) == path]
    if matches:
        key = matches[0]
        row = view.state["runs"][key]
        if (
            len(matches) != 1
            or key not in view.registered
            or row["actor"] != view.actor
            or row.get("imported")
            or (recorded and recorded.get("reservation", key) != key)
        ):
            raise ValueError("Expected one visible prospective plan for this member")
        status = view.nodes["run:" + key]["status"]
        if row["status"] == "reserved" and status == "reserved":
            for name, stamp in row.get("files", {}).items():
                if (
                    not view.access.path_allowed(name)
                    or signature(view.root, name) != stamp[3]
                ):
                    raise ValueError("Reservation inputs changed")
        elif (
            not recorded
            or row["status"] != "completed"
            or status not in ("current", "quarantined")
        ):
            raise ValueError("Bind the owner's plan before results are available")
    elif recorded and "reservation" in recorded:
        raise ValueError("The reservation is no longer available")
    if not matches and view.access.status_before_read({"source": path}) != "current":
        raise ValueError("Unavailable experiment plan")
    file = relative(view.root, path)
    if file.stat().st_nlink != 1:
        raise ValueError("Choose a standalone plan")
    raw = _read(file, _stamp(file))
    if not _document(raw):
        raise ValueError("Use a nonempty experiment plan")
    digest = sha256(raw).hexdigest()
    if matches and view.state["runs"][matches[0]]["plan_sha256"] != digest:
        raise ValueError("Registered plan changed")
    if recorded is not None:
        if recorded["sha256"] != digest:
            raise ValueError("Plan changed")
        return recorded
    if any(
        (view.root / path.parent / name).exists()
        for name in (
            "aris-impact.json",
            "aris-results.json",
            "EXPERIMENT_AUDIT.json",
            "CLAIMS_FROM_RESULTS.md",
        )
    ):
        raise ValueError("A prospective plan cannot have existing results")
    return dict(
        source=str(path),
        sha256=digest,
        **({"reservation": matches[0]} if matches else {}),
    )


def _run(view, case, key):
    from forge_usage_impact import inspect_run

    plan = case["decision"].get("plan")
    if not plan or key not in view.registered:
        raise ValueError("Use a registered run for the plan named at decision time")
    run = view.state["runs"][key]
    if (
        run["actor"] != view.actor
        or Path(run["plan"]) != Path(plan["source"])
        or run["plan_sha256"] != plan["sha256"]
        or run["status"] != "completed"
        or run.get("imported")
        or run["updated"] < case["decision"]["time"]
    ):
        raise ValueError(
            "Expected the same prospective run completed after this decision"
        )
    impact = inspect_run(view, key)
    if impact["status"] not in ("current", "partial") or not impact["digest"]:
        raise ValueError("Recheck the run and its outcome evidence")
    tag = case["start"]["tag"]
    return dict(
        run=key,
        study=impact["study"],
        impact_sha256=impact["digest"],
        recurrence=impact["recurrence"].get(tag),
        detected_at=impact["detected_at"].get(tag),
        feedback=impact["reminders"].get(tag, "unknown"),
        audit=impact["audit"],
    )


def _case(view, events):
    start = events[0]
    if start["kind"] != "start" or events[-1]["kind"] == "retract":
        raise ValueError("Record unavailable")
    scope = _project(view, start["project"])
    if any(start[k] != v for k, v in scope.items()):
        raise ValueError("Project changed")
    case = dict(start=start, phase="started", refs={}, lookups=[])
    for event in events[1:]:
        kind = event["kind"]
        if kind == "lookup" and case["phase"] in ("started", "collecting"):
            case["phase"] = "collecting"
            case["lookups"].append(event)
            for k, v in event["refs"].items():
                if not sources.current(view, k, v):
                    raise ValueError("Source changed")
                case["refs"][k] = v
        elif kind == "decision" and case["phase"] == "collecting":
            for k, choice in event["choices"].items():
                if k not in case["refs"] or (
                    choice == "adopt"
                    and not sources.can_adopt(view, start["project"], k)
                ):
                    raise ValueError("Decision source unavailable")
            if event.get("plan"):
                plan = event["plan"]
                _planned(view, plan["source"], recorded=plan)
            case.update(decision=event, phase="decided")
        elif kind == "outcome" and case["phase"] == "decided":
            if event.get("run"):
                checked = _run(view, case, event["run"])
                if any(event[k] != v for k, v in checked.items()):
                    raise ValueError("Outcome changed")
            case.update(outcome=event, phase="followed_up")
        else:
            raise ValueError("Unexpected decision record sequence")
        proof = event.get("evidence")
        if proof and view.access.status(proof) != "current":
            raise ValueError("Recheck decision evidence")
    return case


def _records(view):
    from forge_usage_store import read as load

    return load(view.root, view.actor)


def _get(view, key):
    history = _records(view).get(label(key))
    if history:
        try:
            return _case(view, history), len(history)
        except (OSError, KeyError, ValueError, TypeError):
            pass
    raise ValueError(
        "Unknown, withdrawn or changed usage record. Check the member and sources."
    )


def _check(view):
    from forge_lineage import _load

    if read(view.root) != view.state or _load(view.root)[1] != view.digest:
        raise ValueError("Workspace changed during usage check. Retry.")


def _append(view, key, event, expected):
    from forge_usage_store import append

    _check(view)
    event.update(board_revision=view.state["revision"], snapshot_sha256=view.digest)
    return append(view.root, view.actor, label(key), event, expected=expected)


def record(view, key, channel, items, *, project=None):
    case, n = _get(view, key)
    if case["phase"] not in ("started", "collecting"):
        raise ValueError("Open a new case for lookups after a decision")
    if (
        project is not None
        and project.absolute() != view.root / case["start"]["project"]
    ):
        raise ValueError("Record the step against its own project")
    event = _append(view, key, dict(kind="lookup", channel=channel, **items), n)
    return dict(
        case=key,
        seq=event["seq"],
        channel=channel,
        references=sorted(items["refs"]),
        skipped=items["skipped"],
    )


def print_record(info):
    print(
        f"Recorded {info['case']} · returned IDs · "
        + (", ".join(info["references"]) or "none")
    )
    if info["skipped"]:
        print(f"  Withheld or ineligible · {info['skipped']}")


def _decide(view, case, args):
    if case["phase"] != "collecting":
        raise ValueError("Record a lookup before one decision per case")
    choices = {}
    for action in ACTIONS:
        for key in getattr(args, action):
            if key in choices or key not in case["refs"]:
                raise ValueError("Choose each returned reference at most once")
            if action == "adopt" and not sources.can_adopt(
                view, case["start"]["project"], key
            ):
                raise ValueError(
                    "Adoption requires a current source and a retained policy for this project"
                )
            choices[key] = action
    if bool(choices) == args.unchanged:
        raise ValueError("Classify returned IDs or explicitly record --unchanged")
    result = dict(kind="decision", choices=choices, reason=_text(args.reason))
    if args.plan:
        if case["start"]["tag"] == "other":
            raise ValueError(
                "Choose a recurrence tag at start to bind a prospective plan"
            )
        result["plan"] = _planned(view, args.plan)
    if args.adopt:
        after = _text(args.after)
        if after == case["start"]["before"] or not args.evidence:
            raise ValueError("Adoption needs a changed decision and its evidence file")
        proof = _proof(view, case, args.evidence, after)
        if args.plan and Path(args.plan) == Path(proof["source"]):
            raise ValueError("Use a separate decision document")
        if view.access.status(proof) != "current":
            raise ValueError("Use an accessible project decision file")
        result.update(after=after, evidence=proof)
    elif args.after or args.evidence:
        raise ValueError("A changed decision needs an adopted source")
    return result


def _outcome(view, case, args):
    if case["phase"] != "decided":
        raise ValueError("Record one follow-up after the decision")
    if args.run:
        if args.note or args.recurrence or args.feedback:
            raise ValueError("Run outcomes use the original impact record")
        return dict(kind="outcome", **_run(view, case, label(args.run)))
    if case["decision"].get("plan"):
        raise ValueError("Complete a bound plan using --run")
    note = _text(args.note)
    proof = _proof(view, case, args.evidence, note)
    if view.access.status(proof) != "current" or proof["sha256"] == case[
        "decision"
    ].get("evidence", {}).get("sha256"):
        raise ValueError("Use a separate current follow-up file")
    return dict(
        kind="outcome",
        evidence=proof,
        note=note,
        recurrence={"yes": True, "no": False}.get(args.recurrence),
        feedback=args.feedback or "unknown",
    )


def _execute(args, view):
    if args.action == "report":
        from forge_usage_report import report

        valid = {}
        excluded = dict(retracted=0, recheck=0)
        for name, events in _records(view).items():
            if events[-1]["kind"] == "retract":
                excluded["retracted"] += 1
                continue
            try:
                valid[name] = _case(view, events)
            except (OSError, ValueError, KeyError, TypeError):
                excluded["recheck"] += 1
        result = report(view, valid, excluded)
        _check(view)
        return result
    key = label(args.case)
    if args.action == "start":
        scope = _project(view, args.project)
        event = dict(kind="start", before=_text(args.before), tag=args.tag, **scope)
        n = 0
    elif args.action == "retract":
        events = _records(view).get(key, [])
        if not events or events[-1]["kind"] == "retract":
            raise ValueError("Unknown or already withdrawn record")
        event = dict(kind="retract", reason=_text(args.reason))
        n = len(events)
    else:
        case, n = _get(view, key)
        if args.action == "status":
            _check(view)
            return dict(case=key, actor=view.actor, **case)
        if args.action == "decide":
            event = _decide(view, case, args)
        else:
            event = _outcome(view, case, args)
    saved = _append(view, key, event, n)
    return dict(
        case=key,
        actor=view.actor,
        kind=saved["kind"],
        seq=saved["seq"],
        time=saved["time"],
    )


def run(args):
    view = sources.workspace(args.root, args.actor, args.catalog)
    result = _execute(args, view)
    if args.action == "report" and not args.json:
        from forge_usage_report import lines

        print("\n".join(lines(result)))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


def register(commands):
    # Accept view options on either side of the action, like memory.
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    common.add_argument("--root", type=Path)
    common.add_argument("--as", dest="actor")
    common.add_argument("--catalog")
    common.add_argument("--json", action="store_true")
    usage = commands.add_parser(
        "usage", help="Trace how returned memories inform decisions and follow-up"
    )
    usage.set_defaults(handler=run)
    usage.add_argument("--root", type=Path)
    usage.add_argument("--as", dest="actor")
    usage.add_argument("--catalog")
    usage.add_argument("--json", action="store_true")
    actions = usage.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "report",
        parents=[common],
        help="Read current coverage, decisions, outcomes and policy status",
    )
    start = actions.add_parser(
        "start",
        parents=[common],
        help="Freeze a proposed action before looking up memories",
    )
    start.add_argument("case")
    start.add_argument("--project", required=True)
    start.add_argument("--before", required=True)
    start.add_argument("--tag", choices=TAGS, default="other")
    decision = actions.add_parser(
        "decide",
        parents=[common],
        help="Classify returned sources and document the change",
    )
    decision.add_argument("case")
    for name in ACTIONS:
        decision.add_argument("--" + name, action="append", default=[], metavar="ID")
    decision.add_argument("--unchanged", action="store_true")
    decision.add_argument("--reason", required=True)
    decision.add_argument("--after", help="Exact excerpt of the changed decision")
    decision.add_argument("--evidence", help="Workspace-relative project document")
    decision.add_argument(
        "--plan", help="Bind the future run to this exact plan before results"
    )
    result = actions.add_parser(
        "outcome",
        parents=[common],
        help="Link the completed run or a documented manual follow-up",
    )
    result.add_argument("case")
    source = result.add_mutually_exclusive_group(required=True)
    source.add_argument("--run")
    source.add_argument("--evidence")
    result.add_argument("--note", help="Exact excerpt from the manual follow-up")
    result.add_argument("--recurrence", choices=("yes", "no", "unknown"))
    result.add_argument("--feedback", choices=FEEDBACK)
    status = actions.add_parser("status", parents=[common])
    status.add_argument("case")
    retract = actions.add_parser(
        "retract",
        parents=[common],
        help="Withdraw a record while preserving its history",
    )
    retract.add_argument("case")
    retract.add_argument("--reason", required=True)
