"""Project-aware readiness checks. Never run scripts from a project being inspected."""

from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from adapters.container_host import probe
from forge_evidence import candidate_step, review_context, review_summary
from forge_plan import STAGES
import forge_training
import forge_atlas


def fingerprint(path):
    if path.is_symlink() or not path.is_file():
        return None
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(131072), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _note_paths(project, key):
    yield key
    if key in {"handoffs/directions.md", "handoffs/evidence.md", "research-wiki/"}:
        return
    folders = project / "handoffs/candidates"
    if (
        folders.is_dir()
        and not folders.is_symlink()
        and not folders.parent.is_symlink()
    ):
        for branch in folders.iterdir():
            if not branch.is_symlink() and branch.is_dir():
                yield (branch / Path(key).name).relative_to(project).as_posix()


def snapshot_notes(project, plan, previous):
    """Keep earlier work. Mark inherited notes until the handoff is revised."""
    question = fingerprint(project / "question.md")
    plan["question_sha256"] = question
    old = previous or {}
    markers = dict(old.get("recheck", {}))
    changed = (
        old.get("workflow") != plan["workflow"]
        or old.get("question_sha256") != question
    )
    before, after = old.get("steps", []), plan["steps"]
    # Only the common prefix of an ordered plan has unchanged dependencies.
    # This also handles custom stage order and a removed step restored later.
    prefix = 0
    if not changed:
        for a, b in zip(before, after):
            if a != b:
                break
            prefix += 1
    for output in {s["output"] for s in before[prefix:] + after[prefix:]}:
        for key in _note_paths(project, output):
            value = fingerprint(project / key)
            if value:
                markers[key] = value
    if markers:
        plan["recheck"] = markers


def note_is_stale(project, plan, path):
    parts = Path(path).parts
    if len(parts) == 4 and parts[:2] == ("handoffs", "candidates"):
        if parts[2] == ".." or parts[3] not in {f"{s}.md" for s in STAGES}:
            return False
    elif path not in {f"handoffs/{s}.md" for s in STAGES} | {"question.md"}:
        return False
    if "question_sha256" in plan and plan["question_sha256"] != fingerprint(
        project / "question.md"
    ):
        return (project / path).is_file()
    marker = plan.get("recheck", {}).get(path)
    return bool(marker and marker == fingerprint(project / path))


# Phase-specific files verified against the pinned native skills. No campaign is
# started to satisfy an internal reference.
MATERIALS = {
    "review-paper": ("paper_review_packet.md",),
    "validate-paper": (
        "paper.tex",
        "references.bib",
        "claims_grounding.json",
        "paper_data.json",
    ),
    "write-paper": ("results_readme.md", "paper_data.json"),
    "write-paper-standalone": ("results_readme.md", "paper_data.json"),
    "generate-concept-figure": ("paper_strategy.json",),
    "draft-task": ("task.md",),
    "run-campaign": ("task.md",),
}
PAPER = {
    "review-paper",
    "validate-paper",
    "write-paper",
    "write-paper-standalone",
    "generate-concept-figure",
    "scientific-evidence",
    "retrieve-references",
}


def studio_check(home, full):
    """Use the same interpreter as the generated entrypoints, independent of cwd."""
    root = home / "envs/researchstudio-idea"
    python = root / "bin/python"
    if not python.is_file():
        python = Path(sys.executable)
    packages = ["requests", "openreview"]
    if full:
        packages += ["feedparser", "pymupdf", "fitz", "bs4"]
    check = """import importlib, json, sys
missing = []
for package in sys.argv[1:]:
    try:
        importlib.import_module(package)
    except Exception:
        missing.append(package)
print(json.dumps(missing))"""
    try:
        result = subprocess.run(
            [str(python), "-I", "-B", "-c", check, *packages],
            text=True,
            capture_output=True,
            timeout=25,
            check=True,
        )
        absent = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return "missing", "ResearchStudio interpreter or import check failed"
    if absent:
        return "missing", "Missing Python imports · " + ", ".join(
            absent
        ) + ". See the ResearchStudio INSTALL.md."
    details = "Python imports passed"
    if full:
        details += " including PDF and HTML readers"
    if not all(os.environ.get(k) for k in ("OPENREVIEW_USER", "OPENREVIEW_PASS")):
        details += ". Optional OpenReview login absent"
    return "present", details


