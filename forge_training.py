"""Matched validation curves and read-only Agentic Scientist campaign checks."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import itertools
import json
import math
import os
from pathlib import Path
import shlex
from statistics import mean, stdev
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
KINDS = ("architecture", "optimizer")
DEMO = ROOT / "training/demo.py"


def add_window_argument(parser):
    parser.add_argument(
        "--learning-window",
        nargs=2,
        type=int,
        metavar=("START", "END"),
        help="Predicted first and clearly visible differences, in update steps",
    )


def check_window(window):
    if window is not None and (
        not isinstance(window, list)
        or len(window) != 2
        or any(type(n) is not int or n < 1 for n in window)
        or window[0] >= window[1]
    ):
        raise ValueError(
            "Use two increasing positive steps or null for learning_window"
        )


def register(commands):
    train = commands.add_parser(
        "train",
        help="Plan paired trials, run an explicit job, or index native evidence",
    )
    train.set_defaults(handler=handle)
    actions = train.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init", help="Write a new study contract")
    add_window_argument(init)
    init.add_argument(
        "--kind", choices=KINDS, help="Defaults to the project's workflow"
    )
    init.add_argument("--candidate", help="Bind the study to a registered candidate")
    init.add_argument(
        "--demo",
        action="store_true",
        help="Include a CPU-only synthetic regression fixture",
    )
    plan = actions.add_parser("plan", help="Preview trial matrix and fingerprint")
    run = actions.add_parser(
        "run", help="Execute the trusted trainer locally for all trials or one index"
    )
    run.add_argument("--index", type=int)
    run.add_argument("--expect", help="Refuse a changed study or trainer")
    slurm = actions.add_parser(
        "slurm", help="Generate a Slurm job array without submitting"
    )
    report = actions.add_parser("report", help="Compare matched validation curves")
    prepare = actions.add_parser(
        "prepare-v3",
        help="Prepare a native task brief and optionally preview the v3 pipeline",
    )
    prepare.add_argument(
        "--cycles",
        type=int,
        required=True,
        help="Maximum idea cycles for the proposed search",
    )
    prepare.add_argument(
        "--preview", action="store_true", help="Run only the pinned agsci --dry-run"
    )
    prepare.add_argument(
        "--include-method",
        action="store_true",
        help="Embed the reviewed custom operation as text in the task brief",
    )
    native = actions.add_parser(
        "import-v3", help="Index an existing native Agentic Scientist run"
    )
    campaign = actions.add_parser(
        "campaign", help="Inspect progress and recovery options for one native v3 run"
    )
    campaign.add_argument(
        "--check-native",
        action="store_true",
        help="Check existing checkpoints or frozen inputs using the pinned runtime",
    )
    for cmd in (init, plan, run, slurm, report, prepare, native, campaign):
        cmd.add_argument("project", type=Path)
    for cmd in (native, campaign):
        cmd.add_argument("run_dir", type=Path)
    native.add_argument(
        "--verify-final",
        action="store_true",
        help="Verify existing sealed evidence with the pinned native runtime",
    )
    native.add_argument(
        "--expect-frozen",
        metavar="ID",
        help="Require --verify-final to match the inputs reviewed before evaluation",
    )
    for cmd in (plan, report, prepare, native, campaign):
        cmd.add_argument("--json", action="store_true")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def encode(data):
    return json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest_file(path):
    digest = sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def project_context(project):
    """Bind the study to its question and workflow while allowing unrelated edits."""
    plan = project / "forge-plan.json"
    return {
        "question_sha256": digest_file(project / "question.md"),
        "workflow": read(plan)["workflow"] if plan.is_file() else "legacy",
    }


def candidate_binding(data):
    keys = ("track", "candidate_record")
    if not any(key in data for key in keys):
        return {}
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in keys):
        raise ValueError("Provide both track and candidate_record for a bound study")
    return {key: data[key] for key in keys}


def implementation_binding(study):
    revision = study.get("source_revision", "")
    if str(revision).startswith("forge-byte-lm-v2:") and (
        not study.get("implementation_sha256")
        or revision != "forge-byte-lm-v2:" + study["implementation_sha256"]
    ):
        raise ValueError("Byte-LM revision differs from the configured implementation")
    if "implementation_sha256" in study:
        return {"implementation_sha256": study["implementation_sha256"]}
    return {}


def implementation_source(folder, study):
    if "implementation_sha256" not in study:
        return None
    path = folder / "candidate.py"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a frozen candidate.py")
    source = path.read_bytes()
    if not source or sha256(source).hexdigest() != study["implementation_sha256"]:
        raise ValueError("Candidate implementation changed. Configure a new study.")
    return source


def require_current(project, study):
    if study.get("project_context") != project_context(project):
        raise ValueError(
            "Study question or workflow changed or unbound. "
            "Inspect the historical report and create a new study before running."
        )
    if candidate_binding(study):
        from forge_evidence import candidate_record

        if candidate_record(project, study["track"]) != study["candidate_record"]:
            raise ValueError(
                "Candidate changed. Inspect the original study before running."
            )


def save(path, data):
    """Publish a complete file without exposing a partially written report."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encode(data) + b"\n")
    Path(f.name).replace(path)


