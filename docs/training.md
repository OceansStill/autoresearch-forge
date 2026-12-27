# Comparing architectures and optimizers

An early lead can disappear after warmup. To check that claim, run the same seeds and tuning opportunities for the original model, the new method and a simpler control. Inspect validation differences at each planned horizon. Keep the final test split outside the tuning loop.

## Try a tiny CPU study

Run from a built Forge checkout. These commands create a new local Forge project and intentionally execute a small supervised regression example. No network, external model, scheduler or GPU is needed for the example.

```bash
python3 forge.py init ../tiny-study --workflow optimizer --question "Does momentum change the learning curve?"
python3 forge.py train init ../tiny-study --demo
python3 forge.py train plan ../tiny-study
python3 forge.py train run ../tiny-study
python3 forge.py train report ../tiny-study
```

The [fixture](../training/demo.py) runs 12 trials across three variants, two seeds and two learning rates. Each trial measures validation MSE at steps 8, 32 and 128. The optimizer example compares SGD, momentum and a control using the gradient direction with a locally computed momentum norm. Its feature-update count is a simple work proxy. To exercise the architecture example in a different project, use `train init PROJECT --demo --kind architecture`. This changes the third input feature while keeping three trainable coefficients. Fixture reports carry `synthetic: true` and provide no evidence about real models.

## Train a causal language model from initialization

The optional [PyTorch starter](../training/causal_lm.py) trains a byte-level Transformer with four causal attention heads per layer. Use an environment with NumPy and a CPU or CUDA build of PyTorch 2.x. Use the same Python interpreter for Forge and its child processes. For example, start with a fresh virtual environment and install `torch` and `numpy` for your platform.

Create a new Forge project and place three disjoint binary byte streams in its `data/` directory. Review their provenance and make sure each file exceeds the context length. Keep the final stream separate. Execute the following from the repository root. The configuration command prepares the study before any training.

```bash
project=../byte-study
python3 forge.py init "$project" --workflow architecture --question "Does multiplicative gating change validation loss after warmup?"
# Place train.bin, validation.bin and holdout.bin under "$project/data/".
python3 training/causal_lm.py "$project" --train data/train.bin \
  --validation data/validation.bin --holdout data/holdout.bin \
  --device cpu --length 128 --width 128 --layers 2 --batch 4 \
  --seeds 7 19 --lr 0.0003 0.001 --horizons 100 500 1000 --learning-window 500 1000
python3 forge.py train plan "$project"
```

For a fixture, pass `--synthetic`. Use `--device cuda` on an appropriate worker. When authorized, run `python3 forge.py train run "$project"` and `python3 forge.py train report "$project"`. Each trial saves its checkpoints, validation loss in nats per byte, cumulative byte count, data-order digest and update norm. The trainer validates the train and validation file hashes before every trial. It checks that the holdout is a separate file and never reads its contents. Local file checks cannot establish independence of the data.

- Architecture studies hold the projection shapes fixed and compare additive GELU, additive SiLU and multiplicative SiLU. Compare the candidate with the SiLU control to isolate the operation.
- For an optimizer study, use a fresh `optimizer` project. Compare SGD, SGD rescaled to the norm of an Adam update computed along its own trajectory, and Adam. The reference calculation uses extra work even for SGD. Use a separate efficiency benchmark for optimizer cost.
- Work counts forward linear-layer multiply-accumulates during training. This proxy excludes attention products, nonlinearities, optimizer work, backward passes and validation. Use a suitable measured budget for comparisons that change those costs. The starter illustrates the interface. For custom studies, use the operation interface below or adapt the trainer and update its revision.

## Try a custom operation

A candidate card records an idea. Use `--implementation` to supply the actual operation in a single trusted Python file inside a fresh project. Without it the starter still uses its built-in comparison. Use the full trainer interface below for new parameters, extra losses or a different compute model.

For an architecture, define `combine(a, b)` to return the same shape as the two feed-forward projections `[batch, time, 2 * width]`. Keep the computation causal. A minimal example in `method.py` is

```python
def combine(a, b):
    return a.sigmoid() * b
```

For an optimizer project, define `make_optimizer(params, lr)` instead. Return an optimizer supporting `zero_grad(set_to_none=True)`, `step()` and `state_dict()`. Its matched control takes the original SGD direction and rescales it to the norm of the proposed update along the control's own trajectory.

