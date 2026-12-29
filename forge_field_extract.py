"""Read-only process observations from registered runs and reproducible pilots."""

from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import forge_claims as claims
import forge_feasibility as feasibility
import forge_team_runs as runs
from forge_field_eval import _audit as _pilot_audit, rehearsal
from forge_team_identity import SampleKeys
from forge_team_shared import signature, visible


_REPORTS = {claims.AUDIT, claims.REPORT, claims.RESULTS}
_INVALID = (
    ValueError,
    OSError,
    KeyError,
    TypeError,
    IndexError,
    ArithmeticError,
    RecursionError,
)
_NEXT = {
    "positive_control": "Check that the positive control clears its declared limit on a separate pilot.",
    "control": "Test the control against its declared limit on a separate pilot.",
    "coverage": "Measure joint eligibility on an independent pilot. Compare the projected count and its uncertainty interval with the required minimum before allocation.",
    "balance": "Check matching against its declared tolerance on a separate pilot.",
}
_MISS = {"ge": "<", "gt": "<=", "le": ">", "lt": ">="}


def _restore(root, record, sample_rules):
    """Verify the original schema before using current aliases or revisions."""
    if signature(root, record["plan"]) != record["plan_sha256"]:
        raise ValueError("Registered plan changed")
    args = SimpleNamespace(
        plan=record["plan"],
        model=None,
        replicate_of=record["replicate_of"],
        sample_rules=sample_rules,
    )
    legacy = "sample_schema" not in record
    restored = runs._freeze(
        root, args, fallback_model=record["model_sha256"], legacy=legacy
    )
    if runs._snapshot(restored) != runs._snapshot(record):
        raise ValueError("Frozen run changed")
    if legacy:
        restored = runs._freeze(root, args, fallback_model=record["model_sha256"])
        if runs._snapshot(restored)["files"] != runs._snapshot(record)["files"]:
            raise ValueError("Unregistered inputs")
    return restored


def _keys(record):
    keys = set(runs._exposures(record))
    for key, aliases in record.get("sample_aliases", {}).items():
        if key in keys:
            keys.update(aliases)
    return keys


def _withdrawn(state, actor, key):
    events = {e["id"]: e for e in state.get("events", [])}
    for event in events.values():
        if event.get("status") != "withdrawn" or not visible(state, actor, event):
            continue
        visited = set()
        while event and event["id"] not in visited:
            if event.get("run") == key:
                return True
            visited.add(event["id"])
            event = events.get(event.get("supersedes"))
    return False


def _available(state, actor, key):
    seen = set()
    while key:
        row = state["runs"].get(key)
        if (
            key in seen
            or not row
            or not visible(state, actor, row)
            or row["status"] != "completed"
            or _withdrawn(state, actor, key)
        ):
            return False
        seen.add(key)
        key = row.get("replicate_of")
    return True


def _linked_drift(state, actor, key, info):
    """Use visible links only as earlier file signatures, never as evidence text."""
    from forge_manuscripts import accessible

    latest = {
        (link["version"], link["claim"]): link
        for link in state.get("claim_links", [])
        if link["run"] == key
    }
    for (version, _), link in latest.items():
        if visible(state, actor, link) and accessible(state, actor, version):
            if (
                info["digests"] != link["digests"]
                or state["runs"][key]["plan_sha256"] != link["plan_sha256"]
            ):
                return True
    return False


def _bundle(root, plan, digests):
    """Validate structured run declarations and any bindings to the selected files."""
    directory = Path(plan).parent
    read = feasibility._reader()

    def declaration(name):
        raw = read(feasibility._input(root, name))
        if sha256(raw).hexdigest() != digests[name]:
            raise ValueError("Run declaration changed")
        return json.loads(raw, object_pairs_hook=feasibility._unique)

    study = declaration(plan)
    results = declaration((directory / claims.RESULTS).as_posix())
    audit = declaration((directory / claims.AUDIT).as_posix())
    if any(rehearsal(data) for data in (study, results, audit)):
        return False
    if (
        str(audit.get("overall_verdict", audit["verdict"])).upper() != audit["verdict"]
        or audit.get("acceptance_status") == "rejected"
    ):
        raise ValueError("Conflicting audit verdict")
    for name, value in audit.get("audited_input_hashes", {}).items():
        ref = name if name in digests else (directory / name).as_posix()
        if ref in digests and str(value).removeprefix("sha256:") != digests[ref]:
            raise ValueError("Audit input changed")
    return True


