# How did memory influence a decision?

Suppose a researcher intended to use a single baseline. A previous experiment
showed that the apparent improvement disappeared under a matched learning rate.
The researcher adds a control, documents why and later checks whether the same
problem recurred. A search, a documented change and a later observation each
answer a different question.

## Read the current picture

From the Forge checkout, set the workspace that owns the project. No command
below creates a team, refreshes the library or runs an experiment.

~~~bash
export FORGE_WORKSPACE=../workspace
python3 forge.py usage report
python3 forge.py usage report --as alice --json
~~~

A solo researcher can use cases without registering a team. A bound
conversation selects its member. Otherwise use `--as alice` consistently
to work with Alice's own registered project. The team counts describe her
visible records and receipts. Other members' private cases stay outside the
report. Repeated views of one board do not make separate datasets.

## Record a decision

Record one case per decision before the first lookup. Use a short unique ID
with letters, digits, dots, underscores or hyphens. All paths in a usage case
are relative to the workspace root. The project must have a current
`question.md` and `forge-plan.json`.

~~~bash
python3 forge.py usage start rates --project projects/optimizer \
  --before "Use the published baseline schedule." --tag control-gap
python3 forge.py memory search "matched schedule" --record rates
python3 forge.py usage status rates
~~~

Only the optional `--record` flag saves the references returned by a lookup.
Use any of the following in an open case, before deciding. Replace the example
IDs with eligible references from your own output.

| Lookup | What can be recorded |
| --- | --- |
| `memory search QUERY` or `memory trace ID` | Visible IDs within the requested limit or depth |
| `papers QUERY` or `papers --contrast AXIS` | Catalog and reading IDs, checked PDF hashes and pages, comparison fingerprints and archived reports |
| `step PROJECT STAGE` | The step's paper results, pending updates and design advice |
| `team --record rates board` or `team --record rates inbox` | Pending event IDs in the selected view. Text boards show at most six, JSON boards include the full pending list. |
| `team --record rates policies` or `team --record rates lessons` | Returned policy IDs and eligible run references |

`team` takes `--as` and `--record` before the action. Pass the actual project
path to `step`, for example `"$FORGE_WORKSPACE/projects/optimizer"`. Isolated
steps and paper searches with `--no-memory` cannot record cases. Set
`FORGE_MEMORY_CATALOG=papers/catalog.json` and point `FORGE_PAPERS` at
`"$FORGE_WORKSPACE/papers"` for [local paper retrieval](papers.md). The
usage commands recognize this catalog by default when present. A custom catalog
must be consistent across commands. Use `.forge-local/readings.json` in the
same workspace for optional shared notes.

Suppose the lookup returned `idea:matched-rate`. After writing the change
to a separate project document, quote its exact wording. Forge normalizes
whitespace before matching the excerpt and pins the document's file hash.

~~~bash
python3 forge.py usage decide rates --adopt idea:matched-rate \
  --reason "Schedule differences could explain the early lead." \
  --after "Add a matched learning-rate control." \
  --evidence projects/optimizer/decision.md
~~~

Classify any returned IDs once with `--read`, `--reject`, `--defer` or
`--adopt`. Repeat the flag for additional sources. Use `--unchanged --reason
"Existing controls already cover the issue."` alone if no classification
is needed. A change requires an adopted ID, a rationale and an excerpt
different from the starting plan. A referenced source cannot serve as its
own decision record. Use short, stable UTF-8 decision and review documents
in the project, up to 1 MiB each. Keep hidden samples and private content out.

An exported lesson and the underlying policy can both be returned. The
policy must be retained by the owner of this project before it can be
recorded as adopted. This command never votes for a proposal, modifies
receipts, approves a trial or changes the [evaluation process](field-learning.md).

## Follow up once

For a manual check, use a second document. Its feedback is reported separately.

~~~bash
python3 forge.py usage outcome rates --evidence projects/optimizer/review.md \
  --note "The review confirmed matching schedules." \
  --recurrence no --feedback useful
python3 forge.py usage report --json
~~~

For a registered experiment, add `--plan runs/pilot/aris-plan.json` to
the original `usage decide` command **before** results exist. The plan can
be unregistered or reserved by the same member. Choose a tag at start from
`control-gap`, `claim-scope`, `late-review` or `scope-correction`. The default
`other` accepts manual follow-up only. Once the [registered run](team-runs.md)
is completed, use `python3 forge.py usage outcome rates --run pilot` in that
same member view. Imports and manual overrides cannot fill a linked outcome.

The linked path checks the original plan, completion record, reports and
`aris-impact.json` beside the plan. That file describes process feedback.
For example, a review may have detected a missing control during the audit.

~~~json
{
  "evidence": "checks/review.md",
  "sha256": "<SHA-256 of that review file>",
  "recurrence": {"control-gap": true},
  "detected_at": {"control-gap": "audit"},
  "reminders": {"control-gap": "missed"}
}
~~~

Evidence here is relative to the run directory. Use an existing review,
separate from registered inputs. Omitted answers stay unknown.
A detection stage requires a recorded recurrence. Reminder responses may
be `useful`, `duplicate`, `irrelevant` or `missed`. A failed audit can inform
process feedback and remains excluded from scientific support.

## Read the denominators

- `prospective` covers opted-in cases in this view. A lookup can return no
  eligible references. Repeated returns of one ID count once per case in
  `references`. Unclassified references stay separate. `by_policy` groups a
  policy and its export once per case.
- The change rate divides documented changes by recorded decisions. Cases
  without an adopted ID contribute to the unchanged group. Decisions with
  both peer and policy sources can contribute to both breakdowns.
- Linked feedback counts cases. Recurrence counts one vote per study and
  issue tag, falling back to the run ID when the study ID is absent. Any
  positive observation counts as recurrence. A negative requires every
  linked observation in that group to be negative. Mixed decision groups
  stay separate. Missing follow-ups appear under `waiting`. Unknown votes
  are excluded from rates, and empty denominators produce `null`.
- `team` counts visible notices, valid responses, direct links, sample
  overlaps, recorded pilots and policy stages. Receipt adoption rates
  use valid responses. Visibility alone says nothing about reading.
  Replay, held-out and shadow counts describe recorded batches.
- `impact` summarizes visible historical process feedback, including runs
  that predate tracking. A linked case can refer to one of those runs.
  The two sections must never be added together. `memory` shows current
  coverage, unresolved checks and completed reports awaiting archival.

The starting plan and the stated reason are self-reports. Hashes verify
source consistency. They cannot establish that a human read a result,
that a change was necessary, or that it prevented an error. To measure
benefit, predefine a comparison on independent tasks, track missed
defects and false alarms and account for shared inputs.

## Local records and corrections

`usage status` and `usage report` are read-only. A changed project, source,
decision document, visibility rule or linked outcome can invalidate an
entire case. The report shows excluded counts without disclosing those
records. To withdraw an entry use `usage retract rates --reason "Superseded"`.
Start a fresh case for further lookups after a decision. Earlier events and
withdrawals remain in local history.

Private histories live in `.forge-local/usage/`. Only explicit case fields,
reference IDs, verification metadata and outcomes are stored. Search
queries, retrieved passages and personal assistant memories are not copied.
Avoid sensitive material in free text and keep these files and exports
private. Writer locking, atomic replacement and a checksum chain detect
concurrent edits and accidental damage. Team views assume cooperative local
users. File checks cannot authenticate an author or detect restoring an
entire older snapshot. No cases are inferred from earlier activity.
