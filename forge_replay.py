"""Offline transfer checks on complete, matched, previously measured alternatives."""

from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import mean

from forge_policy import next_edit, replicated

# No paths, executable skills or free-form instructions enter a proposal.
EDITS = ("context", "floor", "firsts")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate archive field or method")
    return data


def _ranks(scores):
    """Per observation, fraction of other methods beaten. Failed methods tie last."""
    if (
        not isinstance(scores, dict)
        or len(scores) < 2
        or not any(v is not None for v in scores.values())
    ):
        raise ValueError("Supply at least two methods and one measured score")
    if any(
        not k.strip()
        or (v is not None and (type(v) not in (int, float) or not isfinite(v)))
        for k, v in scores.items()
    ):
        raise ValueError("Use finite higher-is-better scores or explicit null failures")
    values = {k: v if v is not None else -float("inf") for k, v in scores.items()}
    return {
        k: mean(
            (v > other) + 0.5 * (v == other)
            for name, other in values.items()
            if k != name
        )
        for k, v in values.items()
    }


def _families(rows):
    """Replicates share task weight. Related tasks never cross a partition."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected an array of matched observations")
    arms = None
    tasks = {}
    families = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "family",
            "task",
            "context",
            "scores",
        }:
            raise ValueError("Expected family, task, context and scores")
        group, task, context = (row[k] for k in ("family", "task", "context"))
        if not all(
            isinstance(s, str) and s.strip() == s and s for s in (group, task, context)
        ):
            raise ValueError("Use nonempty stable IDs and a pre-outcome context")
        scores = _ranks(row["scores"])
        arms = arms or sorted(scores)
        if sorted(scores) != arms:
            raise ValueError("Every observation must cover the same method set")
        family, label, repeats = tasks.setdefault(task, (group, context, []))
        if (family, label) != (group, context):
            raise ValueError("A task must have one family and one context")
        repeats.append(scores)
    for key, (group, context, repeats) in sorted(tasks.items()):
        families[group].append(
            (context, {m: mean(r[m] for r in repeats) for m in arms})
        )
    if len(families) < 20:
        raise ValueError(
            "Need at least 20 task families. Folds and repeated questions do not count."
        )
    return families, arms, len(tasks)


def _fit(families, keys, methods, recipe):
    """Fit the candidate using only development families, one weight per family."""

    def pick(context):
        scores = defaultdict(list)
        for key in keys:
            rows = [r for c, r in families[key] if context is None or context == c]
            if not rows:
                continue
            for m in methods:
                scores[m].append(
                    mean(
                        (r[m] == max(r.values())) if "firsts" in recipe else r[m]
                        for r in rows
                    )
                )

        def utility(m):
            values = sorted(scores[m])
            if "floor" in recipe:
                values = values[: (len(values) + 1) // 2]
            return mean(values)

        return max(methods, key=utility)

    contexts = (
        sorted({c for k in keys for c, _ in families[k]}) if "context" in recipe else []
    )
    return dict(fallback=pick(None), by_context={c: pick(c) for c in contexts})


def _compare(families, keys, old, new):
    def value(rule, key):
        return mean(
            row[rule["by_context"].get(context, rule["fallback"])]
            for context, row in families[key]
        )

    pairs = {k: [value(old, k), value(new, k)] for k in keys}
    diff = [round(b - a, 12) for a, b in pairs.values()]
    wins = sum(d > 0 for d in diff)
    losses = sum(d < 0 for d in diff)
    delta = mean(diff)
    return dict(
        retain=2 * wins > len(keys) and delta > 0,
        reverse=2 * losses > len(keys) and delta < 0,
        unresolved=[],
        wins=wins,
        losses=losses,
        ties=len(keys) - wins - losses,
        mean_delta=delta,
        old=old,
        new=new,
        paired_ranks=pairs,
    )


def replay(raw):
    rows = json.loads(raw, object_pairs_hook=_unique)
    families, methods, tasks = _families(rows)
    keys = sorted(
        families,
        key=lambda name: sha256(("forge-replay-v1\n" + name).encode()).digest(),
    )
    # Four disjoint learn/test episodes. The fifth partition never proposes an edit.
    batches = [keys[i::5] for i in range(5)]
    recipe, history, rounds, tried = [], [], [], []
    for index in (0, 2):
        edit = next_edit([op for op in EDITS if op not in tried], history)
        tried.append(edit)
        candidate = [*recipe, edit]
        panels = []
        for batch in batches[index : index + 2]:
            train, test = batch[::2], batch[1::2]
            old, new = (_fit(families, train, methods, r) for r in (recipe, candidate))
            panels.append(dict(fit=train, **_compare(families, test, old, new)))
        result = replicated(*panels)
        previous = recipe
        if result["retain"]:
            recipe = candidate
        # Once spent, these episodes become development evidence. Estimate
        # which revision of the surviving generator to try on *fresh* episodes.
        if index == 0:
            for alternative in EDITS:
                if alternative in tried:
                    continue
                for panel in panels:
                    fit = panel["fit"]
                    base, changed = (
                        _fit(families, fit, methods, r)
                        for r in (recipe, [*recipe, alternative])
                    )
                    delta = _compare(families, panel["paired_ranks"], base, changed)[
                        "mean_delta"
                    ]
                    history.append((alternative, delta))
        rounds.append(
            dict(
                incumbent=previous,
                challenger=candidate,
                panels=panels,
                revision_evidence=history.copy() if index == 0 else [],
                **result,
            )
        )

    # Freeze choices before scoring the last block. Keep a rejected alternative
    # visible for error analysis. Nothing here is installed or used for training.
    fit = [k for part in batches[:4] for k in part]
    fixed, selected, last = (
        _fit(families, fit, methods, r) for r in ([], recipe, candidate)
    )
    return dict(
        source_type="retrospective",
        archive_sha256=sha256(raw).hexdigest(),
        scope="Archived method selection only. No proposal quality or creative gain inferred.",
        families=len(keys),
        tasks=tasks,
        observations=len(rows),
        methods=methods,
        rounds=rounds,
        recipe=recipe,
        final=_compare(families, batches[4], fixed, selected),
        last_candidate_diagnostic=_compare(families, batches[4], fixed, last),
    )


def register(actions):
    cmd = actions.add_parser(
        "replay", help="Replay a matched outcome archive without activating anything"
    )
    cmd.add_argument("archive", type=Path)
    cmd.set_defaults(
        handler=lambda args: print(
            json.dumps(replay(args.archive.read_bytes()), indent=2)
        )
    )
