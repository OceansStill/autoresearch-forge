"""Recompute evidence dependencies and artifact changes at read time."""

from collections import defaultdict
from pathlib import Path

from forge_claims import findings, ledger
from forge_team_shared import relative, signature, visible

MILESTONES = {
    "aris-plan.json": "plan",
    "aris-preflight.json": "preflight",
    "aris-ready.json": "ready",
    "aris-results.json": "results",
    "EXPERIMENT_AUDIT.json": "audit",
    "CLAIMS_FROM_RESULTS.md": "claims",
}


def progress(root, directory, record=None):
    """Keep file presence and the recorded claims independent."""
    row = dict(
        directory=directory, latest="unreported", audit="unknown", support="unknown"
    )
    for name, stage in MILESTONES.items():
        path = Path(directory) / name
        if not (root / path).exists():
            continue
        try:
            src = relative(root, path)
            if not src.is_file() or src.stat().st_size == 0:
                continue
            row["latest"] = stage
        except (OSError, ValueError):
            row["latest"] = "recheck"
            break
    info = record or findings(root, directory)
    if record:
        row["assessments"] = record["assessments"]
    row.update({key: info[key] for key in ("audit", "support", "parts", "issues")})
    return row


def observe(root, value):
    """Watch a specific file, including a milestone that does not exist yet."""
    path = Path(value)
    if (
        path.is_absolute()
        or not path.name
        or ".." in path.parts
        or path.parts[0] == ".forge-local"
    ):
        raise ValueError(f"Invalid milestone: {value}")
    if not (root / path).exists():
        relative(root, path.parent)
        if not (root / path).is_symlink():
            return None
    return signature(root, value)


def changes(root, member):
    result = {}
    for path, saved in member.get("watch", {}).items():
        try:
            current = observe(root, path)
            if current != saved:
                result[path] = (
                    "missing"
                    if current is None
                    else "created"
                    if saved is None
                    else "changed"
                )
        except (ValueError, OSError):
            result[path] = "unavailable"
    return result


def audit(root, state, actor):
    """Propagate rechecks, never confidence. A paper can have multiple parents."""
    from forge_manuscripts import accessible

    trace = ledger(root, state, actor)
    events = {e["id"]: e for e in state["events"]}
    replacements = {e["supersedes"]: e for e in events.values() if e.get("supersedes")}
    risks = {}
    panels = defaultdict(set)
    files = {}
    for key, event in events.items():
        issues = []
        if not visible(state, actor, event):
            risks[key] = ["restricted upstream record"]
            continue
        status = event["status"]
        if status in ("audited", "confirmed") and not event.get("run"):
            issues.append("author declaration without a linked run audit")
        if status in ("warning", "withdrawn", "refuted"):
            issues.append(status)
        replacement = replacements.get(key)
        if replacement:
            issues.append(
                "superseded by " + replacement["id"] + " · " + replacement["status"]
                if visible(state, actor, replacement)
                else "superseded · check with owner"
            )
        for value, expected in event.get("sources", {}).items():
            if value not in files:
                try:
                    files[value] = signature(root, value)
                except (ValueError, OSError):
                    files[value] = None
            if files[value] != expected:
                issues.append("source changed or unavailable · " + value)
        if event.get("run"):
            run = trace["runs"].get(event["run"])
            if run:
                issues.extend(run["warnings"] + run["issues"])
                if run["audit"] == "FAIL" or run["support"] in ("no", "partial"):
                    issues.append(
                        f"original claim · {run['support']} · audit {run['audit']}"
                    )
            else:
                issues.append("restricted run")

        for upstream in event.get("depends", []):
            if events[upstream]["kind"] in ("run", "progress", "files"):
                issues.append(
                    f"process notice {upstream} carries no scientific verdict"
                )
            if risks[upstream]:
                issues.append(f"recheck upstream {upstream}")
        risks[key] = issues
        for sample in event.get("samples", []):
            panels[event["sources"][sample]].add(key)

    papers = {}
    for version, paper in state["papers"].items():
        if not accessible(state, actor, version):
            continue
        issues = [f"recheck evidence {key}" for key in paper["evidence"] if risks[key]]
        for entry in trace["papers"][version]:
            number = entry["claim"]
            if not entry["links"]:
                issues.append(f"claim {number} has no indexed audit findings")
            for link in entry["links"]:
                for part, status in link["parts"].items():
                    if status != "supported":
                        issues.append(
                            f"claim {number} · {link['run']} · {part} · {status}"
                        )
        for parent in paper["parents"]:
            if papers.get(parent):
                issues.append(f"recheck parent {parent}")
        papers[version] = issues

    return dict(
        claims=trace,
        events={
            key: risks[key]
            for key, event in events.items()
            if risks[key] and visible(state, actor, event)
        },
        versions={key: issues for key, issues in papers.items() if issues},
        shared_samples=[
            dict(sha256=digest, events=sorted(ids))
            for digest, ids in panels.items()
            if len(ids) > 1
        ],
    )


