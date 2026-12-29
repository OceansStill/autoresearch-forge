"""Add visible team references to a memory view. Never display sample keys."""

from itertools import combinations
from pathlib import Path

import forge_claims as claims
import forge_field as field
from forge_evidence import LEDGER, _digest, _read
from forge_lesson_bridge import _receipt, _source
from forge_manuscripts import _lineage
from forge_team_identity import overlap
from forge_team_runs import _exposures
from forge_team_shared import visible


def _safe_run(view, row):
    directory = Path(row["plan"]).parent
    inputs = [row["plan"], *row.get("files", {})]
    inputs.extend(directory / f for f in (claims.AUDIT, claims.REPORT, claims.RESULTS))
    return all(
        view.access.status_before_read({"source": f}) != "private" for f in inputs
    )


def _events(view):
    allowed = set()
    for event in view.state["events"]:
        run = event.get("run")
        if not visible(view.state, view.actor, event) or (
            run and "run:" + run not in view.nodes
        ):
            continue
        if not allowed.issuperset(event.get("depends", [])):
            continue
        files = event.get("sources", {})
        statuses = {
            view.access.status({"source": path, "sha256": digest})
            for path, digest in files.items()
        }
        if "private" in statuses:
            continue
        name = event["id"]
        key = "event:" + name
        allowed.add(name)
        status = event["status"]
        if status != "withdrawn" and (
            name in view.access.replaced
            or statuses - {"current"}
            or (run and view.nodes["run:" + run]["status"] != "current")
            or any(
                view.nodes["event:" + dep]["status"]
                in ("recheck", "withdrawn", "refuted")
                for dep in event.get("depends", [])
            )
        ):
            status = "recheck"
        view.node(key, status=status, kind=event["kind"], scope="notice")
        if run:
            view.edge(key, "reports", "run:" + run)
        for dep in event.get("depends", []):
            view.edge(key, "depends_on", "event:" + dep)
        if event.get("supersedes"):
            view.edge(key, "replaces", "event:" + event["supersedes"])
    return allowed


def register_runs(view):
    for name, row in view.state["runs"].items():
        if not visible(view.state, view.actor, row) or not _safe_run(view, row):
            continue
        plan = row["plan"]
        status = view.access.status({"source": plan, "sha256": row["plan_sha256"]})
        if status == "private":
            continue
        if status == "withdrawn":
            view.excluded["withdrawn_runs"] += 1
        elif row["status"] in ("reserved", "failed"):
            status = row["status"]
        elif status == "recheck":
            view.problems["run_sources"] += 1
        view.plans[Path(plan)].append(name)
        view.registered.add(name)
        view.node(
            "run:" + name,
            status=status,
            registration=row["status"],
            plan=plan,
            sample_count=len(row.get("samples", {})),
        )

    def include_run(key):
        return view.nodes.get("run:" + key, {}).get("status") == "current"

    events = _events(view)

    def include_version(key):
        for record in _lineage(view.state, key).values():
            if not events.issuperset(record["evidence"]):
                return False
            if not view.access.path_allowed(record["project"]):
                return False
            if any(
                not view.access.path_allowed(f["path"])
                for f in record["files"].values()
                if "path" in f
            ):
                return False
        return True

    view.trace_data = claims.ledger(
        view.root,
        view.state,
        view.actor,
        include_run=include_run,
        include_version=include_version,
    )
    for name, result in view.trace_data["runs"].items():
        node = view.nodes["run:" + name]
        if result["audit"] == "FAIL":
            node.update(status="quarantined", audit="FAIL")
            view.excluded["failed_audits"] += 1
        elif result["issues"]:
            node.update(status="recheck")
            view.problems["run_reports"] += 1
        else:
            node.update(
                audit=result["audit"],
                support=result["support"],
                findings=[
                    dict(
                        id=k,
                        label=result["part_labels"].get(k, k),
                        assessment=assessment,
                    )
                    for k, assessment in result["assessments"].items()
                ],
            )
            if "unknown" in (result["audit"], result["support"]):
                view.coverage["incomplete_reports"] += 1


def _overlaps(view):
    runs = view.state["runs"]
    names = [k for k in runs if k in view.registered]
    for key in names:
        parent = runs[key].get("replicate_of")
        if parent in view.registered:
            view.edge("run:" + key, "replicates", "run:" + parent)
    for left, right in combinations(names, 2):
        a, b = runs[left], runs[right]
        pairs = overlap(b, a, _exposures(b), _exposures(a))
        if pairs:
            main = sum(k in b["samples"] and v in a["samples"] for k, v in pairs)
            view.edge(
                "run:" + left, "overlaps", "run:" + right, count=len(pairs), main=main
            )
        elif left in b.get("overlap", []) or right in a.get("overlap", []):
            view.edge("run:" + left, "overlaps", "run:" + right, historical=True)


