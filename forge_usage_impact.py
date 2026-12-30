"""Read historical process feedback from a fresh forge_lineage view."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from forge_lineage import _unique
from forge_team_identity import digest
from forge_team_runs import _read, _stamp
from forge_team_shared import relative

TAGS = ("late-review", "claim-scope", "control-gap", "scope-correction")
STAGES = (
    "design",
    "preflight",
    "implementation",
    "analysis",
    "audit",
    "review",
    "post",
)
REMINDERS = ("useful", "duplicate", "irrelevant", "missed")
NOTE = "aris-impact.json"
_RESTRICTED = re.compile(
    r"(?:^|[._/ -])(?:blind(?:ed)?|held[-_]?out|holdout|private|samples?|prompts?|"
    r"train(?:ing)?|data(?:sets?)?|questions?)(?:$|[._/ -])|盲[题评审测]|训练数据",
    re.I,
)


def _source(view, path, expected=None):
    """Check visibility before opening a bounded regular file, even on a cache hit."""
    if path.is_absolute() or any(p.startswith(".") for p in path.parts):
        raise PermissionError
    item = dict(source=path)
    status = view.access.status_before_read(item)
    if status == "private":
        raise PermissionError
    if status != "current":
        raise ValueError
    if path.name == NOTE and not (view.root / path).exists():
        raise FileNotFoundError
    file = relative(view.root, path)
    if file.stat().st_nlink != 1:
        raise PermissionError
    raw = _read(file, _stamp(file))
    actual = sha256(raw).hexdigest()
    if not raw or (expected is not None and expected != actual):
        raise ValueError
    if view.access.status(dict(item, sha256=actual)) != "current":
        raise ValueError
    return raw, actual


def _document(raw):
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError
    return data


def _feedback(view, plan, note):
    values = note.get("recurrence", {})
    found = note.get("detected_at", {})
    used = note.get("reminders", {})
    if any(not isinstance(d, dict) or d.keys() - TAGS for d in (values, found, used)):
        raise ValueError
    if (
        any(type(v) is not bool for v in values.values())
        or any(values.get(k) is not True or v not in STAGES for k, v in found.items())
        or any(v not in REMINDERS for v in used.values())
    ):
        raise ValueError
    hours = note.get("actual_gpu_hours")
    if hours is not None and (
        type(hours) not in (int, float) or not math.isfinite(hours) or hours < 0
    ):
        raise ValueError
    if note.get("early_stop") is not None and type(note["early_stop"]) is not bool:
        raise ValueError

    # A note can point to a local review document. Never traverse plans, sample
    # manifests or an arbitrary dataset supplied under the guise of a report.
    name, expected = note["evidence"], note["sha256"]
    path = Path(name)
    source = plan.parent / path
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in name
        or path.name == NOTE
        or source == plan
        or path.suffix.lower() not in (".md", ".txt", ".json")
        or _RESTRICTED.search(name)
        or not re.fullmatch("[0-9a-f]{64}", expected)
        or any(str(source) in r.get("files", {}) for r in view.state["runs"].values())
        or any(str(source) in e.get("samples", ()) for e in view.state["events"])
    ):
        raise ValueError
    _source(view, source, expected)
    return dict.fromkeys(TAGS) | values, found, used


def inspect_run(view, key: str) -> dict:
    """Read one visible completed registration. Missing answers remain None.

    Only verified feedback has a digest. A failed audit can inform process
    history but never supplies scientific support.
    """
    result = dict(
        status="unavailable",
        study=None,
        audit="unknown",
        digest=None,
        recurrence=dict.fromkeys(TAGS),
        detected_at={},
        reminders={},
    )
    if key not in view.registered:
        return result
    row = view.state["runs"][key]
    node = view.nodes["run:" + key]
    if "withdrawn" in (row["status"], node["status"]):
        return dict(result, audit="withdrawn")
    if row["status"] != "completed":
        return result
    result["status"] = "recheck"
    try:
        path = Path(row["plan"])
        if path.name == NOTE or path != Path(node.get("plan", path)):
            return result
        raw, frozen = _source(view, path, row["plan_sha256"])
        plan = _document(raw)
        study = plan.get("study_id")
        if "study_id" in plan and (
            not isinstance(study, str) or not study.strip() or not study.isprintable()
        ):
            return result
        result["study"] = "study:" + study.strip() if study else "run:" + key
        # A valid plan can still identify a sibling whose report needs review.
        # Keep that missing vote so another attempt cannot establish a negative.
        if node["status"] not in ("current", "quarantined"):
            return result
        result["audit"] = (
            "FAIL" if node["status"] == "quarantined" else node.get("audit", "unknown")
        )
        try:
            raw, impact = _source(view, path.parent / NOTE)
        except FileNotFoundError:
            return dict(result, status="missing")
        note = _document(raw)
        values, found, used = _feedback(view, path, note)
        reports = view.trace_data["runs"][key]["digests"]
        result.update(
            status="partial" if None in values.values() else "current",
            recurrence=values,
            detected_at=found,
            reminders=used,
            digest=digest([key, row["plan"], frozen, impact, result["audit"], reports]),
        )
    except PermissionError:
        result["status"] = "unavailable"
    except (ValueError, TypeError, OSError, KeyError, RecursionError, OverflowError):
        pass
    return result


def _studies(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["study"]:
            groups[row["study"]].append(row)
    recurrence, detected_at, reminders = {}, {}, {}
    for tag in TAGS:
        stages, usage = Counter(), Counter()
        unknown = 0

        def vote(members, field):
            # Missing observations provide no vote and no evidence of disagreement.
            values = {row[field][tag] for row in members if tag in row[field]}
            if not values:
                return "unknown"
            return next(iter(values)) if len(values) == 1 else "mixed"

        for members in groups.values():
            positive = [row for row in members if row["recurrence"][tag] is True]
            if positive:
                stages[vote(positive, "detected_at")] += 1
            elif any(row["recurrence"][tag] is None for row in members):
                unknown += 1
            usage[vote(members, "reminders")] += 1
        recurrence[tag] = dict(
            events=sum(stages.values()), checked=len(groups) - unknown, unknown=unknown
        )
        detected_at[tag], reminders[tag] = dict(stages), dict(usage)
    return dict(
        studies=len(groups),
        recurrence=recurrence,
        detected_at=detected_at,
        reminders=reminders,
    )


def summarize(view) -> dict:
    """One vote per study and tag. The failed-audit slice overlaps the total."""
    completed, withdrawn = [], 0
    for key in sorted(view.registered):
        status = view.state["runs"][key]["status"]
        if "withdrawn" in (status, view.nodes["run:" + key]["status"]):
            withdrawn += 1
        elif status == "completed":
            completed.append(inspect_run(view, key))
    observed = any(
        row["reminders"] or any(v is not None for v in row["recurrence"].values())
        for row in completed
    )
    return dict(
        status="historical" if observed else "unknown",
        scope="historical_process_only",
        completed_runs=len(completed),
        withdrawn_runs=withdrawn,
        unresolved_runs=sum(row["study"] is None for row in completed),
        reminder_runs=sum(bool(row["reminders"]) for row in completed),
        detection_runs=sum(bool(row["detected_at"]) for row in completed),
        audit_runs=dict(Counter(row["audit"] for row in completed)),
        feedback_runs=dict(Counter(row["status"] for row in completed)),
        failed_audits=_studies(row for row in completed if row["audit"] == "FAIL"),
        **_studies(completed),
    )
