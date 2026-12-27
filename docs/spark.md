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

Use `--problem-file handoffs/problem.txt` instead of `--problem` for a local question. Repeat `--source` with selected project-relative files such as `handoffs/evidence.md` or a saved Atlas note. Each brief includes only the fixed problem, one premise and the selected material. Review these sources for hints about an existing solution. The original project question and plan are fingerprinted, and local evidence is kept out of the navigator's query. Treat the problem and premise themselves as private. Never submit them to external search. Use public topic terms for authorized searches.

## Work independently

The default premises are theory, architecture and learning dynamics. Choose only what helps. For example, `--angle theory --angle "transfer=Which property of numerical integration survives a change of state representation?"` requests two runs. Each has its own `spark/ROUND/ANGLE/brief.md` and native directory. Cross-run draft lookup is disabled. Filesystem separation cannot prove context isolation. Give each author a fresh context with only its own brief and required skill files.

Use the [ResearchStudio environment](../adapters/researchstudio-idea/INSTALL.md) and a trusted marketplace. In the context assigned to `theory`, run the following commands at the indicated times.

```bash
python3 forge.py spark start "$p" first theory
# After carrying out the current native instruction, ask for the next step.
python3 forge.py spark next "$p" first theory
```

`start` calls the upstream navigator, performs local `quality_init` at idea depth and shows the next native instruction. `next` reads the current state. Both use the configured ResearchStudio interpreter when installed. Neither executes a returned shell command, calls a model or performs a literature search. Preserve the native exit status, including handshakes 10 and 11. Follow the [native skill](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md) and its host runbook. Read complete instructions, inspect commands and pass arguments as data. Keep selection and generation in the same context as upstream requires. Use separate fresh contexts for authoring and review. Stop at the user's scope and report missing tools or evidence.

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
| `generated` | A v2 receipt links the problem, local input files and selection/generation outputs. Publication is still open. |
| `proposal_only` | The [native evidence chain](evidence.md#carry-a-mechanism-into-a-derivation-and-novelty-check) identifies a card and candidate. Novelty and effectiveness remain open. |
| `failed_validation`, `needs_work` or `do_not_generate` | Preserve the outcome and inspect its reason, even if a card exists. |
| `incomplete_or_changed` | Inspect missing or mismatched run artifacts. A change in shared sources invalidates the round as a whole. |

`synthesize` lists the evidence from every angle and gives the host a synthesis task. It does not write a derivation or rank candidates. For each proposal, identify the new object, who produces and consumes it, what its removal changes and where a simpler method would disagree. See the upstream [mechanism guidance](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md#L58-L80) and [selection logic](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/references/system-prompts/ideate_select.txt#L63-L74).

Use ARIS for derivation and novelty assessment. Keep incompatible accounts separate and reference the exact candidate. Only combine operations when the derivation predicts something neither achieves alone. For learning-dependent predictions, [declare a learning window](training.md) before testing. A short pilot can leave the effect unresolved. Carry observed results and limitations into the Wiki.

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

`spark/ROUND/shared.md` contains the common question and selected material, without the author's premise or generation instructions. Each author receives its own brief. The native query includes only the fixed question and that author's premise. Keep private evidence local. For a historical run with `--as-of`, use `--source` with reviewed pre-cutoff files, since current Atlas entries and lessons may reveal later results. To evaluate actual outputs, use [paired review](discovery.md#paired-review-across-problems).
