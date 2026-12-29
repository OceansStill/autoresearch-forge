"""Fixed, design-level evaluation of one additional pilot diagnostic."""

from hashlib import sha256
import json
from pathlib import Path

import forge_feasibility as feasibility
from forge_team_identity import SampleKeys, digest
from forge_team_runs import _rows, _uses
from forge_team_shared import label


DECISIONS = ("pass", "flag", "uncertain")
OUTCOMES = ("defect", "viable", "uncertain")


def rehearsal(data):
    return isinstance(data, dict) and any(
        data.get(k, False) is not False
        for k in ("synthetic", "software_fixture_only", "rehearsal")
    )


def _candidate(baseline, checks):
    if baseline == "flag" or "fail" in checks:
        return "flag"
    if not checks or any(status != "pass" for status in checks):
        return "uncertain"
    return baseline


def _audit(path, read, identity):
    def rows(data, suffix):
        return _rows(data, suffix, identity=identity)

    def source(name):
        file = feasibility._input(path.parent, name)
        data = read(file)
        # The team manifest reader otherwise accepts duplicate JSON keys.
        for part in data.splitlines() if file.suffix == ".jsonl" else [data]:
            json.loads(part, object_pairs_hook=feasibility._unique)
        return rows(data, file.suffix)

    plan = json.loads(read(path), object_pairs_hook=feasibility._unique)
    if not isinstance(plan, dict) or "feasibility" not in plan or rehearsal(plan):
        raise ValueError("Each case needs a plan with a feasibility declaration")
    samples = _uses(plan["usage"], source)[0] if "usage" in plan else {}
    pilot = set()
    audit = feasibility.check_plan(
        plan, path.parent, read=read, samples=samples, pilot_ids=pilot, rows=rows
    )
    if audit["timing"] not in ("prospective", "retrospective"):
        raise ValueError("Declare prospective or retrospective pilot timing")
    # Historical diagnostics may have been computed on the development set
    # itself. Never release metrics suppressed by the protected-source check.
    if not audit["checks"] or (audit["overlap_n"] and audit["timing"] == "prospective"):
        raise ValueError("Pilot overlaps planned samples or has invalid provenance")
    return audit, pilot, samples


def _clear_miss(check):
    # This affects an extra advisory flag only. The fixed preflight is unchanged.
    if check["status"] != "fail" or not check.get("interval"):
        return False
    op = next(k for k in feasibility.OPS if k in check)
    return not any(feasibility.OPS[op](bound, check[op]) for bound in check["interval"])


def _accessible(root, path, private):
    if any(path.relative_to(root).is_relative_to(p) for p in private):
        raise ValueError("A private team input is unavailable for this comparison")


