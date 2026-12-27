#!/usr/bin/env python3
"""Find skills and compose a local research plan. No models or experiments run."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build import PINS, ROOT, VERSION
from forge_availability import inspect_skills
from forge_plan import STAGES, WORKFLOWS, binding, compose, validate_plan
from forge_recipes import RECIPES
from forge_registry import CAPABILITIES

PLAN = "forge-plan.json"
GUIDE = ROOT / "WORKFLOW.md"
V2_GUIDE = "eee49d10f4a71bdd5e2c4a672f5b8eef5d44dc0d337095c84e7be430fcec2cec"


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def registry_at(marketplace):
    path = marketplace / "registry.json"
    if not path.is_file():
        raise ValueError(
            "Missing registry.json. Run python3 build.py or specify --marketplace PATH."
        )
    registry = json.loads(path.read_text(encoding="utf-8"))
    if registry["version"] != VERSION:
        raise ValueError(f"Build a fresh marketplace for Forge {VERSION}.")
    return registry["skills"]


def skill_label(skill):
    key = skill["id"]
    via = skill["entrypoint"]
    return key if key == via else f"{key} (internal to {via})"


def search(args, registry):
    query = args.search.casefold()
    selected = [
        item
        for item in registry.values()
        if (not args.capability or args.capability in item["capabilities"])
        and (not args.provider or args.provider == item["provider"])
        and (not args.kind or args.kind == item["kind"])
        and query in (item["id"] + " " + item["description"]).casefold()
    ]
    if args.json:
        print(dump(selected), end="")
        return
    for skill in selected:
        print(
            f"{skill_label(skill)}  [{skill['kind']} · {', '.join(skill['capabilities'])}]"
        )
        print("  " + skill["description"])
    print(f"{len(selected)} of {len(registry)} entries")


def show_plan(plan):
    reason = f" · matched {', '.join(plan['matched'])}" if plan["matched"] else ""
    print(f"{plan['workflow']}{reason} · {len(plan['steps'])} steps")
    for step in plan["steps"]:
        print(f"{step['stage']} → {step['output']}")
        print("  " + step["goal"])
        for skill in step["skills"]:
            print("  • " + skill_label(skill))


def show_step(plan, name, as_json):
    step = next((s for s in plan["steps"] if s["stage"] == name), None)
    if not step:
        raise ValueError(f"No {name} step in this project plan")
    if as_json:
        print(dump(step), end="")
        return
    print(f"Follow AGENTS.md for the {name} step only. {step['goal']}")
    print("Consult available inputs · " + ", ".join(step["inputs"]))
    for skill in step["skills"]:
        print("  • " + skill_label(skill))
    if any(skill["kind"].endswith("-native") for skill in step["skills"]):
        print(
            "Use native skills only inside an authorized session or campaign. Do not launch one for this reference."
        )
    print("Record the work in " + step["output"] + " and preserve earlier notes.")
    print(
        "Stay within the user's authorization. This plan grants no resources or execution permissions."
    )


def read_plan(project):
    if not (project / "question.md").is_file() or not (project / "handoffs").is_dir():
        raise ValueError(f"No Forge project found at {project}")
    path = project / PLAN
    if path.is_symlink():
        raise ValueError("Preserving linked project plan")
    if not path.exists():
        return None
    plan = json.loads(path.read_text(encoding="utf-8"))
    validate_plan(plan)
    return plan


def init(project, question, marketplace, plan):
    """Stage a fresh project and its ARIS Wiki before exposing the directory."""
    if project.is_symlink() or project.exists():
        raise ValueError(f"Choose a new project directory. Preserving {project}")
    helper = marketplace / "plugins/aris/tools/research_wiki.py"
    if not helper.is_file():
        raise ValueError("ARIS Wiki helper missing. Check the marketplace directory.")
    project.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=project.parent, prefix=".forge-") as tmp:
        work = Path(tmp)
        (work / "handoffs").mkdir()
        (work / "question.md").write_text(
            "# Research question\n\n" + question.strip() + "\n", encoding="utf-8"
        )
        (work / "AGENTS.md").write_bytes(GUIDE.read_bytes())
        (work / PLAN).write_text(dump(plan), encoding="utf-8")
        (work / ".gitignore").write_text("*\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, str(helper.resolve()), "init", "research-wiki"],
            cwd=work,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        if project.exists() or project.is_symlink():
            raise ValueError(f"The destination already exists. Preserving {project}")
        work.rename(project)
    print(f"Created {project} with a local ARIS Wiki. Open Codex in this directory.")


def replan(project, plan, previous):
    """Replace the plan only. Migrate a stock v2 guide once on explicit replan."""
    target = project / PLAN
    guide = project / "AGENTS.md"
    with tempfile.TemporaryDirectory(dir=project, prefix=".forge-") as tmp:
        work = Path(tmp)
        new_plan = work / PLAN
        new_plan.write_text(dump(plan), encoding="utf-8")
        if previous is None:
            if (
                guide.is_symlink()
                or not guide.is_file()
                or sha256(guide.read_bytes()).hexdigest() != V2_GUIDE
            ):
                raise ValueError(
                    "Preserving custom AGENTS.md. Use a new project or merge the Forge guide manually."
                )
            with (project / "AGENTS.v2.md").open("xb") as backup:
                backup.write(guide.read_bytes())
            (work / "AGENTS.md").write_bytes(GUIDE.read_bytes())
            (work / "AGENTS.md").replace(guide)
        new_plan.replace(target)
    print(f"Updated {target}. Check existing notes for relevance before reuse.")


def status(project, plan):
    """Report file presence only. Evidence quality requires a separate review."""
    print("Local notes · file presence only")
    if plan:
        print(f"Workflow · {plan['workflow']}")
        steps = plan["steps"]
    else:
        print("Legacy project · no skill plan")
        steps = [
            {"stage": s, "output": f"handoffs/{s}.md", "skills": []}
            for s in RECIPES["general"]
            if s != "memory"
        ]
    for step in steps:
        path = project / step["output"]
        ids = ", ".join(skill["id"] for skill in step["skills"])
        if step["output"] == "research-wiki/":
            print(f"wiki   research-wiki/  {ids}")
            continue
        found = path.is_file() and path.stat().st_size > 0
        print(f"{'found' if found else '  -  '}  {path.name:15} {ids}")
    for kind in ("papers", "ideas", "experiments", "claims"):
        folder = project / "research-wiki" / kind
        count = len(list(folder.glob("*.md"))) if folder.is_dir() else "missing"
        print(f"Wiki {kind} · {count}")


def doctor(plan, marketplace, registry, as_json):
    selected = {}
    for step in plan["steps"]:
        for skill in step["skills"]:
            entry = registry.get(skill["id"])
            if not entry or binding(entry) != skill:
                raise ValueError(
                    f"Plan differs from registry for {skill['id']}. Check the plan or replan."
                )
            selected[entry["id"]] = entry
    report = inspect_skills(selected.values(), marketplace, PINS)
    if as_json:
        print(dump(report), end="")
    else:
        print(
            "Local files and revisions only · plugin enablement and model access unchecked"
        )
        for row in report:
            print(f"{row['status']:9} {row['id']} · {row['detail']}")
    return int(any(row["status"] != "present" for row in report))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("workflows", help="List built-in plans and stage names")
    catalog = commands.add_parser("skills", help="Search skill IDs and descriptions")
    catalog.add_argument("search", nargs="?", default="")
    catalog.add_argument("--capability", choices=CAPABILITIES)
    catalog.add_argument("--provider", help="Host plugin name")
    catalog.add_argument(
        "--kind", choices=("codex", "launcher", "evo-native", "v3-native")
    )
    preview = commands.add_parser(
        "plan", help="Preview a composition without creating files"
    )
    create = commands.add_parser(
        "init", help="Create a new project with a plan and Wiki"
    )
    revise = commands.add_parser(
        "replan", help="Edit selections or switch workflows in an existing project"
    )
    inspect = commands.add_parser(
        "status", help="List selected skills, local notes and Wiki counts"
    )
    step = commands.add_parser("step", help="Print instructions for one planned step")
    check = commands.add_parser(
        "doctor", help="Check the selected local skill files and runtime revisions"
    )
    for cmd in (create, revise, inspect, step, check):
        cmd.add_argument("project", type=Path)
    step.add_argument("stage", choices=STAGES)
    for cmd in (catalog, preview, create, revise, check):
        cmd.add_argument(
            "--marketplace",
            type=Path,
            default=os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace"),
        )
    for cmd in (preview, create):
        cmd.add_argument(
            "--question", help="Omit to enter the question privately at the prompt"
        )
    for cmd in (catalog, preview, check, step):
        cmd.add_argument("--json", action="store_true", help="Print JSON")
    for cmd in (preview, create, revise):
        cmd.add_argument(
            "--workflow",
            choices=WORKFLOWS,
            help="Default is auto. Replan keeps current picks unless set.",
        )
        cmd.add_argument(
            "--use",
            metavar="STAGE=ID[,ID]",
            action="append",
            default=[],
            help="Replace a selection or define a custom step",
        )
        cmd.add_argument(
            "--add",
            metavar="STAGE=ID[,ID]",
            action="append",
            default=[],
            help="Append to an existing selection",
        )
        cmd.add_argument("--skip", choices=STAGES, action="append", default=[])
        cmd.add_argument("--through", choices=STAGES, help="End with this step")
    return parser.parse_args()


def main():
    args = arguments()
    cmd = args.command
    if cmd == "workflows":
        for name, recipe in RECIPES.items():
            print(f"{name:14} " + " → ".join(recipe))
        print(
            "custom         --use in the desired order · available stages "
            + ", ".join(STAGES)
        )
        return
    previous = None
    if hasattr(args, "project"):
        project = args.project.expanduser().absolute()
        if cmd != "init":
            previous = read_plan(project)
        if cmd == "status":
            return status(project, previous)
        if cmd in ("step", "doctor") and previous is None:
            raise ValueError("No project plan. Run replan to adopt a skill plan.")
        if cmd == "step":
            return show_step(previous, args.stage, args.json)
    marketplace = args.marketplace.expanduser()
    registry = registry_at(marketplace)
    if cmd == "skills":
        return search(args, registry)
    if cmd == "doctor":
        return doctor(previous, marketplace, registry, args.json)

    if cmd == "replan":
        question = (
            (project / "question.md")
            .read_text(encoding="utf-8")
            .removeprefix("# Research question\n\n")
        )
    else:
        question = args.question if args.question is not None else input("Question > ")
    plan = compose(
        registry,
        question,
        workflow=args.workflow,
        use=args.use,
        add=args.add,
        skip=args.skip,
        through=args.through,
        previous=previous,
    )
    if cmd == "plan" and args.json:
        print(dump(plan), end="")
        return
    if cmd == "init":
        init(project, question, marketplace, plan)
    elif cmd == "replan":
        replan(project, plan, previous)
    show_plan(plan)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        EOFError,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(f"Forge error · {error}")