def _manuscripts(view):
    # Visibility is decided by the ledger, including all earlier versions.
    trace = view.trace_data
    latest = {
        (link["version"], link["claim"], link["run"]): link
        for link in view.state.get("claim_links", [])
    }
    visible_links = {
        k for k, link in latest.items() if visible(view.state, view.actor, link)
    }
    for version, statements in trace["papers"].items():
        paper = view.state["papers"][version]
        key = "version:" + version
        if paper["sha256"] != _digest(
            {k: v for k, v in paper.items() if k != "sha256"}
        ):
            view.node(key, status="recheck")
            view.problems["manuscripts"] += 1
            continue
        row = view.node(
            key,
            status="snapshot",
            working_copy_changed=version in trace["working_files_changed"],
        )
        for parent in paper["parents"]:
            prev = "version:" + parent
            view.edge(key, "extends", prev)
            if view.nodes.get(prev, {}).get("status") != "snapshot":
                row["status"] = "recheck"
        for event in paper["evidence"]:
            ref = "event:" + event
            view.edge(key, "cites", ref)
            if view.nodes[ref]["status"] in (
                "recheck",
                "withdrawn",
                "refuted",
                "warning",
            ):
                row["status"] = "recheck"
        for claim in statements:
            number = claim["claim"]
            ref = f"statement:{version}#{number}"
            links = {link["run"]: link for link in claim["links"]}
            # Keep withdrawn evidence visible as a pointer, never as an assessment.
            for v, n, run in sorted(visible_links):
                if (v, n) == (version, number) and run in view.registered:
                    links.setdefault(run, None)
            status = "linked" if links else "unlinked"
            if not links:
                view.coverage["unlinked_statements"] += 1
            node = view.node(ref, status=status, scope="manuscript")
            view.edge(key, "contains", ref)
            for run, link in links.items():
                other = "run:" + run
                if (
                    not link
                    or link["stale"]
                    or view.nodes[other]["status"] != "current"
                ):
                    node["status"] = "recheck"
                    view.edge(ref, "recheck", other)
                    if link and link["stale"]:
                        view.problems["stale_claim_links"] += 1
                else:
                    assessments = link["parts"]
                    view.edge(ref, "uses", other, assessments=assessments)
                    if node["status"] != "recheck" and (
                        not assessments or set(assessments.values()) != {"supported"}
                    ):
                        node["status"] = "review"
            if node["status"] != "linked":
                row["status"] = "recheck"
            if node["status"] != "recheck":
                node["title"] = claim["text"]


def _policies(view):
    exports = {}
    for key, record in view.state.get(field.STORE, {}).items():
        source = "run:" + record["run"]
        if record["run"] not in view.registered or not field._allowed(
            view.state, view.actor, record
        ):
            continue
        if not all(
            view.access.path_allowed(p) for p in (record["project"], *record["digests"])
        ):
            continue
        stage = "recheck"
        if view.nodes[source]["status"] == "current":
            stage = field._review(view.root, view.state, view.actor, record)
        node = view.node("policy:" + key, status=stage, scope="process_only")
        if stage == "recheck":
            view.problems["policy_sources"] += 1
        elif stage not in ("rejected", "rolled_back"):
            node.update(
                rule=record["rule"], after=record["after"], project=record["project"]
            )
            if record["actor"] == view.actor:
                receipt = _receipt(record)
                exports.setdefault(record["project"], {})[_source(receipt)] = receipt
        view.edge("policy:" + key, "learned_from", source)
    for key, record in view.state.get(field.STORE, {}).items():
        if record.get("parent"):
            view.edge("policy:" + key, "revises", "policy:" + record["parent"])
    for project, receipts in exports.items():
        _export_links(view, Path(project), receipts)


def _export_links(view, project, receipts):
    """An owner may trace a project receipt. Never infer use or approval from export."""
    if not view.access.path_allowed(project / LEDGER):
        return
    for file in sorted((view.root / project / LEDGER).glob("*.json")):
        local = file.relative_to(view.root)
        if view.access.status_before_read({"source": local}) != "current":
            continue
        try:
            event = _read(file)
            sources = event.get("sources")
            if not isinstance(sources, list) or len(sources) != 1:
                continue
            source = sources[0]
            if source not in receipts or event.get("limits") != ["process_only"]:
                continue
            path = project / source
            if not view.checked(
                dict(source=path, sha256=event["files"][source]), "receipts"
            ):
                continue
            receipt = receipts[source]
            if _read(view.root / path) != receipt or _digest(event)[:16] != file.stem:
                raise ValueError("Stale export")
        except (KeyError, TypeError, ValueError, OSError):
            view.problems["exports"] += 1
            continue
        key = f"lesson:{project}#{file.stem}"
        view.node(key, source=str(local), scope="process_only", status="export_record")
        view.aliases[file.stem].add(key)
        view.edge("policy:" + receipt["id"], "exported_as", key)


def connect_team(view):
    # A report can fail after the event paths passed their visibility checks.
    for event in view.state["events"]:
        row = view.nodes.get("event:" + event["id"])
        if not row or row["status"] in ("withdrawn", "refuted"):
            continue
        if (
            event.get("run")
            and view.nodes["run:" + event["run"]]["status"] != "current"
        ) or any(
            view.nodes["event:" + k]["status"] in ("withdrawn", "refuted", "recheck")
            for k in event.get("depends", [])
        ):
            row["status"] = "recheck"
    _overlaps(view)
    _manuscripts(view)
    _policies(view)
