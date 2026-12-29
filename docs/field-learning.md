# Learn design checks from audited runs

A study needs four examples that satisfy two conditions together. Each
condition looks common on its own, yet only one example qualifies. Forge can
propose counting joint eligibility on an independent pilot, projecting that
rate to the planned sample size and checking the uncertainty interval. The
question for the next round is whether this catches more flawed designs
without turning feasible designs away.

## Identify a candidate

One registered member can extract lessons, propose checks and replay history
in a single session. A different visible member can join later to score
the holdout and shadow assessments. Opening another conversation alone
does not establish independent review.

Use an existing [local team](team.md). In this example Alice owns the
[registered run](team-runs.md) `first` and the project `projects/a`.
Paths in team arguments are relative to the workspace. Keep real material
outside the public checkout.

```bash
root=../workspace
python3 forge.py team --root "$root" --as alice lessons
python3 forge.py team --root "$root" --as alice lessons --run first
python3 forge.py team --root "$root" --as alice learn-run first --project projects/a
python3 forge.py team --root "$root" --as alice policies
```

`lessons` is read-only. A run with a separate historical pilot needs
`--pilot-plan replay/plan.json` on both the single-run scan and `learn-run`.
See [extraction and provenance](field-extraction.md). For new runs with a
[declared pilot](feasibility.md), use the following at completion to combine
registration and extraction in one board transaction.

```bash
python3 forge.py team --root "$root" --as alice finish-run first --status completed --learn-project projects/a
```

A passing audit and a reproducible threshold miss can create one candidate
per check kind. Warnings, unresolved measurements and unsupported claims
need inspection. The candidate identifies an observed design problem.
Attributing the underlying scientific cause takes separate evidence.
Repeating the same registration preserves its ID and trials.

## Diagnose history

Set `policy` to one returned ID. Prepare a [case manifest](field-evaluation.md)
with the original decision and the plan for each design. Use `uncertain` for
an unrecorded historical decision. One optional replay is available before
the first holdout. This can include the discovery case itself. Even a
perfect replay yields no credit toward retention.

```bash
policy=coverage-0123456789abcdef
python3 forge.py team --root "$root" --as alice replay-policy "$policy" --cases history/cases.json --outcomes history/outcomes.json
python3 forge.py team --root "$root" --as alice policies "$policy"
```

## Freeze decisions before opening assessments

A separate evaluator prepares the holdout outcome file. Use the following
format, replacing the placeholders with the SHA-256 of each evidence file.
Supply a different nonempty document for each design and one outcome per
case. A scientifically negative result can come from a viable design. A
documented design failure is a `defect`. Use `uncertain` for unresolved cases.
Set `independent` to false for a non-independent historical assessment.

```json
{
  "independent": true,
  "labels": {"a": "defect", "b": "viable"},
  "evidence": {"a": "holdout/review-a.json", "b": "holdout/review-b.json"},
  "sha256": {"a": "<digest of review-a.json>", "b": "<digest of review-b.json>"}
}
```

The evaluator gives Alice only the SHA-256 of the complete holdout outcome
file. Alice records it as `commitment` and freezes original and candidate
decisions on the same designs. Bob opens the outcomes after the freeze.
Each member runs their own commands.

```bash
python3 forge.py team --root "$root" --as alice freeze-policy "$policy" --phase holdout --cases holdout/cases.json --commitment "$commitment"
python3 forge.py team --root "$root" --as bob score-policy "$policy" --outcomes holdout/outcomes.json
```

A passing holdout permits a shadow comparison on a different project.
Freeze it before those samples appear in the run registry. Keep candidate
predictions out of the new project's actual decisions. Record independent
outcomes later. The shadow phase accepts no pre-existing commitment.

```bash
python3 forge.py team --root "$root" --as alice freeze-policy "$policy" --phase shadow --cases shadow/cases.json
python3 forge.py team --root "$root" --as bob score-policy "$policy" --outcomes shadow/outcomes.json
```

Both phases require at least two designs with prospective independent pilots,
fresh sample identities and projects separate from the source and earlier
phases. Include both viable and defective designs. The [fixed comparison](field-evaluation.md)
requires fewer misses, no extra false alarms and sufficient decisive calls in
both classes. Small panels test a workflow and provide limited evidence of
generalization. Neither score measures discovery success.

## Use or withdraw a decision

| State | Next action |
| --- | --- |
| `proposed` | Inspect the source, optionally replay, then freeze the holdout. |
| `holdout_pending` or `shadow_pending` | A different visible team member scores the frozen batch. |
| `holdout_passed` | Freeze a fresh shadow batch. |
| `ready` | The owner can run `retain-policy ID` explicitly. |
| `retained` | A verified reminder appears in the owner's source project at `step PROJECT design` with team context enabled. |
| `rejected` | Inspect the reasons. Resolved extra false alarms permit one `revise-policy ID` interval variant with new evaluation material. |
| `recheck` | Revisit changed or withdrawn evidence, inputs or evaluation code. Guidance is suppressed. |
| `rolled_back` | Inspect the history. Used evaluation material stays spent. |

```bash
python3 forge.py team --root "$root" --as alice retain-policy "$policy"
FORGE_WORKSPACE="$root" python3 forge.py step "$root/projects/a" design
```

To withdraw a check, use `rollback-policy ID --reason "assessment withdrawn"`.
Use `lessons` to inspect prior rejections and withdrawals during the next
round. A revision keeps its parent's record. Withdrawing the parent also
invalidates dependent guidance. For a separate test in the proposal workflow,
[export a project-local lesson](lesson-bridge.md). The original preflight,
review criteria, installed skills, scheduler permissions and project plans
stay unchanged.

## Trust and privacy

Use `--no-team` for blind work. Keep private projects, labels, reviewer
notes and the local board out of public history. Team identity is cooperative.
The `--as` option selects a view. A member name alone cannot guarantee a
fresh reviewer. Keep unopened evidence under separate access controls.
Digests check the recorded bytes. Humans still need to verify timing,
representative sampling, independent labels and hidden dependencies.
