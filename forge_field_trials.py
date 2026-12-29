"""Freeze paired design decisions before opening labels. No model or scheduler."""

from hashlib import sha256
import json
from pathlib import Path
import re

from forge_feasibility import _unique
from forge_field_eval import _accessible, freeze_cases, score_cases
from forge_field_extract import _private_paths
from forge_team_identity import digest
from forge_team_shared import now, relative, signature


def protocol():
    """A change in the grading or extraction code requires a new candidate."""
    return digest(
        {
            name: sha256(
                Path(__file__).with_name("forge_" + name + ".py").read_bytes()
            ).hexdigest()
            for name in (
                "field_trials",
                "field_eval",
                "field_extract",
                "field",
                "feasibility",
                "team_identity",
                "team_runs",
            )
        }
    )


def verify_files(root, files):
    for path, expected in files.items():
        if signature(root, path) != expected:
            raise ValueError("An input changed. Recheck the original record")


def _isolated_project(left, right):
    a, b = Path(left), Path(right)
    return not (a.is_relative_to(b) or b.is_relative_to(a))


def check_development(state, keys, files):
    """Held-out inputs stay spent after rejection, retraction or rollback."""
    for item in state.get("field_policies", {}).values():
        for phase, batch in item["trials"].items():
            if phase == "replay":
                continue
            if set(keys).intersection(batch["frozen"]["sample_keys"]) or set(
                files
            ).intersection(batch.get("outputs", {}).values()):
                raise ValueError(
                    "Do not reuse protected evaluation material for development"
                )


def _check_exposure(state, record, frozen):
    """Even private runs prevent reusing exposed units. Never disclose their IDs."""
    keys = set(frozen["sample_keys"])
    for run in state["runs"].values():
        prior = set(run["samples"]) | set(run.get("pilot_samples", []))
        for aliases in run.get("sample_aliases", {}).values():
            prior.update(aliases)
        if keys & prior or (
            "sample_schema" not in run and prior.intersection(frozen["legacy_keys"])
        ):
            raise ValueError("Evaluation uses previously registered samples")
    excluded = {record["project"]}
    for other in state.get("field_policies", {}).values():
        if keys.intersection(other["sample_keys"]):
            raise ValueError("Evaluation overlaps development inputs")
        for phase, batch in other["trials"].items():
            if set(frozen["digests"].values()).intersection(
                batch.get("outputs", {}).values()
            ):
                raise ValueError("Prior evaluation evidence cannot become a new pilot")
            if keys.intersection(batch["frozen"]["sample_keys"]):
                raise ValueError(
                    "A previous comparison has already exposed these units"
                )
            if other is record or other["id"] == record["parent"]:
                excluded.update(c["project"] for c in batch["frozen"]["cases"])
    for case in frozen["cases"]:
        if any(not _isolated_project(case["project"], prior) for prior in excluded):
            raise ValueError(
                "Use a different project from development and each earlier phase"
            )
        if any(not _isolated_project(case["plan"], prior) for prior in excluded):
            raise ValueError("Evaluation plan is inside a previous project")


def _outcomes(root, path, trial, *, replay, private):
    """Labels are human assessments. Evidence digests attest files, not honesty."""
    src = relative(root, path)
    _accessible(root, src, private)
    if (
        not src.is_file()
        or src.stat().st_size > 1 << 20
        or src.is_relative_to(root / ".forge-local")
    ):
        raise ValueError("Use a separate local assessment file up to 1 MiB")
    raw = src.read_bytes()
    checksum = sha256(raw).hexdigest()
    if trial.get("commitment") and checksum != trial["commitment"]:
        raise ValueError("Labels do not match the prior holdout commitment")
    data = json.loads(raw, object_pairs_hook=_unique)
    if (
        not isinstance(data, dict)
        or set(data) != {"labels", "evidence", "independent", "sha256"}
        or type(data["independent"]) is not bool
    ):
        raise ValueError(
            "Supply labels, evidence paths, their sha256 digests and an independence declaration"
        )
    if not replay and not data["independent"]:
        raise ValueError("An independent assessment is required")
    labels = data["labels"]
    evidence = data["evidence"]
    if (
        not isinstance(labels, dict)
        or not isinstance(evidence, dict)
        or not isinstance(data["sha256"], dict)
        or set(labels) != set(data["sha256"])
        or set(labels) != set(evidence)
    ):
        raise ValueError("Each outcome needs its own evidence file")
    report = score_cases(trial["frozen"], labels)
    files = {str(src.relative_to(root)): checksum}
    for case, value in evidence.items():
        if not isinstance(value, str):
            raise ValueError("Supply one file for each outcome")
        key = relative(root, value).relative_to(root).as_posix()
        _accessible(root, root / key, private)
        file_hash = signature(root, key)
        if data["sha256"][case] != file_hash:
            raise ValueError("Outcome evidence differs from its declared digest")
        if not (root / key).stat().st_size or file_hash in files.values():
            raise ValueError("Provide distinct nonempty evidence for each case")
        files[key] = file_hash
    if set(files.values()).intersection(trial["frozen"]["digests"].values()):
        raise ValueError("Do not grade using the pilot inputs as outcome evidence")
    return dict(score=report, outputs=files, scored=now())


