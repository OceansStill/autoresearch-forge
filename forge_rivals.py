"""Compare declared predictions and construct synthetic counterexamples offline."""

from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys


MAX_BRANCHES = 100_000
MAX_INPUT = 1 << 20


def _label(value):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 256
        or value.strip() != value
        or not value.isprintable()
    ):
        raise ValueError(
            "Use trimmed, printable names and outcomes of 1 to 256 characters"
        )
    return value


def _cells(row):
    if not isinstance(row, dict):
        raise ValueError("Expected an object mapping controls to outcomes")
    cells = {}
    for control, value in row.items():
        _label(control)
        if value is None:
            cells[control] = None
            continue
        labels = value if isinstance(value, list) else [value]
        outcomes = frozenset(_label(item) for item in labels)
        if not outcomes or len(outcomes) != len(labels):
            raise ValueError("Use distinct outcomes or null for an unknown prediction")
        cells[control] = outcomes
    return cells


def _minimum(pairs):
    """Cover each pair with one separating control. Return None on search cutoff."""
    choices = sorted((p["controls"] for p in pairs), key=len)
    covers = {}
    for index, names in enumerate(choices):
        for name in names:
            covers[name] = covers.get(name, 0) | (1 << index)

    # Each bit is an uncovered pair. Any complete solution must choose at least
    # one of the controls for its first pair. Reuse identical remaining problems.
    memo = {0: ()}
    branches = 0

    def solve(mask):
        nonlocal branches
        if mask in memo:
            return memo[mask]
        first = (mask & -mask).bit_length() - 1
        best = None
        for control in choices[first]:
            branches += 1
            if branches > MAX_BRANCHES:
                return None
            tail = solve(mask & ~covers[control])
            if tail is None:
                return None
            candidate = tuple(sorted((control, *tail)))
            if best is None or (len(candidate), candidate) < (len(best), best):
                best = candidate
                if len(best) == 1:
                    break
        memo[mask] = best
        return best

    solution = solve((1 << len(choices)) - 1)
    return list(solution) if solution is not None else None


def _compare(left, right, predictions, controls, observed):
    result = {
        key: [] for key in ("controls", "same", "overlap", "unknown", "inconclusive")
    }
    for key in controls:
        a, b = predictions[left].get(key), predictions[right].get(key)
        if a is None or b is None:
            field = "unknown"
        elif a == b:
            field = "same"
        elif a & b:
            field = "overlap"
        elif key in observed:
            # A set-valued observation is still compatible with both rows.
            field = "inconclusive"
        else:
            field = "controls"
        result[field].append(key)
    return dict(pair=[left, right], **result)


def _witnesses(pairs, predictions, observed):
    """One concrete counterexample per pair to identification by one outcome."""
    for pair in pairs:
        left, right = pair["pair"]
        shared = pair["same"] + pair["overlap"]
        for control in sorted(shared, key=lambda name: (name not in observed, name)):
            common = predictions[left][control] & predictions[right][control]
            if control in observed:
                common = common & observed[control]
            if not common:
                continue
            probe = next(iter(pair["controls"]), None)
            yield dict(
                pair=[left, right],
                control=control,
                shared_outcome=min(common),
                observation_compatible=control in observed,
                separating_control=probe,
                contrasting_outcomes={
                    name: min(predictions[name][probe]) for name in (left, right)
                }
                if probe
                else {},
                role="logical_example_only",
            )
            break


