"""Local, append-only handoffs between research tools. Never starts a model."""

from datetime import datetime, timezone
import fcntl
import hashlib
from itertools import islice
import json
import math
from pathlib import Path
import re
import unicodedata

from forge_prompts import PROMPTS

LEDGER = Path("research-wiki/forge")
LOCAL_ONLY = {"synthetic", "synthetic_unknown"}
REASONS = (
    "observation",
    "undertrained",
    "implementation",
    "inconclusive",
    "strategy",
    "failed-prediction",
)
CANDIDATES = {
    "phase2_generate/phase2_generate_output.json",
    "phase2_coherence/refined_candidate.json",
    "phase2_coherence/repaired_candidate.json",
    "phase3_revise/final_candidate.json",
}


def _inside(root, name):
    """Native receipts may contain absolute input paths. Never follow them outside their run."""
    path = root / name
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError(f"Expected an unlinked path inside {root}")
    return path


def _sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def _digest(obj):
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def _read(path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return obj


class Sources:
    """Carry relative filenames and content hashes, keeping the originals in place."""

    def __init__(self, root):
        self.root = root
        self.files = {}

    def add(self, name, expected=None):
        path = _inside(self.root, name)
        key = path.relative_to(self.root).as_posix()
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty evidence file {key}")
        actual = _sha(path)
        if (expected is not None and expected != actual) or self.files.setdefault(
            key, actual
        ) != actual:
            raise ValueError(f"Evidence changed or receipt mismatch in {key}")
        return key

    def read(self, name):
        return _read(self.root / self.add(name))

    def present(self, name):
        path = _inside(self.root, name)
        if path.exists():
            return True
        self.files[path.relative_to(self.root).as_posix()] = None
        return False


def _receipt(src, run, stage):
    receipt = src.read(run / ".quality" / stage / "receipt.json")
    if receipt.get("contract_version") != 2:
        raise ValueError(f"Unsupported Idea Spark receipt for {stage}")
    sides = []
    for key in ("inputs_sha256", "outputs_sha256"):
        hashes = receipt.get(key)
        if not isinstance(hashes, dict) or not hashes:
            raise ValueError(f"Missing {key} for {stage}")
        linked = set()
        for name, expected in hashes.items():
            if not isinstance(expected, str):
                raise ValueError("Missing receipt hash")
            path = _inside(run, name)
            src.add(path, expected)
            linked.add(path.relative_to(run).as_posix())
        sides.append(linked)
    return sides


def _spark(args, src):
    from forge_spark import bind_run, generation

    run = _inside(src.root, args.run_dir)
    contract = src.read(run / "run_contract.json")
    if contract.get("contract_version") != 2 or not contract.get("run_id"):
        raise ValueError("Expected a native Idea Spark v2 run contract")
    result = {
        "run": run.relative_to(src.root).as_posix(),
        "run_id": contract["run_id"],
        "depth": contract.get("depth", "experiment"),
        "as_of": contract.get("as_of", ""),
        **bind_run(src, run, contract),
    }
    if "angle" in result:
        result["generation_receipt"] = generation(src, run)
    for name, status in (
        ("do_not_generate.md", "do_not_generate"),
        ("phase4/work/failed_card.json", "failed_validation"),
        ("phase_3_failed.md", "failed_validation"),
        ("needs_work.json", "needs_work"),
    ):
        if src.present(run / name):
            result.update(status=status, reason=src.add(run / name))
            return result

    if "angle" in result and not result["generation_receipt"]:
        raise ValueError("Missing generation receipt for this Idea Spark angle")
    # Follow the actual candidate chosen by the skeleton, never the newest filename.
    mechanism = "phase4/work/mechanism_record.json"
    expansion = "phase4/work/phase4_expansion.json"
    card = "phase4/idea.detail.en.md"
    render = "phase4/work/render_status.json"
    hits = "phase3_collision/collision_hits.json"
    selected, built = _receipt(src, run, "skeleton")
    choices = selected & CANDIDATES
    _, collisions = _receipt(src, run, "collision")
    technical_inputs, technical = _receipt(src, run, "technical_assemble")
    final_inputs, final = _receipt(src, run, "final_assemble")
    published, outputs = _receipt(src, run, "publication")
    if "phase4/work/repaired_technical.json" in final_inputs:
        repair_inputs, repaired = _receipt(src, run, "technical_repair_materialize")
        if not choices & repair_inputs or not repaired & final_inputs:
            raise ValueError("Unbound technical repair")
        final_inputs = repair_inputs
    if (
        len(choices) != 1
        or mechanism not in built
        or "phase4/work/phase4_skeleton.json" not in built & technical_inputs
        or "phase4/work/technical_expansion.json" not in technical & final_inputs
        or hits not in selected & collisions
        or expansion not in final & published
        or not {card, render} <= outputs
    ):
        raise ValueError(
            "Incomplete Idea Spark candidate, collision or publication link"
        )
    candidate = choices.pop()
    record = src.read(run / mechanism)
    version = _digest(src.read(run / candidate))
    if record.get("candidate_sha256") != version:
        raise ValueError("Mechanism record belongs to a different candidate")
    detail = src.read(run / expansion)
    validation = src.read(run / render)
    failed = (
        "FAILED VALIDATION" in str(detail.get("proposal_status", ""))
        or "FAILED VALIDATION" in (run / card).read_text(encoding="utf-8")
        or any(
            f.get("severity") == "fail"
            for f in validation.get("validation_findings", [])
        )
    )
    result.update(
        status="failed_validation" if failed else "proposal_only",
        candidate=src.add(run / candidate),
        candidate_sha256=version,
        mechanism=src.add(run / mechanism),
        dataflow=record.get("dataflow_status", "unknown"),
        card=src.add(run / card),
        retrieval_coverage=detail.get("retrieval_coverage", []),
        pools=[src.add(run / hits)],
    )
    post = "phase3_revise/collision/collision_hits.json"
    if src.present(run / post):
        _, revised = _receipt(src, run, "post_collision")
        if post not in revised:
            raise ValueError("Unbound post-revision evidence")
        result["pools"].append(src.add(run / post))
    for name in (
        "phase0/retrieval_coverage.json",
        "phase3_collision/collision_coverage.json",
        "phase3_revise/post_revision_audit.json",
        "phase3_revise/novelty_reaudit.json",
    ):
        if src.present(run / name):
            src.add(run / name)
    return result


def _review(args, src):
    contract = args.contract or "idea-stage/docs/research_contract.md"
    if not args.contract and not src.present(contract):
        contract = "docs/research_contract.md"
    out = {"contract": src.add(contract), "status": "unavailable"}
    if not args.audit and not src.present("EXPERIMENT_AUDIT.json"):
        return out
    out["audit"] = src.add(args.audit or "EXPERIMENT_AUDIT.json")
    out.update(_audit(src, src.read(out["audit"])))
    return out


def _audit(src, audit):
    """Apply the same input checks to direct audits and imported ARIS reviews."""
    status = str(audit["integrity_status"]).lower()
    if status not in {"pass", "warn", "fail", "unavailable"}:
        raise ValueError("Unknown ARIS integrity status")
    hashes = audit.get("audited_input_hashes", {})
    if not isinstance(hashes, dict):
        raise ValueError("Invalid ARIS input hashes")
    inputs = []
    limits = {_source_type(src.root, audit)} & LOCAL_ONLY
    for name, expected in hashes.items():
        if not isinstance(expected, str):
            raise ValueError("Missing ARIS input hash")
        key = src.add(name, expected.removeprefix("sha256:"))
        inputs.append(key)
        path = src.root / key
        if path.suffix.lower() in {".json", ".md", ".txt", ".log"}:
            data = None
            if path.suffix.lower() == ".json":
                try:
                    data = _read(path)
                except ValueError:
                    # ARIS accepts arbitrary files, including arrays of results.
                    pass
            origins = {_source_type(path, data), _arena_origin(src, key, data or {})}
            if "process_candidate" in origins:
                raise ValueError("A process candidate is not an audited observation")
            limits.update(origins & LOCAL_ONLY)
    return dict(
        status=status,
        inputs_bound=bool(hashes),
        audited_inputs=inputs,
        limits=sorted(limits),
        acceptance_status=audit.get("acceptance_status", "unknown"),
        executor_family=audit.get("executor_family"),
        reviewer_family=audit.get("reviewer_family"),
        verdict_id=audit.get("verdict_id"),
        claims=audit.get("claims", []),
    )


def _reversals(data):
    """Compare signs only within a single tuning setting, metric and study."""
    signs = {}
    for row in data.get("comparisons", []):
        for reference in ("baseline", "control"):
            value = row.get("candidate_minus_" + reference)
            if value is None or value == 0:
                continue
            signs.setdefault((row["tune"], reference), set()).add(value > 0)
    return [
        {"tune": key[0], "reference": key[1]}
        for key, observed in signs.items()
        if len(observed) > 1
    ]


def _seed_disagreement(data):
    for row in data.get("comparisons", []):
        for field in ("candidate_minus_baseline", "candidate_minus_control"):
            signs = {d[field] > 0 for d in row.get("paired_deltas", []) if d.get(field)}
            if len(signs) == 2:
                return True
    return False


def _training_conditions(data):
    """Reconstruct the matched grid from reported observations, excluding effect sizes."""
    from forge_training import check, matched

    try:
        trials = data["trials"]
        seeds = sorted({trial["seed"] for trial in trials})
        check(dict(data, seeds=seeds))
        window = data["learning_window"]
        if (
            len(seeds) < 2
            or not window
            or not set(window).issubset(data["horizons"])
            or data["window_coverage"]["status"] != "covered"
            or data.get("unmatched")
        ):
            return None
        grid = {}
        for trial in trials:
            key = (trial["seed"], trial["tune"], trial["variant"])
            curve = {r["step"]: r for r in trial["curve"]}
            if key in grid or len(curve) != len(trial["curve"]):
                return None
            validation = data["splits"]["validation"]
            for row in curve.values():
                if row.get("split", validation) != validation:
                    return None
                if type(row["value"]) not in (int, float) or not math.isfinite(
                    row["value"]
                ):
                    return None
                if any(
                    k in row and row[k] != data[k]
                    for k in ("metric", "compute_unit", "exposure_unit")
                ):
                    return None
            grid[key] = curve
        slots = range(len(data["tuning"]))
        variants = sorted(data["variants"])
        if len(grid) != len(seeds) * len(slots) * len(variants):
            return None
        observations = []
        exposures = {}
        previous = {}
        for step in data["horizons"]:
            amounts = set()
            for seed in seeds:
                rows = [grid[seed, t, v][step] for t in slots for v in variants]
                if not matched(rows, data["compute_tolerance"]):
                    return None
                for i, row in enumerate(rows):
                    for k in ("compute", "exposure"):
                        x = row[k]
                        if (
                            type(x) not in (int, float)
                            or not math.isfinite(x)
                            or x <= previous.get((seed, i, k), 0)
                        ):
                            return None
                        previous[seed, i, k] = x
                    if not isinstance(row["order"], str) or not row["order"].strip():
                        return None
                    observations.append(
                        (seed, step, i, row["order"], row["exposure"], row["compute"])
                    )
                    amounts.add(row["exposure"])
            exposures[str(step)] = sorted(amounts)
        return {
            "kind": data["kind"],
            "source_revision": data["source_revision"],
            "splits": data["splits"],
            "references": {
                k: data["variants"][k] for k in variants if k != "candidate"
            },
            "exposure_unit": data["exposure_unit"],
            "exposure": exposures,
            "compute_unit": data["compute_unit"],
            "grid_sha256": _digest(
                [data["tuning"], data["compute_tolerance"], observations]
            ),
        }
    except (KeyError, TypeError, ValueError, OverflowError):
        # Keep incomplete/legacy results visible, without pooling unknown conditions.
        return None


def _training_scope(root, key, data, limits):
    """Propagate the evaluation boundary even when a user-supplied scope is broader."""
    if "project_context" in data:
        from forge_training import project_context

        if data["project_context"] != project_context(root):
            raise ValueError(
                "Training evidence belongs to a different question or workflow"
            )
    if "study_id" in data:
        if not isinstance(data["study_id"], str) or not data["study_id"].strip():
            raise ValueError("Missing study ID")
        if "index" in data or data.get("status") not in (
            "complete",
            "undertrained",
            "incomplete",
            "unmatched",
        ):
            raise ValueError("Use a Forge study report, not a single trial or plan")
        if (
            key.startswith("training/runs/")
            and Path(key).parent.name != data["study_id"]
        ):
            raise ValueError("Study ID does not match its training directory")
        if type(data.get("synthetic")) is not bool:
            limits.add("synthetic_unknown")
        if "window_coverage" in data or "learning_window" in data:
            window = data.get("window_coverage")
            coverage = window.get("status") if isinstance(window, dict) else None
            if coverage != "covered":
                limits.add("window=" + str(coverage or "unknown"))
        limits.add("validation_only")
        return "forge", "unmeasured"

    limits.add("native_index")
    final = data.get("final_evaluation")
    if final == "qualified" and (
        data.get("status") != "imported"
        or "sealed_metrics" not in data
        or not all(
            data.get(name)
            for name in (
                "validator_revision",
                "task_tree_sha256",
                "program_tree_sha256",
            )
        )
    ):
        final = "unverified"
    if final not in ("qualified", "not_qualified", "unverified", "unmeasured"):
        final = "unknown"
    return "agsci", final


def _label(value):
    if not re.fullmatch(r"[\w][\w.-]{0,63}", value):
        raise ValueError(
            "Use a short identifier with letters, digits, dots, underscores or hyphens"
        )
    return value


def _phrase(value):
    # Keep the case of mathematical symbols, signs, units and decimal points.
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    return text.removesuffix(".").removesuffix("。").strip() or text


def _tested_final(args, src, sources):
    """A native outcome needs both the original verifier and a scientific interpretation."""
    from forge_training import import_v3, project_context

    why = " ".join((args.test_rationale or "").split())
    if (
        not why
        or not args.verify_run
        or len(sources) != 1
        or args.reason != "failed-prediction"
    ):
        raise ValueError(
            "Use --verify-run and --test-rationale with one native index for a failed prediction"
        )
    index = src.read(sources[0])
    run = args.verify_run.expanduser().resolve()
    if (
        index.get("backend") != "agsci"
        or index.get("source") != str(run)
        or index.get("final_evaluation") != "qualified"
    ):
        raise ValueError(
            "Supply a qualified import for this run from train import-v3 --verify-final"
        )
    verified = import_v3(run, verify=True)
    verified["project_context"] = project_context(src.root)
    if verified != index:
        raise ValueError(
            "Native evidence changed. Refresh the verified index before interpreting it"
        )
    return dict(
        test_rationale=why,
        native_task=index["task_tree_sha256"],
        native_program=index["program_tree_sha256"],
    )


_FIXTURE = re.compile(
    r"""(?im)^\s*(?:[-*#>{]+\s*)?(?:["']?(?:synthetic|software_fixture_only)["']?\s*[:=]\s*["']?(?:true|yes|1)\b"""
    r"""|["']?(?:source_type|provenance|source_kind|kind)["']?\s*:\s*["']?(?:synthetic|fixture)\b"""
    r"|(?:this is (?:a )?)?synthetic (?:fixture|example|demo|test|interface)\b"
    r"|all inputs are synthetic\b|no study performed\b|合成(?:示例|样例|测试|夹具))"
)


def _source_type(path, data=None):
    """Classify declarations, without inferring verification from file extensions."""
    if data is None:
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            if any(_FIXTURE.search(line) for line in stream):
                return "synthetic"
        return "researcher_note"
    limits = data.get("limits")
    groups = data.get("groups")
    conditions = [data.get("conditions")]
    if isinstance(groups, list):
        conditions.extend(g.get("conditions") for g in groups if isinstance(g, dict))
    if (
        data.get("synthetic") is True
        or data.get("software_fixture_only") is True
        or data.get("kind") in ("fixture", "synthetic")
        or any(isinstance(c, dict) and c.get("kind") == "fixture" for c in conditions)
        or data.get("source_type") in ("synthetic", "fixture")
        or (isinstance(limits, list) and "synthetic" in limits)
    ):
        return "synthetic"
    if isinstance(limits, list) and "synthetic_unknown" in limits:
        return "synthetic_unknown"
    if "synthetic" in data and type(data["synthetic"]) is not bool:
        return "synthetic_unknown"
    if data.get("kind") == "process_candidate" or (
        data.get("kind") == "learn" and "process_rule" in data
    ):
        return "process_candidate"
    if "integrity_status" in data:
        return "aris_audit"
    if data.get("kind") in ("learn", "review") and "files" in data:
        return "forge_lesson" if data["kind"] == "learn" else "aris_review"
    if data.get("backend") == "agsci":
        return "native_index"
    if "study_id" in data:
        if "synthetic" not in data:
            return "synthetic_unknown"
        return "study_report" if _has_training_fields(data) else "researcher_summary"
    return "researcher_note"


def _has_training_fields(data):
    return any(
        k in data
        for k in (
            "trials",
            "horizons",
            "splits",
            "variants",
            "exposure_unit",
            "compute_unit",
            "source_revision",
            "tuning",
            "comparisons",
            "project_context",
            "kind",
        )
    )


def _check_study_binding(src, data):
    """Check a report against its local snapshot and any embedded trial receipts."""
    from forge_training import candidate_binding, implementation_binding

    binding = candidate_binding(data)
    implementation = implementation_binding(data)
    key = data["study_id"]
    if re.fullmatch("[0-9a-f]{16}", key):
        snapshot = f"training/runs/{key}/study.json"
        if _inside(src.root, snapshot).is_file():
            study = src.read(snapshot)
            if (
                candidate_binding(study) != binding
                or implementation_binding(study) != implementation
                or any(data[k] != study[k] for k in study.keys() & data.keys())
            ):
                raise ValueError(
                    "Study candidate or conditions differ from the original snapshot"
                )
    for trial in data.get("trials") or []:
        if not isinstance(trial, dict):
            raise ValueError("Invalid trial in study report")
        receipt = trial.get("receipt") or {}
        if not isinstance(receipt, dict):
            raise ValueError("Invalid trial receipt in study report")
        if receipt.get("status") != "finished":
            continue
        if (
            candidate_binding(receipt) != binding
            or implementation_binding(receipt) != implementation
            or receipt.get("study_id") != key
            or receipt.get("synthetic") is not data.get("synthetic")
        ):
            raise ValueError(
                "Trial receipt differs from the reported study or candidate"
            )


def _learn(args, src):
    change = {}
    for key in ("scope", "before", "after"):
        text = " ".join(getattr(args, key).split())
        if not text:
            raise ValueError(f"Empty {key}")
        change[key] = text
    if _phrase(change["before"]) == _phrase(change["after"]):
        raise ValueError("Describe what changed in the next prediction or control")
    if args.reason == "failed-prediction":
        for key in ("premise", "fix"):
            value = " ".join((getattr(args, key) or "").split())
            if not value:
                raise ValueError("A failed prediction needs both --premise and --fix")
            change[key] = value
    elif args.premise or args.fix:
        raise ValueError("Use --premise and --fix with --reason failed-prediction")
    if getattr(args, "claim_id", None) is not None:
        change["claim_id"] = _label(args.claim_id)
    if getattr(args, "relation", None):
        if "claim_id" not in change or args.reason == "failed-prediction":
            raise ValueError(
                "Use --relation with --claim-id on a follow-up observation"
            )
        change["relation"] = args.relation
    elif "claim_id" in change and args.reason != "failed-prediction":
        change["relation"] = "supplement"
    limits = set()
    if args.reason in ("undertrained", "implementation", "inconclusive"):
        limits.add(args.reason)
    runs = []
    source_types = {}
    sources = list(dict.fromkeys(src.add(name) for name in args.source))
    if (
        getattr(args, "verify_run", None)
        or getattr(args, "test_rationale", None) is not None
    ):
        change.update(_tested_final(args, src, sources))
    for key in sources:
        training = key.startswith("training/runs/")
        if training and not (
            Path(key).match("training/runs/*/report.json")
            or Path(key).match("training/runs/*/report-*.json")
        ):
            raise ValueError(
                "Use the Forge study report in training/runs/STUDY_ID/report.json"
            )
        data = src.read(key) if key.lower().endswith(".json") else None
        source_type = _source_type(src.root / key, data)
        if getattr(args, "synthetic", False):
            source_type = "synthetic"
        if source_type in LOCAL_ONLY:
            limits.add(source_type)
        if source_type == "native_index" and "test_rationale" in change:
            source_type = "rechecked_native"
        source_types[key] = source_type
        if data is not None:
            if (
                args.reason == "failed-prediction"
                and "test_rationale" not in change
                and "status" in data
                and data["status"] != "complete"
            ):
                limits.add("unconfirmed")
            if training and "study_id" not in data:
                raise ValueError("Expected a Forge study report")
            if "study_id" in data or data.get("backend") == "agsci":
                backend, final = _training_scope(src.root, key, data, limits)
                limits.add("final_evaluation=" + final)
                status = data.get("status", "unknown")
                reversals = _reversals(data)
                conditions = None
                if backend == "forge":
                    _check_study_binding(src, data)
                if backend == "forge" and (training or _has_training_fields(data)):
                    conditions = _training_conditions(data)
                    if (
                        not conditions
                        and status == "complete"
                        and not any(flag.startswith("window=") for flag in limits)
                    ):
                        limits.add("comparison_unknown")
                runs.append(
                    {
                        "source": key,
                        "backend": backend,
                        "track": data.get("track"),
                        "candidate_record": data.get("candidate_record"),
                        "synthetic": data.get("synthetic"),
                        "id": data.get("study_id") or data.get("run_id"),
                        "status": status,
                        "scope": data.get("scope"),
                        "horizons": data.get("horizons"),
                        "learning_window": data.get("learning_window"),
                        "window_coverage": data.get("window_coverage"),
                        "metric": data.get("metric"),
                        "direction": data.get("direction"),
                        "search_outcome": data.get("reported_search_outcome"),
                        "sign_reversals": reversals,
                        "conditions": conditions,
                        "seed_disagreement": _seed_disagreement(data),
                        "final_evaluation": final,
                    }
                )
                if status != "complete":
                    limits.add(
                        status
                        if status
                        in {"incomplete", "unmatched", "undertrained", "imported"}
                        else "unknown"
                    )
                if reversals:
                    limits.add("horizon_sensitive")
    return dict(
        change,
        sources=sources,
        source_types=source_types,
        runs=runs,
        status=args.reason,
        limits=sorted(limits),
    )


def _arena_origin(src, key, data):
    """A paired verdict can omit the conditions. Bind them in the original round."""
    path = Path(key)
    if len(path.parts) >= 3 and path.parts[0] == "arena":
        name = Path(*path.parts[:2]) / "round.json"
        if not _inside(src.root, name).is_file():
            return "synthetic_unknown"
        meta = src.read(name)
        if meta.get("mode") == "paired":
            name = meta.get("conditions")
            digest = meta.get("inputs", {}).get(name)
            if not name or not digest:
                raise ValueError("Missing paired run conditions")
            src.add(name, digest)
            return _source_type(src.root / name, src.read(name))
    if data.get("mode") == "paired":
        # A detached verdict cannot show that the pair used research materials.
        return "synthetic_unknown"


def _bind_record(src, record):
    """Pin the ledger entry and all its present and absent inputs."""
    path = LEDGER / (record["id"] + ".json")
    if _digest(src.read(path))[:16] != record["id"]:
        raise ValueError("Changed evidence record")
    for key, digest in record["files"].items():
        if digest is not None:
            src.add(key, digest)
        elif src.present(key):
            raise ValueError("A previously absent source appeared")


def bind_lesson(src, event):
    """A prepared round must also go stale if a cited claim update changes."""
    _bind_record(src, event)
    for update in event.get("_updates", []):
        _bind_record(src, update)


def _lineage(src, event, records):
    """Carry provenance through derived lessons, direct audits and reviewed inputs."""
    parents = {}
    audits = {}
    limits = set(event["limits"])
    by_id = {r["id"]: r for r in records}
    legacy = "source_types" not in event
    types = event.setdefault("source_types", {})
    if not event.get("sources"):
        limits.add("synthetic_unknown")
    if legacy and event.get("track") and event["runs"]:
        event["role"] = "retrospective"
        limits.add("retrospective")
    for key in event.get("sources", []):
        path = _inside(src.root, key)
        if key not in src.files:
            raise ValueError("Missing receipt hash for lesson source")
        data = src.read(key) if path.suffix.lower() == ".json" else None
        kind = _source_type(path, data)
        data = data or {}
        if kind == "process_candidate" and "process_rule" not in event:
            raise ValueError("Use a process candidate only with evolve propose")
        if legacy and kind == "study_report":
            limits.add("comparison_unknown")
        origin = _arena_origin(src, key, data)
        if origin in LOCAL_ONLY and kind != "synthetic":
            kind = origin
        if kind in LOCAL_ONLY:
            limits.add(kind)
        if types.get(key) not in {"synthetic", "rechecked_native"}:
            types[key] = kind
        if "integrity_status" in data:
            review = dict(
                _audit(src, data), id=src.files[key][:16], contract=None, audit=key
            )
            audits[key] = _review_fields(review)
        if data.get("kind") not in ("review", "learn") or "files" not in data:
            continue
        parent = by_id.get(_digest(data)[:16])
        if (
            not parent
            or not _current(src.root, parent)
            or parent.get("_pending_conflicts")
        ):
            raise ValueError("Select a current parent record from this project")
        bind_lesson(src, parent)
        if parent["kind"] == "review":
            audits[parent.get("audit") or key] = _review_fields(parent)
            continue
        parents[parent["id"]] = dict(
            scope=parent["scope"], status=parent["status"], track=parent.get("track")
        )
        limits.update(parent["limits"])
        limits.add("derived")
        audits.update(parent.get("audits", {}))

    event.update(parents=parents, audits=audits, limits=sorted(limits))
    _link_reviews(src, event, records)


def _link_reviews(src, event, records):
    """Replay links by path and version, including the first review registered later."""
    sources = {k: src.files[k] for k in event["sources"]}
    matches = {}
    copies = set(event.get("source_checks", []))
    for review in records:
        if review["kind"] != "review" or not review.get("audit"):
            continue
        files = review["files"]
        if (
            files.get("question.md") != src.files["question.md"]
            or review["workflow"] != event["workflow"]
        ):
            continue
        audit = review["audit"]
        inputs = review.get("audited_inputs")
        if inputs is None:
            # Older receipts omit the input list. Use the recorded file versions
            # even when the contract or audit can no longer be read.
            inputs = files.keys() - {"question.md", review["contract"], audit}
        audited = {k: files[k] for k in inputs if k != "question.md"}
        if not any(k in sources and sources[k] == files[k] for k in (*audited, audit)):
            if not set(sources.values()).isdisjoint(audited.values()):
                copies.add(review["id"])
            continue
        # A new lesson can bind a fresh review. Replaying an existing lesson
        # must retain its original dependency when a file later changes.
        if "recorded" not in event or review["recorded"] <= event["recorded"]:
            matches[audit] = review
        else:
            matches.setdefault(audit, review)
    for audit, review in matches.items():
        if not _current(src.root, review):
            if "id" not in event:
                raise ValueError(
                    f"Changed review {review['id']}. Recheck and register the review first."
                )
            event.setdefault("_pending_reviews", []).append(review["id"])
            continue
        _bind_record(src, review)
        event["audits"][audit] = _review_fields(review)
    if copies:
        event["source_checks"] = sorted(copies)
    limits = set(event["limits"])
    if copies:
        limits.add("source_check")
    for review in event["audits"].values():
        limits.update(review.get("limits", []))
        if (
            review["status"] != "pass"
            or review["acceptance_status"] != "accepted"
            or not review["inputs_bound"]
            or review["families"] != "distinct"
            or not review["claim_impacts"]
            or any(
                c["id"] == "unknown" or c["impact"] != "supported"
                for c in review["claim_impacts"]
            )
        ):
            limits.add("audit_limited")
    event["limits"] = sorted(limits)


def _events(root):
    folder = _inside(root, LEDGER)
    records = []
    for path in folder.glob("*.json"):
        event = _read(_inside(root, path))
        if path.stem != _digest(event)[:16]:
            raise ValueError(f"Changed evidence record {path.name}")
        records.append(dict(event, id=path.stem))
    records.sort(key=lambda e: e["recorded"])
    prior = []
    reviews = [e for e in records if e["kind"] == "review"]
    for event in records:
        if event["kind"] == "learn":
            legacy = "parents" not in event or "source_types" not in event
            if (legacy or reviews) and _current(root, event):
                # Add dependencies in memory only. Never rewrite a historical ID.
                src = Sources(root)
                src.files = event["files"]
                try:
                    if legacy:
                        _lineage(src, event, prior)
                    if reviews:
                        _link_reviews(src, event, reviews)
                except (ValueError, OSError, KeyError):
                    event["_changed_parent"] = True
            event.setdefault("source_types", {})
        prior.append(event)
    _apply_relations(root, records)
    return records


def _current(root, event, *, prospective=False):
    if (
        event.get("_superseded_by")
        or event.get("_changed_parent")
        or event.get("_pending_reviews")
    ):
        return False
    if event["kind"] == "learn" and any("backend" not in run for run in event["runs"]):
        # Old lessons could promote a synthetic trial receipt. Rebind the report.
        return False
    if "process_rule" in event:
        from forge_lesson_bridge import is_current

        if not is_current(root, event, prospective=prospective):
            return False
    if (
        event["kind"] in {"spark", "review", "candidate"}
        or event.get("track")
        or event.get("runs")
        or event.get("premise")
        or event.get("claim_id")
        or event.get("parents")
        or event.get("audits")
        or "process_rule" in event
    ):
        plan = _read(_inside(root, "forge-plan.json"))
        if event["workflow"] != plan["workflow"]:
            return False
    for name, digest in event["files"].items():
        path = _inside(root, name)
        if digest is None and not path.exists():
            continue
        if not path.is_file() or _sha(path) != digest:
            return False
    return True


def _families(event):
    families = [event.get(name + "_family") for name in ("reviewer", "executor")]
    if not all(isinstance(name, str) for name in families):
        return "unknown"
    reviewer, executor = (name.strip().casefold() for name in families)
    if {"", "unknown", "unavailable", "n/a"} & {reviewer, executor}:
        return "unknown"
    return "same" if reviewer == executor else "distinct"


def _review_fields(event):
    """Keep verdicts visible without copying private claim text or audit notes."""
    claims = event.get("claims")
    impacts = []
    if isinstance(claims, list):
        for claim in claims:
            item = claim if isinstance(claim, dict) else {}
            impacts.append(
                {
                    k: " ".join(str(item.get(k) or "unknown").split())
                    for k in ("id", "impact")
                }
            )
    return {
        "id": event["id"],
        "contract": event["contract"],
        "audit": event.get("audit"),
        "has_audit": bool(event.get("audit")),
        "status": event["status"],
        "inputs_bound": event.get("inputs_bound", False),
        "families": _families(event),
        "acceptance_status": event.get("acceptance_status") or "unknown",
        "claim_impacts": impacts,
        "limits": event.get("limits", []),
    }


def _judgments(review):
    judgments = ", ".join(
        f"{c['id']} {c['impact']}" for c in review.get("claim_impacts", [])
    )
    return (
        f"integrity={review['status']} · acceptance={review.get('acceptance_status', 'unknown')} "
        f"· claims={judgments or 'unknown'} · families={review['families']}"
    )


def review_summary(review):
    return (
        f"{_judgments(review)} "
        f"· contract={review.get('contract', 'unknown')} · audit={review.get('audit') or 'unavailable'}"
    )


def _claim_key(event):
    return (
        event.get("workflow"),
        event.get("files", {}).get("question.md"),
        event.get("track"),
        event.get("candidate_record"),
        _phrase(event["scope"]),
        event["claim_id"],
    )


def _relate(src, event, records):
    """Capture the prior versions in scope, never subsequent measurements."""
    key = _claim_key(dict(event, files=src.files))
    targets = [
        r["id"]
        for r in records
        if r.get("claim_id")
        and _claim_key(r) == key
        and _current(src.root, r)
        and LOCAL_ONLY.isdisjoint(r["limits"])
    ]
    if event["relation"] != "supplement":
        if not targets:
            raise ValueError("No current claim with this ID, candidate and scope")
        if not LOCAL_ONLY.isdisjoint(event["limits"]):
            raise ValueError("A fixture cannot revise a research claim")
        if event["relation"] in {"correct", "supersede"} and any(
            f"{LEDGER}/{key}.json" in src.files for key in targets
        ):
            raise ValueError("Use the corrected original evidence to replace a claim")
    if event["relation"] in {"correct", "supersede"}:
        # An explicit resolution also retires an outstanding stale objection.
        targets.extend(
            r["id"]
            for r in records
            if r.get("relation") == "contradict"
            and _claim_key(r) == key
            and r["id"] not in targets
            and not r.get("_superseded_by")
            and LOCAL_ONLY.isdisjoint(r["limits"])
        )
    event["targets"] = targets


def _apply_relations(root, records):
    """Resolve append-only corrections without mutating the historical receipts."""
    by_id = {r["id"]: r for r in records}
    for event in records:
        # A changed replacement cannot silently revive a withdrawn measurement.
        if event.get("relation") in ("correct", "supersede") and LOCAL_ONLY.isdisjoint(
            event["limits"]
        ):
            for previous in event["targets"]:
                if previous in by_id:
                    by_id[previous]["_superseded_by"] = event["id"]
    claims = {}
    pending = {}
    for event in records:
        for key in event.get("parents", {}):
            if key not in by_id or not _current(root, by_id[key]):
                event["_changed_parent"] = True
        if (
            not event.get("claim_id")
            or event.get("_superseded_by")
            or not LOCAL_ONLY.isdisjoint(event["limits"])
        ):
            continue
        key = _claim_key(event)
        if _current(root, event):
            claims.setdefault(key, []).append(event)
        elif event.get("relation") == "contradict":
            pending.setdefault(key, []).append(event["id"])
    for key, group in claims.items():
        updates = [r for r in group if r.get("relation")]
        conflict = key in pending or any(r["relation"] == "contradict" for r in updates)
        for event in group:
            if conflict:
                event["limits"] = sorted(set(event["limits"]) | {"conflict"})
            if key in pending:
                event["_pending_conflicts"] = pending[key]
            event["_updates"] = [
                {k: r[k] for k in ("id", "relation", "after", "files", "audits")}
                for r in updates
                if r["id"] != event["id"]
                and (
                    event["id"] in r.get("targets", []) or r["relation"] == "contradict"
                )
            ]
    # A child can predate a review or objection to any of its ancestors.
    for event in records:
        for key in event.get("parents", {}):
            parent = by_id.get(key)
            if not parent or event.get("_changed_parent"):
                continue
            event["limits"] = sorted(set(event["limits"]).union(parent["limits"]))
            event["audits"].update(parent.get("audits", {}))
            for name, digest in parent["files"].items():
                if event["files"].setdefault(name, digest) != digest:
                    event["_changed_parent"] = True
            for field in ("_pending_conflicts", "source_checks"):
                if parent.get(field):
                    event[field] = sorted(
                        set(event.get(field, [])).union(parent[field])
                    )
            for update in parent.get("_updates", []):
                if update["id"] != event["id"] and all(
                    r["id"] != update["id"] for r in event.setdefault("_updates", [])
                ):
                    event["_updates"].append(update)


def lesson_context(root, event):
    """Selected handoff fields only. Keep paths, raw claims and review notes local."""
    lines = []
    for key, parent in event.get("parents", {}).items():
        track = f" · candidate={parent['track']}" if parent["track"] else ""
        lines.append(
            f"Derived from {key} · {parent['status']} · {parent['scope']}{track}"
        )
    for key in event.get("source_checks", []):
        lines.append(
            f"Check source identity · {key} · same bytes at a different path. Audit scope unconfirmed."
        )
    for key in event.get("_pending_conflicts", []):
        lines.append(
            f"Changed evidence · conflict {key} pending recheck. Keep the claim open."
        )
    for review in event.get("audits", {}).values():
        bound = "bound" if review["inputs_bound"] else "unavailable"
        lines.append(f"ARIS {review['id']} · {_judgments(review)} · inputs={bound}")
    if "claim_id" in event:
        link = event.get("relation", event["status"])
        refs = ", ".join(event.get("targets", []))
        lines.append(
            f"Claim {event['claim_id']} · {link}" + (f" · {refs}" if refs else "")
        )
    for update in event.get("_updates", []):
        lines.append(
            f"Related {update['relation']} · {update['id']} · check before reuse"
        )
        for review in update["audits"].values():
            lines.append(f"Related review {review['id']} · {_judgments(review)}")
    return "".join(line + "\n" for line in lines)


def review_context(project, candidate=None):
    """Return only summary fields from the latest review. Never fall back to older evidence."""
    root = Path(project).resolve()
    latest = next(
        (
            e
            for e in reversed(_events(root))
            if e["kind"] == "review" and e.get("track") == candidate
        ),
        None,
    )
    if not latest or not _current(root, latest):
        return None
    return _review_fields(latest)


def _append(path, marker, text):
    if path.is_symlink():
        raise ValueError("Refusing to write through a linked file")
    with path.open("a+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        if marker not in stream.read():
            stream.write(text)
            stream.flush()


def _save(root, kind, data, src, *, announce=True):
    now = datetime.now(timezone.utc).isoformat()
    plan = _read(_inside(root, "forge-plan.json"))
    event = dict(
        data, recorded=now, kind=kind, workflow=plan["workflow"], files=src.files
    )
    if not _current(root, event):
        raise ValueError("Evidence changed while recording")
    key = _digest(event)[:16]
    folder = _inside(root, LEDGER)
    folder.mkdir(exist_ok=True)
    log = _inside(root, "research-wiki/log.md")
    with (folder / (key + ".json")).open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(event, indent=2, ensure_ascii=False) + "\n")
    _append(
        log,
        key,
        f"\n- {now} · Forge {kind} [{key}](forge/{key}.json) · {data['status']}\n",
    )
    if announce:
        print(f"{key}  {kind}  {data['status']}")
    return key


def save_atlas(project, data, body):
    """Keep only selected reading material, separate from observations and verdicts."""
    root = project.expanduser().resolve()
    src = Sources(root)
    src.add("question.md")
    plan = _read(_inside(root, "forge-plan.json"))
    if plan.get("question_sha256") != src.files["question.md"]:
        raise ValueError(
            "Replan for the current question before saving Atlas reading notes"
        )
    wiki = _inside(root, "research-wiki")
    if not wiki.is_dir():
        raise ValueError("Expected a Forge project with Research Wiki")
    digest = hashlib.sha256(body.encode()).hexdigest()
    folder = _inside(root, "research-wiki/atlas")
    folder.mkdir(exist_ok=True)
    path = _inside(root, folder / f"{data['revision'][:12]}-{digest[:16]}.md")
    if not path.exists():
        with path.open("x", encoding="utf-8") as out:
            out.write(body)
    note = src.add(path, digest)
    entry = dict(
        status="reading_only",
        revision=data["revision"],
        note=note,
        entries=[row["id"] for row in data["entries"]],
        repository=data["repository"],
    )
    if not any(e["kind"] == "atlas" and e["files"] == src.files for e in _events(root)):
        _save(root, "atlas", entry, src)
    print(note)


def _export(root, args):
    event = next(
        (e for e in _events(root) if e["id"] == args.id and e["kind"] == "learn"), None
    )
    if (
        not event
        or "process_rule" in event
        or not _current(root, event)
        or event.get("_pending_conflicts")
        or not LOCAL_ONLY.isdisjoint(event["limits"])
    ):
        raise ValueError("Select a current, non-synthetic lesson ID")
    folder = args.memory_dir.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    marker = f"Forge lesson {args.id}"
    limits = ", ".join(event["limits"]) or "limited to the recorded comparison"
    notes = "".join(f"- {s}\n" for s in lesson_context(root, event).splitlines())
    text = (
        f"\n\n## {marker}\n\n"
        f"- Sources · {_source_summary(event)}\n"
        f"- Scope · {event['scope']}\n- Earlier prediction or control · {event['before']}\n"
        f"- Next prediction or control · {event['after']}\n"
        f"- Evidence · {event['status']} · {limits}. Longer training remains unknown.\n"
        f"{notes}"
    )
    # A later review or contradiction can change the effective context while
    # retaining the original record ID. Preserve both snapshots, once each.
    _append(folder / (args.store + "-memory.md"), text, text)
    print(f"Recorded {marker} in {args.store}-memory.md")


def _comparison(run):
    """Use the same comparison boundary for reminders and follow-up questions."""
    return dict(
        metric=run.get("metric"),
        direction=run.get("direction"),
        window=run.get("learning_window") or run.get("horizons"),
        **(run.get("conditions") or {}),
    )


def premise_context(root, records, *, pairs=None):
    """Find a pair of scoped misses. Different file names alone are insufficient."""
    groups = {}
    conditions = {}
    disputed = set()
    contrast = ""
    latest = ""
    for event in records:
        if event["kind"] != "learn" or event["status"] != "failed-prediction":
            continue
        # Never pool local validation with sealed results or different learning windows.
        native = event.get("native_task")
        allowed = {"validation_only", "final_evaluation=unmeasured"}
        if native and event.get("test_rationale"):
            allowed = {
                "native_index",
                "imported",
                "final_evaluation=qualified",
            }
            if set(event["limits"]) != allowed:
                continue
        if set(event["limits"]) - allowed:
            continue
        if not _current(root, event):
            continue
        if any(run.get("seed_disagreement") for run in event["runs"]):
            disputed.add(event["id"])
        claim = (
            ("id", event["claim_id"])
            if "claim_id" in event
            else ("text", _phrase(event["premise"]), _phrase(event["before"]))
        )
        windows = sorted({_digest(_comparison(r)) for r in event["runs"]})
        if len(windows) > 1:
            continue
        if event["runs"] and event["runs"][0].get("conditions"):
            topic = (event.get("track"), _phrase(event["scope"]), claim)
            other, reference = conditions.setdefault(topic, (windows, event["id"]))
            if other != windows:
                contrast = (
                    f"Different study conditions · {reference} + {event['id']}. "
                    "Check data, exposure, compute and controls before comparing these misses."
                )
        group = (
            event.get("track"),
            event.get("candidate_record"),
            native,
            tuple(windows),
            _phrase(event["scope"]),
            claim,
        )
        sources = {event["files"][key] for key in event["sources"]}
        studies = {run["id"] for run in event["runs"]}
        if native:
            studies.add(event["native_program"])
        fix = _phrase(event["fix"]).casefold()
        seen_files, seen_runs, fixes = groups.setdefault(group, (set(), set(), {}))
        # A re-labelled copy cannot make an old observation a different intervention.
        if not sources.isdisjoint(seen_files) or not studies.isdisjoint(seen_runs):
            continue
        seen_files.update(sources)
        seen_runs.update(studies)
        fixes.setdefault(fix, event["id"])
        if len(fixes) > 1:
            other = next(ref for key, ref in fixes.items() if key != fix)
            if pairs is not None:
                pairs.append((other, event["id"]))
            refs = f"{LEDGER}/{event['id']}.json + {LEDGER}/{other}.json"
            latest = f"attack-premise · {refs}\n"
            if {other, event["id"]} & disputed:
                latest += "Reconcile opposing seed effects before considering a change of premise."
            else:
                latest += PROMPTS["attack-premise"]
            for update in event.get("_updates", []):
                latest += f"\nClaim {event['claim_id']} · {update['relation']} · {update['id']} · {update['after']}"
            if not native and not any(r.get("conditions") for r in event["runs"]):
                latest += (
                    "\nResearcher reports only. Training conditions are unverified."
                )
    return "\n".join(filter(None, (contrast, latest)))


def _candidate(args, src):
    track = _label(args.name)
    if any(e.get("track") == track for e in _events(src.root)):
        raise ValueError(
            "Preserving the existing candidate. Choose a new name for a revision"
        )
    plan = _read(_inside(src.root, "forge-plan.json"))
    if (
        plan.get("question_sha256", src.files["question.md"])
        != src.files["question.md"]
    ):
        raise ValueError(
            "Replan for the current question before registering candidates"
        )
    details = {}
    for key in ("operation", "assumption", "prediction", "horizon"):
        value = " ".join(getattr(args, key).split())
        if not value:
            raise ValueError(f"Empty {key}")
        details[key] = value
    for name in args.source:
        src.add(name)
    folder = _inside(src.root, f"handoffs/candidates/{track}")
    folder.mkdir(parents=True, exist_ok=False)
    return dict(track=track, status="hypothesis", **details)


def _select(root, records, track):
    card = next(
        (e for e in records if e["kind"] == "candidate" and e["track"] == track), None
    )
    if not card or not _current(root, card):
        raise ValueError(
            "Unknown or changed candidate. Check evidence list for this question and workflow"
        )
    _inside(root, f"handoffs/candidates/{_label(track)}")
    return card


def candidate_record(project, track):
    """Return the exact current card ID to bind a study before execution."""
    root = Path(project).resolve()
    return _select(root, _events(root), track)["id"]


def candidate_step(project, step, track):
    """Keep question discovery shared and write each mechanism's work separately."""
    root = project.resolve()
    folder = f"handoffs/candidates/{_label(track)}"

    def path(name):
        if name.startswith("handoffs/") and name not in {
            "handoffs/directions.md",
            "handoffs/evidence.md",
        }:
            name = f"{folder}/{Path(name).name}"
            _inside(root, name)
        return name

    return dict(
        step,
        candidate=track,
        inputs=[path(name) for name in step["inputs"]],
        output=path(step["output"]),
    )


def _bind(root, src, track):
    card = _select(root, _events(root), track)
    # Bind to the exact card and its inputs, so a changed source also invalidates the lesson.
    _bind_record(src, card)
    return card["id"]


def _lesson_track(args, src, data):
    """A card selected after training cannot change which candidate the study tested."""
    track = getattr(args, "candidate", None)
    role = getattr(args, "role", None)
    runs = data["runs"]
    if role and (not runs or not track):
        raise ValueError(
            "--role requires --candidate and a study report or native index"
        )
    bound = []
    for run in runs:
        name, record = run["track"], run["candidate_record"]
        if name is None and record is None:
            continue
        if not isinstance(name, str) or not record:
            raise ValueError("Incomplete study candidate binding")
        if _bind(src.root, src, name) != record:
            raise ValueError("Study candidate record changed")
        bound.append(name)
    if bound and role != "shared-control":
        track = track or bound[0]
        if any(name != track for name in bound):
            raise ValueError(
                "Study tested another candidate. Use --role shared-control for a common reference"
            )
    if track and runs:
        if role != "shared-control":
            if role == "tested" and len(bound) != len(runs):
                raise ValueError("Testing requires a candidate bound before training")
            role = "tested" if len(bound) == len(runs) else "retrospective"
        data["role"] = role
        if role != "tested":
            data["limits"] = sorted(set(data["limits"]) | {role})
    return track


def _step_entries(root, records, kind):
    # Field lessons enter the proposal workflow only through evaluated evolution.
    entries = [e for e in records if e["kind"] == kind and "process_rule" not in e]
    if kind == "atlas":
        return entries[-1:]
    groups = {}
    for event in entries:
        # Retain older unlabelled Spark runs as independent leads too.
        key = event.get("track") or (event.get("run") if kind == "spark" else None)
        groups.setdefault(key, []).append(event)
    if kind != "learn":
        return [batch[-1] for batch in groups.values()]
    result = []
    for batch in groups.values():
        current = list(islice((e for e in reversed(batch) if _current(root, e)), 3))
        # Preserve unresolved restrictions even beyond the recent notes.
        selected = {e["id"] for e in current}
        selected.add(batch[-1]["id"])
        for event in batch:
            if event.get("_superseded_by"):
                continue
            if (
                event.get("relation") in ("correct", "supersede", "contradict")
                or event.get("_pending_reviews")
                or event.get("_pending_conflicts")
                or event.get("source_checks")
                or (event.get("audits") and not _current(root, event))
            ):
                selected.add(event["id"])
        result.extend(e for e in batch if e["id"] in selected)
    return result


def _source_summary(event):
    kinds = ", ".join(sorted(set(event["source_types"].values()))) or "unknown"
    return f"{kinds} · role={event['role']}" if event.get("role") else kinds


def _study_summary(run):
    result = f"Study {run['id']}"
    if run.get("track"):
        result += f" · tested={run['track']}@{run['candidate_record']}"
    conditions = run.get("conditions")
    if conditions:
        split = conditions["splits"]
        refs = conditions["references"]
        exposures = ", ".join(
            f"{step}→{'/'.join(map(str, amounts))}"
            for step, amounts in conditions["exposure"].items()
        )
        result += (
            f" · train={split['train']} · validation={split['validation']}"
            f" · baseline={refs['baseline']} · control={refs['control']}"
            f" · cumulative {conditions['exposure_unit']} by step {exposures}"
        )
    if run.get("seed_disagreement"):
        result += " · paired differences disagree across seeds"
    return result


def step_context(project, stage, candidate=None, *, next_questions=None):
    """Show scoped summaries and references. Keep the underlying data local."""
    root = Path(project).resolve()
    records = _events(root)
    lines = []
    if candidate is not None:
        _select(root, records, candidate)
        records = [
            e for e in records if e.get("track") == candidate or e["kind"] == "atlas"
        ]
    cards = [e for e in records if e["kind"] == "candidate"]
    for card in cards:
        ref = f"{LEDGER}/{card['id']}.json"
        if not _current(root, card):
            lines.append(
                f"Changed candidate · {card['track']} · {ref}. Recheck before reuse."
            )
            continue
        lines.append(f"Hypothesis · {card['track']} · {ref}")
        lines.append(
            f"Operation · {card['operation']} · Assumption · {card['assumption']}"
        )
        lines.append(f"Prediction · {card['prediction']} · Horizon · {card['horizon']}")
    if len(cards) > 1 and stage in {"proposal", "design", "decision"}:
        lines.append(
            "Compare predictions against the same simple rival. Reconsider earlier candidates if new evidence separates them. Use --candidate NAME to focus."
        )
    if stage in {"directions", "evidence", "proposal", "decision"}:
        pairs = []
        cue = premise_context(root, records, pairs=pairs)
        if next_questions is not None and stage in {"directions", "decision"}:
            from forge_discovery import propose_questions

            next_questions.extend(propose_questions(root, records, pairs))
        if cue:
            lines.append(cue)
    for kind, use in (
        (
            "atlas",
            {"directions", "evidence", "proposal", "design", "decision", "memory"},
        ),
        ("spark", {"proposal", "novelty", "design", "decision"}),
        ("review", {"decision", "memory", "writing"}),
        (
            "learn",
            {"directions", "evidence", "proposal", "design", "decision", "memory"},
        ),
    ):
        if stage not in use:
            continue
        for event in _step_entries(root, records, kind):
            ref = f"{LEDGER}/{event['id']}.json"
            if event.get("track"):
                ref = f"{event['track']} · {ref}"
            if not _current(root, event):
                lines.append(f"Changed evidence · {ref}. Recheck before use.")
                if event.get("relation") == "contradict":
                    lines.append(
                        f"Claim {event['claim_id']} · conflict pending recheck."
                    )
                if event.get("_pending_reviews") or event.get("audits"):
                    ids = event.get("_pending_reviews") or [
                        r["id"] for r in event["audits"].values()
                    ]
                    lines.append(
                        f"Review pending recheck · {', '.join(ids)}. Keep restrictions in place."
                    )
                continue
            summary = (
                review_summary(_review_fields(event))
                if kind == "review"
                else event["status"]
            )
            lines.append(f"Local {kind} evidence · {summary} · {ref}")
            if kind == "atlas":
                lines.append(
                    f"Atlas reading · {event['note']} · {event['revision'][:12]}. Check the primary evidence before transfer."
                )
            elif kind == "spark":
                if event["status"] != "proposal_only":
                    lines.append(
                        "Retain this as a diagnostic record only. No validated proposal."
                    )
                else:
                    lines.append(
                        f"Derive from the candidate {event['candidate_sha256'][:12]} and mechanism sources. "
                        "Check revision warnings. Reuse the collision pools and target retrieval gaps only."
                    )
            elif kind == "review":
                if event["status"] == "fail":
                    lines.append(
                        "Integrity failed. Preserve the finding and downgrade confidence."
                    )
                if _families(event) != "distinct":
                    lines.append(
                        "Independent model family unconfirmed. Treat positive judgments as provisional."
                    )
                if not event.get("inputs_bound"):
                    lines.append("Provisional only. Audit input hashes unavailable.")
                lines.append(
                    "Compare with the original contract. Report integrity, independence and remaining gaps separately."
                )
            else:
                lines.append(f"Sources · {_source_summary(event)}")
                lines.extend(_study_summary(run) for run in event["runs"])
                if event["limits"]:
                    lines.append("Limits · " + ", ".join(event["limits"]))
                if "synthetic" in event["limits"]:
                    lines.append(
                        "Synthetic fixture only. Exclude from research conclusions."
                    )
                    continue
                if "synthetic_unknown" in event["limits"]:
                    lines.append(
                        "Study provenance unknown. Recheck the report before research use."
                    )
                    continue
                lines.extend(lesson_context(root, event).splitlines())
                if event.get("test_rationale"):
                    lines.append(
                        "Recorded interpretation of a rechecked final · "
                        + event["test_rationale"]
                    )
                if any(flag.startswith("window=") for flag in event["limits"]):
                    lines.append(
                        "The learning window is unresolved. Keep longer-term predictions open."
                    )
                if len(event["sources"]) > 1:
                    lines.append(
                        "Compare the evidence across sources. Revisit the assumption that conflicts with the observations."
                    )
                lines.append(
                    f"Recorded revision · {event['scope']} · {event['before']} → {event['after']}"
                )
    return "\n".join(lines)


def _handle(args):
    root = args.project.expanduser().resolve()
    if (
        not _inside(root, "forge-plan.json").is_file()
        or not _inside(root, "research-wiki").is_dir()
    ):
        raise ValueError("Expected a Forge project with Research Wiki")
    kind = args.action
    if kind == "export":
        return _export(root, args)
    if kind == "list":
        for event in _events(root):
            if args.candidate is not None and event.get("track") != args.candidate:
                continue
            state = "current" if _current(root, event) else "changed"
            if "_superseded_by" in event:
                state = "superseded"
            print(
                event["id"],
                event["kind"],
                event["status"],
                state,
                *([event["track"]] if event.get("track") else []),
                *([_source_summary(event)] if event["kind"] == "learn" else []),
                *(
                    [f"claim={event['claim_id']}", event.get("relation", "")]
                    if event.get("claim_id")
                    else []
                ),
                *(
                    [f"by={event['_superseded_by']}"]
                    if "_superseded_by" in event
                    else []
                ),
            )
        return
    src = Sources(root)
    src.add("question.md")
    data = {
        "candidate": _candidate,
        "spark": _spark,
        "review": _review,
        "learn": _learn,
    }[kind](args, src)
    track = getattr(args, "candidate", None)
    if kind == "learn":
        track = _lesson_track(args, src, data)
    if track is not None:
        data.update(track=track, candidate_record=_bind(root, src, track))
    if kind == "learn":
        records = _events(root)
        data["workflow"] = _read(_inside(root, "forge-plan.json"))["workflow"]
        _lineage(src, data, records)
        if "relation" in data:
            _relate(src, data, records)
    _save(root, kind, data, src)


def register(commands):
    main = commands.add_parser(
        "evidence", help="Link local proposals, audits and lessons"
    )
    actions = main.add_subparsers(dest="action", required=True)
    for name, tip in (
        ("candidate", "Keep one distinguishable mechanism and its prediction in view"),
        (
            "spark",
            "Bind a native Idea Spark run to its candidate and retrieval evidence",
        ),
        ("review", "Read an ARIS research contract and optional integrity audit"),
        (
            "learn",
            "Record a scoped prediction change from one or several local results",
        ),
        ("list", "Check local evidence references for changed sources"),
        ("export", "Append one selected lesson to local EvoSkills memory"),
    ):
        cmd = actions.add_parser(name, help=tip)
        cmd.set_defaults(handler=_handle)
        cmd.add_argument("project", type=Path)
        if name in {"spark", "review", "learn", "list"}:
            cmd.add_argument("--candidate", help="A registered candidate name")
        if name == "candidate":
            cmd.add_argument("name")
            for key in ("operation", "assumption", "prediction", "horizon"):
                cmd.add_argument("--" + key, required=True)
            cmd.add_argument(
                "--source",
                action="append",
                default=[],
                help="Project-relative supporting file, repeatable",
            )
        elif name == "spark":
            cmd.add_argument("run_dir", type=Path)
        elif name == "review":
            cmd.add_argument("--contract")
            cmd.add_argument("--audit")
        elif name == "learn":
            cmd.add_argument("--source", action="append", required=True)
            cmd.add_argument(
                "--synthetic",
                action="store_true",
                help="Mark the entire lesson as a fixture and keep it local",
            )
            cmd.add_argument(
                "--role",
                choices=("tested", "shared-control"),
                help="Use the study's original candidate or cite a shared control",
            )
            for key in ("scope", "before", "after"):
                cmd.add_argument("--" + key, required=True)
            cmd.add_argument("--reason", choices=REASONS, default="observation")
            cmd.add_argument(
                "--premise", help="Shared assumption behind a failed prediction"
            )
            cmd.add_argument(
                "--fix", help="Distinct change tested against that prediction"
            )
            cmd.add_argument(
                "--claim-id",
                help="Stable ID for one premise and prediction under the same scope",
            )
            cmd.add_argument(
                "--relation",
                choices=("supplement", "contradict", "supersede", "correct"),
                help="Relate this observation to earlier lessons with the same claim ID and scope",
            )
            cmd.add_argument(
                "--verify-run",
                type=Path,
                help="Recheck one imported native final against its original run",
            )
            cmd.add_argument(
                "--test-rationale",
                help="How the qualified final tested and missed the prediction",
            )
        elif name == "export":
            cmd.add_argument("id")
            cmd.add_argument("--memory-dir", type=Path, required=True)
            cmd.add_argument(
                "--store", choices=("experiment", "ideation"), default="experiment"
            )
