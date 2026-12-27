"""Compose ordered, project-local skill plans without invoking any runtime."""

from copy import deepcopy

import forge_prompts
from forge_recipes import RECIPES, framing_request, infer_intent, step as recipe_step
from forge_registry import VERSION

# Capabilities check the shipped defaults. Explicit assignments can cross labels.
STAGES = {
    "directions": ("discovery", "ideation"),
    "evidence": ("discovery", "memory", "novelty", "validation"),
    "proposal": ("ideation", "theory", "engineering"),
    "novelty": ("novelty",),
    "design": ("design", "engineering"),
    "results": ("execution", "engineering"),
    "decision": ("validation", "theory"),
    "memory": ("memory",),
    "writing": ("writing",),
}
WORKFLOWS = ("auto", *RECIPES, "custom")


def check_recipes(registry):
    """Catch stale defaults at build time, including names with a valid prefix."""
    for name, recipe in RECIPES.items():
        for stage, step in recipe.items():
            for key in step["skills"]:
                if key not in registry or not set(STAGES[stage]).intersection(
                    registry[key]["capabilities"]
                ):
                    raise ValueError(f"Check {name}/{stage} assignment for {key}")


def assignments(values, example="STAGE=plugin:skill[,plugin:skill]"):
    mapping = {}
    for value in values:
        stage, sep, skills = value.partition("=")
        ids = [s.strip() for s in skills.split(",")]
        if not sep or stage not in STAGES or "" in ids:
            raise ValueError(f"Expected {example}, got {value}")
        if stage in mapping:
            raise ValueError(
                f"Combine assignments for {stage} in one comma-separated list"
            )
        mapping[stage] = ids
    return mapping


def binding(skill):
    """Save the entrypoint and origin needed to identify a skill offline."""
    return {k: skill[k] for k in ("id", "kind", "entrypoint", "source", "path")}


def _resolve(ids, registry):
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Each step needs a nonempty list of distinct skills")
    result = []
    for key in ids:
        if key not in registry:
            raise ValueError(f"Unknown skill {key}. Try 'forge.py skills'.")
        result.append(binding(registry[key]))
    return result


