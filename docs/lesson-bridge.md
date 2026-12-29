# Test a team observation in a proposal experiment

Suppose a pilot found that too few examples met two conditions together. A
`coverage` candidate can prompt a proposal author to count jointly eligible
examples and specify how many are needed to distinguish two predictions.
This tests a change in research practice. It cannot establish why the original
experiment produced its result.

## Export one lesson

Use the owner and the project selected when [recording the team candidate](field-learning.md).
The project needs a Forge plan, a question and a Research Wiki. Replace the example
policy ID with an ID from `policies`.

```bash
root=../workspace
project="$root/projects/a"
python3 forge.py team --root "$root" --as alice policies
policy=coverage-0123456789abcdef
python3 forge.py team --root "$root" --as alice export-lesson "$policy"
python3 forge.py evidence list "$project"
```

The JSON result contains a `lesson` ID. Repeating the export returns the same
ID. The project records the scoped revision in `research-wiki/forge/` and a
receipt in its `process/` directory. The original run, sample files, analyses
and evaluations stay in place. A stage change alone leaves the lesson ID intact.

## Compare proposals

Use an existing [evolution cohort](evolution.md#set-up-one-cohort) or initialize
one with fresh questions outside the project. Set `lesson` to the returned ID.

```bash
python3 forge.py evolve propose "$project" coverage1 --lesson "$lesson"
python3 forge.py evolve status "$project"
```

Each kind of observation selects a fixed design prompt. Authors receive the
generated design task without the team's raw analysis or project paths.

| Check | What the proposed prompt asks for |
| --- | --- |
| `coverage` | Count joint eligibility and specify a useful minimum. |
| `positive_control` | Predict a known response and identify an insensitive measurement. |
| `control` | Remove the proposed operation while holding other conditions fixed. |
| `balance` | Identify a nuisance variable, a balance test and a stopping condition. |

The default rehearsal can use a current candidate before retention. A cohort
initialized with `--prospective` requires explicit team retention first. The
generated proposal skill must then pass the cohort's own comparison before use.
Ordinary Wiki steps omit these lessons. They cannot serve as downstream
observations, Spark revision briefs, new evidence sources or memory exports.
A selector that depends on team process evidence stays in its source project.

Forge rechecks the committed team record, eligibility and input hashes when
reading the lesson and using an active proposal skill. Run the evolution commands
as the project's bound owner or from an unbound conversation. An explicit
`team --as` applies only to that command. A changed source, unavailable board,
withdrawal or rejected policy blocks reuse. Inspect `evolve status` and follow
the [recovery procedure](evolution.md#apply-follow-up-and-restore) for any
affected trial. Historical receipts remain available.
