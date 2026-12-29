"""Choose the next scientific question using scoped evidence and selected reading."""

import forge_atlas


def follow_up(event):
    """Suggest a change to the question or comparison, never a scientific verdict."""
    limits = set(event["limits"])
    if {"synthetic", "synthetic_unknown"} & limits:
        return "Fixture or unknown origin. Check provenance before research use."
    if "source_check" in limits:
        return "Does the matching content come from the same measurement? Check provenance before drawing on the audit or counting a new result."
    if "audit_limited" in limits:
        return "Which audited input or unsupported claim needs a separate check before using this revision?"
    if "conflict" in limits or any(
        r.get("seed_disagreement") for r in event.get("runs", [])
    ):
        return "Where do the accounts disagree? Match data, seeds and horizons before changing the prediction."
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


def _history_questions(root, records, covered):
    """Contrast explicitly linked revisions across the ledger, at most once per candidate."""
    from forge_evidence import _claim_key, _comparison, _current, _phrase

    anchors = {}
    suggested = set()
    for event in reversed(records):
        track = event.get("track")
        if (
            track in suggested
            or event["kind"] != "learn"
            or not event.get("claim_id")
            or event["id"] in covered
            or event["status"] not in {"failed-prediction", "observation"}
            or set(event["limits"]) - {"validation_only", "final_evaluation=unmeasured"}
        ):
            continue
        kinds = set(event["source_types"].values())
        if kinds == {"study_report"} and len(event["runs"]) == 1:
            run = event["runs"][0]
            if not run.get("conditions") or run.get("seed_disagreement"):
                continue
        elif kinds == {"researcher_note"} and not event["runs"]:
            run = None
        else:
            continue
        if not _current(root, event):
            continue
        key = (_claim_key(event), bool(run))
        latest = anchors.setdefault(key, event)
        if latest is event:
            continue
        hashes = {event["files"][k] for k in event["sources"]}
        if any(latest["files"][k] in hashes for k in latest["sources"]):
            continue
        studies = []
        differences = []
        boundary = "Check that these researcher notes use the same controls and measurement first."
        if run:
            other = latest["runs"][0]
            if run["id"] == other["id"]:
                continue
            studies = [run["id"], other["id"]]
            a, b = _comparison(run), _comparison(other)
            differences = [field for field in a if a[field] != b[field]]
            boundary = f"Compare validation {run['metric']} at the recorded window {a['window']} with the same controls. Final performance remains open."
        if differences:
            changes = ", ".join(
                f.replace("grid_sha256", "training grid").replace("_", " ")
                for f in differences
            )
            direction = "reconcile"
            question = (
                f"Studies {studies[0]} and {studies[1]} differ in {changes}. "
                f"Would «{event['after']}» and «{latest['after']}» still hold under the same conditions? "
                "Align the measurement and vary one condition at a time. Which outcome would reverse, and which would persist? Keep the studies separate."
            )
        elif _phrase(event["after"]) != _phrase(latest["after"]):
            direction = "deepen"
            question = (
                f"Which revision of «{event['before']}» survives a matched test, "
                f"«{event['after']}» or «{latest['after']}»? {boundary} "
                "Find one input where they predict different outcomes. State both predictions and the observation that would rule each out."
            )
        else:
            continue
        suggested.add(track)
        yield dict(
            direction=direction,
            lessons=[event["id"], latest["id"]],
            scope=latest["scope"],
            candidate=track,
            claim_id=latest["claim_id"],
            question=question,
            studies=studies,
            differing_conditions=differences,
        )


