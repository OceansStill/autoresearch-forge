"""Matched validation curves for architecture and optimizer studies."""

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
    native = actions.add_parser(
        "import-v3", help="Index an existing native Agentic Scientist run"
    )
    for cmd in (init, plan, run, slurm, report, native):
        cmd.add_argument("project", type=Path)
    native.add_argument("run_dir", type=Path)
    native.add_argument(
        "--verify-final",
        action="store_true",
        help="Verify existing sealed evidence with the pinned native runtime",
    )
    for cmd in (plan, report, native):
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


def require_current(project, study):
    if study.get("project_context") != project_context(project):
        raise ValueError(
            "Study question or workflow changed or unbound. "
            "Inspect the historical report and create a new study before running."
        )


def save(path, data):
    """Publish a complete file without exposing a partially written report."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(encode(data) + b"\n")
    Path(f.name).replace(path)


def create(project, folder, kind, demo, learning_window=None):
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


def verify_final(run):
    """Run the pinned validator in isolation, with only its trusted checkout on the import path."""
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
            "Install the pinned Agentic Scientist v3 runtime before final verification"
        )
    head = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != rev or subprocess.check_output(
        ["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"]
    ):
        raise ValueError(
            "Need a clean pinned Agentic Scientist v3 checkout for verification"
        )
    result = subprocess.run(
        [
            str(checkout / ".venv/bin/python"),
            "-I",
            "-B",
            str(ROOT / "training/verify_v3.py"),
            str(run),
        ],
        cwd=checkout,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(
            f"Native final verification failed. {result.stderr.strip()[-400:]}"
        )
    return dict(json.loads(result.stdout), validator_revision=rev)


def import_v3(run, verify):
    """Index native evidence. Validation of sealed outcomes stays with agsci."""
    investigation = run / "investigation"
    task = run / "task/task.md"
    if not task.is_file() or not task.stat().st_size:
        raise ValueError("Expected a native run-local task snapshot")
    receipt = read(run / ".investigation_completion.json")
    best = read(investigation / "best_program_manifest.json")
    if (
        not isinstance(best, dict)
        or receipt["schema_version"] != 1
        or receipt["status"] != "completed"
        or receipt["outcome"] not in ("winner", "completed_no_winner")
        or receipt["manifest_sha256"] != sha256(encode(best)).hexdigest()
    ):
        raise ValueError("Investigation receipt missing, incomplete or stale")
    final = run / "final_evaluation/final_manifest.json"
    paths = [
        task,
        run / ".investigation_completion.json",
        investigation / "best_program_manifest.json",
    ]
    optional = [
        run / "task/task_contract.json",
        investigation / "attempts_history.jsonl",
        run / ".downstream_selection.json",
        final,
        run / "final_evaluation/invocation.json",
    ]
    for path in optional:
        if path.is_file():
            paths.append(path)
    if any(
        path.is_symlink() or not path.resolve().is_relative_to(run) for path in paths
    ):
        raise ValueError("Expected run-local evidence")
    index = {
        "backend": "agsci",
        "run_id": run.name,
        "source": str(run),
        "status": "imported",
        "scope": "Native index only. Recheck qualification and evidence with agsci before use.",
        "reported_search_outcome": receipt["outcome"],
        "final_evaluation": "unverified" if final.is_file() else "unmeasured",
        "paths": {str(p.relative_to(run)): digest_file(p) for p in paths},
    }
    if verify:
        if not final.is_file():
            raise ValueError("No final manifest to verify")
        index.update(verify_final(run))
        index["scope"] = (
            "Native manifest, task, frozen program and sealed results verified. Qualification follows the native contract."
        )
    return index


def handle(args):
    project = args.project.expanduser().resolve()
    if not (project / "question.md").is_file() or not (project / "handoffs").is_dir():
        raise ValueError("Choose a Forge project")
    folder = project / "training"
    if folder.is_symlink():
        raise ValueError("Preserving linked training directory")
    if args.action == "init":
        return create(project, folder, args.kind, args.demo, args.learning_window)
    if args.action == "import-v3":
        result = import_v3(args.run_dir.expanduser().resolve(), args.verify_final)
        result["project_context"] = project_context(project)
        output = (
            folder / "imports" / (sha256(encode(result)).hexdigest()[:16] + ".json")
        )
        if output.parent.is_symlink():
            raise ValueError("Preserving linked imports directory")
        output.parent.mkdir(parents=True, exist_ok=True)
        save(output, result)
        print(
            json.dumps(result) if args.json else f"Indexed native evidence at {output}"
        )
        return

    study = read(folder / "study.json")
    check(study)
    if args.action != "report":
        require_current(project, study)
    if (folder / "trainer.py").is_symlink():
        raise ValueError("Supply a local training/trainer.py")
    trainer = (folder / "trainer.py").read_bytes()
    if trainer == DEMO.read_bytes() and not study["synthetic"]:
        raise ValueError("Synthetic trainer requires synthetic=true")
    study_id = sha256(encode(study) + trainer).hexdigest()[:16]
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
        with (root / "trainer.py").open("xb") as f:
            f.write(trainer)
    if (
        (root / "trainer.py").is_symlink()
        or read(root / "study.json") != study
        or (root / "trainer.py").read_bytes() != trainer
    ):
        raise ValueError("Changed study snapshot")
    if args.action == "report":
        data = report(root, study, trials)
        historical = study.get("project_context") != project_context(project)
        if historical:
            data["scope"] = (
                "Historical study for another or unbound question or workflow. "
                + data["scope"]
            )
            data["historical_status"] = data["status"]
            data["status"] = "historical"
        else:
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
