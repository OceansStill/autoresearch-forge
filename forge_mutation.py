"""Compose proposal skills locally from selected Wiki signals and a prior method."""

from pathlib import Path
from typing import NamedTuple

from forge_evidence import Sources, _current, _events, bind_lesson, premise_context


class _Move(NamedTuple):
    title: str
    invent: str
    reuse: str
    observable: str
    skill: str


_MOVES = {
    "construct-mechanism": _Move(
        "Construct a mechanism from a required effect",
        "Work backwards from two desired outputs. Identify the smallest intermediate "
        "quantity that would make both possible. Derive a rule that produces it from "
        "available inputs and a second rule that consumes it. Evaluate both by hand.",
        "Work backwards from the desired output to derive a missing intermediate.",
        "a worked input where both producing and using a new quantity are necessary",
        "aris:formula-derivation",
    ),
    "recode-state": _Move(
        "Change what the system represents",
        "Construct two histories with the same visible state that need different next "
        "actions. Find a relation that separates them. Replace one redundant coordinate "
        "with that relation and derive how to update it from observations alone.",
        "Separate two histories that the existing representation treats identically.",
        "two previously indistinguishable histories and a runnable rule separating them",
        "orchestra-ai-research:creative-thinking-for-research",
    ),
    "transfer-structure": _Move(
        "Transfer a relation across fields",
        "Strip away the field's terminology. Find a distant system facing the same "
        "constraint. Map its state, allowed action and conserved quantity to this "
        "problem. Where the analogy fails, replace the failing action with one derived "
        "from the target's constraints. Show how that changes an output.",
        "Borrow an invariant from another field and derive its consequence here.",
        "a cross-field mapping that yields a new operation and predicts its failure boundary",
        "orchestra-ai-research:brainstorming-research-ideas",
    ),
    "separate-predictions": _Move(
        "Invent from a disagreement between predictions",
        "Build a minimal pair of inputs that preserves a simple rival's sufficient "
        "statistic while changing a suspected cause. Derive a new operation sensitive "
        "only to that difference. Predict both outputs and the case where they coincide.",
        "Find a pair of inputs on which the closest simple rival must agree.",
        "an explicit input pair with equal control outputs and unequal proposed outputs",
        "aris:research-refine",
    ),
    "trace-learning": _Move(
        "Build a mechanism for delayed learning",
        "Identify the first event that reveals which action was useful. Derive what "
        "must survive until then, how a later signal changes the next update and how "
        "that update affects a future decision. Contrast it with an immediate response. "
        "Predict the earliest divergence in units of informative events.",
        "Trace the first informative event through an update to a later decision.",
        "a derived exposure threshold and distinct early and late predictions",
        "aris:formula-derivation",
    ),
}
OPERATORS = {name: move.title for name, move in _MOVES.items()}


class _Focus(NamedTuple):
    operator: str
    rationale: str
    prompt: str


# Priority across selected signals. Each retains its own witnesses.
_FOCUS = {
    "learning-window": _Focus(
        "trace-learning",
        "Exposure or a reversal may obscure the mechanism. Long-run benefit remains open.",
        "Separate what can change on first use from what requires repeated exposure.",
    ),
    "shared-premise": _Focus(
        "recode-state",
        "Two distinct fixes missed a shared prediction in the recorded scope. "
        "Check the conditions before discarding the premise.",
        "Derive a solution that drops an assumption common to the obvious fixes.",
    ),
    "ambiguous-prediction": _Focus(
        "separate-predictions",
        "A missed or unresolved prediction suggests a need for more distinct alternatives.",
        "Start with two explanations that fit the same observation for different reasons.",
    ),
    "narrow-search": _Focus(
        "transfer-structure",
        "A strategy revision suggests testing whether the search transfers across settings.",
        "Preserve one constraint while replacing the familiar way of satisfying it.",
    ),
    "missing-operation": _Focus(
        "construct-mechanism",
        "An observation changed a prediction or control. Try deriving a concrete operation.",
        "Choose one observation that an existing operation leaves unexplained.",
    ),
}


