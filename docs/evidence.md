# Reuse evidence across Forge steps

An architecture can lose early in training and win later. In the next study, the useful change might be to match update norms and compare both time points. Forge can record that change with the exact version of the evidence behind it. The scientist still judges what the evidence supports.

Use the commands below from the Forge checkout. Set `project` to a project created with `forge.py init`. All *input* paths are relative to the project or absolute paths inside it. Keep each native run in its own directory. These commands read existing results. They start no model, training run or search.

## Keep competing mechanisms in view

Imagine two explanations for a gain from additional recurrent steps. A model could preserve prior state selectively or simply take a smaller step. Keep both as hypotheses until a matched comparison distinguishes them. This example needs only a new local project and the built marketplace.

```bash
project=../state-study
python3 forge.py init "$project" --question "Design a recurrent cell with a learned state update" --through design
python3 forge.py evidence candidate "$project" retain \
  --operation "Gate the new state using the previous state" \
  --assumption "The model learns when prior evidence is useful" \
  --prediction "Selective gains survive matching mean update size" \
  --horizon "Compare steps 500 and 1000 after warmup"
python3 forge.py evidence candidate "$project" scale \
  --operation "Use a constant residual multiplier" \
  --assumption "Update size explains the full effect" \
  --prediction "Matching update size removes the gap" \
  --horizon "Use the same two checkpoints"
python3 forge.py step "$project" proposal
python3 forge.py step "$project" design --candidate retain --json
python3 forge.py evidence list "$project" --candidate scale
```