```python
import torch

def make_optimizer(params, lr):
    return torch.optim.SGD(params, lr=lr, momentum=0.9)
```

Use one file per project. The following setup assumes existing data files and a card named `retain`. Omit `--candidate retain` if exploring unregistered code. Add `--synthetic` for fixture data.

```bash
python3 training/causal_lm.py "$project" --train data/train.bin \
  --validation data/validation.bin --holdout data/holdout.bin \
  --candidate retain --implementation method.py --learning-window 500 1000
python3 forge.py train plan "$project" --json
# Execute only reviewed code, with a local PyTorch environment.
python3 training/probe.py "$project" --strict
```

Setup reads the source without executing it. The study copies it to `training/candidate.py`. The snapshot, trial requests, receipts and report carry its SHA-256 digest. Changing the original file does not change the study. Configure a fresh study for a revision. Pin any imported dependencies separately. Probe and run execute the supplied Python with the invoking user's permissions. Use only trusted code. The harness does not give the operation holdout data or sandbox it.

For example, a gate that normalizes channels with LayerNorm and then averages over the sequence can read future tokens. Adding the same number to every channel can hide this effect. The CPU probe replaces suffixes with fresh random channels, changing each input separately. It checks five prefix lengths across sequences of length 3 and 7 with gradients on and off, replaying the CPU random state. Inspect the 20 comparisons in `prefix_checks`. With `--strict`, observed future dependence prints the JSON report and returns exit code 1. The original command without the flag still reports the finding. Training does not run the probe automatically.

Setup checks the two-argument interface without importing the file. The architecture probe checks repeatability, shape, device, dtype, finite values and gradients. It reports the gradient paths and a difference from the additive SiLU control. The optimizer probe checks the interface, gradient clearing and two finite updates against SGD rescaled to each step norm. The probes use the first tuning slot. They can identify a counterexample on these inputs. Passing leaves other shapes, inputs, training states and devices untested.

## Connect a trainer

Run `python3 forge.py train init PROJECT --kind architecture` or use `--kind optimizer`. This creates an editable `training/study.json`. It preserves an existing study. Complete the contract and supply your trusted `training/trainer.py` before running a job.

To track a specific prediction, register the candidate before creating the study. For example, in a new architecture project run the following commands.

```bash
python3 forge.py evidence candidate PROJECT gate \
  --operation "Multiply the hidden feature by a learned gate" \
  --assumption "The interaction helps beyond the activation change" \
  --prediction "Lower validation loss than the additive SiLU control" \
  --horizon "Updates 500 to 1000"
python3 forge.py train init PROJECT --candidate gate --learning-window 500 1000
```

Keep the generated `track` and `candidate_record` fields intact. Both enter the study fingerprint, every trial request and receipt, and the report. Forge checks the card and its sources again before planning, generating a Slurm script or running a trial. A stale binding leaves the old report available as historical evidence. The binding identifies the intended test. Review the trainer to confirm it implements that operation. Existing studies without a binding retain their original IDs. A later association in `evidence learn` is retrospective.

| Field | Meaning |
| --- | --- |
| `project_context` | Forge records the digest of `question.md` and the workflow name. Keep this generated field intact. |
| `synthetic` | Set this to `true` for fixtures. Forge carries it into requests, trial receipts and reports. |
| `source_revision` | Exact version of external training code and data. Change this when any external dependency changes. |
| `variants` | Give `baseline`, `control` and `candidate` distinct method descriptions. Additional ablations can have their own keys. |
| `splits` | Identify separate train, validation and holdout data. The trainer request contains only the train and validation names. The data owner must verify actual disjointness. |
| `metric`, `direction` | Select the validation metric and `min` or `max` before measuring. |
| `seeds`, `tuning` | Pair seeds and apply the same grid of tuning slots to each variant. A slot can hold method-specific values keyed by variant. Use matching data order and initial conditions where applicable. |
| `horizons` | Increasing update counts for intermediate and final validation. Include the interval when the proposed mechanism should begin to matter. |
| `learning_window` | Optional pair of increasing positive update steps. Choose when you expect the candidate to start separating from the control and when you expect a visible difference. |
| `exposure_unit`, `compute_unit` | Use measured examples or tokens and a declared work measure such as FLOPs. Record how the trainer estimates work. |
| `compute_tolerance` | Largest permitted relative difference from minimum work for each seed and horizon, including across tuning slots. Zero enforces equality. |

