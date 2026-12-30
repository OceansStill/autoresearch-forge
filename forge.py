#!/usr/bin/env python3
"""Plan research, record evidence and run explicitly requested matched trials."""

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
from forge_checks import check_context, note_is_stale, snapshot_notes
import forge_training
import forge_team
import forge_lineage
import forge_usage
import forge_feasibility
import forge_rivals
import forge_discovery
import forge_evidence
import forge_prompts
import forge_papers
import forge_arena
import forge_atlas
import forge_spark
import forge_autoskills
import forge_evolution
from forge_plan import STAGES, WORKFLOWS, binding, compose, validate_plan
from forge_recipes import RECIPES
from forge_registry import CAPABILITIES

PLAN = "forge-plan.json"
GUIDE = ROOT / "WORKFLOW.md"
V2_GUIDE = "eee49d10f4a71bdd5e2c4a672f5b8eef5d44dc0d337095c84e7be430fcec2cec"
V30_GUIDE = "999227391177a52d4a8cf7abd055d3e7d7ed3ed6f11f6308cdbb8fa9c824b2bc"
V31_GUIDE = "3dde4bc6cfa864282f128b8b3a33b62743d6c01a5ff2026da8cdd189e25e737b"
V33_GUIDE = "f6ae592710a478bd22b5fd0702f36175b1020bd83c9434c07312606919c6b56b"
V34_GUIDE = "897ffa12170fe382c551ee93b7c9a4d5a76b94ec9ee6c14130bcb9ad975cba1f"
V35_GUIDE = "56ecb723a4b8d61717489a7e5b17100629c8da2389fd7fb9a9c749393da84813"
V36_GUIDE = "267a3f0a9e65c0b27cb91359b1fc4b757e090ae11567a6c77dbfc3a72b19d1a8"
V37_GUIDE = "9a4725700730caae3b9e57f1fc049d4bdce34fbbcd66dd976c5d9d0993dfbc9b"
V38_GUIDE = "8464242e97c9ebab7235fbd82ce7ac497b3441bb2f1f93500ddfe63701a9f17f"
V39_GUIDE = "c68002f1ef802b89c2abcaffe24308a66b0963eafe3ec55cea466b1011304c58"
V311_GUIDE = "5472e683669df7148f2aff17593c93ba30c4f3fb71811881296a2a1ac3d67898"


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
    count = len(plan["steps"])
    print(f"{plan['workflow']}{reason} · {count} {'step' if count == 1 else 'steps'}")
    if plan.get("routing_note"):
        print(plan["routing_note"])
    for step in plan["steps"]:
        print(f"{step['stage']} → {step['output']}")
        print("  " + step["goal"])
        if step.get("prompts"):
            print("  Forge prompts · " + ", ".join(step["prompts"]))
        for skill in step["skills"]:
            print("  • " + skill_label(skill))


def show_step(
    project,
    plan,
    name,
    as_json,
    candidate=None,
    atlas_ids=None,
    papers=True,
    team=True,
    usage_case=None,
    usage_actor=None,
):
    if name == "proposal":
        plan = forge_evolution.overlay(project.resolve(), plan)
    step = next((s for s in plan["steps"] if s["stage"] == name), None)
    if not step:
        raise ValueError(f"No {name} step in this project plan")
    questions = []
    context = forge_evidence.step_context(
        project, name, candidate, next_questions=questions
    )
    if candidate is not None:
        step = forge_evidence.candidate_step(project, step, candidate)
    atlas = None
    if atlas_ids:
        if name not in {"directions", "evidence", "proposal"}:
            raise ValueError(
                "Compare Atlas observations during directions, evidence or proposal"
            )
        atlas = forge_discovery.atlas_contrast(atlas_ids)
    elif any(s["id"] == "forge-atlas:phenomena-search" for s in step["skills"]):
        try:
            snapshot = forge_atlas.load()
            question = (
                (project / "question.md")
                .read_text(encoding="utf-8")
                .removeprefix("# Research question\n\n")
            )
            atlas = {"revision": snapshot.sha, "matches": snapshot.search(question, 4)}
        except (ValueError, OSError) as error:
            atlas = {"unavailable": str(error)}
    if team and forge_papers.EXCLUDED.search(
        (project / "question.md").read_text(encoding="utf-8")
    ):
        team = False
    shared = forge_team.context(project, design=(name == "design")) if team else None
    memory = team and (
        not shared or shared["members"][shared["actor"]]["mode"] != "independent"
    )
    capture = None
    if usage_case is not None:
        from forge_usage_sources import workspace, step_sources

        if not team:
            raise ValueError("Usage capture is unavailable on isolated steps")
        view = workspace(actor=usage_actor)
    local = (
        forge_papers.for_step(
            project,
            plan,
            name,
            shared=memory,
            actor=view.actor if usage_case is not None else None,
        )
        if papers
        else None
    )
    if usage_case is not None:
        capture = forge_usage.record(
            view,
            usage_case,
            "step." + name,
            step_sources(view, shared, local, as_json),
            project=project,
        )
    stale = [
        path
        for path in [*step["inputs"], step["output"]]
        if note_is_stale(project, plan, path)
    ]
    if as_json:
        record = dict(step)
        if capture:
            record["usage"] = capture
        if shared:
            record["team"] = shared
        if context:
            record["evidence_context"] = context
        if questions:
            record["next_questions"] = questions
        if atlas:
            record["atlas"] = atlas
        if local:
            record["local_papers"] = local
        if stale:
            record["recheck"] = stale
        print(dump(record), end="")
        return
    if capture:
        forge_usage.print_record(capture)
    print(f"Follow AGENTS.md for the {name} step only. {step['goal']}")
    if shared:
        print("\n".join(forge_team.lines(shared)))
    if "evolution" in step:
        update = step["evolution"]
        print(f"Project researcher {update['version'][:12]} · {update['scope']}")
        print(update["skill"])
    for key, text in step.get("prompts", {}).items():
        print(f"{key} · {text}")
    print("Consult available inputs · " + ", ".join(step["inputs"]))
    if stale:
        print("Changed scope · recheck before reuse · " + ", ".join(stale))
    if context:
        print(context)
    for item in questions:
        print(
            f"Consider {item['direction']} · {', '.join(item['lessons'])} · {item['scope']}"
        )
        print(item["question"])
    if local:
        forge_papers.display(local)
    if atlas:
        if "contrasts" in atlas:
            print(forge_discovery.format_contrast(atlas))
        elif "unavailable" in atlas:
            print("Optional Atlas lookup · " + atlas["unavailable"])
        else:
            print(
                f"Atlas reading leads · {atlas['revision'][:12]} · verify scope and sources"
            )
            for hit in atlas["matches"]:
                print(f"  {hit['id']} · {hit['name']} · {hit['zh'] or hit['summary']}")
            if not atlas["matches"]:
                print("No lexical match. Try 'atlas search' with a synonym.")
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


