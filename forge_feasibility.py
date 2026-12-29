"""Read-only feasibility checks on independent pilot units before a planned run."""

import json
import math
import operator
from hashlib import sha256
from pathlib import Path
from statistics import NormalDist, fmean, stdev

from forge_team_shared import relative

KINDS = ("positive_control", "control", "coverage", "balance")
ROLES = ("pilot", "engineering", "development")
OPS = {"ge": operator.ge, "gt": operator.gt, "le": operator.le, "lt": operator.lt}


def register(commands):
    cli = commands.add_parser(
        "feasibility", help="Check pilot controls, coverage and matching before a run"
    )
    cli.add_argument("--plan", required=True, type=Path, help="Local run plan JSON")
    cli.add_argument("--json", action="store_true", help="Print the full audit")
    cli.set_defaults(handler=run)


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON key in feasibility input")
    return record


def _number(value):
    try:
        finite = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError("Expected a finite numeric measurement or limit")
    return value


def _interval(values, stat, bounds, alpha):
    n, mean = len(values), fmean(values)
    z = NormalDist().inv_cdf(1 - alpha / 2)
    if stat == "rate":
        # Wilson score interval, including pilots with no successes or failures.
        scale = 1 + z * z / n
        center = (mean + z * z / (2 * n)) / scale
        radius = z * math.sqrt((mean * (1 - mean) + z * z / (4 * n)) / n) / scale
        lo = 0.0 if mean == 0 else center - radius
        hi = 1.0 if mean == 1 else center + radius
        return mean, [lo, hi], "Wilson"
    if bounds is not None:
        low, high = bounds
        if min(values) < low or max(values) > high:
            raise ValueError("Measurements outside declared bounds")
        radius = (high - low) * math.sqrt(math.log(2 / alpha) / (2 * n))
        return mean, [max(low, mean - radius), min(high, mean + radius)], "Hoeffding"
    if n < 2 or min(values) == max(values):
        return mean, None, "unknown variance"
    radius = z * stdev(values) / math.sqrt(n)
    return mean, [mean - radius, mean + radius], "normal approximation"


def _check(rule, records, target, alpha):
    if not isinstance(rule, dict) or rule.get("kind") not in KINDS:
        raise ValueError("Choose a supported feasibility check kind")
    if set(rule) - {"kind", "field", "stat", "bounds", *OPS}:
        raise ValueError("Unknown feasibility check setting")
    field, stat = rule.get("field"), rule.get("stat")
    fields = field if isinstance(field, list) else [field]
    if not 1 <= len(fields) <= 64 or any(
        not isinstance(f, str) or not f.strip() for f in fields
    ):
        raise ValueError("Name the measurement field for each check")
    if stat not in ("mean", "rate") or (len(fields) > 1 and stat != "rate"):
        raise ValueError("Choose a mean or a joint binary rate")
    if "bounds" in rule:
        bounds = rule["bounds"]
        if stat != "mean" or not isinstance(bounds, list) or len(bounds) != 2:
            raise ValueError("Expected two population bounds for a mean")
        if _number(bounds[0]) >= _number(bounds[1]):
            raise ValueError("Expected increasing population bounds")
    tests = rule.keys() & OPS.keys()
    if len(tests) != 1:
        raise ValueError("Declare exactly one of ge, gt, le or lt per check")
    op = tests.pop()
    threshold = _number(rule[op])
    coverage = rule["kind"] == "coverage"
    if coverage:
        if stat != "rate" or op != "ge" or type(threshold) is not int or threshold < 1:
            raise ValueError("Coverage needs a rate and a positive integer ge count")
    elif stat == "rate" and not 0 <= threshold <= 1:
        raise ValueError("A rate limit must be between 0 and 1")
    result = dict(rule, status="missing", n=len(records))
    missing = sum(any(r.get(f) is None for f in fields) for r in records)
    if missing:
        return dict(result, missing=missing, reason="Incomplete pilot measurements")
    if stat == "rate":
        if any(r[f] not in (0, 1) for r in records for f in fields):
            raise ValueError("Rate fields must be binary indicators")
        # Joint eligibility is measured on each unit, never inferred by
        # multiplying marginal rates from correlated conditions.
        values = [int(all(r[f] for f in fields)) for r in records]
        result["successes"] = sum(values)
    else:
        values = [_number(r[fields[0]]) for r in records]
    try:
        point, interval, method = _interval(values, stat, rule.get("bounds"), alpha)
    except ArithmeticError as error:
        raise ValueError("Pilot measurements exceed numeric limits") from error
    if coverage:
        result.update(rate=point, rate_interval=interval, target_n=target)
        if not target:
            return dict(result, reason="Missing or ambiguous target population")
        # Preserve exact integer thresholds when the pilot and target have
        # equal size. A rounded rate times N can fall just below the count.
        point = result["successes"] * target / len(values)
        interval = [bound * target for bound in interval]
    if interval:
        for value in interval:
            _number(value)
    result.update(estimate=point, interval=interval, method=method)
    if not OPS[op](point, threshold):
        return dict(result, status="fail", reason="Point estimate misses the limit")
    if interval is None or not all(OPS[op](x, threshold) for x in interval):
        return dict(result, status="uncertain", reason="Insufficient precision")
    return dict(result, status="pass")