def board(root, state, actor):
    from forge_team_runs import summary

    recheck = audit(root, state, actor) if actor else None
    reports = (
        {(r["actor"], r["directory"]): r for r in recheck["claims"]["runs"].values()}
        if recheck
        else {}
    )
    members = {}
    for name, data in state["members"].items():
        row = {k: data[k] for k in ("mode", "updated")}
        if (actor and visible(state, actor, {"actor": name})) or (
            not actor and data["mode"] != "independent"
        ):
            row["stage"] = data["stage"]
            row.update(
                {k: data[k] for k in ("projects", "focus", "model", "attention")}
            )
            row["changes"] = changes(root, data)
            row["tracked"] = [
                progress(root, folder, reports.get((name, folder)))
                for folder in data.get("tracked", [])
            ]
            if actor:
                from forge_manuscripts import accessible

                row["versions"] = [
                    k
                    for k, v in state["papers"].items()
                    if v["actor"] == name and accessible(state, actor, k)
                ]
        members[name] = row
    result = dict(revision=state["revision"], actor=actor, members=members)
    if actor:
        receipts = state["receipts"].get(actor, {})
        result["pending"] = [
            {k: event[k] for k in ("id", "actor", "kind", "status", "text", "time")}
            for event in state["events"]
            if event["actor"] != actor
            and event["id"] not in receipts
            and visible(state, actor, event)
        ]
        result["runs"] = summary(root, state, actor)
        result["recheck"] = recheck
    return result


def lines(report, limit=6):
    yield f"Forge team · {report['actor'] or 'overview'} · revision {report['revision']}"
    for key, row in report["members"].items():
        details = " · ".join(
            str(row[k])
            for k in ("stage", "mode", "updated", "model", "focus", "attention")
            if row.get(k)
        )
        yield f"  {key} · {details}"
        for item in row.get("tracked", []):
            yield f"    {item['directory']} · {item['latest']} file · audit {item['audit']} · claim support {item['support']}"
            for part, impact in item["parts"].items():
                status = item.get("assessments", {}).get(part, "audit finding only")
                yield f"      {part} · {status} · audit finding {impact}"
            for issue in item["issues"]:
                yield f"      Recheck · {issue}"
        if row.get("versions"):
            yield "    Drafts · " + ", ".join(row["versions"][-4:])
        for path, change in row.get("changes", {}).items():
            yield f"    {change} · {path}"
    if not report["actor"]:
        yield "  Choose team --as NAME board for that member’s updates."
        return
    for item in report.get("design_guidance", []):
        yield f"  Design suggestion · {item['id']} · {item['guidance']}"
    for run in report.get("runs", []):
        yield f"  {run['actor']} · {run['run_id']} · {run['status']}"
        for warning in run.get("warnings", []):
            yield f"    {warning}"
    pending = report["pending"]
    for item in pending[-limit:]:
        yield f"  {item['id']} · {item['actor']} · {item['kind']} · {item['status']} · {item['text']}"
    if len(pending) > limit:
        yield f"  {len(pending)} pending · team inbox for all updates"
    for field in ("events", "versions"):
        for key, reasons in report["recheck"][field].items():
            yield f"  Recheck {key} · " + ", ".join(reasons)
    for key, paths in report["recheck"]["claims"]["working_files_changed"].items():
        yield f"  {key} · {len(paths)} working files differ from snapshot"
    for group in report["recheck"]["shared_samples"]:
        yield "  Same sample file · " + ", ".join(group["events"])
