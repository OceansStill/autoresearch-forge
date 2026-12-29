# Which part of the claim survived?

An edit can change the next score without reliably moving it in a predicted direction. A single “partial” label hides that distinction. Forge can link one numbered statement in a frozen draft to several findings, each with its own assessment. A run ending, a file appearing and a colleague proposing a test are separate events.

## Try it with two temporary projects

Run this block from the Forge checkout. The example uses fictional results and a provisional review. The implementation file never runs.

```bash
w=$(mktemp -d)
mkdir "$w/a" "$w/b"
printf 'Study of an intervention\n' > "$w/a/draft.md"
printf '# toy implementation\n' > "$w/a/readout.py"
printf '%s\n' '{"dataset":"toy","sample_id":"1","kind":"mc"}' > "$w/a/items.jsonl"
cat > "$w/a/aris-plan.json" <<'PLAN'
{"model":"toy@1","implementation":["readout.py"],
 "usage":[{"source":"items.jsonl","kind":"mc","role":"exploration","slice":[0,1],"arms":["base","edit"]}]}
PLAN
python3 forge.py team --root "$w" register a a --mode integration --track-run a
python3 forge.py team --root "$w" register b b --mode integration
python3 forge.py team --root "$w" --as a reserve trial --plan a/aris-plan.json
python3 forge.py team --root "$w" --as a verify-run trial
printf '%s\n' '{"units":1}' > "$w/a/aris-results.json"
cat > "$w/a/EXPERIMENT_AUDIT.json" <<'AUDIT'
{"verdict":"WARN","acceptance_status":"provisional",
 "claims":[{"id":"response","impact":"supported"},{"id":"direction","impact":"unsupported"}]}
AUDIT
printf '%s\n' 'Claim support `partial`' > "$w/a/CLAIMS_FROM_RESULTS.md"
python3 forge.py team --root "$w" --as a finish-run trial --status completed
python3 forge.py team --root "$w" --as a snapshot v1 --file draft.md --claim 'Response and direction'
python3 forge.py team --root "$w" --as a link-claim a/v1 --claim 1 --run trial --part response --part direction
python3 forge.py team --root "$w" --as b claims
```

Look for `papers["a/v1"][0].links[0].parts`. The response is provisional. Direction is unsupported. Both findings describe the tested hypotheses. A manuscript can accurately describe a negative result. Forge cannot check the truth of its prose.

Only the version owner can add links from the CLI. Give the one-based number of a snapshot's `--claim` and one or more distinct audit IDs. Use `--part overall` for a report without individual IDs. Each new entry for that statement and run replaces the active selection of IDs. The old entry remains on the local board. Different runs can inform the same statement. Sharing follows both manuscript and run visibility. A contributor to linked evidence cannot subsequently declare an independent review of the version or its descendants.

## Check changes and scope

- `team claims` and `team audit` are read-only. Run plans identify the directories holding the three report files. A link pins the plan, manuscript, audit, results manifest and claim report by digest. A stale link prompts a recheck in the affected version and its descendants. Inspect the changes before indexing again.
- A report can contain one line beginning with `Claim support` or `原主张支持度` and the value `yes`, `partial`, `no` or `unclear` in backticks. The audit lists individual findings under `claims`. Review and claim reports are limited to 1 MiB each. The result manifest must be a nonempty JSON object up to 8 MiB.
- An affirmative finding remains provisional unless the completed run has a passing, complete, accepted independent or cross-family review and matching plan and result digests in `audited_input_hashes`. Digests may have the prefix `sha256:`. Keys can be either filenames or workspace-relative paths. Missing observations, failed audits and explicit refutations stay distinct. An unsupported endpoint is insufficient to conclude an effect is absent.
- These checks cover registered files and reported decisions. They do not rerun analyses, verify every raw artifact referenced inside a manifest or establish reviewer identity. A changed working file appears under `working_files_changed` separately from the frozen snapshot. A process notice in a dependency chain carries no scientific verdict.
- Keep projects with independent or blind work isolated. See [visibility and scope](team.md). These modes apply to Forge output on a shared filesystem. They provide no operating-system access control.

## Develop a discriminating question

`team synthesize` groups visible cross-project dependencies, distinguishes notices from proposals and run-linked records, and pairs supported or provisional observations with unresolved endpoints. Treat these questions as prompts. Check whether both endpoints can be measured on the same experimental unit. Do not count shared samples as independent replications.

Continue in the same shell. The second member proposes a control. The design below gives two rival explanations for a score change.

```bash
python3 forge.py team --root "$w" --as b publish 'Compare a matched sham edit' --kind design --status hypothesis
cat > "$w/design.json" <<'SPEC'
{"question":"Does the effect survive a matched sham comparison?",
 "runs":["trial"],"events":["e6"],
 "predictions":{"direct":{"edit":"change","contrast":"positive"},
                "general":{"edit":"change","contrast":"flat"}}}
SPEC
python3 forge.py team --root "$w" --as a synthesize --spec design.json
printf '%s\n' '{"units":2}' > "$w/a/aris-results.json"
python3 forge.py team --root "$w" --as b audit
```

The event ID is specific to this fresh example. On an existing board, use the IDs returned by `publish` or `inbox`. Cite at least two visible contributors via `runs` and `events`. The design accepts `question`, `predictions` and an optional `focal` explanation. Source IDs supply context only. All predictions are assumptions. Only the contrast separates the two rows. After the manifest change the original link must show `stale: true`.

Use [rivals check](rivals.md) separately to assess observed outcomes. Test your [pilot](feasibility.md) and [verify the frozen run](team-runs.md) before investing in a new comparison.
