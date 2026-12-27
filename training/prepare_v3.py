"""Prepare a study-bound task for native v3 task drafting. Never launch a search."""

from hashlib import sha256
import json
import subprocess

from forge_training import encode, native_runtime, read, window_coverage

PHASES = ["task_drafting", "investigation", "ablations"]


def brief(project, study, study_id, method):
    question = (project / "question.md").read_bytes()
    if sha256(question).hexdigest() != study["project_context"]["question_sha256"]:
        raise ValueError("Question changed while preparing the native task")
    # Deliberately omit split locations, trainer source, results and sealed data.
    requirements = {
        key: study[key]
        for key in (
            "kind",
            "synthetic",
            "variants",
            "direction",
            "metric",
            "seeds",
            "tuning",
            "horizons",
            "learning_window",
            "compute_unit",
            "exposure_unit",
            "compute_tolerance",
            "implementation_sha256",
            "track",
            "candidate_record",
        )
        if key in study
    }
    if "candidate_record" in study:
        from forge_evidence import LEDGER

        card = read(project / LEDGER / (study["candidate_record"] + ".json"))
        requirements["hypothesis"] = {
            key: card[key]
            for key in ("operation", "assumption", "prediction", "horizon")
        }
    score = "negative mean" if study["direction"] == "min" else "mean"
    edit = (
        "Change only the candidate architecture. Check causal prefix invariance for sequence models."
        if study["kind"] == "architecture"
        else "Change only the candidate optimizer. Check update norms and state across steps."
    )
    text = f"""# Goal

{question.decode("utf-8").strip().removeprefix("# Research question").strip()}

# Search and evaluation

{edit} Keep baseline, control, evaluator and data fixed. Use one candidate per attempt.
Pair all variants by seed, data order, exposure and tuning slot. Check the
declared relative work tolerance and report measured costs missing from any proxy.
Report each validation checkpoint and the signed paired differences from both references.

Maximize combined_score on development data. For each slot compute the {score}
of {study["metric"]} across all seeds at update {study["horizons"][-1]}. Use the
best slot score for each variant under equal tuning budgets. Reject incomplete,
nonfinite or unmatched comparisons. An early lead cannot establish a later
effect. If the planned horizons miss a predicted endpoint, keep that prediction open.

# Data and evidence

Use only approved training and development resources. Stop for missing real
resources or reference implementations. Keep sealed data and final evaluation
outside search. Require an independent final comparison for a scientific claim.
Synthetic studies exercise the software only.

# Matched study {study_id}

```json
{json.dumps(requirements, ensure_ascii=False, indent=2, sort_keys=True)}
```
"""
    if method is not None:
        text += (
            "\n# Starting candidate operation\n\n```python\n"
            + method.decode("utf-8")
            + "\n```\n"
        )
    return text.encode("utf-8")


def native_preview(command, cycles, run):
    checkout, revision = native_runtime()
    result = subprocess.run(
        [
            str(checkout / ".venv/bin/python"),
            "-I",
            "-B",
            "-m",
            "src.agsci.main",
            *command[1:],
        ],
        cwd=checkout,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode:
        raise ValueError(f"Native dry run failed. {result.stdout.strip()[-600:]}")
    events = [
        json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")
    ]
    starts = [e["fields"] for e in events if e.get("event") == "pipeline_start"]
    if (
        len(starts) != 1
        or starts[0].get("dry_run") is not True
        or starts[0].get("phases") != PHASES
        or starts[0].get("paths.results_dir") != str(run)
        or starts[0].get("execution.max_idea_cycles") != cycles
        or [
            e["fields"]["phase_name"] for e in events if e.get("event") == "phase_start"
        ]
        != PHASES
    ):
        raise ValueError(
            "Unexpected native preview. Check pinned runtime and task paths."
        )
    return dict(validator_revision=revision, native_preview=starts[0])


def prepare(project, study, study_id, trainer, method, args):
    from build import PINS

    if args.cycles < 1:
        raise ValueError("Choose a positive --cycles limit")
    if args.include_method and method is None:
        raise ValueError("--include-method requires a custom implementation")
    if "${" in str(project) or "\n" in str(project) or "\r" in str(project):
        raise ValueError("Native paths cannot contain interpolations or line breaks")
    content = brief(project, study, study_id, method if args.include_method else None)
    summary = dict(
        backend="agsci",
        status="draft",
        native_revision=PINS["agsci"]["commit"],
        study_id=study_id,
        project_context=study["project_context"],
        trainer_sha256=sha256(trainer).hexdigest(),
        task_sha256=sha256(content).hexdigest(),
        kind=study["kind"],
        synthetic=study["synthetic"],
        method_included=args.include_method,
        cycles=args.cycles,
        phases=PHASES,
        search_started=False,
        planned_window_coverage=window_coverage(study, study["horizons"]),
    )
    base = project / "training/v3"
    root = base / sha256(encode(summary)).hexdigest()[:16]
    task, run = root / "task", root / "run"
    if any(p.is_symlink() for p in (base, root, task, run)) or run.exists():
        raise ValueError(
            "Preserving linked or occupied native paths. Inspect the existing run first."
        )
    command = [
        "agsci",
        "run",
        "--dry-run",
        "task.dir=" + json.dumps(str(task), ensure_ascii=False),
        "paths.run_dir=" + json.dumps(str(run), ensure_ascii=False),
        "agent.name=codex",
        "execution.phases=" + ",".join(PHASES),
        f"investigation.execution.max_idea_cycles={args.cycles}",
        "logging.format=json",
    ]
    summary.update(task_dir=str(task), run_dir=str(run), preview_command=command)
    metadata, source = root / "handoff.json", task / "task.md"
    if root.exists():
        if (
            not task.is_dir()
            or set(task.iterdir()) != {source}
            or any(p.is_symlink() or not p.is_file() for p in (source, metadata))
            or source.read_bytes() != content
            or metadata.read_bytes() != encode(summary) + b"\n"
        ):
            raise ValueError("Preserving changed native task or handoff")
    else:
        task.mkdir(parents=True)
        with source.open("xb") as output:
            output.write(content)
        with metadata.open("xb") as output:
            output.write(encode(summary) + b"\n")
    if args.preview:
        summary.update(native_preview(command, args.cycles, run))
    return summary