def create(project, folder, kind, demo, learning_window=None, candidate=None):
    check_window(learning_window)
    if not kind:
        kind = read(project / "forge-plan.json")["workflow"]
    if kind not in KINDS:
        raise ValueError("Choose --kind architecture or --kind optimizer")
    variants = (
        ["linear", "cubic feature", "quadratic feature"]
        if kind == "architecture"
        else ["SGD", "SGD with local momentum norm", "momentum"]
    )
    study = {
        "kind": kind,
        "synthetic": demo,
        "project_context": project_context(project),
        "source_revision": "synthetic-v1" if demo else "",
        "variants": dict(
            zip(("baseline", "control", "candidate"), variants if demo else [""] * 3)
        ),
        "splits": {
            k: f"synthetic-{k}" if demo else ""
            for k in ("train", "validation", "holdout")
        },
        "metric": "mse" if demo else "validation_loss",
        "direction": "min",
        "seeds": [7, 19],
        "horizons": [8, 32, 128] if demo else [],
        "learning_window": learning_window or ([32, 128] if demo else None),
        "tuning": [{"lr": 0.01}, {"lr": 0.05}] if demo else [{}],
        "exposure_unit": "examples" if demo else "tokens",
        "compute_unit": "feature updates" if demo else "FLOP",
        "compute_tolerance": 0.0,
    }
    if candidate is not None:
        from forge_evidence import candidate_record

        study.update(
            track=candidate, candidate_record=candidate_record(project, candidate)
        )
    folder.mkdir(exist_ok=True)
    path = folder / "study.json"
    trainer = folder / "trainer.py"
    if demo and (trainer.exists() or trainer.is_symlink()):
        raise ValueError("Preserving existing training/trainer.py")
    with path.open("x", encoding="utf-8") as f:
        print(json.dumps(study, indent=2), file=f)
    if demo:
        with trainer.open("xb") as f:
            f.write(DEMO.read_bytes())
    print(f"Created {path}. Review the study and trainer before execution.")


def check(study):
    if not isinstance(study, dict):
        raise ValueError("Expected a JSON study object")
    candidate_binding(study)
    implementation_binding(study)
    if study["kind"] not in KINDS or study["direction"] not in ("min", "max"):
        raise ValueError("Invalid study kind or metric direction")
    if type(study["synthetic"]) is not bool:
        raise ValueError("synthetic must be a boolean")
    for field in ("metric", "source_revision", "exposure_unit", "compute_unit"):
        if not isinstance(study[field], str) or not study[field].strip():
            raise ValueError(f"Specify {field} in training/study.json")
    for key, required in (
        ("variants", {"baseline", "control", "candidate"}),
        ("splits", {"train", "validation", "holdout"}),
    ):
        mapping = study[key]
        if not isinstance(mapping, dict) or not required.issubset(mapping):
            raise ValueError(f"Missing required {key}")
        names = [v.strip() for v in mapping.values() if isinstance(v, str)]
        if "" in names or len(set(names)) != len(mapping):
            raise ValueError(f"Provide distinct non-empty {key}")
    for key in ("seeds", "horizons"):
        items = study[key]
        if (
            not isinstance(items, list)
            or not items
            or any(type(n) is not int or n < int(key == "horizons") for n in items)
            or len(set(items)) != len(items)
        ):
            raise ValueError(f"Check {key} in training/study.json")
    if sorted(study["horizons"]) != study["horizons"]:
        raise ValueError("List evaluation horizons in increasing order")
    check_window(study.get("learning_window"))
    tolerance = study["compute_tolerance"]
    if type(tolerance) not in (int, float) or not 0 <= tolerance < 1:
        raise ValueError(
            "Set compute_tolerance to a fraction between 0 and 1 (exclusive of 1)"
        )
    grid = study["tuning"]
    if (
        not isinstance(grid, list)
        or not grid
        or not all(isinstance(item, dict) for item in grid)
        or len(set(map(encode, grid))) != len(grid)
    ):
        raise ValueError("Use a shared grid of distinct tuning objects")


def matrix(study, study_id):
    for index, (tune, seed, variant) in enumerate(
        itertools.product(
            range(len(study["tuning"])), study["seeds"], sorted(study["variants"])
        )
    ):
        yield {
            "study_id": study_id,
            **candidate_binding(study),
            **implementation_binding(study),
            **(
                {"project_context": study["project_context"]}
                if "project_context" in study
                else {}
            ),
            "index": index,
            "kind": study["kind"],
            "synthetic": study["synthetic"],
            "source_revision": study["source_revision"],
            "variant": variant,
            "method": study["variants"][variant],
            "seed": seed,
            "tune": tune,
            "tuning": study["tuning"][tune],
            "train_split": study["splits"]["train"],
            "validation_split": study["splits"]["validation"],
            "horizons": study["horizons"],
            "metric": study["metric"],
            "compute_unit": study["compute_unit"],
            "exposure_unit": study["exposure_unit"],
        }