The overview keeps both operations, assumptions and predictions visible. Use distinct names for revisions. A card can cite project files with repeated `--source` options, including a revealed [Arena answer](discovery.md#independent-drafts) and verdict. Changing that source, the question or the workflow invalidates the link and its downstream lessons. Old records remain available in the ledger.

Use `--candidate retain` on `evidence spark` or `evidence review` to link a native record. With `step --candidate retain`, follow the printed paths in `handoffs/candidates/retain/` from proposal through decision. The question, early discovery notes, Atlas readings and Wiki remain shared. After a replan, both `step` and `doctor` check the selected branch for inherited notes. Revising one branch leaves other branches' warnings in place.

With no name, steps show the latest Spark and review for each candidate and up to three recent current lessons per candidate. Active corrections, replacements and contradictions remain visible even after newer notes arrive. The summary identifies the latest changed lesson and keeps pending reviews and objections visible when newer notes arrive. Earlier unlabelled Spark runs remain visible by run directory. Use `evidence list` to inspect every version.

### Attribute a training comparison

Suppose an experiment tests `retain` against a constant step size. The project can use that control when considering `scale`, but the experiment still tests `retain` only.

1. Before training, run `python3 forge.py train init "$project" --candidate retain` in a project without a training study. This records the card ID and name in the study. Complete the [training contract](training.md#connect-a-trainer) and check that the trainer actually implements the card.
2. After a report exists, use `evidence learn` with the report as a source. The lesson inherits the recorded candidate. Add `--candidate retain --role tested` to require that binding explicitly.
3. To cite the same report as a common reference, use `--candidate scale --role shared-control` on a separate lesson. Forge keeps the tested name and card ID alongside the recipient. A conflicting candidate name without the shared role is rejected.

For an older study or native index without a training-time binding, `--candidate` records a `retrospective` attribution. Shared controls and retrospective links cannot count toward a repeated candidate failure. A focused step filters evidence references. The project still shares one editable training contract and filesystem.

## Carry a mechanism into a derivation and novelty check

For a [managed round](spark.md), use the project-relative path `spark/ROUND/ANGLE/native`. Forge also checks the fixed problem, premise, selected source files, native query, cross-run context and literature cutoff. A managed proposal must link its generation receipt to the original inputs and outputs. These checks cannot establish model identity or isolation of the author contexts.

After using the native [Idea Spark](../adapters/researchstudio-idea/INSTALL.md) workflow in `$project/spark/run-01`, link the run once.

```bash
project=../architecture-study
python3 forge.py evidence spark "$project" spark/run-01
python3 forge.py evidence list "$project"
python3 forge.py step "$project" proposal
python3 forge.py step "$project" novelty
```

The project Wiki receives a reference for the observed native outcome.

- `proposal_only` identifies the candidate selected by the native skeleton receipt. The handoff checks the version-2 deterministic receipts for retrieval, skeleton, technical assembly, applicable technical repair, final assembly and publication. It verifies the candidate digest against `mechanism_record.json`. These checks establish file consistency only. The native reviewers still own scientific validation.
- `failed_validation`, `do_not_generate` and `needs_work` retain the negative outcome and a path to the reason. Preserve the original files. An incomplete run with no such marker cannot be imported as a proposal.
- For a derivation, use the linked candidate and the `sources` in the mechanism record. Check its `dataflow_status`. A trace from an earlier version may be stale. Write the proposed mathematical operation, assumptions and limiting cases in `handoffs/proposal.md` alongside the candidate digest. Changing that operation calls for a new native revision.
- For novelty, reuse the linked collision hits, post-revision evidence and retrieval coverage. Start a targeted comparison for any missing family. Respect the native `as_of` cutoff in historical studies. The CLI never automatically transmits a query. Removing the outer novelty step leaves native Idea Spark retrieval intact.

Absolute paths in native receipts refer to the original run location. Import in place. A missing or edited input requires checking the original or regenerating the affected native artifact.

## Preserve the original claim and integrity status

```bash
python3 forge.py evidence review "$project" \
  --contract idea-stage/docs/research_contract.md \
  --audit EXPERIMENT_AUDIT.json
python3 forge.py step "$project" decision
```

By default Forge reads the ARIS research contract from the path above or `docs/research_contract.md`. Omitting `--audit` uses `EXPERIMENT_AUDIT.json` if present. Missing audits become `unavailable`. When the audit includes `audited_input_hashes`, the bridge checks the referenced project files. Missing hashes leave the assessment provisional. A mismatch requires checking which run was audited. Preserve integrity warnings, the independent review status and the original claim separately. The handoff neither starts supplementary experiments nor upgrades provisional findings.

For example, `integrity=pass · acceptance=provisional · claims=C1 supported, C2 unsupported` leaves C2 unsupported. The decision summary and the `aris:result-to-claim` check in `doctor` include these fields, the family comparison and paths to the contract and audit. With other checks clear, `doctor` reports `check-claims` until acceptance is recorded as `accepted` and each listed claim has an ID and a `supported` impact. Check the original contract for omitted claims.

When a lesson cites `EXPERIMENT_AUDIT.json`, an ARIS review receipt or an input bound to a registered review, the Spark brief, shared material and local export carry the integrity status, acceptance, claim IDs and impacts, family comparison and input binding. A later review of the same files can add warnings to an existing lesson. Forge labels unresolved reviews `audit_limited` and excludes these lessons from repeated-failure counts. Raw claim text and review notes stay local. Review the original audit before using the revision.

For example, suppose an audit finds claim C1 unsupported after a lesson and its follow-up have already been recorded. Both now carry that judgment. If the contract changes, both become unavailable for Spark, export and new derivations. Restoring the original inputs restores the link. To work under a revised contract, check the audit, register the review again and record a fresh lesson. A new receipt leaves earlier bindings intact.

Forge matches reviewed files by project path and content hash within the same question and workflow. A different path with identical bytes gets a `source_check` reminder and cannot count towards a pivot. Verify its origin before treating it as an independent observation. The reminder carries the review ID without transferring the judgment.

## Change a prediction or control

Use one `--source` per measured comparison. The example below is a hypothetical study. Replace both paths, scope and conclusions with your actual records. The paths may also point to local [training reports](training.md) under `training/runs/STUDY_ID/report.json` or a local v3 index in `training/imports/`.

```bash
python3 forge.py evidence learn "$project" \
  --source results/early.md --source results/later.md \
  --scope "Same initialization and batches at two development horizons" \
  --before "Expect larger updates to improve both horizons" \
  --after "Match update norms and compare both horizons separately" \
  --reason observation
python3 forge.py evidence list "$project"
python3 forge.py step "$project" directions
```

For Forge training, pass the study report or a versioned `report-*.json` in the same directory. A single trial receipt, request or log cannot establish a comparison. If the study binds a custom implementation, its hash must agree across the report, finished receipts and any local study snapshot. Even a complete study retains `validation_only` and `final_evaluation=unmeasured`. When a candidate's difference against a given reference changes sign within the same tuning setting, `horizon_sensitive` identifies that comparison for review. A sign change alone says nothing about significance. The bridge keeps comparisons from different studies separate.

An imported v3 index retains its native evaluation status, including `unverified` and `not_qualified`. The lesson records the imported snapshot. It does not revalidate the native run or establish the origin of the data. Recheck qualification with the native validator before drawing conclusions. Forge checks any attached project context against the current question and workflow.

Use `--reason undertrained`, `implementation` or `inconclusive` to retain uncertainty. Use `strategy` for a reusable procedure. The recorded scope limits every update. A short trial cannot settle long-term performance.

### Identify the source

Forge records a source type for each input. A plain note is a `researcher_note`. A minimal hand-written study summary without training details is a `researcher_summary`. A `study_report` records what the trainer reported. A `native_index` becomes `rechecked_native` only for a final rechecked as described below. File hashes detect edits. The researcher remains responsible for verifying how observations were obtained.

Use `evidence learn --synthetic` for demonstrations, especially when their format is ambiguous. Forge also recognizes JSON `"synthetic": true`, Markdown front matter such as `synthetic: true`, and explicit fixture labels such as a heading `# Synthetic fixture`. A marked source keeps the entire lesson local, including when mixed with real observations. Forge checks older lessons against their original files in memory and preserves their ledger IDs. Automatic detection cannot identify every unmarked simulation.

For Arena, a single fixture group in a report makes the whole report synthetic. Forge checks paired verdicts and other round files against the original conditions. A detached paired verdict with unknown provenance stays local. To cite a prior lesson, pass `--source research-wiki/forge/LESSON_ID.json`. The new record carries its parent's scope, limits, audit summaries and underlying file hashes. A `derived` record cannot supply another independent failure. Editing the original measurement invalidates all dependent lessons.

## Find a question across earlier observations

Suppose one note suggests matching update size and a later one suggests matching direction. On the same validation inputs, can two updates with identical norms and opposite directions separate the predictions? Write down the expected outcome for each account before testing.

Use the same `--claim-id` and scope when the notes concern the same prediction. Run `python3 forge.py step "$project" directions --json` or use `decision`. Forge searches beyond the recent summaries and proposes up to one extra comparison per candidate. Each suggestion in `next_questions` names both lesson IDs. It leaves the plan and Spark materials unchanged.

- For distinct researcher notes, check comparable measurements first. The question asks for one input where the revisions predict different outcomes. Different file hashes alone cannot establish independent observations or scientific disagreement.
- For two complete validation studies, `studies` gives both IDs. A difference in the comparison conditions produces a `reconcile` question with `differing_conditions`. Inspect the original studies to separate data order, compute and tuning when the training grid differs. Matching conditions allow a `deepen` question within the recorded learning window.
- The comparison keeps candidates, scopes, claims and kinds of evidence separate. Derived records, disputed seeds, incomplete comparisons and unresolved restrictions cannot supply a pair. The comparison alone never triggers a pivot.

## When two changes miss a prediction

The [premise reminder](discovery.md#repeated-failures) tolerates whitespace and a terminal period in English or Chinese. Keep units and mathematical symbols consistent. When two descriptions refer to exactly the same assumption **and** prediction, pass the same `--claim-id` to both `evidence learn` commands. This explicit link replaces text matching for that pair. Evidence must still agree on question, workflow, candidate and scope. Fix names, sources and study IDs must be distinct.

Two runs at step 1000 may have seen 256,000 and 4,096,000 tokens. Forge keeps those observations separate. For reported training comparisons it checks the metric and direction, covered window, splits, source revision, reference methods, tuning grid, seeds, data order, cumulative exposure, compute and units at the planned checkpoints. The step summary shows the controls and cumulative exposure and flags opposing signs across paired seeds. Different conditions invite a comparison of the studies. Missing details produce `comparison_unknown`. Re-register older reports to recover those details. Researcher notes and minimal summaries retain their own reminders, explicitly marked as unverified, and never pool with measured grids.

A qualified native result means the task's checks passed. It can still contradict a scientific prediction. A stored index alone never activates the reminder. To associate a missed prediction with an existing qualified final, give the original run explicitly and explain the comparison. For example, with a verified project-relative index in `$index` and its original directory in `$run`, use the command below.

```bash
python3 forge.py evidence learn "$project" --source "$index" \
  --reason failed-prediction --fix gate --scope "Same task and frozen evaluation" \
  --premise "Selectivity matters" --before "Gain over the matched control" \
  --claim-id matched-gain --after "Check state reuse on the hard subset" \
  --verify-run "$run" --test-rationale "The score matched the control at equal exposure"
```

Use a rationale supported by the actual comparison. This opt-in path calls the pinned v3 verifier on the existing result and compares the entire refreshed index with the supplied one. It does not launch the evaluator. Two rechecked results can raise the same advisory only for the same native task and different programs and runs. Local and native outcomes stay separate. The interpretation remains an investigator's judgment. The ledger retains the import as a snapshot, so recheck the originals before later scientific use.

### Link new evidence to a claim

Suppose two tests of `matched-gain` used the wrong answer key. Preserve the original files and record the corrected analysis separately. Reuse the exact candidate, scope and claim ID from the affected tests.

```bash
python3 forge.py evidence learn "$project" --source results/rescored.md \
  --scope "Same task and frozen evaluation" --claim-id matched-gain \
  --relation correct --before "Both changes missed the prediction" \
  --after "The corrected scores disagree. Check the two subsets separately."
python3 forge.py evidence list "$project"
python3 forge.py step "$project" decision --json
```

| Relation | Effect on earlier current records with the same question, workflow, candidate, scope and claim ID |
|---|---|
| `supplement` | Adds context beside the premise reminder. This is the default for a follow-up with a claim ID. |
| `contradict` | Keeps both accounts and flags a conflict for reconciliation. Suspends the repeated-failure reminder for this claim. |
| `correct` | Withdraws the earlier records because of an error. Use an independent corrected source. |
| `supersede` | Replaces the earlier records with a revised analysis. Use a fresh claim ID or narrower scope for unrelated tests. |

The last three relations require an existing current claim. A fixture cannot contradict or replace research evidence. Corrections and replacements record the affected lesson IDs in `targets`. The ledger retains the original entries as `superseded`, excludes them from reminders and blocks their reuse in Spark and exports. Their descendants become stale. A changed replacement does not revive a withdrawn measurement. The researcher chooses the relation and checks its scientific scope.

If an objection changes on disk, the summary retains the conflict and identifies the stale receipt even after unrelated notes arrive. The original observations can still be inspected. Spark, export and derived lessons require resolving the pending conflict. Restore the original material or record a verified correction or replacement against the same claim. An active objection and its sources also follow earlier lessons into Spark, including through parent lessons.

## Keep local provenance and explicitly share selected lessons

Each registration adds a content-addressed JSON record to `research-wiki/forge/` and links it from `research-wiki/log.md`. Existing ARIS cards and graphs remain intact. Replanning preserves this history. `evidence list` checks the question and source hashes and flags changed records. Switching workflows also marks earlier Spark and ARIS receipts as stale.

For relevant stages, `step` shows the recorded scope and the prediction or control before and after the revision. Check original sources before using them. With `step --json`, these summaries appear in `evidence_context`. Keep step output and the Wiki private. They may contain unpublished results.

When two distinct fixes fail the same prediction, record each with `--reason failed-prediction --premise "…" --fix "…"`. Use the same scope and prediction to compare the attempts. [Recheck the shared assumption](discovery.md#repeated-failures) before another local change. Short, incomplete or inconclusive trials retain their own labels.

To transfer one lesson to a local EvoSkills memory directory, first inspect its JSON entry. The following command appends the selected scope, change and limits to `experiment-memory.md`. Set `--store ideation` to use `ideation-memory.md` instead. The destination is resolved from the current shell directory. Use a local directory you designate for that workspace.

```bash
python3 forge.py evidence export "$project" LESSON_ID \
  --memory-dir ../local-evo-workspace/memory --store experiment
```

Repeating an unchanged export leaves a single entry. If a later audit or conflict changes the summary, exporting again appends the updated snapshot. Source types, evaluation limits, audit judgments and linked record IDs travel with the lesson. Raw artifacts and source paths stay in the Forge project. Changed sources, synthetic materials and Forge studies without an explicit `synthetic` flag are ineligible for export. Rebind older training lessons marked `changed` using the study report. A local export is a snapshot. If a later correction withdraws an exported lesson, export the replacement and review the old entry in the destination. The operation does not start an EvoScientist session, modify a native cycle counter or automatically share private history. Review the text before granting another application access to this directory.
