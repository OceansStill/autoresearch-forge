"""Short, stage-local Forge instructions. These are independent of plugin installation."""

import json
from pathlib import Path

PROMPTS = {
    "wish": (
        "Name the outcome worth changing even if today's method disappeared. Contrast a near-term "
        "signal with an ambitious target and the assumption it would overturn. Keep the baseline, "
        "metric, protected outcomes and resource limits explicit. Mark unknowns and label targets as goals."
    ),
    "reframe": (
        "Separate the question from the proposed fix. Try a different explanation that predicts "
        "something different. For a borrowed idea, spell out where the analogy breaks."
    ),
    "sharpen": (
        "Choose the observation that separates those explanations. Name the comparison, what to measure, "
        "where to find the raw evidence and when the effect could emerge. State what would change your mind."
    ),
    "attack-premise": (
        "Check whether distinct fixes missed the same prediction for the same reason. Identify the shared "
        "assumption and contrast an approach that drops it with the simplest rival. Say which observation "
        "would separate them. If the premise fails, reformulate the question without it. Keep unresolved training horizons open."
    ),
    "ponytail": (
        "For implementation, reuse the working baseline and change only the path needed to test the claim. "
        "Check the affected behavior and a regression case. Preserve the proposed mechanism, controls, "
        "validation and data protections."
    ),
}


def defaults(workflow, stage):
    if workflow == "custom":
        return ()
    if stage == "directions":
        if workflow in {"general", "optimizer", "architecture"}:
            return ("wish", "reframe", "sharpen")
        return ("reframe", "sharpen")
    if workflow == "improvement" and stage == "evidence":
        return ("reframe", "sharpen")
    if stage == "results" and workflow not in {"general", "campaign"}:
        return ("ponytail",)
    return ()


def select(names):
    if list(names) == ["none"]:
        return {}
    if len(set(names)) != len(names) or set(names) - PROMPTS.keys():
        raise ValueError(
            "Choose distinct prompts from 'forge.py prompts' or 'none' alone"
        )
    return {key: PROMPTS[key] for key in names}


def audit(paths):
    """Flag repeated prose without emitting private content or rewriting sources."""
    files = {}
    if paths:
        for path in paths:
            path = path.expanduser()
            if not path.exists():
                raise ValueError(f"Missing prompt input {path}")
            for file in sorted(path.rglob("*.md")) if path.is_dir() else [path]:
                if file.is_file() and not file.is_symlink():
                    files[str(file.resolve())] = file.read_text(encoding="utf-8")
    else:
        from forge_recipes import RECIPES

        files["WORKFLOW.md"] = (
            Path(__file__).with_name("WORKFLOW.md").read_text(encoding="utf-8")
        )
        files.update({f"prompt/{key}": text for key, text in PROMPTS.items()})
        files.update(
            {
                f"{name}/{stage}": task["goal"]
                for name, recipe in RECIPES.items()
                for stage, task in recipe.items()
            }
        )
    if not files:
        raise ValueError("No prompt files to inspect")
    units = {}
    for name, body in files.items():
        fence = None
        paragraph = []
        for number, raw in enumerate([*body.splitlines(), ""], 1):
            line = raw.strip()
            if fence:
                if line.startswith(fence):
                    fence = None
                continue
            if line.startswith(("```", "~~~")):
                fence = line[:3]
                line = ""
            if line and not line.startswith("#"):
                paragraph.append(line)
                continue
            unit = " ".join(" ".join(paragraph).split())
            if len(unit) >= 60:
                units.setdefault(unit, []).append([name, number - len(paragraph)])
            paragraph.clear()
    repeats = [
        {
            "locations": refs,
            "extra_normalized_bytes": (len(refs) - 1) * len(unit.encode()),
        }
        for unit, refs in units.items()
        if len(refs) > 1
    ]
    return {
        "bytes_by_source": {key: len(body.encode()) for key, body in files.items()},
        "duplicates": sorted(repeats, key=lambda item: -item["extra_normalized_bytes"]),
    }


def _handle(args):
    if args.command == "prompts":
        for key, text in PROMPTS.items():
            print(f"{key} · {text}")
    else:
        print(json.dumps(audit(args.paths), ensure_ascii=False, indent=2))


def register(commands):
    cmd = commands.add_parser("prompts", help="List optional step instructions")
    cmd.set_defaults(handler=_handle)
    cmd = commands.add_parser(
        "audit-prompts",
        help="Measure Forge prose or local Markdown and locate repetitions",
    )
    cmd.add_argument("paths", type=Path, nargs="*")
    cmd.set_defaults(handler=_handle)