def curve(folder, trial):
    """Only the trainer's measured values count as observations."""
    rows = []
    with (folder / "metrics.jsonl").open(encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            if (
                not isinstance(row, dict)
                or row.get("split") != trial["validation_split"]
            ):
                raise ValueError("Expected only the declared validation split")
            for key in ("metric", "compute_unit", "exposure_unit"):
                if key in row and row[key] != trial.get(key):
                    raise ValueError(f"Measurement contradicts the study {key}")
            for key in ("step", "value", "compute", "exposure"):
                x = row.get(key)
                if type(x) not in (int, float) or not math.isfinite(x):
                    raise ValueError(f"Missing or non-finite measurement {key}")
                if key != "value" and x <= (rows[-1][key] if rows else 0):
                    raise ValueError(f"Expected increasing {key}")
            if type(row["step"]) is not int or row["step"] > trial["horizons"][-1]:
                raise ValueError("Unexpected update step or exceeded budget")
            if not isinstance(row.get("order"), str) or not row["order"].strip():
                raise ValueError("Provide a data-order identifier at each checkpoint")
            encode(row)
            rows.append(row)
    if not rows:
        raise ValueError("Empty learning curve")
    return rows


def run_trial(project, root, trial):
    require_current(project, trial)
    implementation_source(root, trial)
    folder = root / str(trial["index"])
    if folder.is_symlink():
        raise ValueError("Preserving linked trial directory")
    if folder.exists():
        if (folder / "receipt.json").exists() and read(folder / "receipt.json")[
            "status"
        ] == "finished":
            verified_curve(folder, trial)
            return
        raise ValueError(
            f"Preserving unfinished trial {folder}. Archive it before retrying."
        )
    folder.mkdir()
    request = folder / "request.json"
    save(request, trial)
    start = time.monotonic()
    receipt = {
        "status": "failed",
        "study_id": trial["study_id"],
        "synthetic": trial["synthetic"],
        "project_context": trial["project_context"],
        "index": trial["index"],
        **candidate_binding(trial),
        **implementation_binding(trial),
    }
    try:
        with (folder / "log.txt").open("xb") as log:
            proc = subprocess.run(
                [sys.executable, str(root / "trainer.py"), str(request)],
                cwd=project,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        receipt["exit_code"] = proc.returncode
        if proc.returncode:
            raise ValueError(f"Trainer failed. Check {folder / 'log.txt'}")
        rows = curve(folder, trial)
        if read(request) != trial:
            raise ValueError("Trainer changed trial request")
        receipt.update(status="finished", curve_sha256=sha256(encode(rows)).hexdigest())
    finally:
        receipt["elapsed_seconds"] = time.monotonic() - start
        save(folder / "receipt.json", receipt)


def verified_curve(folder, trial):
    receipt = read(folder / "receipt.json")
    if "project_context" in trial and (
        receipt.get("synthetic") is not trial["synthetic"]
        or receipt.get("project_context") != trial["project_context"]
        or candidate_binding(receipt) != candidate_binding(trial)
        or implementation_binding(receipt) != implementation_binding(trial)
    ):
        raise ValueError(f"Trial provenance changed in {folder}")
    if receipt["status"] != "finished":
        return receipt, []
    if type(receipt.get("exit_code")) is not int or receipt["exit_code"] != 0:
        raise ValueError(f"Finished trial has no successful exit code in {folder}")
    rows = curve(folder, trial)
    if (
        read(folder / "request.json") != trial
        or receipt["study_id"] != trial["study_id"]
        or receipt["index"] != trial["index"]
        or receipt["curve_sha256"] != sha256(encode(rows)).hexdigest()
    ):
        raise ValueError(f"Trial data changed in {folder}")
    return receipt, rows


def matched(group, tolerance):
    compute = [r["compute"] for r in group]
    return len({(r["order"], r["exposure"]) for r in group}) == 1 and max(
        compute
    ) <= min(compute) * (1 + tolerance)


def window_coverage(study, steps):
    """Check the two predicted checkpoints without interpolating between them."""
    window = study.get("learning_window")
    limits = []
    if window is None:
        status = "undeclared"
    else:
        if window[0] not in steps:
            limits.append("missing_start")
        if window[1] not in steps:
            limits.append("missing_end")
        status = "uncovered" if limits else "covered"
    if len(steps) < 2:
        limits.append("single_horizon" if steps else "no_horizons")
    if len(study["seeds"]) == 1:
        limits.append("single_seed")
        if status == "covered":
            status = "limited"
    return {"status": status, "limits": limits, "seed_count": len(study["seeds"])}


def window_summary(study, coverage):
    window = study.get("learning_window")
    label = f" at steps {window[0]} and {window[1]}" if window else ""
    parts = [f"Learning window{label}", coverage["status"]]
    return " · ".join(parts + [key.replace("_", " ") for key in coverage["limits"]])


def compare(study, measured, tune, step):
    values = {
        seed: {v: measured[tune, seed, step, v]["value"] for v in study["variants"]}
        for seed in study["seeds"]
    }
    means = {v: mean(row[v] for row in values.values()) for v in study["variants"]}
    paired = [
        {
            "seed": seed,
            "candidate_minus_baseline": row["candidate"] - row["baseline"],
            "candidate_minus_control": row["candidate"] - row["control"],
        }
        for seed, row in values.items()
    ]
    return {
        "step": step,
        "tune": tune,
        "means": means,
        "candidate_minus_baseline": means["candidate"] - means["baseline"],
        "candidate_minus_control": means["candidate"] - means["control"],
        "paired_deltas": paired,
        "paired_sd": {
            key: stdev(row[key] for row in paired) if len(paired) > 1 else None
            for key in ("candidate_minus_baseline", "candidate_minus_control")
        },
    }


def report(root, study, trials):
    evidence = []
    measured = {}
    status = "complete"
    for t in trials:
        folder = root / str(t["index"])
        receipt, rows = (
            verified_curve(folder, t)
            if (folder / "receipt.json").exists()
            else ({"status": "missing"}, [])
        )
        evidence.append(
            {
                "index": t["index"],
                "variant": t["variant"],
                "seed": t["seed"],
                "tune": t["tune"],
                "receipt": receipt,
                "curve": rows,
            }
        )
        if not rows:
            status = "incomplete"
        for row in rows:
            measured[t["tune"], t["seed"], row["step"], t["variant"]] = row

    comparisons = []
    mismatch = []
    across_tuning = []
    for horizon in study["horizons"]:
        # Complete grid only. Never select on just the fast trials.
        rows = [
            measured.get((t["tune"], t["seed"], horizon, t["variant"])) for t in trials
        ]
        if None in rows:
            if status == "complete":
                status = (
                    "undertrained"
                    if any(e["curve"][-1]["step"] < horizon for e in evidence)
                    else "incomplete"
                )
            break
        for seed in study["seeds"]:
            grid = []
            for tune in range(len(study["tuning"])):
                group = [measured[tune, seed, horizon, v] for v in study["variants"]]
                if not matched(group, study["compute_tolerance"]):
                    mismatch.append({"tune": tune, "seed": seed, "step": horizon})
                grid.extend(group)
            # Each tuning slot can be fair in isolation while the winners of
            # different slots received unequal budgets or different examples.
            if not mismatch and not matched(grid, study["compute_tolerance"]):
                across_tuning.append(
                    {"scope": "across_tuning", "seed": seed, "step": horizon}
                )
        if mismatch:
            status = "unmatched"
            break
        for tune in range(len(study["tuning"])):
            comparisons.append(compare(study, measured, tune, horizon))
    choices = {}
    if across_tuning and status == "complete":
        status = "unmatched"
    if status == "complete":
        best = min if study["direction"] == "min" else max
        last = comparisons[-len(study["tuning"]) :]
        for name in study["variants"]:
            row = best(last, key=lambda item: item["means"][name])
            choices[name] = {"tune": row["tune"], "validation_mean": row["means"][name]}
    matched_steps = sorted(
        {row["step"] for row in comparisons} - {row["step"] for row in across_tuning}
    )
    coverage = window_coverage(study, matched_steps)
    scope = (
        "Validation only. Longer training and independent holdout results remain unknown. "
        f"{window_summary(study, coverage)}. "
        "Coverage alone cannot establish an effect. Check paired differences and precision."
    )
    if across_tuning:
        scope += " Tuning slots differ in data order, exposure or compute. Compare only within a slot."
    if study["synthetic"]:
        scope = "Synthetic interface test. " + scope
    return {
        "study_id": root.name,
        **candidate_binding(study),
        **implementation_binding(study),
        "kind": study["kind"],
        "source_revision": study["source_revision"],
        "project_context": study.get("project_context"),
        "variants": study["variants"],
        "horizons": study["horizons"],
        "learning_window": study.get("learning_window"),
        "window_coverage": {**coverage, "matched_steps": matched_steps},
        "compute_unit": study["compute_unit"],
        "exposure_unit": study["exposure_unit"],
        "compute_tolerance": study["compute_tolerance"],
        "status": status,
        "synthetic": study["synthetic"],
        "scope": scope,
        "splits": study["splits"],
        "metric": study["metric"],
        "direction": study["direction"],
        "tuning": study["tuning"],
        "comparisons": comparisons,
        "development_choices": choices,
        "unmatched": mismatch + across_tuning,
        "trials": evidence,
        "final_evaluation": "unmeasured",
    }


def native_runtime():
    """Use the same pinned checkout for task previews and artifact verification."""
    from build import PINS
    from forge_availability import source_dir

    home = Path(
        os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins")
    ).expanduser()
    checkout = source_dir(home, "agsci", PINS).resolve()
    rev = PINS["agsci"]["commit"]
    if (
        not (checkout / ".git").is_dir()
        or not (checkout / ".venv/bin/python").is_file()
    ):
        raise ValueError(
            "Install the pinned Agentic Scientist v3 runtime before native checks"
        )
    head = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != rev or subprocess.check_output(
        [
            "git",
            "--no-optional-locks",
            "-C",
            str(checkout),
            "status",
            "--porcelain",
            "--untracked-files=no",
        ]
    ):
        raise ValueError(
            "Need a clean pinned Agentic Scientist v3 checkout for verification"
        )
    return checkout, rev


def native_check(run, *, final_dir=None):
    """Run the pinned validator in isolation, with only its trusted checkout on the import path."""
    checkout, rev = native_runtime()
    search = final_dir is None
    result = subprocess.run(
        [
            str(checkout / ".venv/bin/python"),
            "-I",
            "-B",
            str(ROOT / "training/verify_v3.py"),
            str(run),
            *(["--check-search"] if search else ["--final-dir", str(final_dir)]),
        ],
        cwd=checkout,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        stage = "search check" if search else "final verification"
        raise ValueError(f"Native {stage} failed. {result.stderr.strip()[-400:]}")
    return dict(json.loads(result.stdout), validator_revision=rev)


def local_artifact(path, directory=False):
    """Refuse redirected, partial or non-regular paths before inspecting data."""
    if path.is_symlink() or (
        path.exists() and not (path.is_dir() if directory else path.is_file())
    ):
        raise ValueError(f"Expected run-local evidence at {path}")
    return path.exists()


FINAL_FILES = ("invocation.json", "final_manifest.json")


def final_directories(run):
    """Pinned v3 omits paths.final_evaluation_dir from its pipeline journal."""
    default = run / "final_evaluation"
    local_artifact(default, directory=True)
    # Never search task resources, generated programs or other stage outputs
    # for a substitute final. Do not follow links or descend into sealed results.
    stages = {
        "task",
        "investigation",
        "downstream",
        "task_drafting",
        "ablations",
        "posthoc",
        "paper",
        "revision",
        ".git",
    }

    def raise_error(error):
        raise error

    occupied_default = False
    found_under_default = False
    for root, dirs, files in os.walk(run, onerror=raise_error):
        folder = Path(root)
        if folder == run:
            dirs[:] = [name for name in dirs if name not in stages]
            continue
        if folder == default:
            occupied_default = bool(files or dirs)
            dirs[:] = [name for name in dirs if name != "results"]
        if (
            "pipeline_events.jsonl" in files
            or ".investigation_completion.json" in files
        ):
            # A nested campaign has its own search and final.
            dirs.clear()
            continue
        if any(name in files or name in dirs for name in FINAL_FILES):
            if folder.is_relative_to(default):
                found_under_default = True
            yield folder
            dirs[:] = [name for name in dirs if name != "results"]
    if occupied_default and not found_under_default:
        yield default


@dataclass(frozen=True)
class RunEvidence:
    paths: dict
    finals: tuple
    conflict: str

    @property
    def manifest(self):
        return any(Path(name).name == "final_manifest.json" for name in self.paths)

    @property
    def invocation(self):
        return any(Path(name).name == "invocation.json" for name in self.paths)


def final_conflict(finals, events, hashes):
    if len(finals) > 1:
        return "Multiple possible native final directories."
    if not events:
        return ""
    if not finals:
        return "The journal records a final attempt without run-local files."
    complete = [e for e in events if e.get("status") == "completed"]
    if not complete:
        if any(e.get("status") in ("failed", "degraded") for e in events) and any(
            Path(name).name == "final_manifest.json" for name in hashes
        ):
            return "A failed final phase has a retained manifest."
        return ""
    if not set(FINAL_FILES).issubset(Path(name).name for name in hashes):
        return "The journal reports a completed final without both run-local files."
    outcomes = [e["outcome"] for e in complete if e.get("outcome")]
    if outcomes:
        path = finals[0] / "final_manifest.json"
        try:
            # Match the pinned verifier's limit before decoding an unverified file.
            manifest = read(path) if path.stat().st_size <= 1024 * 1024 else None
        except ValueError:
            manifest = None
        if not isinstance(manifest, dict):
            return "The journal reports a final outcome with an unreadable manifest."
        outcome = manifest.get("outcome")
        if manifest.get("schema_version") == 1 and manifest.get("correct") is True:
            outcome = "qualified"
        if any(value != outcome for value in outcomes):
            return "The final outcome differs between the journal and manifest."
    return ""


def inspect_run(run, partial):
    """Share one run-local snapshot between campaign checks and both import modes."""
    for name in ("task", "investigation", "downstream"):
        local_artifact(run / name, directory=True)
    pipeline, final_events = pipeline_progress(run, partial)
    finals = tuple(sorted(final_directories(run)))
    files = [
        run / name
        for name in (
            "task/task.md",
            "task/task_contract.json",
            ".investigation_completion.json",
            "investigation/best_program_manifest.json",
            "investigation/attempts_history.jsonl",
            ".downstream_selection.json",
        )
    ]
    files.extend(folder / name for folder in finals for name in FINAL_FILES)
    hashes = {
        str(p.relative_to(run)): digest_file(p) for p in files if local_artifact(p)
    }
    conflict = final_conflict(finals, final_events, hashes)
    if conflict:
        conflict += " Preserve the run and inspect paths.final_evaluation_dir and the native logs before reuse."
    return pipeline, RunEvidence(hashes, finals, conflict)


def import_v3(run, verify, *, evidence=None):
    """Index native evidence. Validation of sealed outcomes stays with agsci."""
    if evidence is None:
        _, evidence = inspect_run(run, [])
    if evidence.conflict and verify:
        raise ValueError(evidence.conflict)
    investigation = run / "investigation"
    task = run / "task/task.md"
    if not task.is_file() or not task.stat().st_size:
        raise ValueError("Expected a native run-local task snapshot")
    receipt = read(run / ".investigation_completion.json")
    best = read(investigation / "best_program_manifest.json")
    if (
        not isinstance(best, dict)
        or not isinstance(receipt, dict)
        or type(receipt.get("schema_version")) is not int
        or receipt.get("schema_version") != 1
        or receipt.get("status") != "completed"
        or receipt.get("outcome") not in ("winner", "completed_no_winner")
        or receipt.get("manifest_sha256") != sha256(encode(best)).hexdigest()
    ):
        raise ValueError("Investigation receipt missing, incomplete or stale")
    index = {
        "backend": "agsci",
        "run_id": run.name,
        "source": str(run),
        "status": "imported",
        "scope": "Native index only. Recheck qualification and evidence with agsci before use.",
        "reported_search_outcome": receipt["outcome"],
        "final_evaluation": "unverified" if evidence.manifest else "unmeasured",
        "paths": evidence.paths,
    }
    if evidence.conflict:
        index.update(final_evaluation="conflict", final_conflict=evidence.conflict)
    elif evidence.finals:
        final = evidence.finals[0]
        if final != run / "final_evaluation":
            index["final_dir"] = str(final.relative_to(run))
        if not evidence.manifest:
            index["final_evaluation"] = "incomplete"
    if verify:
        if not evidence.manifest:
            raise ValueError("No final manifest to verify")
        index.update(native_check(run, final_dir=evidence.finals[0]))
        if inspect_run(run, [])[1] != evidence:
            raise ValueError("Run evidence changed during verification")
        index["scope"] = (
            "Native manifest, task, frozen program and sealed results verified. Qualification follows the native contract."
        )
    return index


def journal(path, partial):
    """Read complete rows only. A writer can still be appending the last row."""
    if not local_artifact(path):
        return
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            try:
                item = json.loads(line)
            except ValueError:
                if not line.endswith(b"\n"):
                    partial.append(str(path))
                    break
                raise ValueError(f"Invalid journal row {number} in {path}") from None
            if not isinstance(item, dict):
                raise ValueError(f"Expected an object at {path} row {number}")
            yield item


def pipeline_progress(run, partial):
    """Keep final attempts across restarts, even when showing the latest session."""
    final_events = []
    pipeline = {"sessions": 0, "status": "unknown", "phases": {}}
    for item in journal(run / "pipeline_events.jsonl", partial):
        event, fields = item.get("event"), item.get("fields", {})
        if not isinstance(fields, dict):
            raise ValueError("Invalid pipeline event fields")
        if event == "pipeline_start":
            pipeline.update(
                sessions=pipeline["sessions"] + 1,
                status="open",
                phases={},
                cycle_budget=fields.get("execution.max_idea_cycles"),
            )
        elif event == "pipeline_end":
            pipeline["status"] = fields.get("status") or "ended"
        elif event in ("phase_start", "phase_end") and fields.get("phase_name"):
            pipeline["phases"][fields["phase_name"]] = (
                "started" if event == "phase_start" else fields.get("status")
            )

            if (
                fields["phase_name"] == "final_evaluation"
                and fields.get("status") != "skipped"
            ):
                final_events.append(fields)
    return pipeline, final_events


def campaign_workers(run, partial):
    investigation = run / "investigation"
    folders = [investigation]
    for worker in sorted(investigation.glob("worker_*")):
        if local_artifact(worker, directory=True):
            folders.append(worker)
            folders.extend(sorted(worker.glob("round_*")))
    workers = []
    for folder in folders:
        if not local_artifact(folder, directory=True):
            continue
        state_file = folder / "outer_state.json"
        history = folder / "attempts_history.jsonl"
        if not local_artifact(state_file) and not local_artifact(history):
            continue
        state = read(state_file) if state_file.is_file() else {}
        if not isinstance(state, dict):
            raise ValueError(f"Invalid checkpoint at {state_file}")
        attempts = Counter(
            str(item.get("attempt_status", "unknown"))
            for item in journal(history, partial)
        )
        score = state.get("best_combined_score")
        if type(score) not in (float, int) or not math.isfinite(score):
            score = None
        workers.append(
            {
                "dir": str(folder.relative_to(investigation)),
                "cycle": state.get("current_cycle"),
                "failure_streak": state.get("failure_streak"),
                "best_search_score": score,
                "best_correct": state.get("best_correct")
                if type(state.get("best_correct")) is bool
                else None,
                "attempts": dict(attempts),
            }
        )
    return workers


def prior_finals(project, run, current):
    """Warn on indexed prior exposure without exposing scores in the report."""
    folder = project / "training/imports"
    if not local_artifact(folder, directory=True):
        return []
    digest = current.get("task/task_contract.json")
    prior = []
    for path in sorted(folder.glob("*.json")):
        local_artifact(path)
        index = read(path)
        if not isinstance(index, dict) or index.get("backend") != "agsci":
            continue
        paths = index["paths"]
        if not isinstance(paths, dict):
            raise ValueError(f"Invalid native index at {path}")
        same_run = index["source"] == str(run)
        if not same_run and (
            not digest or paths.get("task/task_contract.json") != digest
        ):
            continue
        # Compare only to the current safe snapshot, never open paths from an index.
        if index.get("final_conflict") or any(
            Path(name).name in FINAL_FILES
            and (not same_run or current.get(name) != value)
            for name, value in paths.items()
        ):
            prior.append(path.name)
    return prior


def frozen_id(context, index):
    """Bind the pre-final decision to native input hashes and the search record."""
    payload = {
        "project_context": context,
        "source": index["source"],
        "reported_search_outcome": index["reported_search_outcome"],
        "validator_revision": index["validator_revision"],
        "task_tree_sha256": index["task_tree_sha256"],
        "program_tree_sha256": index["program_tree_sha256"],
        "paths": {
            k: v for k, v in index["paths"].items() if Path(k).name not in FINAL_FILES
        },
    }
    return sha256(encode(payload)).hexdigest()


def import_path(project, index):
    return (
        project
        / "training/imports"
        / (sha256(encode(index)).hexdigest()[:16] + ".json")
    )


def campaign(project, run, check_native=False):
    """Read one exact run. A next action is advice, never an execution request."""
    if not run.is_dir() or not any(
        (run / p).exists()
        for p in ("task", "investigation", "pipeline_events.jsonl", "final_evaluation")
    ):
        raise ValueError("Choose an exact native run directory")
    partial = []
    pipeline, evidence = inspect_run(run, partial)
    workers = campaign_workers(run, partial)
    receipt = run / ".investigation_completion.json"
    manifest = evidence.manifest
    invocation = evidence.invocation
    occupied = bool(evidence.finals)
    prior = prior_finals(project, run, evidence.paths)
    data = {
        "run_dir": str(run),
        "pipeline": pipeline,
        "workers": workers,
        "partial_journals": partial,
        "prior_final_indexes": prior,
        "reported_search_outcome": None,
        "selection": "unchecked",
        "final_evaluation": "unverified"
        if manifest
        else "incomplete"
        if occupied
        else "unmeasured",
        "invocation_present": invocation,
        "final_directories": [str(p.relative_to(run)) for p in evidence.finals],
    }

    def action(name, guidance):
        return dict(data, next_action=name, guidance=guidance)

    if evidence.conflict:
        data.update(final_evaluation="conflict", final_conflict=evidence.conflict)
        return action("inspect_final", evidence.conflict)
    if occupied and not (manifest and invocation):
        return action(
            "inspect_final",
            "Preserve final artifacts. Check the job and logs. Never retry a retained invocation in this run.",
        )
    if receipt.is_file():
        index = import_v3(run, verify=check_native and manifest, evidence=evidence)
        data["reported_search_outcome"] = index["reported_search_outcome"]
        if manifest and check_native:
            for key in (
                "final_evaluation",
                "validator_revision",
                "task_tree_sha256",
                "program_tree_sha256",
            ):
                data[key] = index[key]
            for key in ("evaluation_evidence", "compute_usage"):
                if key in index:
                    data[key] = index[key]
            data["selection"] = "frozen"
            if index["reported_search_outcome"] == "completed_no_winner":
                data["fallback"] = read(run / ".downstream_selection.json")[
                    "selection_kind"
                ]
        elif check_native:
            data.update(native_check(run))
            if inspect_run(run, [])[1] != evidence:
                raise ValueError("Run evidence changed during selection checks")
        if data["selection"] == "frozen" and "task_tree_sha256" in data:
            context = project_context(project)
            data["frozen_id"] = frozen_id(context, {**index, **data})
            if manifest:
                index["project_context"] = context
                path = import_path(project, index)
                if local_artifact(path) and read(path) == index:
                    data["verified_index"] = str(path.relative_to(project))
    elif occupied or (run / ".downstream_selection.json").exists():
        return action(
            "inspect_receipt",
            "Downstream evidence lacks a completion receipt. Preserve the run and inspect native logs.",
        )
    if prior:
        return action(
            "review_reuse",
            "A prior import records a different final or invocation for this run or identical contract. Check holdout exposure before further decisions.",
        )
    if manifest:
        if "verified_index" in data:
            return action(
                "review_outcome",
                "Review the verified task outcome against the original prediction. Keep final metrics out of search.",
            )
        if check_native:
            return action(
                "index_final",
                "Use train import-v3 with --verify-final to retain the native outcome. Interpret the scientific claim separately.",
            )
        return action(
            "verify_final",
            "Verify the existing artifacts with train import-v3 --verify-final. Keep the evaluator stopped.",
        )
    if check_native and not receipt.is_file() and workers:
        data.update(native_check(run))
    if partial or pipeline["status"] == "open":
        return action(
            "monitor",
            "Check the live job and latest native journal before considering recovery. An open journal cannot prove liveness.",
        )
    if not (run / "task/task.md").is_file():
        return action(
            "check_task",
            "Inspect task drafting and baseline validation with setup-task.",
        )
    if not receipt.is_file():
        if not workers:
            return action(
                "inspect_search",
                "Check baseline validation and investigation logs. No checkpoint was observed.",
            )
        if not check_native:
            return action(
                "check_checkpoint",
                "Check the original job, failure and checkpoint with --check-native before considering recovery.",
            )
        if data["checkpoint_errors"]:
            return action(
                "inspect_search",
                "No usable native checkpoint. Inspect the original failure and preserve this run.",
            )
        return action(
            "review_resume",
            "Confirm the job stopped and fix the failure. Review the native resume hint, original workers, pruning and budget before an authorized restart.",
        )
    if not check_native:
        return action(
            "check_selection",
            "Check the completion receipt, frozen inputs and any fallback with --check-native.",
        )
    if data["selection"] != "frozen":
        return action(
            "review_no_winner",
            "No winner. Review the native fallback policy before any downstream phase. A preview cannot serve as a frozen program.",
        )
    if "task_tree_sha256" not in data:
        return action(
            "review_contract",
            "No sealed task contract. Keep search evidence separate and review the task setup.",
        )
    return action(
        "review_final",
        "Review ablations, promotion criteria, independent data and container isolation before any authorized native final_evaluation.",
    )


def handle(args):
    project = args.project.expanduser().resolve()
    if not (project / "question.md").is_file() or not (project / "handoffs").is_dir():
        raise ValueError("Choose a Forge project")
    folder = project / "training"
    if folder.is_symlink():
        raise ValueError("Preserving linked training directory")
    if args.action == "init":
        return create(
            project, folder, args.kind, args.demo, args.learning_window, args.candidate
        )
    if args.action == "campaign":
        data = campaign(project, args.run_dir.expanduser().resolve(), args.check_native)
        if args.json:
            print(json.dumps(data, allow_nan=False))
        else:
            pipe = data["pipeline"]
            print(f"Session {pipe['sessions']} · {pipe['status']} · {pipe['phases']}")
            for row in data["workers"]:
                print(
                    f"{row['dir']} · cycle {row['cycle']} · attempts {row['attempts']} · failure streak {row['failure_streak']}"
                    f" · best search score {row['best_search_score']} (correct={row['best_correct']})"
                )
            print(
                f"Search {data['reported_search_outcome'] or 'unconfirmed'} · selection {data['selection']} · final {data['final_evaluation']}"
            )
            if data["final_directories"]:
                print("Final directories · " + ", ".join(data["final_directories"]))
            if "frozen_id" in data:
                print(f"Frozen ID · {data['frozen_id']}")
            if "fallback" in data:
                print(f"Fallback · {data['fallback']}")
            if "verified_index" in data:
                print(f"Verified index · {data['verified_index']}")
            if "evaluation_evidence" in data:
                episodes = data["evaluation_evidence"]
                print(
                    f"Episode evidence · {episodes['status']} · count {episodes.get('episode_count', 'unknown')}"
                )
            if "compute_usage" in data:
                usage = data["compute_usage"]
                print(
                    f"Final usage · {usage['elapsed_seconds']}s · RPC calls {usage['rpc_calls']}"
                )
            print(f"{data['next_action']} · {data['guidance']}")
        return
    if args.action == "import-v3":
        if args.expect_frozen is not None and not args.verify_final:
            raise ValueError("--expect-frozen requires --verify-final")
        result = import_v3(args.run_dir.expanduser().resolve(), args.verify_final)
        result["project_context"] = project_context(project)
        if args.expect_frozen is not None and args.expect_frozen != frozen_id(
            result["project_context"], result
        ):
            raise ValueError(
                "Frozen inputs changed since review. Preserve the original run and check the selection."
            )
        output = import_path(project, result)
        if output.parent.is_symlink():
            raise ValueError("Preserving linked imports directory")
        output.parent.mkdir(parents=True, exist_ok=True)
        save(output, result)
        print(
            json.dumps(result) if args.json else f"Indexed native evidence at {output}"
        )
        if not args.json and result.get("final_conflict"):
            print("Final conflict · " + result["final_conflict"])
        return

    if (folder / "study.json").is_symlink():
        raise ValueError("Supply a local training/study.json")
    study = read(folder / "study.json")
    check(study)
    if args.action != "report":
        require_current(project, study)
    if (folder / "trainer.py").is_symlink():
        raise ValueError("Supply a local training/trainer.py")
    trainer = (folder / "trainer.py").read_bytes()
    method = implementation_source(folder, study)
    if trainer == DEMO.read_bytes() and not study["synthetic"]:
        raise ValueError("Synthetic trainer requires synthetic=true")
    study_id = sha256(encode(study) + trainer).hexdigest()[:16]
    if args.action == "prepare-v3":
        from training.prepare_v3 import prepare

        data = prepare(project, study, study_id, trainer, method, args)
        if args.json:
            print(json.dumps(data, allow_nan=False))
        else:
            print(f"Native draft · {data['task_dir']}/task.md")
            print("Preview · " + shlex.join(data["preview_command"]))
            if "native_preview" in data:
                print(data["native_preview"])
            print(
                "Review data, evaluator, baseline and compute before any search. No run started."
            )
        return
    root = folder / "runs" / study_id
    if root.parent.is_symlink() or root.is_symlink():
        raise ValueError("Preserving linked run directory")
    trials = list(matrix(study, study_id))
    if args.action == "plan":
        preview = window_coverage(study, study["horizons"])
        if args.json:
            plan = {
                "study_id": study_id,
                "study": study,
                "trials": trials,
                "planned_window_coverage": preview,
            }
            print(json.dumps(plan))
        else:
            print(f"{study_id} · {len(trials)} trials · horizons {study['horizons']}")
            print("Candidate · " + study["variants"]["candidate"])
            print("Planned · " + window_summary(study, preview))
            for t in trials:
                print(
                    f"{t['index']:4d} {t['variant']} · seed {t['seed']} · tuning {t['tune']}"
                )
        return
    if getattr(args, "expect", None) not in (None, study_id):
        raise ValueError("Study or trainer changed. Regenerate the plan.")
    if (
        args.action == "run"
        and args.index is not None
        and args.index not in range(len(trials))
    ):
        raise ValueError("Unknown trial index")
    if args.action == "report" and not root.is_dir():
        raise ValueError("No runs for the current study and trainer")
    if not root.exists():
        root.mkdir(parents=True)
        save(root / "study.json", study)
        if method is not None:
            with (root / "candidate.py").open("xb") as f:
                f.write(method)
        with (root / "trainer.py").open("xb") as f:
            f.write(trainer)
    if (
        (root / "trainer.py").is_symlink()
        or implementation_source(root, study) != method
        or read(root / "study.json") != study
        or (root / "trainer.py").read_bytes() != trainer
    ):
        raise ValueError("Changed study snapshot")
    if args.action == "report":
        data = report(root, study, trials)
        try:
            require_current(project, study)
        except (OSError, ValueError, KeyError):
            historical = True
            data["scope"] = (
                "Historical study. Could not confirm the original question, workflow or candidate. "
                + data["scope"]
            )
            data["historical_status"] = data["status"]
            data["status"] = "historical"
        else:
            historical = False
            revision = root / (
                "report-" + sha256(encode(data)).hexdigest()[:16] + ".json"
            )
            if not revision.exists():
                save(revision, data)
            save(root / "report.json", data)
        if args.json:
            print(json.dumps(data))
        else:
            print(f"{data['status']} · {data['scope']}")
            for row in data["comparisons"]:
                print(f"Step {row['step']} · tuning {row['tune']} · {row['means']}")
                for key, sd in row["paired_sd"].items():
                    pairs = ", ".join(
                        f"seed {d['seed']} {d[key]:+.5g}" for d in row["paired_deltas"]
                    )
                    spread = "unavailable" if sd is None else f"{sd:.5g}"
                    print(f"  {key.replace('_', ' ')} · {pairs} · paired SD {spread}")
            print(root if historical else root / "report.json")
        return

    if args.action == "slurm":
        script = root / "array.sh"
        argv = [
            sys.executable,
            str(ROOT / "forge.py"),
            "train",
            "run",
            str(project),
            "--expect",
            study_id,
            "--index",
        ]
        with script.open("x", encoding="utf-8") as f:
            print(
                "#!/bin/bash",
                f"#SBATCH --array=0-{len(trials) - 1}",
                "set -eu",
                "exec " + shlex.join(argv) + ' "$SLURM_ARRAY_TASK_ID"',
                sep="\n",
                file=f,
            )
        print(f"Generated {script}. No jobs submitted.")
        return
    for t in trials if args.index is None else [trials[args.index]]:
        run_trial(project, root, t)
    print(f"Trial records at {root}")
