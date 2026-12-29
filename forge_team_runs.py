"""Coordinate declared experiments inside the team's locked state. Never run code."""

from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from forge_team_identity import (
    SampleKeys,
    digest as _digest,
    fingerprint,
    overlap,
    same_experiment,
)
from forge_team_shared import label, now, relative, visible


MAX_FILE = 8 << 20
MAX_TOTAL = 32 << 20
DEVELOPMENT = {"training", "exploration", "calibration", "selection", "tuning"}
ROLES = DEVELOPMENT | {"confirmation", "evaluation", "replay"}


def add_commands(subparsers):
    for name, help_text in (
        ("check-run", "Check a local experiment against team reservations"),
        ("verify-run", "Recheck a frozen reservation before submission"),
        ("reserve", "Freeze a local experiment without submitting it"),
        ("import-run", "Index an existing plan at its current revision"),
        ("finish-run", "Record an outcome or withdraw a run"),
    ):
        parser = subparsers.add_parser(name, help=help_text)
        parser.set_defaults(
            team_run=True,
            write=name not in ("check-run", "verify-run"),
            run_action=name,
        )
        if name != "check-run":
            parser.add_argument("run_id")
        if name == "finish-run":
            parser.add_argument(
                "--pilot-plan", help="Historical pilot linked to --learn-project"
            )
            parser.add_argument(
                "--learn-project",
                help="Index check candidates for this project on completion",
            )
            parser.add_argument(
                "--status", choices=("completed", "failed", "withdrawn"), required=True
            )
        else:
            parser.add_argument(
                "--plan",
                required=name != "verify-run",
                help="Workspace-relative JSON file",
            )
            parser.add_argument(
                "--model", help="Model revision if omitted from the plan"
            )
            if name != "verify-run":
                parser.add_argument("--replicate-of", metavar="RUN_ID")


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string in the run plan")
    return value


def _names(values):
    if not isinstance(values, list):
        raise ValueError("Expected a list of names in the run plan")
    return sorted({_name(value) for value in values})


def _stamp(path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def _read(path, stamp):
    if not path.is_file() or stamp[0] > MAX_FILE:
        raise ValueError("Use a regular file up to 8 MiB or a small manifest")
    with path.open("rb") as stream:
        data = stream.read(stamp[0] + 1)
    if len(data) != stamp[0] or _stamp(path) != stamp:
        raise ValueError("An input changed while freezing the experiment")
    return data


def _rows(data, suffix, *, identity=None):
    identity = identity or SampleKeys()
    shared_shard = None
    if suffix == ".jsonl":
        rows = [json.loads(line) for line in data.splitlines()]
    elif suffix == ".json":
        rows = json.loads(data)
        if isinstance(rows, dict):
            shared_shard = rows.get("shard") or rows.get("source")
            rows = rows.get("samples")
    else:
        raise ValueError("Use a JSONL or JSON sample manifest")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty sample manifest")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a sample object")
        dataset = row.get("dataset") or row.get("task")
        kind = _name(row.get("kind") or row.get("group") or row.get("role") or "item")
        if dataset is None and "doc" in row:
            # Older panels use document offsets in a named shard. A calibration
            # label or local path does not create a fresh sample identity.
            shard = Path(_name(row.get("shard") or shared_shard)).name
            if type(row["doc"]) is not int or row["doc"] < 0 or not shard:
                raise ValueError("Expected a shard and a nonnegative document index")
            result[kind, _digest(["shard", shard, row["doc"]])] = None
            continue
        dataset = _name(dataset)
        split = row.get("dataset_split", row.get("split", ""))
        if not isinstance(split, str) or row.get("split", split) != split:
            raise ValueError("Invalid or conflicting sample splits")
        sample = row.get("sample_id", row.get("doc"))
        if type(sample) not in (int, str) or not str(sample).strip():
            raise ValueError("Each sample needs a sample_id or doc")
        key = identity.key(
            dataset.strip(), split.strip(), str(sample).strip(), row.get("revision")
        )
        result[kind, key] = None
    return list(result)