def analyze(spec):
    """Return a JSON-ready design comparison without changing the input or any files."""
    fields = {"predictions", "observations", "focal", "synthetic"}
    if not isinstance(spec, dict) or set(spec) - fields:
        raise ValueError("Expected a prediction matrix. Check the top-level fields")
    rows = spec.get("predictions")
    if not isinstance(rows, dict) or not 2 <= len(rows) <= 32:
        raise ValueError("Declare 2 to 32 rival explanations in predictions")
    predictions = {_label(name): _cells(row) for name, row in rows.items()}
    controls = sorted(set().union(*predictions.values()))
    if len(controls) > 128:
        raise ValueError("Use at most 128 controls per comparison")
    focal = spec.get("focal")
    if focal is not None and _label(focal) not in predictions:
        raise ValueError("The focal explanation must be a row of predictions")
    if "synthetic" in spec and type(spec["synthetic"]) is not bool:
        raise ValueError("The synthetic flag must be a boolean")
    observations = _cells(spec.get("observations", {}))
    if observations.keys() - set(controls):
        raise ValueError("Every observation needs a declared control")
    observed = {key: values for key, values in observations.items() if values}
    contradictions = {}
    missing = {}
    for name, row in sorted(predictions.items()):
        for key, values in sorted(observed.items()):
            if row.get(key) is None:
                missing.setdefault(name, []).append(key)
            elif not row[key] & values:
                contradictions.setdefault(name, []).append(key)
    compatible = sorted(predictions.keys() - contradictions.keys())
    pairs = [
        _compare(left, right, predictions, controls, observed)
        for left, right in combinations(compatible, 2)
        if focal is None or focal in (left, right)
    ]
    unresolved = [item["pair"] for item in pairs if not item["controls"]]
    minimum = None
    if not compatible:
        status = "inconsistent"
    elif focal in contradictions:
        status = "focal_contradicted"
    elif len(compatible) == 1:
        status, minimum = "single_compatible", []
    elif unresolved:
        status = "insufficient"
    else:
        minimum = _minimum(pairs)
        status = "needs_control" if minimum is not None else "search_limit"
    return {
        "status": status,
        "focal": focal,
        "synthetic": spec.get("synthetic"),
        "compatible": compatible,
        "contradictions": contradictions,
        "missing_predictions": missing,
        "pairs": pairs,
        "counterexamples": list(_witnesses(pairs, predictions, observed)),
        "unresolved_pairs": unresolved,
        "minimum_controls": minimum,
        "selected_predictions": {
            key: {
                name: sorted(predictions[name][key])
                if predictions[name].get(key)
                else None
                for name in compatible
            }
            for key in minimum or []
        },
        "scope": "Declared outcomes only. Compatibility can reflect a missing prediction. "
        "Check measurement precision, omitted rivals and causal assumptions separately.",
    }


def _example(key, claim, construction, values, control, limitation, initial, probe):
    baseline, shared, observed = initial
    test, proposed, rival, measured = probe
    return {
        "id": key,
        "synthetic": True,
        "claim": claim,
        "construction": construction,
        "values": values,
        "control": control,
        "limitation": limitation,
        "spec": {
            "synthetic": True,
            "focal": "claim",
            "predictions": {
                "claim": {baseline: shared, test: proposed},
                "simple": {baseline: shared, test: rival},
            },
            "observations": {baseline: observed},
        },
        "measured_control": {test: measured},
    }


def _linear():
    # The donor continues the previous displacement. Rotate it for a control.
    h, donor = (1, 2), (2, 1)
    rotated = (-donor[1], donor[0])

    def score(offset, step):
        x = offset[0] + 2 * (h[0] + step[0])
        y = offset[1] + h[1] + step[1]
        return donor[0] * x + donor[1] * y

    offsets = ((1, -1), (-2, 4))
    scores = [[score(a, donor), score(a, rotated)] for a in offsets]
    gaps = [d - r for d, r in scores]
    difference = gaps[0] - gaps[1]
    return _example(
        "shared_linear_response",
        "A positive donor advantage requires the donor effect to vary across the two prefixes.",
        "Use F_p(x,y) = a_p + (2x,y) with offsets (1,-1) and (-2,4). At (1,2), "
        "dot the output with the previous step (2,1) after adding that same step "
        "or its equal-length rotation (-1,2) to the input.",
        dict(scores=scores, donor_gaps=gaps, paired_difference=difference),
        "Repeat both additions at the same state under a second prefix and subtract the gaps.",
        "A zero difference here leaves effects along other directions open.",
        ("donor_gap", "positive", "positive" if gaps[0] > 0 else "nonpositive"),
        (
            "paired_difference",
            "nonzero",
            "zero",
            "zero" if difference == 0 else "nonzero",
        ),
    )


