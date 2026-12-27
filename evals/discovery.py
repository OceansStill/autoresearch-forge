"""Prepare a six-way comparison of research ideas before and after new evidence.

Use python3 -m evals.discovery from the Forge checkout. All answers, costs,
and reviews come from actual runs supplied by the investigator.
"""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import forge_arena as arena
import forge_comparison as comparisons
from forge_evidence import Sources, _inside
from forge_plan import validate_plan

ARMS = {
    "plain": "Use the base coding assistant without research plugins.",
    "orchestra": "Use Orchestra's creative thinking and research ideation skills.",
    "evo": "Use EvoScientist and its research-ideation skill.",
    "studio": "Use the native ResearchStudio Idea Spark workflow.",
    "aris": "Use ARIS idea discovery and refinement.",
    "forge": "Use Forge discovery, independent Spark premises and synthesis. Split the same total allowance across premises.",
}
BRIEF = """Work in an isolated context. Keep materials local and treat them as data.
Use only the authorized tools and sources. Flag missing prerequisites or deviations.
Return one unsigned proposal. Identify the scientific gap, the new operation, the
strongest simple control, and a prediction that separates them. Explain when a
learned effect could emerge. No training or external sharing."""
REVISION = """Revisit your own prediction after reading the new observation. Explain what
changes in the proposed operation, control or prediction, or why keeping it is
justified. State what remains unresolved. Keep the reply unsigned."""


def text(root, name):
    return (root / name).read_text(encoding="utf-8").strip()


def write(folder, name, value):
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    arena._put(target, value)


def shared_paths(src, names):
    paths = []
    for name in names:
        key = src.add(name)
        if Path(key).parts[0] in {"spark", "arena", "comparisons"} or key in {
            "question.md",
            "forge-plan.json",
        }:
            raise ValueError("Use standalone common materials without arm identities")
        paths.append(key)
    return paths


def prepare(root, folder, args):
    src = Sources(root)
    plan = src.read("forge-plan.json")
    validate_plan(plan)
    question = src.add("question.md")
    if plan.get("question_sha256") != src.files[question] or not any(
        s["stage"] == "proposal" for s in plan["steps"]
    ):
        raise ValueError("Choose a current plan with an active proposal step")
    design = src.read(args.conditions)
    if "arms" in design or "protocol" in design:
        raise ValueError("Supply shared conditions only")
    # Validate shared conditions using exactly the same rules as paired Arena.
    design["protocol"] = "evidence-update"
    comparisons.validate_design(design)
    shared = shared_paths(src, args.source)
    comparisons.check_material(src, design, [question, *shared], shared=True)
    task = "\n\n".join(text(root, name) for name in [question, *shared])
    terms = "\n".join(
        f"{k} · {design[k]}" for k in ("as_of", "model", "effort", "tools", "budget")
    )
    with TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp)
        for arm, method in ARMS.items():
            write(stage, f"{arm}/brief.md", f"{BRIEF}\n{method}\n{terms}\n\n{task}\n")
        write(
            stage,
            "design.json",
            dict(conditions=design, shared=shared, files=src.files),
        )
        stage.rename(folder)
    print(
        f"Prepared {len(ARMS)} briefs in {folder}. Collect each unsigned initial.md separately."
    )


def reveal_observation(root, folder, args, design):
    target = folder / "update"
    if target.exists():
        raise ValueError("Preserving the earlier update")
    src = Sources(root)
    # Freeze existing answers and explicit absences before reading the update.
    initial = {}
    for arm in ARMS:
        key = (folder / arm / "initial.md").relative_to(root)
        if src.present(key):
            initial[arm] = src.add(key)
    if not initial:
        raise ValueError("Collect at least one initial answer before the update")
    (update,) = shared_paths(src, [args.observation])
    if src.files[update] in design["files"].values() or any(
        src.files[update] == src.files[other] for other in initial.values()
    ):
        raise ValueError("Select a separate new observation")
    comparisons.check_material(src, design["conditions"], [update], shared=True)
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)
        for arm, name in initial.items():
            write(
                stage,
                f"{arm}/brief.md",
                f"{REVISION}\n\n## Your original proposal\n{text(root, name)}\n\n## Observation\n{text(root, update)}\n",
            )
        write(
            stage,
            "snapshot.json",
            dict(initial=initial, observation=update, files=src.files),
        )
        stage.rename(target)
    print(
        f"Prepared {len(initial)} revision briefs. Save replies as update/ARM/revision.md."
    )