def _uses(entries, source):
    if not isinstance(entries, list) or not entries:
        raise ValueError("Declare sample usage in the run plan")
    samples, groups, manifests = {}, {}, {}
    for entry in entries:
        if not isinstance(entry, dict) or _name(entry.get("role")) not in ROLES:
            raise ValueError("Unknown sample role")
        role = entry["role"]
        reserve = entry.get("reserve", False)
        if type(reserve) is not bool or (reserve and role != "confirmation"):
            raise ValueError("Only confirmation samples may be reserved as blind")
        name = _name(entry.get("source"))
        if name not in manifests:
            manifests[name] = source(name)
        kind = _name(entry["kind"]) if "kind" in entry else None
        pool = [key for k, key in manifests[name] if kind is None or k == kind]
        limits = entry.get("slice", [0, len(pool)])
        if (
            not isinstance(limits, list)
            or len(limits) != 2
            or any(type(i) is not int for i in limits)
            or not 0 <= limits[0] < limits[1] <= len(pool)
        ):
            raise ValueError("Invalid sample kind or slice")
        keys = pool[slice(*limits)]
        for key in keys:
            prior = samples.get(key, role)
            if prior != role and "confirmation" in (prior, role):
                raise ValueError("Blind samples overlap another role in this plan")
            if key not in samples or prior not in DEVELOPMENT:
                samples[key] = role
        arms = _names(entry.get("arms"))
        if not arms:
            raise ValueError("Declare at least one arm per usage")
        settings = _digest([arms, _names(entry.get("schedules", []))])
        groups.setdefault(settings, set()).update(keys)
    return samples, groups


def _freeze(root, args, *, fallback_model=None, legacy=False):
    path = relative(root, _name(args.plan))
    files = {}
    identity = SampleKeys(getattr(args, "sample_rules", None), legacy=legacy)

    def read(file):
        if file.is_relative_to(root / ".forge-local"):
            raise ValueError("Expected a regular research file")
        name = file.relative_to(root).as_posix()
        stamp = _stamp(file)
        if (
            len(files) >= 128
            or stamp[0] + sum(s[0] for s in files.values()) > MAX_TOTAL
        ):
            raise ValueError("Use at most 128 files and 32 MiB per run")
        data = _read(file, stamp)
        files[name] = [*stamp, sha256(data).hexdigest()]
        return data

    plan = json.loads(read(path))
    if not isinstance(plan, dict):
        raise ValueError("Expected a JSON object for the run plan")
    plan_name = path.relative_to(root).as_posix()
    if "plan" in plan:
        read(relative(path.parent, _name(plan["plan"])))

    def rows(data, suffix):
        return _rows(data, suffix, identity=identity)

    def source(name):
        file = relative(path.parent, name)
        return rows(read(file), file.suffix)

    samples, groups = _uses(plan.get("usage"), source)
    code = []
    for base, key in (
        (path.parent, "implementation"),
        (root, "workspace_implementation"),
    ):
        for name in _names(plan.get(key, [])):
            file = relative(base, name)
            ref = file.relative_to(root).as_posix()
            if ref not in files:
                read(file)
                code.append(files[ref][-1])
    model = plan.get("model", plan.get("checkpoint"))
    if args.model is not None:
        if model is not None and args.model != model:
            raise ValueError("--model conflicts with the frozen plan")
        model = _name(args.model)
    model_id = _digest(_name(model)) if model is not None else fallback_model
    code_id = _digest(sorted(code)) if code else None
    # Names, locations and reporting prose can change between copies of one run.
    omit = {
        "direction",
        "study_id",
        "idea",
        "experiment",
        "planned_gpu_hours",
        "plan",
        "claim",
        "stop",
        "endpoints",
        "usage",
        "model",
        "implementation",
        "workspace_implementation",
    }
    if "model" not in plan:
        omit.add("checkpoint")
    extra = {}
    if "feasibility" in plan and not legacy:
        import forge_feasibility

        omit.add("feasibility")
        pilot_ids = set()
        check = forge_feasibility.check_plan(
            plan,
            path.parent,
            read=read,
            samples=samples,
            pilot_ids=pilot_ids,
            rows=rows,
        )
        extra.update(
            _feasibility=check,
            feasibility_sha256=_digest(check),
            pilot_samples=sorted(pilot_ids),
        )
    conditions = {k: v for k, v in plan.items() if k not in omit}
    settings_id = _digest([sorted(groups), conditions])
    record = {
        "plan": plan_name,
        "plan_sha256": files[plan_name][-1],
        "files": files,
        "samples": samples,
        "model_sha256": model_id,
        "code_sha256": code_id,
        "settings_sha256": settings_id,
        "_groups": groups,
        "_model_from_cli": model is None and fallback_model is not None,
        "replicate_of": label(args.replicate_of)
        if args.replicate_of is not None
        else None,
        **extra,
    }
    record["fingerprint"] = fingerprint(record, groups)
    if not legacy:
        record.update(
            identity.metadata(samples.keys() | set(extra.get("pilot_samples", [])))
        )
    return record