def _majority():
    colors = ["red"] * 4 + ["blue"] * 2
    majority = Counter(colors).most_common(1)[0][0]
    # Each entity receives two views. The predictor retains just one color code.
    codes = [(majority, majority) for _ in colors]
    trials = sum(map(len, codes))
    stable = sum(a == b for a, b in codes)
    correct = sum(code == color for pair, color in zip(codes, colors) for code in pair)
    by_code = {}
    for entity, pair in enumerate(codes):
        for code in pair:
            by_code.setdefault(code, Counter())[entity] += 1
    hits = sum(max(counts.values()) for counts in by_code.values())
    return _example(
        "majority_shortcut",
        "Stable color predictions above half accuracy require entity information.",
        "Give four red and two blue entities two views each. Store and predict only "
        "the majority color. For each stored code, guess its most common entity.",
        dict(
            entities=len(colors),
            trials=trials,
            stable_pairs=stable,
            color_hits=correct,
            best_entity_hits=hits,
        ),
        "Decode identity from the stored code with equal exposure per entity.",
        "The calculation bounds identity decoding from this code alone.",
        (
            "stable_above_half",
            "yes",
            "yes" if stable == len(colors) and 2 * correct > trials else "no",
        ),
        (
            "identity_decoding",
            "above_chance",
            "chance",
            "chance" if hits * len(colors) == trials else "above_chance",
        ),
    )


def _readout():
    states, delta = [-2, 2], 0.25
    outputs = [x**2 for x in states]
    slopes = [((x + delta) ** 2 - (x - delta) ** 2) / (2 * delta) for x in states]
    return _example(
        "equal_readout",
        "Two states with the same scalar readout must respond alike to a local edit.",
        "Read out x squared at -2 and 2. Use a centered difference with step 0.25.",
        dict(outputs=outputs, slopes=slopes),
        "Perturb both states symmetrically and compare their local slopes.",
        "Different local slopes leave the source of the states unknown.",
        ("outputs", "equal", "equal" if outputs[0] == outputs[1] else "different"),
        (
            "slopes",
            "equal",
            "different",
            "different" if slopes[0] != slopes[1] else "equal",
        ),
    )


def counterexamples():
    """Construct numerical witnesses to failed implications, without empirical data."""
    return [_linear(), _majority(), _readout()]


def _object(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate key in the prediction matrix")
    return result


def load_spec(path):
    """Read bounded UTF-8 JSON with unique keys. Callers validate their own fields."""
    if path == "-":
        data = sys.stdin.read(MAX_INPUT + 1).encode("utf-8")
    else:
        source = Path(path).expanduser()
        if not source.is_file():
            raise ValueError("Use a regular JSON file or - for standard input")
        with source.open("rb") as stream:
            data = stream.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise ValueError("Use a prediction matrix of at most 1 MiB")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_object)
    except RecursionError as error:
        raise ValueError("JSON nesting exceeds the matrix format") from error


def _run(args):
    examples = args.rival_action == "examples"
    report = counterexamples() if examples else analyze(load_spec(args.matrix))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif examples:
        print("Synthetic counterexamples only. No empirical evidence.")
        for row in report:
            print(f"\n{row['id']} · {row['claim']}")
            print(row["construction"])
            print(json.dumps(row["values"]))
            print(row["control"], row["limitation"])
    else:
        if report["synthetic"]:
            print("Synthetic matrix")
        print(
            report["status"], "· Compatible", ", ".join(report["compatible"]) or "none"
        )
        for key in ("contradictions", "missing_predictions"):
            for name, controls in report[key].items():
                print(f"{name} · {key} · {', '.join(controls)}")
        for pair in report["pairs"]:
            print(" vs ".join(pair["pair"]))
            if not pair["controls"]:
                print("  No separating control available")
            for key, names in pair.items():
                if key != "pair" and names:
                    print(f"  {key} · {', '.join(names)}")
        for example in report["counterexamples"]:
            print(
                "  Both "
                + " and ".join(example["pair"])
                + f" permit {example['control']} = {example['shared_outcome']}"
            )
        if report["minimum_controls"]:
            print("Minimum controls ·", ", ".join(report["minimum_controls"]))
            for control, row in report["selected_predictions"].items():
                print(f"  {control} · {json.dumps(row, ensure_ascii=False)}")
        print(report["scope"])


def register(commands):
    cli = commands.add_parser("rivals", help="Check rival predictions offline")
    actions = cli.add_subparsers(dest="rival_action", required=True)
    check = actions.add_parser(
        "check", help="Find a minimum set of separating controls"
    )
    check.add_argument("matrix", help="JSON file or - for standard input")
    examples = actions.add_parser(
        "examples", help="Construct synthetic counterexamples"
    )
    for action in (check, examples):
        action.add_argument("--json", action="store_true", help="Print JSON")
        action.set_defaults(handler=_run)