def _private_paths(state, actor):
    """A supplied replay cannot make another member's private files visible."""
    paths = set()
    for owner, member in state["members"].items():
        if not visible(state, actor, {"actor": owner}):
            paths.update(Path(p) for p in member.get("projects", []))
    for row in state["runs"].values():
        if not visible(state, actor, row):
            plan = Path(row["plan"])
            paths.add(plan.parent if plan.parent.parts else plan)
            paths.update(Path(f) for f in row.get("files", {}))
    return paths


def _receipt(root, directory, read, inputs, required):
    """Check an optional sha256sum receipt without following arbitrary references."""
    path = directory / "inputs.sha256"
    if not path.exists() and not path.is_symlink():
        return
    receipt = feasibility._input(directory, path.name)
    expected = {}
    for line in read(receipt).decode().splitlines():
        digest, name = line.split("  ", 1)
        if name in expected:
            raise ValueError("Ambiguous receipt")
        expected[name] = digest
    report = (directory / "report.json").relative_to(root).as_posix()
    if report in expected:
        read(feasibility._input(directory, "report.json"))
        required.add(report)
    if any(
        expected.get(k) != inputs[k]
        for k in required | (expected.keys() & inputs.keys())
    ):
        raise ValueError("Replay inputs changed")


def _replay(root, pilot_plan, original, sample_rules, digests, required, private):
    path = feasibility._input(root, str(pilot_plan))
    reader = feasibility._reader()
    inputs = digests.copy()

    def read(file):
        relative = file.relative_to(root)
        name = relative.as_posix()
        if name not in digests and any(relative.is_relative_to(p) for p in private):
            raise ValueError("Unavailable replay source")
        data = reader(file)
        digest = sha256(data).hexdigest()
        if inputs.setdefault(name, digest) != digest:
            raise ValueError("Replay input changed")
        required.add(name)
        return data

    result, pilots, targets = _pilot_audit(path, read, SampleKeys(sample_rules))
    # Historical targets and every measured unit must be traceable. A replay
    # cannot change the original role by relabeling confirmation rows as dev.
    exposed = runs._exposures(original)
    if (
        not targets
        or result["timing"] != "retrospective"
        or not targets.keys() <= exposed.keys()
        or not pilots <= exposed.keys()
        or any(exposed[k] == "confirmation" for k in pilots)
    ):
        raise ValueError("Unverified historical replay")
    _receipt(root, path.parent, read, inputs, required.copy())
    digests.update(inputs)
    return result


def _pilot(report, audit, emit):
    if not report["checks"]:
        return [
            emit(
                "pilot",
                "Measurements withheld.",
                "Check pilot provenance.",
                "Protected or conflicting pilot sources.",
                status="blocked",
            )
        ]
    result = []
    for check in report["checks"]:
        if check["status"] == "pass":
            continue
        kind = check["kind"]
        field = check["field"]
        if isinstance(field, list):
            field = json.dumps(field, ensure_ascii=False)
        scope = f"{report['timing']} pilot · {field}"
        limited = (
            audit != "PASS"
            or check["status"] != "fail"
            or report["timing"] not in ("retrospective", "prospective")
            or (
                report["timing"] == "prospective"
                and (report["independent"] is not True or report["overlap_n"])
            )
        )
        if check["status"] == "fail":
            op = next(k for k in _MISS if k in check)
            prefix = f"{check['stat']} over {check['n']} units"
            if kind == "coverage":
                prefix = (
                    f"{check['successes']}/{check['n']} eligible. "
                    f"Projected count for {check['target_n']} units"
                )
            estimate = check["estimate"]
            if kind == "coverage" and estimate.is_integer():
                estimate = int(estimate)
            before = f"{prefix} is {estimate} {_MISS[op]} {check[op]}."
        else:
            before = f"{check['status']} over {check['n']} units."
        reason = check["reason"] + ". "
        if audit == "WARN":
            reason += "Audit WARN requires review. "
        reason += (
            "Process observation only. No execution clearance or scientific inference."
        )
        result.append(
            emit(
                kind,
                before,
                _NEXT[kind],
                reason,
                field=field,
                scope=scope,
                status="review" if limited else "eligible",
            )
        )
    if not result:
        result.append(
            emit(
                "pilot",
                "No failed pilot checks.",
                "Retain the declared checks.",
                "No new process candidate from these measurements.",
            )
        )
    return result