def _changed(root, record, verify=False):
    try:
        for name, frozen in record["files"].items():
            path = relative(root, name)
            stamp = _stamp(path)
            if stamp[0] != frozen[0]:
                return True
            if verify or stamp != frozen[:3]:
                if sha256(_read(path, stamp)).hexdigest() != frozen[3]:
                    return True
    except (ValueError, OSError):
        return True
    return False


def _limitations(record):
    warnings = []
    if not record["model_sha256"]:
        warnings.append(
            "Model unspecified. Supply a checkpoint revision for comparison."
        )
    if not record["code_sha256"]:
        warnings.append(
            "No implementation files declared. Code equivalence is unknown."
        )
    if record["replicate_of"]:
        warnings.append(
            "Declared replication. Verify independence before pooling results."
        )
    return warnings


def evidence_warnings(root, state, run_id):
    runs = state["runs"]
    if run_id not in runs:
        return ["Unknown run"]
    record = runs[run_id]
    warnings = _limitations(record)
    if record["status"] != "completed":
        warnings.append(f"Run is {record['status']}")
    if _changed(root, record):
        warnings.append("Frozen plan or input changed or unavailable")
    original = record["replicate_of"]
    seen = {run_id}
    while original:
        if (
            original in seen
            or original not in runs
            or runs[original]["status"] != "completed"
            or _changed(root, runs[original])
        ):
            warnings.append("Replication source is incomplete, withdrawn or changed")
            break
        seen.add(original)
        original = runs[original]["replicate_of"]
    if record["overlap"] or any(run_id in other["overlap"] for other in runs.values()):
        warnings.append(
            "Shared samples. Do not count these samples as independent evidence."
        )
    return warnings


def summary(root, state, actor):
    return [
        {
            "run_id": key,
            "actor": row["actor"],
            "plan": row["plan"],
            "imported": row.get("imported", False),
            "status": row["status"],
            "warnings": evidence_warnings(root, state, key),
        }
        for key, row in sorted(state["runs"].items())
        if visible(state, actor, row)
    ]


def _exposures(record):
    if not record.get("pilot_samples"):
        return record["samples"]
    return {
        **dict.fromkeys(record["pilot_samples"], "exploration"),
        **record["samples"],
    }


def _lineage(runs, key):
    seen = set()
    while key in runs and key not in seen:
        seen.add(key)
        key = runs[key]["replicate_of"]
    return seen


def _digests(record):
    return {
        **{
            key: record[key]
            for key in (
                "plan_sha256",
                "model_sha256",
                "code_sha256",
                "settings_sha256",
                "feasibility_sha256",
                "fingerprint",
            )
            if key in record
        },
        "samples_sha256": _digest([record["samples"], record.get("pilot_samples", [])]),
    }


