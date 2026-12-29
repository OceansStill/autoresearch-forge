# Reading process observations from completed runs

Suppose a completed study used eight development units. A retrospective
check on four of them finds that only one qualifies for an analysis that
requires three. Forge can propose measuring coverage before a future study.
The replay cannot tell us why the original study produced its result.

To inspect existing records without changing the board, use a registered
member's view. The example assumes an existing run named `first`.

```bash
python3 forge.py team --root workspace --as alice lessons
python3 forge.py team --root workspace --as alice lessons --run first
python3 forge.py team --root workspace --as alice lessons --run first --pilot-plan replay/plan.json
```

The default scan skips live reservations and unfinished imports. It checks
the recorded inputs and the run directory's `EXPERIMENT_AUDIT.json`,
`aris-results.json` and `CLAIMS_FROM_RESULTS.md`. It reports missing evidence,
audit concerns, individual claim limitations and recorded sample reuse
visible to the selected member. It reruns any checks in the frozen plan.
A draft cannot establish an observation. Visible claim links can reveal
that the indexed source files have changed.

## Historical replay

An external [feasibility plan](feasibility.md) requires one selected run.
For the example, `workspace/replay/plan.json` contains the following.

```json
{
  "usage": [{"source": "subset.json", "role": "exploration", "arms": ["prior"]}],
  "feasibility": "checks.json"
}
```

In that directory, `checks.json` describes the historical measurement.

```json
{
  "source": "measured.json",
  "role": "development",
  "timing": "retrospective",
  "independent": false,
  "checks": [{"kind": "coverage", "field": "eligible", "stat": "rate", "ge": 3}]
}
```

Use the four registered identities in `subset.json`. In `measured.json`
include each identity once with its binary `eligible` field. Both sets must
belong to the source run. A confirmation unit cannot become a pilot
measurement by changing its role in the replay. Forge verifies old
registrations in their original identity schema and then reapplies the
current adapter's split and revision rules. It keeps all eight source units
and their aliases for later overlap checks.

The external view focuses on the recalculated checks. A saved report alone
cannot supply measurements. An optional `inputs.sha256` beside the replay plan
uses `sha256sum` text records with workspace-relative paths. Include the
registered plan, all three run reports, the replay plan and all its inputs.
If the receipt lists the adjacent `report.json`, its digest must match too.
Digests detect changes to recorded bytes. Sample IDs and digests cannot
authenticate how the historical measurements were produced.

## Reading the result

| Status | Interpretation |
| --- | --- |
| `eligible` | A point estimate missed a declared limit under a PASS audit. The check kind can enter candidate evaluation. |
| `review` | Inspect the observation manually. This includes WARN audits, missing measurements, imprecise estimates and general run diagnostics. |
| `blocked` | The source is unavailable, withdrawn, inconsistent, marked as a software exercise or failed its audit. |

The run plan, results, audit and external plan can each declare a software
exercise with a top-level `synthetic`, `software_fixture_only` or `rehearsal`
flag. Only a literal `false` clears an explicitly supplied flag. A description
of constructed research materials inside a study does not set these flags.

The [evaluation procedure](field-evaluation.md) tests whether a proposed
check improves future design decisions. Extraction alone gives no authority
to launch work, change a manuscript or treat a hypothesis as confirmed.