def _diagnostics(state, actor, key, info, emit):
    rows = []
    if info["audit"] == "WARN" or not info.get("review_complete"):
        rows.append(
            emit(
                "audit",
                f"Audit {info['audit']}.",
                "Review the audit scope and outstanding conditions.",
                "Audit warning or unverified review coverage.",
            )
        )
    for part in info["parts"] or ["overall"]:
        assessment = claims.assessment(info, part)
        if assessment != "supported":
            rows.append(
                emit(
                    "claim_gap",
                    f"{part} is {assessment}.",
                    "Keep the tested claim and its limits separate.",
                    "Assessment from the run audit and results report only.",
                    field=part,
                    scope="run claim",
                )
            )
    record = state["runs"][key]
    if any(
        (name in record.get("overlap", []) or key in other.get("overlap", []))
        and visible(state, actor, other)
        for name, other in state["runs"].items()
    ):
        rows.append(
            emit(
                "shared_samples",
                "Sample reuse recorded.",
                "Check the overlap before combining runs.",
                "Shared samples cannot count as independent replications.",
            )
        )
    return rows


def _scan_one(root, state, actor, key, pilot_plan, sample_rules):
    record = state["runs"][key]
    source = dict(
        run=key,
        actor=record["actor"],
        audit="unknown",
        digests={},
        sample_keys=sorted(_keys(record)),
    )

    def emit(rule, before, after, reason, *, status="review", field="", scope="run"):
        return dict(
            source,
            rule=rule,
            status=status,
            field=field,
            scope=scope,
            before=before,
            after=after,
            reason=reason,
        )

    def block(rule, reason):
        return [
            emit(
                rule,
                reason,
                "Recheck the source before reuse.",
                "Source quarantined.",
                status="blocked",
            )
        ]

    if not _available(state, actor, key):
        return block(
            "run_status",
            "Run or replication source incomplete, unavailable or withdrawn.",
        )
    try:
        restored = _restore(root, record, sample_rules)
    except _INVALID:
        return block(
            "source_drift", "Frozen plan, inputs or identities no longer match."
        )
    source["sample_keys"] = sorted(_keys(record) | _keys(restored))
    digests = source["digests"]
    digests.update(runs._snapshot(restored)["files"])
    directory = Path(record["plan"]).parent
    info = claims.findings(root, directory)
    info["status"] = record["status"]
    source["audit"] = info["audit"]
    reports = {(directory / k).as_posix(): v for k, v in info["digests"].items()}
    digests.update(reports)
    if info["audit"] == "FAIL" or info["issues"]:
        return block("audit", "Failed, invalid or inconsistent run evidence.")
    if _linked_drift(state, actor, key, info):
        return block("source_drift", "Reports differ from indexed source signatures.")
    missing = _REPORTS - info["digests"].keys()
    if missing:
        return [
            emit(
                "missing_reports",
                "Missing " + ", ".join(sorted(missing)) + ".",
                "Locate the matching run reports.",
                "No verified audit bundle.",
            )
        ]
    try:
        if not _bundle(root, record["plan"], digests):
            return block("rehearsal", "A source declares a software exercise.")
    except _INVALID:
        return block("audit", "Conflicting audit or changed source declaration.")
    report = restored.get("_feasibility")
    if pilot_plan is not None:
        try:
            report = _replay(
                root,
                pilot_plan,
                restored,
                sample_rules,
                digests,
                {record["plan"], *reports},
                _private_paths(state, actor),
            )
        except _INVALID:
            return block(
                "pilot", "Cannot verify replay inputs, timing or sample identities."
            )
    try:
        if any(signature(root, k) != v for k, v in digests.items()):
            return block("source_drift", "Source changed during extraction.")
    except _INVALID:
        return block("source_drift", "Source unavailable during extraction.")
    observations = (
        [] if pilot_plan is not None else _diagnostics(state, actor, key, info, emit)
    )
    if report:
        observations.extend(_pilot(report, info["audit"], emit))
    else:
        observations.append(
            emit(
                "no_pilot",
                "No registered feasibility checks.",
                "Use a traceable pilot if a preflight change is proposed.",
                "Run reports alone cannot identify a failed pilot check.",
            )
        )
    return observations


def scan(root, state, actor, *, run_id=None, pilot_plan=None, sample_rules=None):
    """Extract process candidates without writing the board or executing a run."""
    if actor not in state["members"]:
        raise ValueError("Choose a registered member")
    if pilot_plan is not None and run_id is None:
        raise ValueError("Select one run for a retrospective pilot")
    registered = state["runs"]
    if run_id is not None:
        if run_id not in registered or not visible(state, actor, registered[run_id]):
            raise ValueError("Choose a visible registered run")
        keys = [run_id]
    else:
        keys = [
            k
            for k, row in sorted(registered.items())
            if row["status"] not in ("reserved", "observed")
            and visible(state, actor, row)
        ]
    return [
        entry
        for key in keys
        for entry in _scan_one(Path(root), state, actor, key, pilot_plan, sample_rules)
    ]