Use `train plan PROJECT --json` to inspect the matrix. Each study ID binds the contract to the trainer source. Changes produce a different run directory. External datasets, models and code are referenced by the trainer and revision. Forge does not copy them.

Both setup commands accept `--candidate NAME` for a registered card. For the byte-level example, check that the card describes the built-in candidate. A name alone cannot change the operation.

Pass `--learning-window START END` to `forge.py train init` or `training/causal_lm.py` to declare the prediction when configuring either an architecture or an optimizer. The flag never adds training steps. Record why the effect should appear in that interval and how your validation set could resolve it.

Suppose earlier curves suggest a difference should emerge between updates 500 and 1000. Before running, set `"learning_window": [500, 1000]` in `training/study.json` and include both steps in `horizons`. A pilot ending at step 500 can finish with `status` set to `complete` and `window_coverage.status` set to `uncovered`. You can stop that pilot while leaving the later prediction open.

`train plan` previews `planned_window_coverage` without changing the budget or blocking a shorter run. Omit the window or use `null` when the timing is unknown. Existing contracts keep their original study IDs. Adding a window creates a new study.

After a question or workflow change, `train report PROJECT --json` still displays the old results without overwriting them. The same applies to studies created before question tracking. Planning, local execution and Slurm generation require a study bound to the current question and workflow. Keep the original project for comparison and initialize a new study in a new project for the changed question.

**Execution is explicit.** `train run PROJECT` runs all pending trials locally. Use `--index 0` to limit execution to one zero-based index and `--expect STUDY_ID` to guard against changes. Review the trainer before running it. It executes with the permissions and environment of the invoking user. A plan or a generated batch file grants no permission to spend compute.

Forge runs a snapshot of the Python trainer using its own Python interpreter, with the project root as the working directory. The absolute path to `request.json` is passed in `sys.argv[1]`. Each request carries the variant, method, seed, tuning slot and settings, split names, study ID, update horizons, metric and work units. A trainer can delegate to an existing runner and save checkpoints beside the request. Preserve its exit code.

Write `metrics.jsonl` beside the request with one JSON object per observation in ascending step order. For example, a validation measurement for an example-count study could have this shape.

```json
{"step": 8, "split": "dev-v1", "value": 0.2, "exposure": 256, "compute": 16384, "order": "shard-v1-seed7-prefix256", "update_norm": 0.03}
```

Use the exact validation split ID. If a row specifies `metric`, `compute_unit` or `exposure_unit`, it must agree with the request. Record actual cumulative exposure and compute. `order` identifies the data sequence consumed so far, ideally derived from the sample IDs in order. Include additional diagnostics such as update norms, checkpoint paths, learning rates, memory and parameter counts as needed. The current metric computation and order identifier come from the trainer. Forge validates the declared measurements but cannot independently attest to the underlying data stream.

## Slurm and evidence

`python3 forge.py train slurm PROJECT` generates `training/runs/STUDY_ID/array.sh`. It sets the trial range, supplies the expected study ID and invokes the same runner for one array index at a time. No submission is performed. Review site-specific resource requests, scheduler output paths, time limits and visibility of the interpreter and project on compute nodes before an authorized submission. Keep active jobs on their original study. Reuse the saved array script for the same contract.

Each trial directory stores the request, combined output log, curve and receipt with elapsed time. A subsequent run checks finished trials and skips them. A changed curve or unfinished directory is preserved. For a retry, inspect and archive the affected trial after confirming no job is active. A failed trainer exits with a failure and leaves its log.

Use `python3 forge.py train report PROJECT --json` to summarize observed trials. `training/runs/STUDY_ID/report.json` contains the latest report. Content-addressed report copies preserve earlier snapshots.

