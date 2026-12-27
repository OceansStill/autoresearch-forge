# From a research wish to a discriminating observation

An optimizer leads for the first few updates. The team wants a gain that survives longer training at equal compute, with no drop on a protected task. Two explanations fit the early result. The new method could choose a better direction, or it could simply take a larger step. A useful next observation is whether the curves still separate after matching the update norms, including the time when the advantage was predicted to appear. These are hypothetical predictions.

## Compose one step

After the [build](../README.md#build-and-install), run from the Forge checkout.

```bash
python3 forge.py plan --question "Only define the research goal for a new optimizer"
python3 forge.py init ../demo --question "Why does an optimizer lead early and fall behind later?"
python3 forge.py step ../demo directions
python3 forge.py replan ../demo --prompt directions=wish,reframe,sharpen
python3 forge.py step ../demo directions --json
```

The first command previews a goal alone. The project uses a broader question. Forge writes original short prompts alongside each step's plugin skills in `forge-plan.json`. See [design credits](../NOTICE.md#workflow-design-credits). For a reported LLM phenomenon, the optional [Atlas connector](atlas.md) can supply observations and controls.

| Prompt | Purpose | Default placement |
| --- | --- | --- |
| `wish` | Define the gain, hard constraints and a nearer signal. Mark unknown measurements. | General, architecture and optimizer directions |
| `reframe` | Challenge the assumed solution. Identify a rival cause or the boundary of an analogy. | Directions and improvement evidence |
| `sharpen` | Locate a measurement or counterexample and state when it can distinguish the accounts. | With reframe |
| `attack-premise` | Test a shared assumption and consider dropping it. | Evidence reminder below, or explicit selection |
| `ponytail` | Reuse the baseline, make a focused change and test for regressions. Preserve novel mechanisms and controls. | Architecture, optimizer, mechanism and improvement results |

`--prompt STAGE=NAME,NAME` replaces the step's static guidance. `--prompt STAGE=none` removes it. Evidence references remain available. Use `--use` for plugin skills. Custom workflows start without default prompts. Partial replans preserve existing selections. `--workflow auto` recomputes defaults, so check existing customizations first.

## Repeated failures

Suppose changing warmup and clipping separately missed the same prediction. If these tests already exist, record their **actual** outcomes using the corresponding local files. This example uses hypothetical paths.

```bash
python3 forge.py evidence learn ../demo --source runs/warmup.md --reason failed-prediction \
  --fix warmup --scope "validation loss at the planned horizon" --premise "only update size matters" \
  --before "lower loss at fixed compute" --after "compare normalized directions"
python3 forge.py evidence learn ../demo --source runs/clipping.md --reason failed-prediction \
  --fix clipping --scope "validation loss at the planned horizon" --premise "only update size matters" \
  --before "lower loss at fixed compute" --after "check direction at equal norm"
python3 forge.py step ../demo proposal
```

Forge matches the same question, workflow, scope, premise and earlier prediction. Use the same [claim ID](evidence.md#when-two-changes-miss-a-prediction) for equivalent wording. A final English or Chinese period has no effect. It compares distinct fix names, source hashes and study IDs. A matching pair surfaces an advisory with two ledger references in `directions`, `evidence`, `proposal` or `decision`. It cannot reject a direction, schedule another run or change the research decision.

Use `--reason undertrained`, `implementation` or `inconclusive` when appropriate. Changed sources, synthetic reports, incomplete studies, unknown training provenance and reversals across horizons cannot trigger the cue. Local validation applies only to its recorded horizon. A plain text file is an investigator's attestation. Forge cannot infer from prose whether the controls were sound or two observations were statistically independent. See [evidence handoffs](evidence.md).

## Directions after new evidence

Use `python3 forge.py step PROJECT decision --json` or the active `directions` step. The optional `next_questions` field links each suggestion to its lesson IDs, scope and candidate. With `--candidate NAME` the view only considers that branch. Follow one consequential question, or conclude the current line of inquiry if the evidence warrants it.

| Direction | An example of when to consider it |
| --- | --- |
| `deepen` | An early result misses the predicted learning window. Determine when the competing explanations first diverge. |
| `broaden` | A revision changes a prediction. Vary one condition or transfer the relation to another domain and identify where it breaks. |
| `pivot` | Two distinct fixes missed the same prediction under comparable conditions. Look for a cause that does not require the shared premise. |
| `reconcile` | Claims conflict, an audit limits the finding or paired effects disagree across seeds. Resolve the comparison before generalizing. |

These are local proposals, scoped to the sources behind them. A researcher can retain the previous question. The command changes no plan or record. For an agreed change, give an independent author the revised problem through [Spark](spark.md) and select a current lesson if relevant. To compare author decisions before and after the same observation, use the [six-workflow study](comparison.md).

## Independent drafts

Suppose one answer doubles the input, a second adds it to itself and a third squares it. Under ordinary arithmetic, the first two predict the same result. An input of 3 separates both from the third. A reviewer can group the two equivalent answers and still prefer the one with a clearer test.

```bash
python3 forge.py arena prepare ../demo alternatives
```

The three briefs in `../demo/arena/alternatives/{1,2,3}/brief.md` share the question, step goal and selected prompts. Add common evidence with repeated `--source PATH` arguments relative to the project. Arena leaves plugin instructions and other project evidence out of the briefs. Choose an active step with `--stage directions` (default), `--stage proposal` or `--stage evidence`.

One brief starts from first principles, another borrows from another field and a third develops a simple rival. Each proposed mechanism should specify its core operation, assumption, prediction against a matched simple control, expected learning horizon and applicable evidence. Keep missing evidence explicit.

1. Give **one brief** to each fresh, authorized context. Keep the project and other responses private. Save each unsigned reply as `answer.md` beside its brief. Check for identifying clues. Forge cannot enforce isolation or redact prose.
2. Run `python3 forge.py arena compare ../demo alternatives`. Give **only `review.md`** to a fresh reviewer. The answers appear in randomized order. Ask for a choice, a reason and, where justified, groups of equivalent mechanisms.
3. Record the judgment before inspecting the key. If the equivalent answers in the example received labels A and B, the reviewer might choose B.

```bash
python3 forge.py arena reveal ../demo alternatives --choice B --mechanisms 'A+B,C' \
  --reason "A and B both double the input. B gives a test against squaring."
```

Choices are `A`, `B`, `C`, `tie` and `none`. The optional `--mechanisms` uses each label once. Use `A+B+C` for one mechanism or `A,B,C` for three. In `verdict.json`, `mechanism_groups` and `distinct_mechanisms` reflect the reviewer's judgment. Both remain `null` when omitted. Forge counts exact UTF-8 texts in `distinct_answers`. Case and whitespace can change a formula or program. For example, `x+x`, `x+X` and `X+X` give 2, 4 and 6 at `x=1, X=3`. If all three texts match exactly, choose `tie` or `none`.

After reveal, `mapping` identifies origins and `answers` links each label to its file relative to the round. If B maps to `2/answer.md`, pass `--source arena/alternatives/2/answer.md --source arena/alternatives/verdict.json` to [`evidence candidate`](evidence.md) to preserve the link. Track that candidate's derivation, Idea Spark card, experiment and decision with `--candidate NAME`.

Arena leaves handoffs untouched. Use a fresh round for new evidence. Edits to inputs invalidate the round, and edits to answers or the review packet invalidate reveal. Arena runs locally and starts no agents, transfers or training.

## Compare existing outputs

For a workflow comparison, collect three unsigned outputs for the same question, step and evidence cutoff. Match the model, tools and budget. Keep failures, withheld proposals and actual costs in your record. Remove identifying details and later outcomes from the review material. These example paths are relative to the project.

```bash
python3 forge.py arena prepare ../demo comparison --mode external --stage proposal \
  --source shared.md --answer forge=outputs/forge.md \
  --answer original=outputs/original.md --answer baseline=outputs/baseline.md
python3 forge.py arena compare ../demo comparison
```

Use any active step. Share only `review.md` and follow the same blind `reveal` procedure with `comparison` as the round name. Forge copies each output and records hashes of the files and shared inputs. The reviewer sees the question, step, supplied evidence and answers. Generation conditions and scientific claims need independent verification.

To revisit earlier candidates, use their saved paths such as `--answer earlier=arena/alternatives/2/answer.md` and supply the new observation with `--source`. Distinguish what each candidate predicted in advance from what the reviewer learned later.

## Paired review across problems

One proposal may pose a more important question while another gives a better test. Use `paired` to preserve those separate judgments. For example, compare ordinary design with the native workflow on a set of [historical Spark questions](spark.md#replay-a-historical-question). Choose the problems and both arms before looking at outcomes. Keep later results hidden and use separate author contexts. Fix the premise, cutoff, allowed information, model, effort and budget within each pair.

### Keep the run records private

For each project save two unsigned answers in a common format, retain the actual run logs, and record the shared conditions and observed resource use in `runs.json`. The file below illustrates the schema. Replace the placeholders with the actual records. Use `kind` of `replay`, `prospective` or `fixture`. Keep software tests in the fixture group.

```json
{
  "kind": "replay",
  "as_of": "2025-01-01",
  "model": "<model and settings>",
  "effort": "<reasoning effort>",
  "tools": "<permitted tools and information>",
  "budget": "<common allowance and units>",
  "reviewer": "<reviewer and protocol>",
  "arms": {
    "ordinary": {
      "status": "submitted", "trace": "logs/ordinary.txt",
      "usage": "<actual cost>", "coverage": "<retrieval coverage>"
    },
    "native": {
      "status": "submitted", "trace": "logs/native.txt",
      "usage": "<actual cost>", "coverage": "<retrieval coverage>"
    }
  }
}
```

Each submitted arm requires a separate project-relative trace and answer. If an arm has no output, set its status to `missing`, `failed` or `withheld`, record a nonempty `reason` and omit its `--answer`. Keep available traces and costs. Prepare the round and include it directly in the report. When an arm departed from the design, describe that in its `deviation` field. The pair can still receive a review and stays out of the matched counts.

### Review before revealing

```bash
p=../recurrent-study
python3 forge.py arena prepare "$p" paired-review --mode paired --stage proposal \
  --source spark/replay/shared.md --conditions runs.json \
  --answer ordinary=outputs/ordinary.md --answer native=outputs/native.md
python3 forge.py arena compare "$p" paired-review
```

The Spark packet supplies the fixed problem and shared evidence. Forge checks the fingerprint, source files and historical cutoff. Passing `spark/ROUND/ANGLE/brief.md` uses the same shared packet and keeps author instructions private. For v3.5 briefs Forge keeps the fixed problem and explicitly supplied evidence. Without Spark, the assignment contains `question.md` and the selected local sources. For historical replay, set an explicit cutoff on Spark. Forge rejects later dates it recognizes in the shared material and flags undated inputs. The checks rely on the available text and metadata. Inspect undated sources, identifiers, narrative hints and possible hindsight yourself.

Give only `review.md` and the blank `assessment.json` from `arena/paired-review/` to a fresh reviewer. Keep the key, project and logs private. Preserve the packet hash and fill out the assessment before revealing either origin.

- Group the mechanisms as `A+B`, `A,B` or `unknown`. In `group_reason` give an equivalence argument, a separating example or the missing evidence.
- Assess `importance`, `originality` against supplied prior work, `prediction` against the strongest simple rival and `feasibility` of a discriminating test at an adequate learning horizon. For each choose `A`, `B`, `tie` for comparable support or `none` for insufficient evidence. Give a reason and one exact quote from each answer. Identical answers require `tie` or `none` throughout. Equivalent mechanisms require `tie` or `none` on originality.
- Save the completed file in the round. Repeat with independently collected outputs for each problem.

```bash
python3 forge.py arena reveal "$p" paired-review --assessment assessment.json
python3 forge.py arena report "$p/arena/paired-review" ../second-study/arena/paired-review
```

The private JSON report rechecks the original files and judgments. Within each combination of shared conditions, stage and arm names, supply each problem once. The report retains incomplete pairs, unreviewed submissions and deviations. Only `counted_pairs` contribute to the per-criterion counts and mechanism group counts. When the judge cannot tell whether the mechanisms differ, the report lists originality votes separately under `unresolved_originality`. Mechanism counts describe agreement within pairs. They cannot establish how many globally novel mechanisms were discovered.

Forge checks quote membership and file consistency. Investigators must verify that the traces describe the submitted outputs, conditions were matched and the reviewer was independent. Different retrieval coverage can make the comparison about the whole workflow. Test actual utility separately through novelty review, adequately trained controls and held-out evaluation. These commands do not generate proposals, run native evaluation or establish scientific gains.

## Prompt audit and ablation

```bash
python3 forge.py audit-prompts
python3 forge.py audit-prompts WORKFLOW.md
python3 -m evals.ablate
python3 forge.py arena prepare ../demo wording --mode ablation
```

The read-only audit measures the guide, Forge prompts and recipe goals by default. Explicit Markdown files or directories replace that inventory. The report identifies repeated paragraphs of at least 60 normalized characters outside fenced code by location. Review those locations before deleting text. Reuse between separate tasks can be intentional. Source bytes differ from model tokens and runtime cost.

Between v3.1 and v3.2, the default guide fell from 5,816 to 2,838 UTF-8 bytes. To include the guidance that moved into individual steps, sum the guide once and every active step's `goal` and `prompts` values once. These measurements use full default plans with no overrides, comparing [v3.1](https://github.com/OceansStill/autoresearch-forge/tree/351932ac3f0b93a2bb0816b37f4db4a0146e8db0) with v3.2. They exclude plugin sources, user questions and any conditional evidence reminders.

| Workflow | v3.1 bytes | v3.2 bytes |
| --- | ---: | ---: |
| General | 7,322 | 4,823 |
| Architecture | 8,032 | 5,757 |
| Optimizer | 8,047 | 5,772 |
| Mechanism | 7,098 | 4,703 |
| Theory | 6,554 | 3,935 |
| Improvement | 6,978 | 4,608 |
| Campaign | 6,689 | 3,711 |

[Offline results](../evals/offline.json) compare the same [synthetic inputs](../evals/ablate.py) under different rules. Disabling just the goal and reframing patterns gives 8 correct endpoints out of 16. With those patterns enabled, all 16 match. The set includes eight targeted requests and eight controls. One English objective phrase was added to the rules during development. These are regression fixtures, with no estimate of accuracy on unseen requests.

| Premise reminder on 18 fixtures | Matched pairs found out of 3 | False alerts out of 15 |
| --- | ---: | ---: |
| Off | 0 | 0 |
| Count two failed predictions | 3 | 13 |
| Check provenance and scope | 3 | 0 |

For a **generation** comparison, the last command prepares three briefs. All share the question, step, evidence, privacy and execution limits. The minimal brief stops there. The domain brief adds the step goal. The full brief adds its selected prompts. Use the same model, settings, allowed tools, response budget and seed within each comparison. Repeat on fresh questions and seeds. Follow the blind review procedure above with `wording` as the round. Keep ties, identical answers, no-winner verdicts and failed trials in the record. Compare the results by question before adopting a longer prompt. The offline measurements above contain no generated research proposals or evidence of improved scientific discovery.
