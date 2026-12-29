# Coordinate experiments across sessions

Suppose Alice has reserved a baseline and Bob has copied the experiment into
another project. Bob can check whether a result is already available, change
the intervention, or declare a replication. Forge compares declarations in one
local team board. These commands never execute a plan, submit a job, reserve
compute or cancel work in a scheduler.

When a run finishes, you can [extract process lessons](field-learning.md) in the same transaction with `finish-run RUN --status completed --learn-project PROJECT`.

## Try an isolated example

Run the blocks from the Forge checkout in one shell. This walkthrough uses
two toy projects and simulated status changes in a temporary workspace.
No model or data download is needed.

```bash
w=$(mktemp -d)
mkdir "$w/project-a" "$w/project-b"
printf '# Example implementation\n' > "$w/project-a/measure.py"
cat > "$w/project-a/data.jsonl" <<'DATA'
{"dataset":"toy","dataset_split":"train","sample_id":"3","kind":"mc"}
{"dataset":"toy","dataset_split":"train","sample_id":"8","kind":"mc"}
DATA
cat > "$w/project-a/aris-plan.json" <<'PLAN'
{
  "experiment": "baseline",
  "model": "org/model@pinned-revision",
  "conditions": {"seed": 7, "depth": 4},
  "implementation": ["measure.py", "data.jsonl"],
  "usage": [
    {"source": "data.jsonl", "kind": "mc", "slice": [0, 2],
     "role": "exploration", "arms": ["base", "edit"]}
  ]
}
PLAN
cp "$w/project-a/"* "$w/project-b/"
```

## Check before submission

Use the same workspace root for both sessions. Register each member once,
using separate existing project directories. The final check below detects
Bob's duplicate and deliberately returns exit code 1.

```bash
python3 forge.py team --root "$w" register alice project-a
python3 forge.py team --root "$w" register bob project-b
python3 forge.py team --root "$w" --as alice check-run --plan project-a/aris-plan.json
python3 forge.py team --root "$w" --as alice reserve baseline --plan project-a/aris-plan.json
python3 forge.py team --root "$w" --as alice verify-run baseline --model org/model@pinned-revision
python3 forge.py team --root "$w" --as bob check-run --plan project-b/aris-plan.json
```

`check-run` reads the board without changing it. A conflict returns exit code 1
and a JSON report with `allowed: false`. A clear check is a point-in-time view.
`reserve` repeats the comparison under the board's writer lock. Each successful
reservation consumes a workspace-wide ID permanently. Check the board and use
your normal compute approval and submission process separately.

Run `verify-run RUN_ID` as the owner immediately before submission. It reads
every declared input again, rebuilds the sample assignments, model, code and
settings digests, and checks the reservation state, replication sources,
pilot evidence and current conflicts. Pass `--plan PATH` and `--model REV` to
compare the intended plan path and model revision explicitly. If an older
plan relied on `--model` at reservation time, omitting it at verification
reuses that declared ID digest and adds a warning. Verification requires a
declared model and implementation. An import, a closed reservation or changed
inputs cannot clear this check.

The JSON report includes `allowed`, `blockers`, `warnings` and the verified
digests. A blocked verification returns exit code 1. It leaves the board and
any external reservations untouched. The result covers the files at check
time. It cannot verify model weights, the later launch command or changes
after the check. A workspace wrapper can add a read-only ledger check, shown
under `external`. Standalone Forge checks only its local board.

For an intentional replication, name the reserved or completed source.

```bash
python3 forge.py team --root "$w" --as bob reserve rerun --plan project-b/aris-plan.json --replicate-of baseline
```

## Declare your own run

- The CLI `--plan` and any `workspace_implementation` entries are relative to
  the workspace. Inside the JSON, the optional `plan` protocol file,
  `implementation` files and `usage[].source` manifests are relative to the
  JSON file's directory. Use regular files without symlinks or `..`. Each
  declaration can cover 128 files of up to 8 MiB each and 32 MiB total.
  For large artifacts, supply a small pinned manifest.
- For ARIS plans without a `model` or `checkpoint` string, pass
  `--model org/model@revision` on both check and reservation. Forge warns about
  missing model or implementation declarations. The model ID is supplied by
  the researcher. Forge does not inspect weights or infer versions from prose.
- Every usage needs a source, role and nonempty list of arms. Optional
  `schedules` further distinguish conditions. A manifest can be JSONL, a JSON
  array or a JSON object with a `samples` array. Rows use `dataset` or `task`,
  optional `dataset_split` or `split`, and `sample_id` or `doc`. Use consistent
  dataset names, splits and stable IDs across exports. An optional `revision`
  string distinguishes different releases. Repeated rows of the
  same kind and identity count once in first-seen order. The optional `kind`
  filter precedes the zero-based, half-open `slice`.