def propose_questions(root, records, pairs):
    """Suggest research moves from the same scoped ledger used for the step.

    A pair is supplied by the existing comparability check. Never infer a pair
    from counts, duplicated prose, or another candidate's results.
    """
    from forge_evidence import _current, _step_entries

    by_id = {e["id"]: e for e in records}
    moves = []
    covered = set()
    for first, second in reversed(pairs):
        a, b = by_id[first], by_id[second]
        if any(
            run.get("seed_disagreement") for event in (a, b) for run in event["runs"]
        ):
            continue
        if first in covered or second in covered:
            continue
        covered.update([first, second])
        compare = (
            f"Contrast «{a['after']}» with «{b['after']}» under one matched control."
            if a["after"] != b["after"]
            else f"Find a rival to «{b['after']}» that makes a different prediction."
        )
        moves.append(
            dict(
                direction="pivot",
                lessons=[first, second],
                scope=b["scope"],
                candidate=b.get("track"),
                claim_id=b.get("claim_id"),
                question=(
                    f"After «{a['fix']}» and «{b['fix']}» missed «{b['before']}», "
                    f"what would still explain the observations without «{b['premise']}»? "
                    f"{compare} "
                    "Check the original reports before changing direction."
                ),
            )
        )
    for move in _history_questions(root, records, covered):
        moves.append(move)
        covered.update(move["lessons"])
    for event in _step_entries(root, records, "learn"):
        limits = set(event["limits"])
        if event["id"] in covered or limits & {"synthetic", "synthetic_unknown"}:
            continue
        if not _current(root, event):
            continue
        before, after = event["before"], event["after"]
        if limits & {
            "conflict",
            "source_check",
            "audit_limited",
            "retrospective",
            "shared-control",
            "incomplete",
            "unmatched",
            "implementation",
            "comparison_unknown",
            "unknown",
            "unconfirmed",
        } or any(r.get("seed_disagreement") for r in event["runs"]):
            action = "reconcile"
            question = f"{follow_up(event)} Keep «{before}» and «{after}» open."
        elif limits & {"inconclusive", "undertrained", "horizon_sensitive"} or any(
            x.startswith("window=") for x in limits
        ):
            action = "deepen"
            question = (
                f"{follow_up(event)} Compare «{before}» and «{after}» at that horizon."
            )
        elif event["status"] == "failed-prediction":
            action = "deepen"
            question = (
                f"Which observation separates «{event['premise']}» from the explanation behind "
                f"«{after}»? Hold the strongest alternative to «{event['fix']}» fixed."
            )
        else:
            action = "broaden"
            question = (
                f"Where would «{after}» and «{before}» predict different outcomes? "
                "Change one condition or transfer the relation to another field. "
                "Specify which observable stays comparable and where the analogy breaks."
            )
        moves.append(
            dict(
                direction=action,
                lessons=[event["id"]],
                scope=event["scope"],
                candidate=event.get("track"),
                claim_id=event.get("claim_id"),
                question=question,
            )
        )
    return moves


def lesson_brief(src, key):
    """Include only a selected revision, with its scope and limits. Bind all source files."""
    from forge_evidence import _current, _events, bind_lesson, lesson_context

    event = next(
        (e for e in _events(src.root) if e["id"] == key and e["kind"] == "learn"),
        None,
    )
    if (
        not event
        or "process_rule" in event
        or not _current(src.root, event)
        or event.get("_pending_conflicts")
        or {"synthetic", "synthetic_unknown"} & set(event["limits"])
    ):
        raise ValueError("Select a current, non-synthetic lesson from evidence list")
    bind_lesson(src, event)
    return (
        f"## Researcher's proposed revision · {key}\n"
        f"Scope · {event['scope']} · {event['status']}\n"
        f"Sources · {', '.join(sorted(set(event['source_types'].values())))}\n"
        f"Earlier prediction or control · {event['before']}\n"
        f"Revision to test · {event['after']}\n"
        f"Limits · {', '.join(event['limits']) or 'recorded comparison only'}\n"
        f"{lesson_context(src.root, event)}"
        f"{follow_up(event)}\n"
        "Use the revision as a hypothesis. Name the prior prediction you would keep or change, "
        "the observation that justifies that choice and the resulting difference in the control.\n"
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