def compose(
    registry,
    question,
    *,
    workflow=None,
    use=(),
    add=(),
    prompt=(),
    skip=(),
    through=None,
    previous=None,
):
    """A new workflow resets defaults. Partial edits retain the previous selection."""
    if not question.strip():
        raise ValueError("Please provide a non-empty research question.")
    matched = []
    remaining = []
    notes = []
    guidance = {}
    if previous is not None and workflow is None:
        workflow, matched = previous["workflow"], previous["matched"]
        recipe = {
            step["stage"]: {
                "goal": step["goal"],
                "skills": [s["id"] for s in step["skills"]],
            }
            for step in previous["steps"]
        }
        remaining = previous.get("remaining_stages", [])
        guidance = {s["stage"]: dict(s.get("prompts", {})) for s in previous["steps"]}
        if through in remaining:
            # Explicitly extend a truncated preset without resetting its active steps.
            for stage in remaining:
                recipe[stage] = deepcopy(RECIPES[workflow][stage])
            remaining = []
        notes.append(
            "Kept project selections. Use --workflow auto to reconsider the question."
        )
    else:
        inferred, hits, alternatives, limit = infer_intent(question)
        if workflow in (None, "auto"):
            workflow, matched = inferred, hits
            if alternatives:
                notes.append(
                    "Also matched "
                    + ", ".join(alternatives)
                    + ". Check the intended research object or set --workflow."
                )
            elif not matched:
                notes.append(
                    "No specific research object matched. Use --workflow to choose one."
                )
        else:
            notes.append("Using the specified workflow.")
        recipe = {} if workflow == "custom" else deepcopy(RECIPES[workflow])
        if (
            workflow != "custom"
            and through in (None, "directions")
            and limit == "directions"
            and limit not in recipe
        ):
            recipe = {
                "directions": deepcopy(RECIPES["general"]["directions"]),
                **recipe,
            }
        if (
            "directions" in recipe
            and through in (None, "directions")
            and (focus := framing_request(question))
        ):
            wish = focus == "wish"
            task = (
                "State the research goal only."
                if wish
                else "Refine the research question only."
            )
            recipe["directions"] = recipe_step(
                task
                + " Use supplied context. Stop before proposing methods or ranking ideas.",
                "orchestra-ai-research:creative-thinking-for-research",
            )
            guidance["directions"] = forge_prompts.select(
                ("wish",) if wish else ("reframe", "sharpen")
            )
        if through is None and limit in recipe:
            through = limit
            if limit == "proposal":
                # Asking only for a derivation must not silently add upstream
                # literature retrieval, ideation or Idea Spark's own search.
                recipe = {
                    s: task
                    for s, task in recipe.items()
                    if s not in ("directions", "evidence")
                }
                recipe["proposal"] = recipe_step(
                    "Derive the requested rule from the supplied assumptions. Show limiting cases and unresolved steps.",
                    "aris:formula-derivation",
                )
            notes.append(
                f"Inferred a stopping point at {through}. Override with --through."
            )

    replacements, additions = assignments(use), assignments(add)
    for stage, ids in replacements.items():
        if stage not in recipe:
            recipe[stage] = {
                "goal": f"Use the selected skills for {stage} within the scope of question.md.",
            }
        recipe[stage]["skills"] = ids
    if workflow != "custom":
        recipe = {s: recipe[s] for s in STAGES if s in recipe}
        remaining = [s for s in remaining if s not in recipe]
    for stage, ids in additions.items():
        if stage not in recipe:
            raise ValueError(f"Cannot add skills to absent step {stage}")
        recipe[stage]["skills"].extend(ids)

    if through:
        if through not in recipe or through in skip:
            raise ValueError(f"Cannot end at absent or skipped step {through}")
        names = list(recipe)
        end = names.index(through) + 1
        remaining = [
            s for s in names[end:] if s in RECIPES.get(workflow, {})
        ] + remaining
        recipe = {s: recipe[s] for s in names[:end]}
    unknown = set(skip) - recipe.keys()
    if unknown:
        raise ValueError(f"Cannot skip absent steps {sorted(unknown)}")
    for stage in set(skip):
        del recipe[stage]
    lost = (replacements.keys() | additions.keys()) - recipe.keys()
    if lost:
        raise ValueError(f"Cannot assign skills to omitted steps {sorted(lost)}")
    if not recipe:
        raise ValueError(
            "Empty plan. For a custom workflow supply at least one --use assignment."
        )
    if "novelty" not in recipe and any(
        "researchstudio-idea:idea-spark" in task["skills"] for task in recipe.values()
    ):
        notes.append(
            "Idea Spark has internal retrieval even without a separate novelty step."
        )

    inputs = ["question.md", "research-wiki/"]
    for stage, ids in assignments(prompt, "STAGE=NAME[,NAME]").items():
        if stage not in recipe:
            raise ValueError(f"Cannot assign prompts to absent step {stage}")
        guidance[stage] = forge_prompts.select(ids)
    steps = []
    for stage, spec in recipe.items():
        output = f"handoffs/{stage}.md"
        if stage == "memory" and "aris:research-wiki" in spec["skills"]:
            output = "research-wiki/"
        steps.append(
            {
                "stage": stage,
                "goal": spec["goal"],
                "skills": _resolve(spec["skills"], registry),
                "inputs": list(inputs),
                "output": output,
            }
        )
        if stage not in guidance:
            guidance[stage] = forge_prompts.select(
                forge_prompts.defaults(workflow, stage)
            )
        if guidance[stage]:
            steps[-1]["prompts"] = guidance[stage]
        if output not in inputs:
            inputs.append(output)
    return {
        "version": VERSION,
        "workflow": workflow,
        "matched": matched,
        "routing_note": " ".join(notes),
        "steps": steps,
        "remaining_stages": remaining,
    }


def validate_plan(plan):
    """Check paths before reading status or using a project as a replan base."""
    if plan["version"] not in {"3.0.0", "3.1.0", "3.2.0", VERSION} or plan[
        "workflow"
    ] not in (
        *RECIPES,
        "custom",
    ):
        raise ValueError("Unsupported project plan. Check the Forge version.")
    seen = set()
    if not plan["steps"] or not isinstance(plan["matched"], list):
        raise ValueError("Invalid project plan")
    if any(
        s not in RECIPES.get(plan["workflow"], {})
        for s in plan.get("remaining_stages", [])
    ):
        raise ValueError("Invalid remaining stages")
    for step in plan["steps"]:
        name = step["stage"]
        if name not in STAGES or name in seen:
            raise ValueError(f"Invalid or repeated stage {name}")
        seen.add(name)
        valid = {f"handoffs/{name}.md"}
        if name == "memory":
            valid.add("research-wiki/")
        if step["output"] not in valid or not step["skills"] or not step["goal"]:
            raise ValueError(f"Invalid project step {name}")
        prompts = step.get("prompts", {})
        if not isinstance(prompts, dict) or any(
            k not in forge_prompts.PROMPTS or not isinstance(v, str) or not v.strip()
            for k, v in prompts.items()
        ):
            raise ValueError(f"Invalid prompts in {name}")
        for skill in step["skills"]:
            if not skill["id"] or not skill["entrypoint"]:
                raise ValueError("Missing skill ID or entrypoint")