def freeze_cases(
    root, spec_path, rule, *, sample_rules=None, variant="point", private=()
):
    """Read a label-free batch once and recompute decisions from pilot inputs."""
    if variant not in ("point", "interval") or rule not in feasibility.KINDS:
        raise ValueError("Choose one supported feasibility check kind")
    root = Path(root)
    identity = SampleKeys(sample_rules)
    reader = feasibility._reader()
    digests = {}

    def read(path):
        _accessible(root, path, private)
        data = reader(path)
        digests[path.relative_to(root).as_posix()] = sha256(data).hexdigest()
        return data

    spec = feasibility._input(root, str(spec_path))
    batch = json.loads(read(spec), object_pairs_hook=feasibility._unique)
    if (
        not isinstance(batch, dict)
        or set(batch) != {"cases"}
        or not isinstance(batch["cases"], list)
        or not batch["cases"]
    ):
        raise ValueError("Expected only a nonempty list of cases")

    cases, ids, keys, legacy = [], set(), set(), set()
    for item in batch["cases"]:
        if not isinstance(item, dict) or set(item) != {
            "id",
            "project",
            "plan",
            "baseline",
        }:
            raise ValueError("Supply only id, project, plan and baseline per case")
        name = label(item["id"])
        if name in ids or item["baseline"] not in DECISIONS:
            raise ValueError("Expected unique case IDs and valid baseline decisions")
        ids.add(name)
        project = feasibility._input(root, item["project"])
        _accessible(root, project, private)
        if not project.is_dir():
            raise ValueError("Expected a project directory")
        path = feasibility._input(root, item["plan"])
        plan = path.relative_to(root).as_posix()
        audit, pilot, samples = _audit(path, read, identity)
        # Only selected usage rows count. Including the entire manifest would
        # conflate disjoint slices, while using only target_role would leak.
        used = pilot | samples.keys()
        current = set(used)
        for key in used:
            current.update(identity.aliases.get(key, ()))
            legacy.update(identity.old_keys.get(key, ()))
        if keys & current:
            raise ValueError("Pilot or usage sample overlap between cases")
        keys.update(current)
        relevant = [c for c in audit["checks"] if c["kind"] == rule]
        checks = [c["status"] for c in relevant]
        decision = _candidate(item["baseline"], checks)
        if (
            variant == "interval"
            and "fail" in checks
            and not any(map(_clear_miss, relevant))
        ):
            # A crossing interval suppresses only that extra flag.
            revised = [
                "pass" if c.get("interval") else "uncertain"
                for c in relevant
                if c["status"] == "fail"
            ]
            decision = _candidate(
                item["baseline"], revised + [s for s in checks if s != "fail"]
            )
        prospective = (
            audit["timing"] == "prospective"
            and audit["independent"] is True
            and bool(samples)
            and bool(checks)
        )
        cases.append(
            dict(
                id=name,
                project=project.relative_to(root).as_posix(),
                plan=plan,
                plan_sha256=digests[plan],
                pilot_n=len(pilot),
                pilot_sha256=digest(sorted(pilot)),
                usage_n=len(samples),
                usage_sha256=audit["target_sha256"],
                overlap_n=audit["overlap_n"],
                timing=audit["timing"],
                independent=audit["independent"],
                prospective=prospective,
                baseline=item["baseline"],
                checks=checks,
                candidate=decision,
            )
        )
    return dict(
        rule=rule,
        variant=variant,
        cases=cases,
        digests=digests,
        sample_keys=sorted(keys),
        legacy_keys=sorted(legacy),
        sample_rules_sha256=digest(identity.applied),
        prospective=all(c["prospective"] for c in cases),
    )


def _counts(cases, outcomes, arm):
    matrix = {y: dict.fromkeys(DECISIONS, 0) for y in OUTCOMES}
    for case in cases:
        decision = case[arm]
        if decision not in DECISIONS:
            raise ValueError("Invalid frozen decision")
        matrix[outcomes[case["id"]]][decision] += 1
    defect, viable = matrix["defect"], matrix["viable"]
    return dict(
        matrix=matrix,
        tp=defect["flag"],
        fn=defect["pass"],
        fp=viable["flag"],
        tn=viable["pass"],
        misses=defect["pass"] + defect["uncertain"],
        abstentions=sum(row["uncertain"] for row in matrix.values()),
    )


def score_cases(frozen, outcomes):
    """Compare the same designs with one vote per plan, including abstentions."""
    cases = frozen["cases"]
    ids = {case["id"] for case in cases}
    if (
        not cases
        or len(ids) != len(cases)
        or not isinstance(outcomes, dict)
        or outcomes.keys() != ids
        or any(y not in OUTCOMES for y in outcomes.values())
    ):
        raise ValueError(
            "Supply exactly one defect, viable or uncertain outcome per case"
        )
    old = _counts(cases, outcomes, "baseline")
    new = _counts(cases, outcomes, "candidate")
    reasons = []
    if "uncertain" in outcomes.values():
        reasons.append("Unresolved design outcomes")
    for truth in ("defect", "viable"):
        row = new["matrix"][truth]
        count = sum(row.values())
        if not count:
            reasons.append(f"Missing {truth} controls")
        elif 2 * row["uncertain"] >= count:
            reasons.append(f"No decision on a majority of {truth} cases")
    if new["misses"] >= old["misses"]:
        reasons.append("Missed defects did not strictly decrease")
    if new["fp"] > old["fp"]:
        reasons.append("More false alarms on viable designs")
    if not new["tn"]:
        reasons.append("No viable design cleared")
    if any(
        c["candidate"] == "uncertain" and c["baseline"] != "uncertain" for c in cases
    ):
        reasons.append("A previously decided case became uncertain")
    return dict(
        passed=not reasons,
        reasons=reasons,
        n=len(cases),
        baseline=old,
        candidate=new,
        scope="Descriptive small-sample comparison of design diagnostics only.",
    )