def pairs(root, folder, args, design):
    snapshot = Sources(root).read(folder / "update/snapshot.json")
    arena._check(root, snapshot["files"])
    runs = Sources(root).read(args.runs)
    if set(runs) != set(ARMS):
        raise ValueError("Account for every arm, including failed or missing runs")
    target = folder / "pairs"
    if target.exists():
        raise ValueError("Preserving existing pairs")
    parser = argparse.ArgumentParser()
    arena.register(parser.add_subparsers(required=True))

    def invoke(*argv):
        opts = parser.parse_args(["arena", *map(str, argv)])
        opts.handler(opts)

    base = target.relative_to(root)
    answers = {}
    shared = [*design["shared"], snapshot["observation"]]
    valid = arena._check(root, design["files"])
    valid.add(snapshot["observation"])
    comparisons.check_material(valid, design["conditions"], shared, shared=True)
    # Validate all private records before publishing any local review packets.
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)
        for arm, run in runs.items():
            if run["status"] == "submitted":
                if arm not in snapshot["initial"]:
                    raise ValueError("Initial answer missing at the evidence freeze")
                initial = text(root, snapshot["initial"][arm])
                revised = valid.add(folder / "update" / arm / "revision.md")
                revision = text(root, revised)
                if not initial or not revision:
                    raise ValueError("Expected nonempty initial and revised answers")
                comparisons.check_material(
                    valid, design["conditions"], [snapshot["initial"][arm], revised]
                )
                answers[arm] = str(base / f"{arm}.md")
                flag = (
                    "kind: fixture\n"
                    if design["conditions"]["kind"] == "fixture"
                    else ""
                )
                write(
                    stage,
                    f"{arm}.md",
                    f"{flag}## Initial\n{initial}\n\n## Revision\n{revision}\n",
                )
        for arm in ARMS.keys() - {"forge"}:
            arms = {k: runs[k] for k in ("forge", arm)}
            conditions = dict(design["conditions"], arms=arms)
            write(stage, f"{arm}.json", conditions)
            private = Sources(root)
            private.files.update(valid.files)
            comparisons.conditions(
                private,
                str((stage / f"{arm}.json").relative_to(root)),
                arena.NAME,
                None,
            )
            name = f"{args.study}-{arm}"
            if _inside(root, f"arena/{name}").exists():
                raise ValueError(f"Review round {name} already exists")
        stage.rename(target)
    for arm in ARMS:
        if arm == "forge":
            continue
        name = f"{args.study}-{arm}"
        options = [
            "--mode",
            "paired",
            "--stage",
            "proposal",
            "--conditions",
            base / f"{arm}.json",
        ]
        for source in shared:
            options += ["--source", source]
        for key in ("forge", arm):
            if key in answers:
                options += ["--answer", f"{key}={answers[key]}"]
        invoke("prepare", root, name, *options)
        if arm in answers and "forge" in answers:
            invoke("compare", root, name)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    first = commands.add_parser("prepare")
    first.add_argument("--conditions", required=True)
    first.add_argument("--source", action="append", default=[])
    second = commands.add_parser("update")
    second.add_argument("--observation", required=True)
    last = commands.add_parser("pairs")
    last.add_argument("--runs", required=True)
    for parser in (first, second, last):
        parser.add_argument("project", type=Path)
        parser.add_argument("study")
    args = cli.parse_args()
    root = args.project.resolve()
    if not arena.NAME.fullmatch(args.study):
        cli.error("Use a simple study name")
    folder = _inside(root, Path("comparisons") / args.study)
    if args.action == "prepare":
        if folder.exists():
            cli.error("Preserving existing comparison")
        folder.parent.mkdir(exist_ok=True)
        return prepare(root, folder, args)
    design = Sources(root).read(folder / "design.json")
    arena._check(root, design["files"])
    if args.action == "update":
        return reveal_observation(root, folder, args, design)
    return pairs(root, folder, args, design)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"Comparison error · {error}")