def replay(root, state, record, spec, outcomes):
    if record["trials"]:
        raise ValueError("Replay once before independent evaluation")
    private = _private_paths(state, record["actor"])
    frozen = freeze_cases(
        root,
        spec,
        record["rule"],
        sample_rules=record["sample_rules"],
        variant=record["variant"],
        private=private,
    )
    trial = dict(frozen=frozen, opened=now())
    trial.update(_outcomes(root, outcomes, trial, replay=True, private=private))
    check_development(
        state,
        frozen["sample_keys"],
        [*frozen["digests"].values(), *trial["outputs"].values()],
    )
    record["trials"]["replay"] = trial
    return dict(
        phase="replay",
        eligible=False,
        score=trial["score"],
        scope="Historical diagnosis only. Never counts toward retention.",
    )


def freeze(root, state, record, phase, spec, commitment):
    if phase in record["trials"] or phase not in ("holdout", "shadow"):
        raise ValueError("Each independent phase can be opened only once")
    if phase == "holdout":
        if not re.fullmatch("[0-9a-f]{64}", commitment or ""):
            raise ValueError(
                "Commit to the evaluator's holdout label file SHA-256 first"
            )
    elif commitment or not record["trials"].get("holdout", {}).get("score", {}).get(
        "passed"
    ):
        raise ValueError("Shadow needs a successful holdout and fresh, later outcomes")
    frozen = freeze_cases(
        root,
        spec,
        record["rule"],
        sample_rules=record["sample_rules"],
        variant=record["variant"],
        private=_private_paths(state, record["actor"]),
    )
    if not frozen["prospective"] or len(frozen["cases"]) < 2:
        raise ValueError(
            "Use at least two prospectively declared independent cases with the target check"
        )
    _check_exposure(state, record, frozen)
    verify_files(root, frozen["digests"])
    record["trials"][phase] = dict(frozen=frozen, commitment=commitment, opened=now())
    return dict(
        phase=phase,
        case_count=len(frozen["cases"]),
        predictions_sha256=digest(frozen),
        status="awaiting_outcomes",
        scope="No change to the running project or its checks",
    )


def score(root, state, record, actor, outcomes):
    if actor == record["actor"]:
        raise ValueError("A different visible team member must assess these outcomes")
    phase = next(
        (name for name, t in record["trials"].items() if "score" not in t), None
    )
    if phase not in ("holdout", "shadow"):
        raise ValueError("No pending independent comparison")
    trial = record["trials"][phase]
    private = _private_paths(state, actor) | _private_paths(state, record["actor"])
    result = _outcomes(root, outcomes, trial, replay=False, private=private)
    seen = set()
    for other in state["field_policies"].values():
        seen.update(other["digests"].values())
        for batch in other["trials"].values():
            seen.update(batch.get("outputs", {}).values())
            seen.update(batch["frozen"]["digests"].values())
    if seen.intersection(result["outputs"].values()):
        raise ValueError("Outcome evidence has already been used")
    trial.update(result, reviewer=actor)
    return dict(phase=phase, score=result["score"])


def verdict(record):
    if record.get("rollback"):
        return "rolled_back"
    for phase in ("holdout", "shadow"):
        trial = record["trials"].get(phase)
        if not trial:
            return "proposed" if phase == "holdout" else "holdout_passed"
        if "score" not in trial:
            return phase + "_pending"
        if not trial["score"]["passed"]:
            return "rejected"
    return "retained" if record.get("retained") else "ready"


def verify_trials(root, record):
    """The two independent comparisons must still be reproducible from pinned files."""
    for phase, trial in record["trials"].items():
        verify_files(root, trial["frozen"]["digests"])
        if "score" in trial:
            verify_files(root, trial["outputs"])
            if phase != "replay" and (
                not trial["frozen"]["prospective"]
                or not trial.get("reviewer")
                or trial["reviewer"] == record["actor"]
            ):
                raise ValueError("Independent comparison attribution changed")
