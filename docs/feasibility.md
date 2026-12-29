# Check the pilot before a costly run

Suppose a planned study needs at least 40 stable, matched cases from 100
items. In an independent pilot of 100 items, 80 are stable and 80 have a
match. Only 60 satisfy both conditions. Forge counts the intersection on each
pilot item and reports uncertainty around the expected 60 eligible cases.
It also checks a positive control, a sham response and the distance between
matched pairs.

## Try the example

Run this in the Forge checkout. The script writes synthetic inputs into a
temporary directory. The check reads the files and prints JSON without
running an experiment or changing a team board.

```bash
w=$(mktemp -d)
python3 - "$w" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])

def save(name, value):
    (root / name).write_text(json.dumps(value, indent=2))

def item(i):
    return {"dataset": "toy", "split": "pool", "sample_id": i}

save("target.json", [item(i) for i in range(100)])
save("pilot.json", [
    dict(item(i + 100), cue=1, sham=0, stable=int(i < 80),
         matched=int(i >= 20), distance=(i % 2) / 10)
    for i in range(100)
])
save("checks.json", {
    "source": "pilot.json",
    "role": "engineering",
    "timing": "prospective",
    "independent": True,
    "checks": [
        {"kind": "positive_control", "field": "cue", "stat": "rate", "gt": 0.5},
        {"kind": "control", "field": "sham", "stat": "rate", "le": 0.1},
        {"kind": "coverage", "field": ["stable", "matched"], "stat": "rate", "ge": 40},
        {"kind": "balance", "field": "distance", "stat": "mean", "bounds": [0, 1], "le": 0.25}
    ]
})
save("run.json", {
    "feasibility": "checks.json",
    "usage": [
        {"source": "target.json", "role": "confirmation", "arms": ["base", "edit"]}
    ]
})
PY
python3 forge.py feasibility --plan "$w/run.json" --json
```

The example returns `allowed: true`. A design requiring 55 eligible items
would receive `uncertain` because the lower limit is below 55. A requirement
of 70 would receive `fail` because even the point estimate falls short.
Choose the threshold from the scientific design before seeing pilot responses.
These three thresholds illustrate the decision rule.

## Prepare the inputs

- Add `feasibility` to a [team run plan](team-runs.md). It names a JSON file
  relative to the plan. Its `source` names a JSON or JSONL pilot manifest
  relative to the check file. The same local path, size and sample identity
  rules apply as for team runs. The target manifest needs only identifiers
  and any fields used by the plan's sample selectors.
- Choose `pilot`, `engineering` or `development` as the source role. Use
  `prospective` for a check designed before observing the relevant outcomes,
  using material independent of the planned run. Use `retrospective` to
  replay an earlier failure for diagnosis. A retrospective report always
  blocks clearance, including when all its numeric checks pass.
- Supply one row per independent sampling unit. For example, collapse repeated
  measurements within one scene before export. Use stable identities across
  exports. Repeated pilot IDs are invalid, even with different kinds. Set
  `independent` to true only when pilot units are independent and separate
  from the planned population. Unknown independence, absent target identities
  and any overlap with planned items block clearance. Conflicting provenance
  and overlap with confirmation items suppress the measurement report.
- By default the projection uses the number of distinct target IDs in
  `usage`, after filtering and slicing. Multiple arms on one item count once.
  For mixed roles, specify `target_role` to select a role or provide a
  justified `target_n`. A positive integer `target_n` can reduce the population
  for the projection. It cannot exceed the selected pool. All planned items
  still participate in overlap checks.

## Read the audit

Each check uses one comparison from `ge`, `gt`, `le` or `lt`. All checks must
pass. For an absolute tolerance on a signed paired difference, export its
absolute value or declare both lower and upper limits on its mean. These
answer different questions. Include each control and covariate that the
planned inference relies on.

| Kind | What to measure |
| --- | --- |
| `positive_control` | A known response that verifies sensitivity to the intended signal. |
| `control` | A negative, sham, restoration or other comparison measured on the same units. |
| `coverage` | Binary eligibility for each unit. A list of fields requires every field to be true on the same unit. Set `ge` to a positive integer count. |
| `balance` | A matching diagnostic such as a pairwise distance or agreement rate. |

For `stat: rate` use binary values. Forge reports the success count and a
Wilson interval. A coverage check multiplies that rate and its limits by the
target size. This interval describes uncertainty in the **expected count**.
The realized count has additional sampling variability. Dependence, shifts
in the material distribution and rare subgroups require separate design work.

For `stat: mean` use finite measurements. Known population `bounds`, fixed
before seeing the sample, select a two-sided Hoeffding interval. Without
bounds, Forge uses a normal approximation with the sample standard error.
Small or skewed samples can make that approximation unreliable. A single
measurement or constant unbounded sample cannot establish precision.
For a paired contrast, export one paired difference per unit.

With *k* declared checks the two-sided intervals use a Bonferroni allocation
of 0.05 / *k* each. Wilson and normal intervals are approximate. The possible
check outcomes are `pass` when the entire interval satisfies the comparison,
`uncertain` when only the estimate clears it or precision is unknown, `fail`
when the estimate misses it, and `missing` for incomplete measurements or
an unresolved projection size. Missing values never shrink the denominator.

The command exits 0 only on clearance. Inspect `blockers` and `warnings` on
exit 1. The JSON report includes the plan hash, SHA-256 hashes of the local
inputs, a digest of the selected identities and roles, and the individual
thresholds, estimates, methods and intervals. The report cannot establish
when a rule was chosen, whether matching is scientifically adequate or
whether an omitted exposure occurred. Retain the original protocol and pilot
records for review. A pass carries no compute permission or confirmation
evidence.

## Use the team board

The standalone CLI checks the supplied plan in isolation. Use
`team check-run` to check registered exposures as well. When a plan declares
`feasibility`, the team commands recompute it and freeze the check file and
pilot inputs on reservation. The board also records pilot sample hashes for
future overlap checks. Plans without this field keep their existing team
workflow. Directly requesting a feasibility report on such a plan returns
`undeclared`.

For a local integration, call `forge_feasibility.check_plan(plan, directory)`
with the parsed plan and its parent directory. It returns a report or
`None` for an undeclared plan. Malformed inputs raise an exception. The
team adapter can inject a bounded `read(path)`, a `rows(data, suffix)`
identity parser, precomputed `samples` mapping identity digests to roles,
and an output set `pilot_ids`. The function performs no writes.