def _compare(root, state, actor, candidate, *, verifying=None, guard=None):
    runs = state["runs"]
    original = candidate["replicate_of"]
    warnings, blockers, matches, shared = _limitations(candidate), [], [], []
    checks = {}
    if "_feasibility" in candidate:
        checks["feasibility"] = candidate["_feasibility"]
    if guard:
        checks["external"] = guard(root, candidate, verify=verifying is not None)
    hide_pilot = not checks.get("external", {}).get("allowed", True)
    pilots = set(candidate.get("pilot_samples", []))
    if original and (
        original not in runs
        or runs[original]["status"] not in {"reserved", "completed", "observed"}
    ):
        blockers.append("Choose an existing reserved or completed run for replication")
    current = _exposures(candidate)
    duplicates = set()
    for key, row in runs.items():
        if key == verifying:
            continue
        prior = _exposures(row)
        common = overlap(candidate, row, current, prior)
        if not common:
            continue
        shared.append(key)
        main = {
            (a, b)
            for a, b in common
            if a in candidate["samples"] and b in row["samples"]
        }
        same = bool(main) and same_experiment(candidate, row, main)
        if same and row["status"] in {"reserved", "completed", "observed"}:
            duplicates.add(key)
        if any(current[a] == "confirmation" for a, _ in common):
            blockers.append("Blind samples already used or reserved by another run")
        if row["status"] in {"reserved", "observed"} and any(
            prior[b] == "confirmation" for _, b in common
        ):
            blockers.append("Another run protects these blind samples")
            if any(prior[b] == "confirmation" and a in pilots for a, b in common):
                hide_pilot = True
        if any(prior[b] in DEVELOPMENT for _, b in common):
            warnings.append("Previously declared development samples overlap this run.")
        if visible(state, actor, row):
            changed = _changed(root, row)
            matches.append(
                {
                    "run_id": key,
                    "actor": row["actor"],
                    "status": row["status"],
                    "shared_samples": len({a for a, _ in common}),
                    "same_samples": {a for a, _ in main} == candidate["samples"].keys()
                    and {b for _, b in main} == row["samples"].keys(),
                    "same_model": _same(row, candidate, "model_sha256"),
                    "same_code": _same(row, candidate, "code_sha256"),
                    "same_settings": _same(row, candidate, "settings_sha256"),
                    "same_experiment": same,
                    "changed": changed,
                    "review_for_reuse": same
                    and not changed
                    and row["status"] == "completed",
                }
            )
    if hide_pilot and "feasibility" in checks:
        checks["feasibility"] = dict(
            status="blocked",
            allowed=False,
            blockers=["Pilot measurements withheld pending sample clearance"],
            warnings=[],
            checks=[],
        )
    for check in checks.values():
        warnings.extend(check["warnings"])
        blockers.extend(check["blockers"])
        if not check["allowed"] and not check["blockers"]:
            blockers.append("A declared preflight check did not pass")
    if verifying:
        # A new rule can expose duplicates in old, unrelated reservations.
        # Explicit repeats in the same lineage remain valid in either order.
        family = _lineage(runs, verifying)
        duplicates = {key for key in duplicates if not family & _lineage(runs, key)}
    if duplicates and original not in duplicates:
        blockers.append(
            "Same experiment. Review for reuse or declare --replicate-of RUN_ID."
        )
    if shared:
        warnings.append(
            "Shared samples. Verify reuse and independence before combining results."
        )
    candidate["overlap"] = shared
    return {
        "allowed": not blockers,
        "blockers": list(dict.fromkeys(blockers)),
        "warnings": list(dict.fromkeys(warnings)),
        "matches": matches,
        **_digests(candidate),
        **checks,
    }


def _same(row, candidate, field):
    if row[field] and candidate[field]:
        return row[field] == candidate[field]
    return None


def _snapshot(record):
    """Compare content, not mtimes. A restored byte-identical file is valid."""
    fields = (
        "plan",
        "plan_sha256",
        "model_sha256",
        "code_sha256",
        "settings_sha256",
        "samples",
        "fingerprint",
        "sample_schema",
        "sample_rules_sha256",
        "sample_aliases",
        "feasibility_sha256",
        "pilot_samples",
    )
    result = {field: record.get(field) for field in fields}
    result["files"] = {name: meta[3] for name, meta in record["files"].items()}
    return result


