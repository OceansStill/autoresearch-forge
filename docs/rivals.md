# Which controls distinguish the explanations?

Imagine a card with an ID, a color patch and a table assigning IDs to colors.
Three strategies give stable color predictions across repeated views. One looks
up the ID, one copies the patch and one always guesses the majority color.
Stability alone leaves all three explanations open.

Two proposed controls hide the ID or change the assignments and matching
patches while preserving class counts. Run this synthetic comparison from the
Forge checkout.

```bash
python3 forge.py rivals check - --json <<'JSON'
{
  "synthetic": true,
  "predictions": {
    "lookup":   {"views": "stable", "hide_id": "drops",     "reassign": "follows"},
    "patch":    {"views": "stable", "hide_id": "unchanged", "reassign": "follows"},
    "majority": {"views": "stable", "hide_id": "unchanged", "reassign": "constant"}
  },
  "observations": {"views": "stable"}
}
JSON
```

The minimum set is `hide_id` and `reassign`. Hiding the ID separates lookup
from the other two. Reassignment separates patch copying from a constant guess.
Adding `"focal": "lookup"` at the top level asks only about pairs involving
lookup, so `hide_id` suffices. If `hide_id` then gives `unchanged`, the lookup
row conflicts with the observation. Omit `focal` to compare the remaining rows.

## Write a matrix

Start with the strongest simple explanation you can construct. Include shared
predictions as well as disagreements. Define mutually exclusive outcome labels
for each control, including effect thresholds and uncertainty rules, before
examining outcomes. Document those choices in the protocol. The checker only
compares labels, so use consistent spelling, case and units across projects.

- `predictions` maps 2 to 32 explanation names to rows with up to 128 distinct
  controls across the matrix. Use trimmed, printable names and labels of 1 to
  256 characters. A string specifies one possible outcome. A
  nonempty list of distinct strings permits any listed outcome. An omitted cell
  or `null` means unknown. A literal `"?"` counts as an outcome.
- Optional `observations` maps declared controls to outcomes. A list represents
  ambiguity in a single measurement. Omit a measurement or use `null` for a
  proposed control. For a repeat with higher precision, declare a new control
  with its own predictions.
- Optional `focal` names a row. Optional `synthetic` records the supplied origin
  flag. Its absence leaves origin unknown. The checker never verifies provenance.

`python3 forge.py rivals check matrix.json` reads a UTF-8 JSON file. Use `-` for
standard input and `--json` for structured output. Inputs are limited to 1 MiB.
Duplicate keys and malformed inputs raise an error. Any valid report returns
exit code 0, including inconclusive comparisons. These commands operate offline
and leave projects, experiment records and the team board unchanged.

## Read the result

An explanation is `compatible` if no observed outcome set is disjoint from its
corresponding prediction. `contradictions` names the conflicting controls.
`missing_predictions` flags holes at measured controls. An empty row can remain
compatible through ignorance.

Each entry of `pairs` compares two compatible rows in scope. Only unmeasured
controls with disjoint predictions appear in `controls`. Other columns have
identical predictions (`same`), partly overlapping predictions (`overlap`),
missing cells (`unknown`) or an ambiguous measurement consistent with both
disjoint predictions (`inconclusive`). `unresolved_pairs` lists pairs with no
remaining separating control.

| Status | Interpretation |
| --- | --- |
| `needs_control` | `minimum_controls` is a smallest set covering every pair in scope. Inspect `selected_predictions` for the expected outcomes. |
| `insufficient` | At least one pair lacks a separating control. Check the missing predictions or specify a new intervention. |
| `single_compatible` | One row remains and `minimum_controls` is empty. Check for untested assumptions and missing rivals. |
| `focal_contradicted` | The focal row conflicts with an observation while another row remains compatible. |
| `inconsistent` | Every row conflicts with at least one observation. Check the measurements and the set of explanations. |
| `search_limit` | Each pair has a potential test, but the search exhausted its budget before establishing a minimum. |

The search minimizes the number of controls, with lexicographic tie breaking.
For one uncovered pair it tries each separating control and solves the
remaining pairs, reusing repeated subproblems. It stops after 100,000 branches.
`minimum_controls` is `null` whenever a complete recommendation is unavailable.
The calculation assumes controls can be combined and their outcomes measured
precisely. It ignores cost, statistical power and joint constraints between
outcomes. A minimum set can still be impractical or miss an unlisted rival.

## Recalculate three counterexamples

```bash
python3 forge.py rivals examples
python3 forge.py rivals examples --json
```

These are **synthetic counterexamples** to specific logical implications.
They provide no empirical evidence about a trained model or a real project.

| Example | Numerical check | What the control reveals |
| --- | --- | --- |
| `shared_linear_response` | Set `F_p(x,y) = a_p + (2x,y)` with offsets `(1,-1)` and `(-2,4)`. Add the previous step `(2,1)` or its equal-length rotation `(-1,2)` to `(1,2)`. Dot the result of `F_p` with `(2,1)`. | The score pairs are `(16,5)` and `(15,4)`. Both donor gaps equal 11. Subtracting the gaps gives zero because the linear response is shared. |
| `majority_shortcut` | Use four red and two blue entities with two views each. Store a constant red code. | All six view pairs agree and color accuracy is 8/12. An optimal identity guess from the code gets 2/12, exactly uniform chance. |
| `equal_readout` | Evaluate `x²` at `-2` and `2`. Compute the centered difference using step `0.25` at both states. | The readouts both equal 4 while the slopes are −4 and 4. A matched readout leaves local sensitivity open. |

The pure Python API accepts dictionaries so a caller can compare a shared
protocol without creating a file. Each example separates its initial observation
from the calculated control outcome.

```python
from forge_rivals import analyze, counterexamples

for case in counterexamples():
    spec = case["spec"]
    before = analyze(spec)
    observations = {**spec["observations"], **case["measured_control"]}
    after = analyze(dict(spec, observations=observations))
    print(case["id"], before["minimum_controls"], after["status"])
```

All three initially allow both rows. The synthetic control conflicts with the
specified claim in each case. Applying the logic to a real study requires
independent justification of the predictions, controls and observations.

### Counterexamples from your matrix

For each compatible pair with a shared prediction, `counterexamples` gives one concrete outcome allowed by both rows on one control. A measured control takes precedence when the shared outcome also fits the observation. If the two rows each fit a different value in a broad observation, Forge cannot use those values as a common outcome. A distinguishing follow-up, when available, includes one example value per rival. These are logical examples under the declared predictions. No observations are generated.
