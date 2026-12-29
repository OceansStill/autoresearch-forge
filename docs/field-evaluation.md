# Evaluating a pilot diagnostic

Suppose two designs would both pass the original review. Each requires at
least four eligible items from a target of ten. A separate ten-item pilot
finds zero eligible items for design A and ten for design B. Adding the
`coverage` check flags A and preserves B. If an independent assessment
later finds a coverage defect in A and confirms that B was feasible, the
extra check prevented one missed defect with zero additional false alarms.
The sample size for this comparison is **two designs**. The twenty pilot
items support the individual checks.

The [field learning workflow](field-learning.md) manages registration,
separation between phases, assessment and withdrawal. The evaluator below
performs only the paired comparison. It never starts an experiment, edits a
plan or writes to a team board.

## Freeze decisions

Prepare a workspace-relative JSON file such as `cases.json`. Each project
directory and plan path is relative to the workspace root, even when the
batch file lives in a subdirectory.

```json
{
  "cases": [
    {"id": "a", "project": "study", "plan": "study/a/run.json", "baseline": "pass"},
    {"id": "b", "project": "study", "plan": "study/b/run.json", "baseline": "pass"}
  ]
}
```

Use unique short IDs. Record the original review decision as `pass`,
`flag` or `uncertain` before seeing the extra diagnostic or the outcome.
The batch accepts only the fields shown. Keep outcomes and proposed answers
out of the inputs. Retain evidence for the original decision separately.

Each plan follows the [pilot feasibility format](feasibility.md). Both
example plans can use the same text when each has its own local inputs.

```json
{
  "feasibility": "checks.json",
  "usage": [{"source": "targets.json", "role": "evaluation", "arms": ["base", "test"]}]
}
```

For the example, place the following in each `checks.json`.

```json
{
  "role": "pilot",
  "timing": "prospective",
  "independent": true,
  "source": "pilot.json",
  "checks": [{"kind": "coverage", "field": "eligible", "stat": "rate", "ge": 4}]
}
```

Each `targets.json` contains ten sample identities. Each `pilot.json`
contains ten different identities with an extra binary `eligible` field.
Use stable IDs across exports. All four sets in this example are disjoint.
For a runnable synthetic check in a temporary directory, run
`python3 -B -m unittest discover -s tests -p test_field_eval.py` in the checkout.

The evaluator reruns the complete feasibility calculation with the plan's
thresholds and uncertainty adjustment. Only checks of the proposed kind
affect the paired decision. Supported kinds are `coverage`, `balance`,
`control` and `positive_control`. Apply the first matching rule below.

| Condition | Candidate decision |
| --- | --- |
| Baseline already flags the design | `flag` |
| Any check of the proposed kind fails | `flag` |
| No such check exists, or any matching result is missing or uncertain | `uncertain` |
| All matching checks pass | Keep the original decision |

The table describes the original point-estimate candidate. After a rejection
involving additional false alarms, an interval variant can add a flag only
when the full interval misses the limit. A point miss with an interval
crossing the threshold leaves the baseline in place for that check. Missing
intervals on failed checks and uncertain companion checks still require
abstention unless another check gives a definite flag. Existing baseline
flags and the original feasibility check stay in force.

A batch is prospective only when every case declares prospective,
independent pilot evidence, uses a nonempty target sample and includes the
proposed kind. This describes the source and design. Inspect the decisions
separately for missing measurements and imprecise estimates. A retrospective
case may reuse development samples within that case. The record reports
`overlap_n`. Prospective overlap, protected sources, conflicting provenance
and sample reuse across cases are rejected. Historical scores are descriptive
and cannot qualify a candidate for retention.

The snapshot contains SHA-256 digests of the batch, plans, check files,
pilot observations and usage manifests. It counts each pilot unit once and
includes selected usage identities across all roles and arms after filtering
and slicing. `sample_keys` includes equivalent spellings of fixed splits and
pinned revisions. The extra `legacy_keys` allow conservative comparisons with
old records that omitted revisions. Current records distinguish genuinely
different revisions. Identity hashes can still disclose low-entropy IDs by
enumeration. Keep the snapshot private.

## Score independent outcomes

Use one outcome per case. A `defect` means a documented design problem
undermined the planned test. A `viable` design could perform the intended
test, including a test that returned a negative scientific result. Use
`uncertain` when evidence cannot distinguish the two. A canceled job alone
does not establish a defect. Assess outcomes independently of pilot scores.

For local integration, the two pure evaluation steps accept the following
inputs. The illustrative labels belong to the synthetic example. Use the
team workflow to commit and review actual assessments.

```python
from forge_field_eval import freeze_cases, score_cases

frozen = freeze_cases(workspace, "cases.json", "coverage")
report = score_cases(frozen, {"a": "defect", "b": "viable"})
```

Each arm reports a matrix with outcomes as rows and decisions as columns.
`tp` and `fp` count flags on defective and viable designs respectively.
`fn` and `tn` count explicit passes on the same two groups. The stricter
`misses` count includes every defective design that received a pass or an
abstention. The fixed rule requires all of the following in each batch.

- Every case has a resolved outcome. Both outcome classes are present.
- The candidate misses strictly fewer defects and raises no additional
  false alarms. At least one viable design receives a pass.
- No previously decided design becomes uncertain. The candidate makes a
  definite decision on more than half the cases in each outcome class.

The report lists every failed condition. A passing score describes only
this paired set of designs. Small batches provide no significance guarantee,
estimate of publication success or proof that the intervention improves
scientific discovery. Project affiliation, independence, timing and the
quality of the assessment require human review. The software can check
declared identities and file contents but cannot detect all related samples
or undisclosed exposure.