def check_context(project, plan, selected, report, args):
    """Report readiness separately from file presence. Include actionable gaps."""
    home = Path(
        os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins")
    ).expanduser()
    workspace = args.context.expanduser() if args.context else project
    stages = [s for s in plan["steps"] if not args.stage or s["stage"] == args.stage]
    candidate = getattr(args, "candidate", None)
    if candidate:
        stages = [candidate_step(project, s, candidate) for s in stages]
    engine_check = cache(lambda: probe(home, args.image))
    packages = cache(lambda full: studio_check(home, full))

    @cache
    def atlas_state():
        try:
            info = forge_atlas.load().stats()
            return (
                None,
                f"Atlas {info['revision'][:12]} · {info['phenomena']} phenomena",
            )
        except (OSError, ValueError) as error:
            return "needs-input", str(error)

    def has(root, name):
        file = root / name
        return file.is_file() and file.stat().st_size > 0

    for row in report:
        key = row["id"]
        skill = selected[key]
        slug = key.split(":")[1]
        uses = [s for s in stages if any(x["id"] == key for x in s["skills"])]
        row["files"] = row["status"]
        notes = []

        def issue(state, message):
            if row["status"] == "present":
                row["status"] = state
            notes.append(message)

        for step in uses:
            stage = step["stage"]
            if skill.get("capabilities") and not set(STAGES[stage]).intersection(
                skill["capabilities"]
            ):
                issue(
                    "check-scope",
                    f"Check {stage} against this skill's declared capabilities",
                )
            stale = [
                p
                for p in [*step["inputs"], step["output"]]
                if note_is_stale(project, plan, p)
            ]
            if stale:
                issue(
                    "stale",
                    "Recheck after plan or question change · " + ", ".join(stale),
                )

        if skill["provider"] == "forge-atlas":
            state, detail = atlas_state()
            if state:
                issue(state, detail)
            else:
                notes.append(detail)
        if skill["provider"] == "researchstudio-idea" and slug in {
            "idea-spark",
            "scoop-check",
            "paper-search",
        }:
            state, message = packages(slug != "paper-search")
            issue(state, message)
        if skill["kind"] == "evo-native":
            if not args.evo_workspace or not args.evo_workspace.expanduser().is_dir():
                issue(
                    "needs-context",
                    "Supply --evo-workspace for the authorized native session",
                )
            else:
                notes.append(
                    "Evo workspace exists. Active session and skill loading unchecked"
                )
        if skill["provider"] == "agentic-scientist-v3":
            required = MATERIALS.get(slug, ())
            missing = [f for f in required if not has(workspace, f)]
            if missing:
                issue("needs-input", "Supply --context with " + ", ".join(missing))
            if (
                slug == "run-campaign"
                and not missing
                and not (
                    all(has(workspace, name) for name in ("evaluate.py", "capture.py"))
                    and (workspace / "program_0").is_dir()
                    and any((workspace / "program_0").iterdir())
                )
            ):
                issue(
                    "needs-input",
                    "Task scaffold incomplete. Confirm eligibility for the experimental brief-only mode",
                )
            if skill["kind"] == "v3-native":
                if not args.context or not workspace.is_dir():
                    issue(
                        "needs-context", "Supply --context for an existing native phase"
                    )
                if slug in PAPER and any(
                    s["stage"] not in {"writing", "decision"} for s in uses
                ):
                    issue("check-scope", "Paper phase required")
                notes.append("Native phase orchestration required")
            if slug == "run-campaign" or slug in PAPER:
                state, message = engine_check()
                issue(state, message)
        if key == "aris:run-experiment" and plan["workflow"] in {
            "architecture",
            "optimizer",
        }:
            folder = project / "training"
            if (folder / "study.json").is_file():
                try:
                    study = forge_training.read(folder / "study.json")
                    forge_training.check(study)
                    forge_training.require_current(project, study)
                except (OSError, ValueError, KeyError, TypeError):
                    issue(
                        "check-study",
                        "Study incomplete or out of date. Inspect train plan before execution",
                    )
                else:
                    if candidate and study.get("track") != candidate:
                        issue("check-study", "Study is not bound to this candidate")
                    if study["synthetic"]:
                        notes.append("Synthetic fixture only")
                    if study["kind"] != plan["workflow"]:
                        issue(
                            "check-scope",
                            "Study kind differs from the selected workflow",
                        )
                if (
                    not has(folder, "trainer.py")
                    or (folder / "trainer.py").is_symlink()
                ):
                    issue("needs-input", "Supply a trusted training/trainer.py")
            elif not has(
                project,
                f"handoffs/candidates/{args.candidate}/design.md"
                if getattr(args, "candidate", None)
                else "handoffs/design.md",
            ):
                issue(
                    "needs-input",
                    "Supply a training study or an existing experiment design",
                )
        if key == "aris:result-to-claim":
            review = review_context(project, candidate)
            if not review:
                issue(
                    "needs-input",
                    "Bind the original contract and audit with evidence review or refresh changed sources",
                )
            else:
                notes.append(review_summary(review))
                if review["status"] != "pass":
                    issue("check-audit", "Audit status · " + review["status"])
                if not review["inputs_bound"]:
                    issue("unverified", "Audit not linked to input hashes")
                if review["families"] != "distinct":
                    issue("unverified", "Review independence provisional")
                if "claim_impacts" in review and (
                    str(review["acceptance_status"]).casefold() != "accepted"
                    or not review["claim_impacts"]
                    or any(
                        c["id"] == "unknown" or c["impact"].casefold() != "supported"
                        for c in review["claim_impacts"]
                    )
                ):
                    issue(
                        "check-claims",
                        "Check acceptance and claim support in the audit",
                    )
        if notes:
            row["detail"] += ". " + ". ".join(dict.fromkeys(notes))