- Use `training`, `exploration`, `selection`, `tuning` or `calibration` for
  development. Other roles are `evaluation`, `replay` and `confirmation`.
  All confirmation rows receive blind protection. Only those rows accept
  `"reserve": true`.
- To check an independent pilot, add `"feasibility": "feasibility.json"` to
  the plan. Forge freezes the specification, pilot file and report digest,
  checks the pilot against protected samples and records its sample IDs as
  development exposures. A failed check blocks reservation. The pilot does
  not change the main experiment fingerprint. Omitting the field leaves the
  pilot check inactive.

### Sample identity across versions

By default a missing split, `train` and `test` are three different identities.
A trusted workspace adapter can pass `args.sample_rules` to the team and
feasibility handlers. For example, `{"toy-test": ("test", "r1")}` declares
one single-split export whose missing split means `test` and whose omitted
revision means `r1`. Conflicting splits fail validation. A different explicit
revision stays distinct. The rule applies only to that exact dataset name.

The board retains hashed aliases and a digest of the applicable rules. Old
3.12 declarations keep their original fingerprints, including blind reservations
whose manifests are no longer available. Because 3.12 ignored dataset
revisions, possible old matches still participate in exposure checks. Use
the same workspace adapter for reservation and verification. Verification
reconstructs the original digests before checking current conflicts.

## Interpret a match

| Observation | Action |
| --- | --- |
| Same declared experiment, reserved or completed | Inspect the existing run. An intentional repeat requires `--replicate-of` naming a match. |
| Overlapping samples with different settings, code or model | Review shared observations and dependencies. The overlap alone allows a new development run. |
| Incoming confirmation overlaps any prior declaration, or a proposed use overlaps an active blind reservation | Choose fresh confirmation rows or wait for the active reservation to close and label a later replay accurately. Replication cannot bypass blind protection. |
| Confirmation overlaps a different role in one plan | Correct the declared split before proceeding. |

For visible matches the report gives the shared sample count, per-field
comparisons, drift and `review_for_reuse`. An unknown code or model comparison
is `null`. The experiment fingerprint combines declared model ID, implementation
contents, arms and schedules per sample, and plan settings. Directory names,
experiment and study labels, planned hours, claim, stop and endpoint text do
not determine equivalence. Put execution settings such as seeds and intervention
parameters in `conditions`. Keep changes to analysis rules visible in the plan.
Review the actual results and protocol before reuse. A match cannot establish
semantic equivalence, and a replication declaration cannot establish independence.

Private runs still participate in collision checks. Their IDs, paths and
per-run details stay out of peer reports, including after a switch out of
independent mode. The shared file stores hashes of sample identities and
declared roles. Researchers with direct filesystem access must respect the
blind protocol. Checks cover registered runs only. They cannot detect omitted
exposures, changed identifiers, near-duplicates or work on another board.

## Close or withdraw

The owner records an outcome after checking the external job.

```bash
python3 forge.py team --root "$w" --as alice finish-run baseline --status completed
python3 forge.py team --root "$w" --as alice board
```

Completion verifies all frozen files against their reservation hashes. A
changed or missing file prevents completion. Preserve the old record, mark it
`failed` or `withdrawn` as appropriate, and reserve a new ID for a revised plan.
An owner can also withdraw a completed run. Failed and withdrawn declarations
retain sample history because closure cannot establish that the samples were
unseen. The board checks for changes on later reads, using file metadata to
skip unchanged inputs. Evidence linked through `publish --run` carries warnings
about changes, withdrawn sources and shared samples into the team audit.

## Bring in existing work

Use `team --as alice import-run NAME --plan PATH` to include an existing
experiment in future checks. Its initial state is `observed`. The stored
fingerprints describe the import time. Explicitly check the artifacts before
using `finish-run`. A completed run can have a failed audit or an unsupported
claim. For passive file monitoring alone use `team --as alice update --track-run DIR`.

For legacy manifests a nonnegative integer `doc` offset and a named `shard`
can identify a document. A JSON object containing `samples` may set the shared
shard with `shard` or `source`. Local directories are ignored for these names.
Different datasets reusing the same shard basename may collide. Use explicit
dataset, split and sample IDs in new plans. For missing identifiers, unrecognized
formats and oversized inputs, preserve the originals and prepare a small,
verified manifest. File monitoring alone cannot check sample overlap.