def verify(
    root, state, actor, run_id, *, plan=None, model=None, sample_rules=None, guard=None
):
    """Check a reservation without a board transaction or an external write."""
    runs = state["runs"]
    row = runs.get(label(run_id))
    report = dict(allowed=False, blockers=[], warnings=[])
    if actor not in state["members"] or not row or row["actor"] != actor:
        report["blockers"].append("Choose a reservation owned by the current member")
        return report
    report.update(run_id=run_id, status=row["status"])
    if row["status"] != "reserved" or row.get("imported"):
        report["blockers"].append(
            "Only a live reservation can be verified for submission"
        )
    if plan is not None and plan != row["plan"]:
        report["blockers"].append("Plan path differs from the reservation")
    if not row["model_sha256"] or not row["code_sha256"]:
        report["blockers"].append(
            "Submission verification needs a model and implementation"
        )
    if report["blockers"]:
        return report
    args = SimpleNamespace(
        plan=row["plan"],
        model=model,
        replicate_of=row["replicate_of"],
        sample_rules=sample_rules,
    )
    try:
        legacy = "sample_schema" not in row
        restored = _freeze(
            root, args, fallback_model=row["model_sha256"], legacy=legacy
        )
        if _snapshot(row) != _snapshot(restored):
            raise ValueError("Frozen files or experiment digests changed")
        # A legacy declaration must still match the exact old keys. Reapply
        # today's aliases separately to catch previously invisible collisions.
        candidate = (
            _freeze(root, args, fallback_model=row["model_sha256"])
            if legacy
            else restored
        )
        result = _compare(root, state, actor, candidate, verifying=run_id, guard=guard)
        report.update(result)
        report.update(_digests(row))
        if candidate["_model_from_cli"]:
            report["warnings"].append(
                "Using the model ID from the reservation. Pass --model to compare a revision."
            )
        prior = row["replicate_of"]
        seen = {run_id}
        while prior:
            parent = runs.get(prior)
            if (
                prior in seen
                or not parent
                or parent["status"] not in {"reserved", "completed", "observed"}
                or _changed(root, parent, verify=True)
            ):
                report["blockers"].append(
                    "Replication source withdrawn, failed or changed"
                )
                break
            seen.add(prior)
            prior = parent["replicate_of"]
        if _changed(root, row, verify=True):
            report["blockers"].append("Frozen files changed during verification")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        report["blockers"].append(f"Cannot verify frozen inputs or model: {error}")
    report["allowed"] = not report["blockers"]
    return report


def run(args, root, state, actor):
    runs = state["runs"]
    if args.run_action != "check-run":
        key = label(args.run_id)
    if args.run_action == "verify-run":
        return verify(
            root,
            state,
            actor,
            key,
            plan=args.plan,
            model=args.model,
            sample_rules=getattr(args, "sample_rules", None),
            guard=getattr(args, "run_guard", None),
        )
    if args.run_action == "finish-run":
        row = runs.get(key)
        if not row or row["actor"] != actor:
            raise ValueError("Only the owner may finish a run")
        if row["status"] not in {"reserved", "observed"} and not (
            row["status"] == "completed" and args.status == "withdrawn"
        ):
            raise ValueError("Invalid run status transition")
        if args.status == "completed" and _changed(root, row, verify=True):
            raise ValueError(
                "Frozen plan or input changed. Withdraw and reserve a new run."
            )
        row["status"] = args.status
        row["updated"] = now()
        return {
            "run_id": key,
            "status": args.status,
            "warnings": evidence_warnings(root, state, key),
        }
    if args.run_action in ("reserve", "import-run") and key in runs:
        raise ValueError("Run ID already in use")
    candidate = _freeze(root, args)
    guard = (
        getattr(args, "run_guard", None) if args.run_action != "import-run" else None
    )
    report = _compare(root, state, actor, candidate, guard=guard)
    if args.run_action in ("reserve", "import-run"):
        if report["blockers"]:
            raise ValueError(" ".join(report["blockers"]))
        if _changed(root, candidate):
            raise ValueError("An input changed while reserving the experiment")
        private = state["members"][actor]["mode"] == "independent"
        status = "observed" if args.run_action == "import-run" else "reserved"
        runs[key] = dict(
            {k: v for k, v in candidate.items() if not k.startswith("_")},
            actor=actor,
            status=status,
            imported=args.run_action == "import-run",
            updated=now(),
            scope="independent" if private else "collaborative",
        )
        report.update(run_id=key, status=status)
    return report
