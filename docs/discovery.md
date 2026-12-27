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

Forge matches the same question, workflow, scope, premise and earlier prediction. Keep these descriptions consistent. It compares distinct fix names, source hashes and study IDs. A matching pair surfaces an advisory with two ledger references in `directions`, `evidence`, `proposal` or `decision`. It cannot reject a direction, schedule another run or change the research decision.

Use `--reason undertrained`, `implementation` or `inconclusive` when appropriate. Changed sources, synthetic reports, incomplete studies, unknown training provenance and reversals across horizons cannot trigger the cue. Local validation applies only to its recorded horizon. A plain text file is an investigator's attestation. Forge cannot infer from prose whether the controls were sound or two observations were statistically independent. See [evidence handoffs](evidence.md).

## Independent drafts

```bash
python3 forge.py arena prepare ../demo alternatives
```

The three local packets in `../demo/arena/alternatives/{1,2,3}/brief.md` start from the same question. One starts from first principles, another borrows an idea from another field and a third develops a simple rival. Include common evidence with repeated `--source PATH` arguments relative to the project. Only supply material appropriate for every participant. `--stage proposal` or `--stage evidence` selects a different active step.

1. Give **only one brief** to each fresh, authorized context. Keep the project, other responses and key out of those contexts. Save each unsigned reply as `answer.md` beside its brief. Inspect for self-identification. Forge prepares files locally and cannot enforce isolation or remove identifying clues in prose.
2. Run `python3 forge.py arena compare ../demo alternatives`. Give only `review.md` to a fresh reviewer. Answers appear in randomized order. Assess their importance, proposed mechanisms, discriminating predictions and evidence limits. Record convergence if drafts coincide.
3. Record the blind decision with `python3 forge.py arena reveal ../demo alternatives --choice tie --reason "Both accounts predict the observations available so far"`. Choices are `A`, `B`, `C`, `tie` or `none`. The command saves `verdict.json` containing the choice, rationale and key. Reviewers should remain blind until then. The verdict leaves handoffs untouched.

Use a new round name for a new comparison. Source edits invalidate the round and changes to answers or the review packet invalidate reveal. No agents, paid services, transfers or training start from these commands.

## Prompt audit and ablation

```bash
python3 forge.py audit-prompts
python3 forge.py audit-prompts WORKFLOW.md
python3 -m evals.ablate
python3 forge.py arena prepare ../demo wording --mode ablation
```

The read-only audit measures the guide, Forge prompts and recipe goals by default. Explicit Markdown files or directories replace that inventory. The report identifies repeated paragraphs of at least 60 normalized characters outside fenced code by location. Review those locations before deleting text. Reuse between separate tasks can be intentional. Source bytes differ from model tokens and runtime cost.

The default guide fell from 5,816 to 2,838 UTF-8 bytes. To include the guidance that moved into individual steps, sum the guide once and every active step's `goal` and `prompts` values once. These measurements use full default plans with no overrides, comparing [v3.1](https://github.com/OceansStill/autoresearch-forge/tree/351932ac3f0b93a2bb0816b37f4db4a0146e8db0) with v3.2. They exclude plugin sources, user questions and any conditional evidence reminders.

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

| Premise reminder on 14 fixtures | Matched pairs found out of 2 | False alerts out of 12 |
| --- | ---: | ---: |
| Off | 0 | 0 |
| Count two failed predictions | 2 | 10 |
| Check provenance and scope | 2 | 0 |

For a **generation** comparison, the last command prepares three briefs. All share the question, step, evidence, privacy and execution limits. The minimal brief stops there. The domain brief adds the step goal. The full brief adds its selected prompts. Use the same model, settings, allowed tools, response budget and seed within each comparison. Repeat on fresh questions and seeds. Follow the blind review procedure above with `wording` as the round. Keep ties, identical answers, no-winner verdicts and failed trials in the record. Compare the results by question before adopting a longer prompt. The offline measurements above contain no generated research proposals or evidence of improved scientific discovery.
