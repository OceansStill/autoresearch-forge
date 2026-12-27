# Reuse evidence across Forge steps

An architecture can lose early in training and win later. In the next study, the useful change might be to match update norms and compare both time points. Forge can record that change with the exact version of the evidence behind it. The scientist still judges what the evidence supports.

Use the commands below from the Forge checkout. Set `project` to a project created with `forge.py init`. All *input* paths are relative to the project or absolute paths inside it. Keep each native run in its own directory. These commands read existing results. They start no model, training run or search.

## Carry a mechanism into a derivation and novelty check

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

For Forge training, pass the study report or a versioned `report-*.json` in the same directory. A single trial receipt, request or log cannot establish a comparison. Even a complete study retains `validation_only` and `final_evaluation=unmeasured`. When a candidate's difference against a given reference changes sign within the same tuning setting, `horizon_sensitive` identifies that comparison for review. A sign change alone says nothing about significance. The bridge keeps comparisons from different studies separate.

An imported v3 index retains its native evaluation status, including `unverified` and `not_qualified`. The lesson records the imported snapshot. It does not revalidate the native run or establish the origin of the data. Recheck qualification with the native validator before drawing conclusions. Forge checks any attached project context against the current question and workflow.

Use `--reason undertrained`, `implementation` or `inconclusive` to retain uncertainty. Use `strategy` for a reusable procedure. The recorded scope limits every update. A short trial cannot settle long-term performance.

## Keep local provenance and explicitly share selected lessons

Each registration adds a content-addressed JSON record to `research-wiki/forge/` and links it from `research-wiki/log.md`. Existing ARIS cards and graphs remain intact. Replanning preserves this history. `evidence list` checks the question and source hashes and flags changed records. Switching workflows also marks earlier Spark and ARIS receipts as stale.

For relevant stages, `step` points to recent evidence so a scientist can check applicability before using it. The same references appear in `evidence_context` when using `step --json`. The evidence files may contain unpublished results. Keep the Wiki private.

When two distinct fixes fail the same prediction, record each with `--reason failed-prediction --premise "…" --fix "…"`. Use the same scope and prediction to compare the attempts. [Recheck the shared assumption](discovery.md#repeated-failures) before another local change. Short, incomplete or inconclusive trials retain their own labels.

To transfer one lesson to a local EvoSkills memory directory, first inspect its JSON entry. The following command appends the selected scope, change and limits to `experiment-memory.md`. Set `--store ideation` to use `ideation-memory.md` instead. The destination is resolved from the current shell directory. Use a local directory you designate for that workspace.

```bash
python3 forge.py evidence export "$project" LESSON_ID \
  --memory-dir ../local-evo-workspace/memory --store experiment
```

Repeating the same export leaves a single entry. The evaluation limits travel with the lesson. Raw artifacts and source paths stay in the Forge project. Changed sources, synthetic studies and Forge studies without an explicit `synthetic` flag are ineligible for export. Rebind older training lessons marked `changed` using the study report. The operation does not start an EvoScientist session, modify a native cycle counter or automatically share private history. Review the text before granting another application access to this directory.