def _reader():
    from forge_team_runs import MAX_TOTAL, _read, _stamp

    cache = {}

    def read(path):
        if path not in cache:
            stamp = _stamp(path)
            if (
                len(cache) >= 128
                or sum(map(len, cache.values())) + stamp[0] > MAX_TOTAL
            ):
                raise ValueError("Use at most 128 files and 32 MiB per check")
            cache[path] = _read(path, stamp)
        return cache[path]

    return read


def _input(directory, value):
    if not isinstance(value, str) or ".forge-local" in Path(value).parts:
        raise ValueError("Expected a relative research input path")
    return relative(directory, value)


def check_plan(plan, directory, *, read=None, samples=None, pilot_ids=None, rows=None):
    """Return an audit or None for a legacy plan. No writes or board lookups.

    Team callers supply the frozen reader and normalized target identities.
    When supplied, pilot_ids is an output set for cross-run exposure checks.
    """
    if not isinstance(plan, dict):
        raise TypeError("Expected a run plan object")
    if "feasibility" not in plan:
        return None

    from forge_team_runs import _rows, _uses

    directory = Path(directory)
    read = read or _reader()
    rows = rows or _rows
    inputs = {}

    def load(path):
        data = read(path)
        inputs[path.relative_to(directory).as_posix()] = sha256(data).hexdigest()
        return data

    def source(name):
        path = _input(directory, name)
        return rows(load(path), path.suffix)

    file = _input(directory, plan["feasibility"])
    spec = json.loads(load(file), object_pairs_hook=_unique)
    known = {
        "source",
        "role",
        "timing",
        "independent",
        "checks",
        "target_n",
        "target_role",
    }
    if not isinstance(spec, dict) or spec.keys() - known:
        raise ValueError("Expected a feasibility object with supported settings")
    if samples is None:
        samples = _uses(plan["usage"], source)[0] if plan.get("usage") else {}

    blockers, warnings = [], []
    role = spec.get("role")
    timing = spec.get("timing")
    if role not in ROLES:
        raise ValueError("Declare a pilot, engineering or development source")
    if timing is not None and not isinstance(timing, str):
        raise ValueError("Expected a timing declaration")
    if "independent" in spec and type(spec["independent"]) is not bool:
        raise ValueError("Expected a boolean independence declaration")
    if timing != "prospective":
        blockers.append("Only prospective evidence can clear a pre-run check")
    if spec.get("independent") is not True:
        blockers.append("Independent pilot units and separation are unverified")
    if not samples:
        blockers.append("No planned sample identities to verify separation")
    target_role = spec.get("target_role")
    roles = set(samples.values())
    if target_role is not None and (
        not isinstance(target_role, str) or target_role not in roles
    ):
        raise ValueError("Unknown target_role in declared usage")
    pool = sum(
        target_role is None or value == target_role for value in samples.values()
    )
    target = spec.get("target_n", pool if target_role or len(roles) == 1 else None)
    if "target_n" in spec and (type(target) is not int or target < 1 or target > pool):
        raise ValueError("target_n must fit the declared population")

    path = _input(file.parent, spec.get("source"))
    data = load(path)
    identities = {key for _, key in rows(data, path.suffix)}
    if pilot_ids is not None:
        pilot_ids.update(identities)
    metadata = {}
    if path.suffix == ".jsonl":
        records = [json.loads(s, object_pairs_hook=_unique) for s in data.splitlines()]
    else:
        records = json.loads(data, object_pairs_hook=_unique)
        if isinstance(records, dict):
            metadata = records
            records = records["samples"]
    if len(records) != len(identities):
        raise ValueError("Pilot needs one row per distinct sample identity")
    overlap = identities & samples.keys()
    if overlap:
        blockers.append(f"Pilot overlaps {len(overlap)} planned samples")
    protected = any(samples[key] == "confirmation" for key in overlap)
    if any(
        r.get("role", role) not in (*ROLES, "dev", "wire", "exploration", "calibration")
        or r.get("timing", timing) != timing
        or r.get("independent", spec.get("independent")) is not spec.get("independent")
        for r in [metadata, *records]
    ):
        blockers.append("Pilot row provenance conflicts with the source declaration")
        protected = True

    rules = spec.get("checks")
    if not isinstance(rules, list) or not 1 <= len(rules) <= 128:
        raise ValueError("Declare between 1 and 128 feasibility checks")
    checks = []
    alpha = 0.05 / len(rules)
    if protected:
        blockers.append("No measurements reported for protected or invalid sources")
    else:
        for rule in rules:
            check = _check(rule, records, target, alpha)
            checks.append(check)
            if check["status"] != "pass":
                blockers.append(f"{check['kind']} {check['field']}: {check['reason']}")
        if any(c.get("method") == "normal approximation" for c in checks):
            warnings.append("Unbounded means use an approximate normal interval.")
    warnings.append(
        "Timing, sampling independence and representativeness are declarations. "
        "This check cannot authorize execution or establish a scientific result."
    )
    if spec.get("independent") is not True or overlap:
        warnings.append(
            "Intervals assume independent sampling and are illustrative only."
        )
    status = "blocked" if blockers else "pass"
    if timing == "retrospective":
        status = "retrospective"
    return {
        "status": status,
        "allowed": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "inputs": inputs,
        "role": role,
        "timing": timing,
        "independent": spec.get("independent"),
        "pilot_n": len(identities),
        "overlap_n": len(overlap),
        "target_n": target,
        "target_role": target_role,
        "target_sha256": sha256(
            json.dumps(sorted(samples.items())).encode()
        ).hexdigest(),
        "per_check_alpha": alpha,
        "checks": checks,
    }


def run(args):
    from forge_team_identity import SampleKeys
    from forge_team_runs import _rows

    try:
        path = args.plan.expanduser().absolute()
        path = _input(Path(path.anchor), str(path.relative_to(path.anchor)))
        read = _reader()
        data = read(path)
        plan = json.loads(data, object_pairs_hook=_unique)
        keys = SampleKeys(getattr(args, "sample_rules", None))
        report = check_plan(
            plan, path.parent, read=read, rows=lambda d, s: _rows(d, s, identity=keys)
        )
        if report is None:
            report = {
                "allowed": False,
                "status": "undeclared",
                "blockers": ["Plan has no feasibility declaration"],
            }
        report["plan_sha256"] = sha256(data).hexdigest()
    except (ValueError, OSError, TypeError, KeyError, ArithmeticError) as exc:
        report = {"allowed": False, "status": "invalid", "blockers": [str(exc)]}
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        print(f"Pilot feasibility · {report['status']}")
        for check in report.get("checks", []):
            print(
                f"{check['kind']} {check['field']} · {check['status']} · "
                f"{check.get('estimate')} {check.get('interval')}"
            )
        for message in report["blockers"] + report.get("warnings", []):
            print(message)
    return int(not report["allowed"])
