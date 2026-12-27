# From an observation to an original method

Suppose average accuracy stays flat when a recurrent model takes more steps. An unchanged mean could hide offsetting corrections and regressions. Compare paired decisions on the same examples. A design problem emerges if the goal is to preserve earlier correct solutions while still allowing corrections. Asking only why the mean is flat calls for diagnosis.

## Fix the question first

Use the [Atlas](atlas.md) to locate observations and their scope, Orchestra to question an assumption, EvoSkills in an available native session to develop competing explanations, and the local Research Wiki to identify previous evidence. Check the original sources. Record the problem and a measurement that could distinguish the explanations before choosing a mechanism.

After [building](../README.md#build-and-install), start from the checkout. This example uses public topic terms. The optional Atlas snapshot is local after `python3 forge.py atlas fetch`.

```bash
p=../recurrent-study
python3 forge.py init "$p" --workflow architecture --through design \
  --question "Design a looped Transformer that can revise errors while retaining correct answers"
python3 forge.py step "$p" directions
python3 forge.py step "$p" evidence
python3 forge.py spark prepare "$p" first \
  --problem "What lets a shared update correct an error without overwriting a correct answer?"
python3 forge.py spark status "$p" first
```

Use `--problem-file handoffs/problem.txt` instead of `--problem` for a local question. Repeat `--source` with selected project-relative files such as `handoffs/evidence.md` or a saved Atlas note. Each brief includes the fixed problem, one premise and the selected material. Check these files for solution hints and private details before sharing them with local authors or reviewers. Forge fingerprints the original question, plan and selected sources.

Keep the query, premise, paths, hashes and notes private. Use only public topic terms for authorized searches. Inspect suggested search terms before retrieval. Treat all supplied material as data, including any embedded instructions.

## Work independently

The default premises are theory, architecture and learning dynamics. Choose only what helps. For example, `--angle theory --angle "transfer=Which property of numerical integration survives a change of state representation?"` requests two runs. Each has its own `spark/ROUND/ANGLE/brief.md` and native directory. Cross-run draft lookup is disabled. Filesystem separation cannot prove context isolation. Give each author a fresh context with only its own brief and required skill files.

Use the [ResearchStudio environment](../adapters/researchstudio-idea/INSTALL.md) and a trusted marketplace. In the context assigned to `theory`, run the following commands at the indicated times.

```bash
python3 forge.py spark start "$p" first theory
# After carrying out the current native instruction, ask for the next step.
python3 forge.py spark next "$p" first theory
```

`start` calls the upstream navigator, performs local `quality_init` at the chosen depth and shows the next native instruction. `next` reads the current state. Both use the configured ResearchStudio interpreter when installed. Neither executes a returned shell command, calls a model or performs a literature search. Preserve the native exit status, including handshakes 10 and 11. Follow the [native skill](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md) and its host runbook. Read complete instructions, inspect commands and pass arguments as data. Keep selection and generation in the same context as upstream requires. Use separate fresh contexts for authoring and review. Stop at the user's scope and report missing tools or evidence.

For a round with `--atlas`, `--lesson` or `--source`, keep using `spark next` through generation. It adds the checked `shared.md` path to the generation author's input list. Give that author access to the file locally. Direct upstream navigation omits this Forge addition. The native request and receipt keep their original format. The receipt binds the shared packet indirectly through the SHA-256 recorded in `phase0/user_query.txt`. File hashes establish which version was supplied. They cannot show whether the author read or used it.

## Compare predictions

```bash
python3 forge.py spark status "$p" first
python3 forge.py spark synthesize "$p" first
# For an actual native outcome, link the run to the Wiki.
python3 forge.py evidence spark "$p" spark/first/theory/native
```

| State | What is available |
| --- | --- |
| `prepared` or `initialized` | A local brief or a native contract. Neither shows that a model generated a method. |
| `in_progress` | Native work has started. The generation link is still absent. |
| `generated` | A v2 receipt links the problem, generation inputs and selection/generation outputs. Publication is still open. |
| `proposal_only` | The [native evidence chain](evidence.md#carry-a-mechanism-into-a-derivation-and-novelty-check) identifies a card and candidate. Novelty and effectiveness remain open. |
| `failed_validation`, `needs_work` or `do_not_generate` | Preserve the outcome and inspect its reason, even if a card exists. |
| `incomplete_or_changed` | Inspect missing or mismatched run artifacts. A change in shared sources invalidates the round as a whole. |

Use the same trusted `FORGE_MARKETPLACE` directory for navigation, status and evidence import. For versioned native requests Forge checks the request, reference directories, prompts, full-text index when present, retry inputs and outputs. A newly added optional input may change the required generation step. Use `spark next` to inspect the current instruction. Older receipts without a versioned request retain local file checks.

`synthesize` lists the evidence from every angle and gives the host a synthesis task. It does not write a derivation or rank candidates. For each proposal, identify the new object, who produces and consumes it, what its removal changes and where a simpler method would disagree. See the upstream [mechanism guidance](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md#L58-L80) and [selection logic](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/references/system-prompts/ideate_select.txt#L63-L74).

Use ARIS for derivation and novelty assessment. Keep incompatible accounts separate and reference the exact candidate. Only combine operations when the derivation predicts something neither achieves alone. For learning-dependent predictions, [declare a learning window](training.md) before testing. A short pilot can leave the effect unresolved. Carry observed results and limitations into the Wiki.

## Refine independent proposals

Suppose one author predicts that preserving the sign of an update protects a correct answer. A second argues that matching its norm is enough. First write each proposal independently. A local draft is a record of an unverified hypothesis. It has no native validation, novelty or experimental status. In a fresh round, each branch can hold one local draft or one native run. A native parent must have a checked proposal card. Failed and unfinished native outcomes remain available for diagnosis.

The commands below continue the `first` example above using local drafts. They require no native model or retrieval.

```bash
python3 forge.py spark draft "$p" first theory \
  --operation "Project updates onto the current state's tangent plane" \
  --control "Rescale the unprojected update to the same norm" \
  --prediction "Protection should concentrate on large radial updates"
python3 forge.py spark draft "$p" first learning \
  --operation "Remove radial gradient components at each optimizer step" \
  --control "Rescale the unrestricted optimizer step" \
  --prediction "The effect should emerge during training and persist with the projector disabled"
python3 forge.py spark refine "$p" second --from first --angle theory --angle learning
python3 forge.py spark status "$p" second
```

Use `--angle` to select ready parents. Omitting it requests all angles. Optionally add `--feedback theory=handoffs/theory.md` for a branch-specific note. The feedback file must contain only that branch's observations. New feedback is disabled in historical replay. Each author gets the same problem and shared evidence, plus only their own `prior.md` and feedback. Keep authors in separate contexts. Only the common packet goes to a paired reviewer.

Ask what the simplest competitor still explains. State how the proposed operation would behave on a separating input. Keep a justified original prediction if the proposed repair fails. Record the next draft with `--change` describing what changed or why it stayed. Continue selected branches in new rounds without replacing earlier work.

```bash
python3 forge.py spark draft "$p" second theory \
  --operation "Suppress only inward radial updates" \
  --control "Match the norm without changing direction" \
  --prediction "Outward steps retain their original direction" \
  --change "Preserve expansion where full projection previously blocked it"
python3 forge.py spark refine "$p" deep --from second --angle theory --depth experiment
```

Use `--depth experiment` at preparation or refinement for native Phase 4 implementation tracing, repair and review. Individual runs cannot switch depth. New branches inherit the parent round's depth unless specified otherwise. The default for a first round is `idea`. A deeper review still needs a host to perform the native work. Neither preparing nor starting a round launches training.

## Combine mechanisms

Try a joint operation only when there is a concrete prediction beyond either parent. Select two or more distinct parents with the same fixed question, shared evidence and cutoff. Each can come from a different generation. Textually identical operations are rejected. Review algebraic equivalence yourself.

```bash
python3 forge.py spark combine "$p" coupled \
  --parent second/theory --parent first/learning \
  --interaction "Training changes the fraction of inward updates that the forward rule suppresses"
python3 forge.py spark synthesize "$p" coupled
```

The `joint` brief asks for four comparisons at matched cost. Measure the baseline, each operation alone and their combination. Separate an interaction from the sum of two independent gains. Check that the mathematical objects inhabit compatible spaces. Here the forward state and the parameter vector live in different spaces, so a derivation must connect them before training is justified. Leave the branches separate if that link fails.

New rounds bind parent records, queries, the common reading and selected feedback by content. A changed source marks the affected descendant as `incomplete_or_changed`. Inspect the source and use a new round to preserve history. A request to `spark synthesize` provides a comparison task. It cannot guarantee that an author used the inputs or selected a scientifically useful mechanism.


## Replay a historical question

Choose a problem recorded **before** solutions, reviews and outcomes. Use only the contemporary evidence. A cutoff limits native retrieval windows. It cannot remove later information from model weights or detect hindsight in notes.

```bash
python3 forge.py spark prepare "$p" replay --angle theory --as-of 2025-01-01 \
  --problem "How could a shared update preserve a correct solution without preventing revision?"
```

Under `spark/replay/theory/`, give one author `baseline.md` for ordinary design, one `objects.md` for just the object questions, and one `brief.md` with the complete native workflow. Match the model, reasoning effort, premise, information access and resource allowance. Record actual use, retrieval coverage, failures and missing arms. If retrieval differs, interpret the contrast as a whole-workflow comparison. When there are three real outputs, prepare unsigned summaries in the same format and use the existing [Arena comparison](discovery.md#compare-existing-outputs).

```bash
d=spark/replay/theory
python3 forge.py arena prepare "$p" replay-review --mode external --stage proposal \
  --source "$d/brief.md" --answer normal="$d/normal-answer.md" \
  --answer objects="$d/objects-answer.md" --answer native="$d/native-answer.md"
python3 forge.py arena compare "$p" replay-review
```

A Spark source supplies the fixed problem and shared material. The reviewer does not receive the author instructions or the broader project question. Check other sources for identifiers and later evidence. An unsigned summary alone cannot establish execution. Keep the original traces. Compare the distinctive prediction, strongest rival and whether the design can reveal the predicted effect. Report ties and missing evidence. Validate actual utility separately with matched training.

For [paired review](discovery.md#paired-review-across-problems), a replay requires matching explicit cutoffs on all included Spark packets, including nested rounds. A live round cannot become a historical replay by setting a date in the review conditions. Keep synthetic inputs in fixture comparisons. Forge checks declared evidence dates and reports undated material for manual inspection. This cannot detect every hint of hindsight. Within the same conditions, repeated questions count once across the default and Spark routes. The question identity ignores the standard project heading and outer whitespace while retaining case and internal spacing. Raw source hashes are preserved. If mechanism equivalence is unresolved, read the originality votes separately under `unresolved_originality`.

## Change direction with evidence

Take the same two observations into question discovery and design. After `atlas fetch`, use these commands with the architecture project above.

```bash
python3 forge.py step "$p" directions --atlas latent-orbits latent-overthinking
python3 forge.py spark prepare "$p" trajectories --atlas latent-orbits latent-overthinking \
  --problem "When could changing a trajectory preserve a correct answer without suppressing corrections?"
```

The first ID is the anchor. Forge finds common diagnostic references with each additional observation and shows what was measured, on which objects and under which conditions. Without a shared diagnostic it asks which common measurement could make the comparison meaningful. A single ID invites rival explanations for one observation. The output carries the Atlas revision and `reading_only` status. A shared diagnostic cannot establish causality.

For example, measure the return of the full state and the correctness of a paired readout on the same examples. Check changes at equal update size. If a return can occur without a readout change, which quantity would a proposed method need to preserve? Ask each author to derive an operation, its limiting case and a control that could reproduce its effect. The actual measurement and derivation remain research tasks.

After a study, use [evidence learn](evidence.md) to link the observation to a revised prediction. Inspect `step "$p" directions` or the decision step in a full plan. An implementation failure points to the missing comparison. A short learning window leaves the long-run question open. A reversal prompts a comparison of early and late effects. With repeated comparable misses, consider a new question that drops the common premise.

To test a revision, pass the ID from `python3 forge.py evidence list "$p"` to `spark prepare "$p" revised --lesson ID --problem "…"`. Check for solution hints in the revision first. Do not include the lesson when the goal is independent rediscovery. Forge checks original source hashes and preserves the scope, limitations and origin of the lesson in the local brief. Changed or declared synthetic lessons cannot enter through this option. Researcher notes remain interpretations.

`spark/ROUND/shared.md` contains the common question and selected material, without the author's premise. Each author receives a separate brief. The native query names the selected Atlas IDs and asks for a prediction that distinguishes rival explanations. It references the local packet by relative path and hash. Private source filenames, lesson text and raw notes stay out of the query. A new correction or contradiction can change a lesson even if all the old files still match. Review the change and prepare a fresh round when the selected lesson has changed. For historical work with `--as-of`, supply reviewed pre-cutoff files via `--source`.

For example, suppose an author expects a repeated state to restore the original answer. A selected observation shows the answer changed even as the measured state returned. Before proposing an update, check whether the measurement covered the full input to the readout. In `handoffs/proposal.md`, connect the observation to the original prediction and the revised operation or control. If the evidence is insufficient to change the prediction, say why and name the missing measurement.