def _bind(src, lessons, records):
    """Pin dependencies too, without treating related lessons as new observations."""
    pending = list(lessons)
    seen = set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        event = records.get(key)
        if (
            not event
            or event["kind"] != "learn"
            or not _current(src.root, event)
            or event.get("_pending_conflicts")
        ):
            raise ValueError("Select current Wiki lesson IDs from evidence list")
        allowed = {
            "derived",
            "undertrained",
            "inconclusive",
            "validation_only",
            "final_evaluation=unmeasured",
            "horizon_sensitive",
        }
        if event.get("test_rationale") and event.get("native_task"):
            allowed.update({"native_index", "imported", "final_evaluation=qualified"})
        blocked = [
            flag
            for flag in event["limits"]
            if flag not in allowed and not flag.startswith("window=")
        ]
        if blocked or any(run.get("seed_disagreement") for run in event["runs"]):
            why = ", ".join(blocked) or "seed disagreement"
            raise ValueError(f"Cannot derive a research skill from {key} ({why})")
        bind_lesson(src, event)
        pending.extend(event.get("parents", {}))
        pending.extend(item["id"] for item in event.get("_updates", []))


def _signal(event):
    flags = set(event["limits"])
    if flags & {"undertrained", "horizon_sensitive"} or any(
        flag.startswith("window=") for flag in flags
    ):
        return "learning-window"
    if (
        event["status"] in {"inconclusive", "failed-prediction"}
        or "inconclusive" in flags
    ):
        return "ambiguous-prediction"
    if event["status"] == "strategy":
        return "narrow-search"
    return "missing-operation"


def diagnose(project: Path, lessons: list[str]) -> dict:
    """Suggest a process change. Keep scoped records separate except for matched misses."""
    if (
        not lessons
        or isinstance(lessons, str)
        or not all(isinstance(key, str) for key in lessons)
        or len(set(lessons)) != len(lessons)
    ):
        raise ValueError("Choose one or more distinct Wiki lesson IDs")
    src = Sources(project.expanduser().resolve())
    records = {event["id"]: event for event in _events(src.root)}
    _bind(src, lessons, records)
    selected = [records[key] for key in lessons]
    witnesses = {_signal(event): [event["id"]] for event in selected}
    pairs = []
    premise_context(src.root, selected, pairs=pairs)
    if pairs:
        witnesses["shared-premise"] = pairs[-1]
    signals = [name for name in _FOCUS if name in witnesses]
    first = signals[0]
    ranking = [_FOCUS[name].operator for name in signals]
    refs = []
    for key in witnesses[first]:
        row = records[key]
        kinds = ", ".join(sorted(set(row["source_types"].values())))
        refs.append(f"{key} ({row['status']}, {kinds})")
    return dict(
        lessons=list(lessons),
        signal=first,
        rationale=f"{' + '.join(refs)}. {_FOCUS[first].rationale}",
        ranking=ranking + [op for op in OPERATORS if op not in ranking],
        files=src.files,
    )


_CONSTRAINTS = (
    "Try deriving the same effect with one existing resource reassigned.",
    "Change the order of two actions and derive when their order matters.",
    "Give each participant only local information. Derive the smallest message needed.",
    "Exchange the roles of two variables. Derive which symmetry the new rule must break.",
    "Replace a continuous action with a response to a discrete event. Derive the trigger.",
)


def synthesize(operator: str, diagnosis: dict, parent: str, generation: int) -> dict:
    """Recompose from known primitives only. Never copy case text or parent prose."""
    if operator not in _MOVES or diagnosis.get("signal") not in _FOCUS:
        raise ValueError("Unknown proposal operator or diagnosis")
    if type(generation) is not int or generation < 1:
        raise ValueError("Expected a positive generation number")
    move = _MOVES[operator]
    focus = _FOCUS[diagnosis["signal"]]
    headings = set(parent.splitlines())
    previous = next((m for m in _MOVES.values() if f"# {m.title}" in headings), None)
    constraint = _CONSTRAINTS[(generation - 1) % len(_CONSTRAINTS)]
    skills = [move.skill, "aris:formula-derivation"]
    combine = ""
    if previous:
        skills.append(previous.skill)
        combine = (
            f"\n\n{previous.reuse} Apply that requirement to the new rule. Show one "
            "interaction that neither construction produces alone, or keep the simpler rule."
        )
    body = f"""# {move.title}

Use during an original-method proposal. Start with one concrete case from the supplied problem.
{focus.prompt}

{move.invent}

{constraint} If impossible, identify the minimum relaxation needed.{combine}

Return one mechanism as an equation or pseudocode with a worked example. Give the strongest
simple control at equal cost, a distinguishing prediction and a condition under which it fails.
Keep novelty and effectiveness open. Stop at the proposal.
"""
    return dict(
        skill=body,
        skills=list(dict.fromkeys(skills)),
        reason=f"{focus.rationale} {move.title}.",
        prediction=(
            "On unseen questions at equal budget, expect a higher fraction of proposals "
            f"than the parent with {move.observable}."
        ),
    )