At each step and tuning slot, inspect `paired_deltas` alongside the means. Each seed gets a candidate-minus-baseline and candidate-minus-control difference. Negative values favor the candidate for error metrics. Differences of +1 and −1 average to zero even though both runs changed. `paired_sd` gives the sample standard deviation of each set of differences across seeds, or `null` with one seed. Complete studies also show the best slot per variant on the last validation horizon. These choices still need independent evaluation.

| Report status | What it supports |
| --- | --- |
| `complete` | Matched validation curves across all requested horizons. |
| `incomplete` | A trial failed, is missing, or skipped an intermediate observation. |
| `undertrained` | At least one otherwise valid curve ended before a required horizon. |
| `unmatched` | Data order, exposure or work diverged beyond the contract. |
| `historical` | The question or workflow changed or the study lacks a recorded context. Check `historical_status` for the original comparison status. |

`window_coverage` reports the declared seed count, matched steps and limits separately. Only planned checkpoints matched across the full grid count. Forge never interpolates a missing endpoint.

| `window_coverage.status` | Meaning |
| --- | --- |
| `undeclared` | The study gives no predicted interval. |
| `uncovered` | One or both predicted steps lack matched observations. |
| `limited` | Both steps were matched for a single seed. |
| `covered` | Both steps were matched for at least two seeds. Check seed variation, validation precision and the overall comparison status before interpreting the effect. |

Within-slot comparisons stop at the first unsupported horizon. If each slot is internally matched but different slots use different data orders or budgets, Forge preserves those comparisons, flags `across_tuning` and withholds the best-slot choices. No status settles longer training. The local trainer reserves the holdout by convention, with no container isolation. For the next decision use the report as a `--source` for `forge.py evidence learn` and record which prediction or control changed.

## Keep a native Agentic Scientist campaign together

Use the [native runtime](../adapters/agentic-scientist-v3/INSTALL.md) for task setup, baseline validation, investigation, ablations and sealed final evaluation. For existing GPU training code, supply a runnable task scaffold and evaluator with the authorized resource limits. Keep the search score separate from the final metric. Point Forge at one exact run directory containing the run-local `task/` and `investigation/`. It never picks the latest run for you.

### Prepare an architecture or optimizer search

From a configured study with a trainer, prepare the native task and optionally check the actual pipeline configuration. The first command works offline without the native runtime.

```bash
python3 forge.py train prepare-v3 PROJECT --cycles 2 --json
python3 forge.py train prepare-v3 PROJECT --cycles 2 --preview --json
```

Forge writes `training/v3/ID/task/task.md` and a sibling `training/v3/ID/handoff.json`. The native drafting phase accepts this single-file task. The handoff binds the question, study ID, trainer digest, task digest, pinned revision, proposed run directory and cycle limit. Repeating the command checks the same files and preserves edits. A changed study or budget gets a separate directory.

The brief includes the question, candidate hypothesis when bound, comparison grid, learning window and validation scoring rule. For a loss, the proposed search score is the negative mean across seeds at the last horizon, taking the best tuning slot under equal budgets. Check that this rule fits the research objective. A missing endpoint stays visible in `planned_window_coverage`. The cycle limit covers ideas. Set resource and evaluation budgets separately before launch.

Forge omits data files, split locations, trainer source and results. Add `--include-method` to embed the frozen custom operation as text. Review the brief for private information in the question, tuning settings, descriptions or source before any external use.

`--preview` invokes the pinned `agsci run --dry-run` for task drafting, investigation and ablations only. It checks the resolved phases, run directory and cycle limit in the native events. No agent, container, training or sealed evaluation runs. A successful preview leaves the status at `draft`. It checks the configuration only. Use native `setup-task` to supply approved resources, review the editable program, build a task-specific evaluator and check the baseline before authorizing `run-campaign`. Native drafting is experimental, especially for complex training tasks. If you adapt the task, keep a separate working copy and review the updated launch paths. Use the actual run directory for subsequent checks.

### Inspect or recover an existing run

Suppose the job log ends during investigation. Inspect the same run before deciding whether it can resume.

```bash
python3 forge.py train campaign PROJECT RUN_DIR
python3 forge.py train campaign PROJECT RUN_DIR --check-native --json
```

Both commands are read-only. The first reads local journals and checks the completion receipt against the best-program manifest. It reports the most recent pipeline session, each worker and round separately, attempt counts, failure streaks and the reported best search score when available. The second uses the clean pinned runtime to check an available checkpoint, resolve a completed search or verify existing final artifacts. Neither command starts a job, queries Slurm, runs an evaluator, writes an import or prints final metrics.