def add_role(project, marketplace):
    role = marketplace / "plugins/aris/agents/aris-fanout-leaf.toml"
    target = project / ".codex/agents" / role.name
    for item in (project / ".codex", target.parent, target):
        if item.is_symlink() or (item.exists() and not item.is_dir()):
            return
    if role.is_file() and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            file.write(role.read_bytes())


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
        add_role(work, marketplace)
        snapshot_notes(work, plan, None)
        (work / PLAN).write_text(dump(plan), encoding="utf-8")
        (work / ".gitignore").write_text("*\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, "-B", str(helper.resolve()), "init", "research-wiki"],
            cwd=work,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        if project.exists() or project.is_symlink():
            raise ValueError(f"The destination already exists. Preserving {project}")
        work.rename(project)
    print(f"Created {project} with a local ARIS Wiki. Open Codex in this directory.")


def replan(project, plan, previous, marketplace):
    """Replace the plan only. Migrate a stock guide once on explicit replan."""
    target = project / PLAN
    guide = project / "AGENTS.md"
    snapshot_notes(project, plan, previous)
    with tempfile.TemporaryDirectory(dir=project, prefix=".forge-") as tmp:
        work = Path(tmp)
        new_plan = work / PLAN
        new_plan.write_text(dump(plan), encoding="utf-8")
        stock = (
            sha256(guide.read_bytes()).hexdigest()
            if not guide.is_symlink() and guide.is_file()
            else None
        )
        if previous is None and stock != V2_GUIDE:
            raise ValueError(
                "Preserving custom AGENTS.md. Use a new project or merge the Forge guide manually."
            )
        backups = {
            V2_GUIDE: "AGENTS.v2.md",
            V30_GUIDE: "AGENTS.v3.0.md",
            V31_GUIDE: "AGENTS.v3.1.md",
            V33_GUIDE: "AGENTS.v3.2-3.3.md",
            V34_GUIDE: "AGENTS.v3.4.md",
            V35_GUIDE: "AGENTS.v3.5.md",
            V36_GUIDE: "AGENTS.v3.6.md",
            V37_GUIDE: "AGENTS.v3.7.md",
            V38_GUIDE: "AGENTS.v3.8.md",
            V39_GUIDE: "AGENTS.v3.9.md",
            V311_GUIDE: "AGENTS.v3.10-3.11.md",
        }
        if stock in backups:
            add_role(project, marketplace)
            name = backups[stock]
            with (project / name).open("xb") as backup:
                backup.write(guide.read_bytes())
            (work / "AGENTS.md").write_bytes(GUIDE.read_bytes())
            (work / "AGENTS.md").replace(guide)
        new_plan.replace(target)
    print(f"Updated {target}. Check existing notes for relevance before reuse.")


def status(project, plan, team=True):
    """Report note presence and scope changes. Evidence quality needs review."""
    print("Local notes · presence and scope changes")
    if team and not forge_papers.EXCLUDED.search(
        (project / "question.md").read_text(encoding="utf-8")
    ):
        shared = forge_team.context(project)
        if shared:
            print("\n".join(forge_team.lines(shared)))
    if plan:
        if (project / forge_evolution.DIRECTORY / "events").is_dir():
            try:
                plan = forge_evolution.overlay(project.resolve(), plan)
            except (OSError, ValueError, KeyError, TypeError) as error:
                print(f"Showing the base plan. Recheck evolution records · {error}")
            for step in plan["steps"]:
                if "evolution" in step:
                    print(
                        f"Local proposal guidance · {step['evolution']['version'][:12]}"
                    )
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
        label = "found" if found else "  -  "
        if found and plan and note_is_stale(project, plan, step["output"]):
            label = "stale"
        print(f"{label}  {path.name:15} {ids}")
    for kind in ("papers", "ideas", "experiments", "claims"):
        folder = project / "research-wiki" / kind
        count = len(list(folder.glob("*.md"))) if folder.is_dir() else "missing"
        print(f"Wiki {kind} · {count}")


def doctor(project, plan, marketplace, registry, args):
    if args.stage in (None, "proposal"):
        plan = forge_evolution.overlay(project.resolve(), plan)
    if args.candidate is not None:
        forge_evidence.step_context(project, "design", args.candidate)
    selected = {}
    for step in plan["steps"]:
        if args.stage and step["stage"] != args.stage:
            continue
        for skill in step["skills"]:
            entry = registry.get(skill["id"])
            if not entry or binding(entry) != skill:
                raise ValueError(
                    f"Plan differs from registry for {skill['id']}. Check the plan or replan."
                )
            selected[entry["id"]] = entry
    if not selected:
        raise ValueError(f"No {args.stage} step in this plan")
    report = inspect_skills(selected.values(), marketplace, PINS)
    if not args.files_only:
        check_context(project, plan, selected, report, args)
    if args.json:
        print(dump(report), end="")
    else:
        print("Local preflight · model access and scientific validity unchecked")
        for row in report:
            print(f"{row['status']:13} {row['id']} · {row['detail']}")
    return int(any(row["status"] != "present" for row in report))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    forge_training.register(commands)
    forge_team.register(commands)
    forge_lineage.register(commands)
    forge_usage.register(commands)
    forge_feasibility.register(commands)
    forge_rivals.register(commands)
    forge_evidence.register(commands)
    forge_prompts.register(commands)
    forge_papers.register(commands)
    forge_arena.register(commands)
    forge_spark.register(commands)
    forge_autoskills.register(commands)
    forge_evolution.register(commands, registry_at)
    forge_atlas.register(commands, save=forge_evidence.save_atlas)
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
        "doctor", help="Check selected skills, dependencies and task context"
    )
    check.add_argument(
        "--files-only", action="store_true", help="Only check files and runtime pins"
    )
    check.add_argument("--stage", choices=STAGES)
    check.add_argument("--context", type=Path, help="Native task or phase workspace")
    check.add_argument(
        "--evo-workspace", type=Path, help="Existing local EvoScientist workspace"
    )
    check.add_argument("--image", default="agentic-scientist/agent-cli:latest")
    for cmd in (step, check):
        cmd.add_argument("--candidate", help="Focus on one registered candidate")
    for cmd in (create, revise, inspect, step, check):
        cmd.add_argument("project", type=Path)
    step.add_argument("stage", choices=STAGES)
    step.add_argument(
        "--record", metavar="CASE", help="Save the step's returned memory references"
    )
    step.add_argument(
        "--as", dest="usage_actor", help="Member for --record, must match the step view"
    )
    step.add_argument("--no-papers", action="store_true", help="Skip local PDF lookup")
    for cmd in (step, inspect):
        cmd.add_argument(
            "--no-team",
            action="store_true",
            help="Skip team updates and shared reading notes",
        )
    step.add_argument(
        "--atlas",
        nargs="+",
        metavar="ID",
        help="Contrast selected Atlas readings offline",
    )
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
        cmd.add_argument(
            "--prompt",
            metavar="STAGE=NAME[,NAME]",
            action="append",
            default=[],
            help="Set Forge prompts for one step. Use none to clear.",
        )
        cmd.add_argument("--skip", choices=STAGES, action="append", default=[])
        cmd.add_argument("--through", choices=STAGES, help="End with this step")
    return parser.parse_args()


def main():
    args = arguments()
    if hasattr(args, "handler"):
        return args.handler(args)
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
            return status(project, previous, not args.no_team)
        if cmd in ("step", "doctor") and previous is None:
            raise ValueError("No project plan. Run replan to adopt a skill plan.")
        if cmd == "step":
            if args.usage_actor and args.record is None:
                raise ValueError("Use step --as only with --record")
            return show_step(
                project,
                previous,
                args.stage,
                args.json,
                args.candidate,
                args.atlas,
                not args.no_papers,
                not args.no_team,
                args.record,
                args.usage_actor,
            )
    marketplace = args.marketplace.expanduser()
    registry = registry_at(marketplace)
    if cmd == "skills":
        return search(args, registry)
    if cmd == "doctor":
        return doctor(project, previous, marketplace, registry, args)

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
        prompt=args.prompt,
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
        replan(project, plan, previous, marketplace)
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
