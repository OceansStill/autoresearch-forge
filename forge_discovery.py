"""Choose the next scientific question using scoped evidence and selected reading."""

import forge_atlas


def follow_up(event):
    """Suggest a change to the question or comparison, never a scientific verdict."""
    limits = set(event["limits"])
    if {"synthetic", "synthetic_unknown"} & limits:
        return "Fixture or unknown origin. Check provenance before research use."
    if {"retrospective", "shared-control"} & limits:
        return "Which candidate-specific measurement is missing? Keep this comparison separate."
    if {"implementation", "incomplete", "unmatched"} & limits:
        return "Which control or implementation check could account for the discrepancy? Resolve that before changing the hypothesis."
    if {"undertrained", "inconclusive"} & limits or any(
        x.startswith("window=") for x in limits
    ):
        return "When would the rivals first diverge? Identify the missing exposure or measurement precision. The long-run effect remains open."
    if {"comparison_unknown", "unconfirmed", "unknown"} & limits:
        return "Can the sources establish the same conditions and outcome? Resolve missing evidence before generalizing the revision."
    if "horizon_sensitive" in limits:
        return "Where did the ordering reverse? Compare an early transient with a persistent gain at matched exposure."
    if event["status"] == "failed-prediction":
        return "Which premise distinguishes the failed change from a different explanation? Predict a case where they disagree before choosing another fix."
    return "What observation would favor the previous prediction over the revision? Hold the strongest simple comparison fixed."


def lesson_brief(src, key):
    """Include only a selected revision, with its scope and limits. Bind all source files."""
    from forge_evidence import LEDGER, _current, _events

    event = next(
        (e for e in _events(src.root) if e["id"] == key and e["kind"] == "learn"),
        None,
    )
    if (
        not event
        or not _current(src.root, event)
        or {"synthetic", "synthetic_unknown"} & set(event["limits"])
    ):
        raise ValueError("Select a current, non-synthetic lesson from evidence list")
    src.add(LEDGER / f"{key}.json")
    for path, digest in event["files"].items():
        if digest is None:
            if src.present(path):
                raise ValueError("Lesson changed while preparing the round")
        else:
            src.add(path, digest)
    return (
        f"## Researcher's proposed revision · {key}\n"
        f"Scope · {event['scope']} · {event['status']}\n"
        f"Sources · {', '.join(sorted(set(event['source_types'].values())))}\n"
        f"Earlier prediction or control · {event['before']}\n"
        f"Revision to test · {event['after']}\n"
        f"Limits · {', '.join(event['limits']) or 'recorded comparison only'}\n"
        f"{follow_up(event)}\n"
    )


def atlas_contrast(ids):
    """Compare the first observation with each rival using common diagnostics, if any."""
    data = forge_atlas.load().connect(ids)
    anchor, *others = data["entries"]
    contrasts = []
    for other in others:
        pair = [anchor["id"], other["id"]]
        shared = [d for d in data["diagnostics"] if set(pair).issubset(d["entries"])]
        if shared:
            question = (
                f"Can {pair[0]} and {pair[1]} come apart under the same measurement "
                f"({shared[0]['title']})? Predict both outcomes when only one state variable changes."
            )
        else:
            question = (
                f"What common observable would make {pair[0]} and {pair[1]} comparable? "
                "First check the object, data and measurement site. The Atlas lists no shared diagnostic."
            )
        contrasts.append(
            dict(pair=pair, diagnostics=[d["ref"] for d in shared], question=question)
        )
    if not others:
        contrasts.append(
            dict(
                pair=[anchor["id"]],
                diagnostics=anchor["diagnostics"],
                question=f"What two processes could yield {anchor['id']} under the reported measurement? Change one assumption to separate them.",
            )
        )
    return dict(
        status="reading_only",
        revision=data["revision"],
        contrasts=contrasts,
        reading=forge_atlas.markdown(data),
    )


def format_contrast(data):
    questions = "\n".join("- " + c["question"] for c in data["contrasts"])
    return f"## Questions from Atlas · reading_only\n{questions}\n\n{data['reading']}"


def design_prompt(data):
    goal = (
        "Derive an operation that changes one outcome while preserving the other."
        if len(data["contrasts"][0]["pair"]) > 1
        else "Derive an operation that changes the observation under just one of the explanations."
    )
    return f"\n{goal} Identify its limiting case and a simpler control that would refute the need for it."