For example, if v3 wrote `RUN_DIR/sealed_final/`, both commands show `sealed_final` in `final_directories`. The importer records the actual relative paths and passes that directory to the pinned v3 verifier. The pre-evaluation `frozen_id` stays the same when the final outputs appear.

The pinned pipeline journal omits `paths.final_evaluation_dir`. Forge checks for a unique run-local directory containing `invocation.json` or `final_manifest.json`. It skips linked directories, task and investigation trees, other native stage outputs and nested campaigns. An external output without a journal entry can go undetected. Check the original launch settings before concluding that a holdout is unused.

| Observation | Next decision |
| --- | --- |
| Open session or unfinished last journal line | Check the job and logs. An open session alone cannot establish that a worker is alive. |
| Search ended without a receipt | Check `checkpoint_errors` with `--check-native`. A usable checkpoint still requires a stopped job and supported worker and pruning settings. Follow the native recovery hint with the original agent, model and budget. |
| `completed_no_winner` | A fallback preview leaves the selection unfrozen. Only the authorized native pipeline can freeze it. Even a verified baseline fallback retains the original search outcome. |
| Frozen inputs and `review_final` | Review ablations, the promotion rule, independent data and container isolation. Save the displayed `frozen_id` before the authorized native final evaluation. |
| Retained invocation without a final manifest | Preserve the directory. Check the job and evaluator state. The once-only invocation prevents a same-run retry. |
| `conflict` and `inspect_final` | Multiple locations, missing files after a recorded final, or conflicting outcomes require inspection. Review the original `paths.final_evaluation_dir` and native logs across sessions. A plain import keeps the warning for later rounds. Verified import stops until the discrepancy is resolved. |
| `review_reuse` | Inspect `prior_final_indexes` for a removed or changed final in the same run or a prior invocation or final under the identical task contract in another run. Review holdout exposure before any further selection. |

The reuse warning covers only existing project imports and exact file hashes. A changed contract can still reuse data. Keep a separate record of holdout access and use independent data for a new confirmation after tuning on any final result.

### Verify and index a completed run

Use the original pre-evaluation ID for a guarded import. Replace `FROZEN_ID` below with that saved value.

```bash
python3 forge.py train import-v3 PROJECT RUN_DIR --verify-final --expect-frozen FROZEN_ID
python3 forge.py train campaign PROJECT RUN_DIR --check-native --json
```

The guard binds the question, workflow, run path, validator revision, native task and program hashes, completion receipt, best manifest, run-level attempt history and fallback selection when present. Individual worker journals remain diagnostic. A mismatch stops the import. The ID excludes final outputs and cannot establish when a decision was made. Retain the pre-evaluation record independently. After verification, `verified_index` identifies a matching current import when available.

For an existing campaign without a saved ID, use either command below according to the evidence available.

```bash
python3 forge.py train import-v3 PROJECT RUN_DIR
python3 forge.py train import-v3 PROJECT RUN_DIR --verify-final
```

The first command indexes the run-local task, investigation receipt and matching best-program manifest. It records available attempt history, fallback selection, invocation and final manifest under `training/imports/`. A run with no sign of final evaluation stays unmeasured. A retained invocation alone counts as incomplete. An indexed manifest stays unverified. A fallback selection after a search without a winner retains the original search outcome.

The second command requires a clean, pinned native runtime and an existing sealed result. It calls the upstream completion, frozen-program and final-manifest verifiers, checking the task, evaluator, program and results. It records the native qualification outcome and reported final metrics only on successful verification. It does not launch or re-run the evaluator. Native qualification applies only to the declared task. Review the scientific claim separately.

For schema 3, verified imports and `campaign --check-native` retain `evaluation_evidence` and `compute_usage`. The former reports episode availability, count and digest when present. The latter gives final evaluation elapsed time, RPC calls and limits. These figures cover the final evaluation alone. An unavailable episode record can still accompany a qualified outcome. Campaign checks keep sealed scores hidden. Older schemas omit both fields. Reimport a previously verified schema 3 run to refresh the index with these summaries.
