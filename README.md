# ![AutoResearch Forge](docs/assets/forge-banner.webp)

**v3.16.0 · Choose skills for a research question and combine them across plugins in the same step.**

[中文说明](README.zh-CN.md) · [Recursive improvement](#recursive-improvement) · [Idea Spark](#idea-spark) · [Forge Atlas](#forge-atlas) · [Workflow design sources](#workflow-design-sources) · [Research workflow](#research-workflow) · [Install](#build-and-install) · [Try a project](#try-a-project) · [Changes](CHANGELOG.md) · [Cite Forge](CITATION.cff) · [BibTeX](references.bib) · [Credits](NOTICE.md) · [Licensing](LICENSE.md)

Suppose an optimizer wins early in training and falls behind later. What would distinguish a better update rule from a learning rate that simply suits the first few steps? Forge gives Codex tools to develop competing explanations, check related work, design a matched test and remember what the result actually showed.

**New in v3.16**　[Track how memory informs a decision](docs/usage.md). Record a plan before a lookup, cite the change and follow up on recurring problems. `usage report` separates recorded decisions, team receipts and the validation history of design advice. Ordinary lookups stay read-only.

**New in v3.15**　[Trace research memory](docs/memory.md) from a paper or Wiki idea to experiments, decisions, manuscript claims and proposed design checks. `memory trace` shows overlapping samples and keeps the audit, support for a prediction and decision to continue separate.

**New in v3.14**　[Learn design checks from audited runs](docs/field-learning.md). Replay historical failures, freeze predictions on held-out designs and test a candidate in a new project without changing its decisions. Check for missed defects and false alarms before keeping any advice.

**New in v3.13**　[Trace individual findings and compare research questions](docs/claims.md) across independent drafts. [Construct counterexamples and choose distinguishing tests](docs/rivals.md), [check pilot controls and coverage](docs/feasibility.md) and [verify a reservation](docs/team-runs.md) against current files.

**New in v3.12**　[Coordinate research sessions](docs/team.md) across separate working directories. [Check experiments for overlap](docs/team-runs.md), [compare manuscript branches](docs/manuscripts.md) and trace a withdrawn observation to every affected version.

**New in v3.11**　[Search a private library](docs/papers.md) with keywords and optional multilingual embeddings. Inspect page-level formulas, controls and limitations. Compare opposing estimates with both experimental settings visible. Evaluate retrieval on your own labeled pages.

## Skill sources

| Plugin | Codex skills | How it helps |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | Challenge assumptions, transfer ideas between fields, plan training and evaluation. |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | Explore competing explanations with the EvoScientist application, WebUI and 16 native [EvoSkills](https://github.com/EvoScientist/EvoSkills). |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea) | 4 | Develop one proposal with Idea Spark, find papers, check overlap or request feedback on an idea. |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | Set up a task, preview an experiment, run an approved campaign and inspect results. |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | Check novelty, audit experiments, evaluate claims and maintain the Research Wiki. |
| [Forge Atlas](docs/atlas.md) | 3 | Search reported LLM phenomena, compare related observations and derive testable mechanisms. |

The [catalog](catalog/skills.tsv) covers **five framework integrations and one Forge connector**. Its 223 upstream skills include 192 direct Codex skills and 31 native skills. Adding two Forge launchers and three original Atlas skills gives **228 entries**, including **197 Codex entrypoints**. See `build/marketplace/registry.json` for sources, paths and capabilities.

## Workflow design sources

Forge also adapts selected ideas from three sources in its own prompts and local commands. They require no additional installation and add no entries to the skill catalog.

| Source | Ideas adopted | How Forge uses them |
| --- | --- | --- |
| Wishful Research | Set an ambitious research goal before choosing a method. | The [`wish` prompt](docs/discovery.md#compose-one-step) identifies a target, an early signal of progress and the outcomes that must hold. |
| [pstack](https://github.com/cursor/plugins/tree/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack) by Lauren Tan (poteto) | Reframe, Sharpen, Attack the Premise, No Prose and Arena | `reframe` and `sharpen` clarify the question. `attack-premise` revisits assumptions behind [repeated failures](docs/discovery.md#repeated-failures). [`audit-prompts`](docs/discovery.md#prompt-audit-and-ablation) locates repeated text. [`arena`](docs/discovery.md#independent-drafts) supports independent drafts and blind comparisons. |
| [Ponytail](https://github.com/DietrichGebert/ponytail/tree/v5.3.3) by DietrichGebert | Avoid overengineering and speculative defensive code. | The `ponytail` prompt focuses implementation on the change needed to test the mechanism while preserving controls, regression checks and data protections. |

See the [design credits](NOTICE.md#workflow-design-credits) and [Forge prompt definitions](forge_prompts.py).

## Research workflow

[Local paper search](docs/papers.md) finds formulas, experiments, appendices and limitations in a page index. With a library configured, `step` can show page references and excerpts during `directions` and `evidence`. Use `--no-papers` to skip the lookup.

For the optimizer question, derive the update rule with `aris:formula-derivation`. Combine `orchestra-ai-research:ml-training-recipes` and `aris:experiment-plan` in one design step. To isolate the effect of one state variable, add `aris:ablation-planner` to that step.

```mermaid
flowchart TD
    Q["Scientific goal and scope<br/>Choose skills by step"] --> D["Find a consequential question<br/>Orchestra and EvoSkills"]
    P["Atlas observations and primary sources"] --> D
    D --> H["Compare rival explanations<br/>Fix a question and a distinguishing observation"]
    H --> M["Independent drafts and derivations<br/>Idea Spark and ARIS"]
    M -.-> B["Optional blind Arena review<br/>Operations, predictions and controls"]
    B -.-> N
    M --> N["Novelty review and study design"]
    N -->|Authorized| T["Probe the operation and match training<br/>Check the learning window"]
    N -->|Authorized| C["Native Scientist v3 search<br/>Freeze and evaluate in isolation"]
    T --> R["ARIS review and synthesis<br/>Separate integrity, acceptance and claims"]
    C --> R
    R --> W["Research Wiki<br/>Scope and prediction changes"]
    W -.->|Insufficient training| N
    W -.->|Repeated comparable misses| D
    W -.->|New evidence separates rivals| H
    W -.->|Conflicting evidence| R
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

“Causal analysis is complete. Please design a new architecture.” selects the architecture template. “Only derive a new optimizer, no hyperparameter search” selects just the derivation. `forge.py plan` uses English and Chinese rules to identify the research object, background tools, negation and scope. It shows matched terms, alternatives and inferred stopping points. Use `--workflow` to choose a [template](forge_recipes.py) and `--through` for an explicit endpoint. **Planning never starts a model, training run or review.**

Run `python3 forge.py step PROJECT decision --json` to see suggested `next_questions` with their candidates, conditions and supporting records. The researcher decides which questions to pursue.

| Workflow | How the skills work together |
| --- | --- |
| `architecture` | Combine Idea Spark with a derivation. Design matched training from initialization and ablations. |
| `optimizer` | Derive the update rule. Control for step size, tuning budget and training horizon. |
| `mechanism` | Start from a reported phenomenon, check source scope and compare competing explanations with a matched intervention. |
| `theory` | Derive, write and check a proof independently. Skip experimental design and execution. |
| `improvement` | Start with existing failures, compare simple fixes and check for regressions. |
| `campaign` | Start with the benchmark. Separate search scores from isolated final evaluation. |
| `general` | Start with competing explanations when no more specific intent matches. |
| `custom` | Choose as little as one skill. The order of `--use` defines the steps. |

<details>
<summary>See the five-plugin workflow diagram used in v2 projects</summary>

```mermaid
flowchart TD
    A["Research goal"]
    subgraph Sources[" "]
        B["Orchestra<br/>Creative thinking"]
        C["EvoScientist<br/>Prior evidence and<br/>rival explanations"]
    end
    A --> B
    A --> C
    B --> D["ResearchStudio Idea<br/>Develop an original<br/>mechanism"]
    C --> D
    D --> E["ARIS + ResearchStudio<br/>Check novelty"]
    E --> F["Agentic Scientist v3<br/>Design experiments<br/>and train models"]
    F --> G["ARIS<br/>Audit results and<br/>evaluate claims"]
    G --> H["Research Wiki<br/>Shared knowledge"]
    H --> B
    H --> C
    style Sources fill:none,stroke:none
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

</details>

### Recursive improvement

Suppose the proposals keep rediscovering an existing rule. Forge can ask the author to factor that rule into steps and change one dependency. If the revised proposals still lose, it can try the reverse approach. Construct the mapping to the existing rule, then design an operation that makes that mapping impossible.

```mermaid
flowchart TD
    L["Wiki evidence and earlier reviews"] --> R["Current researcher"]
    R --> Q{"What should change?"}
    Q -->|Skill| A["Compare the new and current skills<br/>on fresh questions"]
    Q -->|Selector| B["Propose a local or borrowed selector"]
    B --> C["Compare offspring on two parents<br/>One unused batch per parent"]
    C -->|Both pairs win| G["Keep only the selector"]
    G --> A
    C -->|Otherwise| K["Keep the incumbent and record the result"]
    A -->|Win| W["Use the local skill in prospective projects"]
    A -->|No win| K
    K --> Q
    W --> F["Check later results and source decisions"]
    F -->|Regression| U["Roll back affected versions"]
    U --> R
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:12px,ry:12px,font-size:13px
```

- `evolve propose --auto` chooses a change using checked outcomes. It can revise the design step that addresses originality, prediction, importance or feasibility. [Reviewed EvoScientist AutoSkills drafts](docs/autoskills.md) can also enter a local comparison.
- `evolve propose --from-project` borrows a selector for the same diagnosis. Each selector generates a proposal skill for each starting point. Fresh authors answer the same questions within each pair. Both pairs must win their own blind comparisons. A proposed researcher then faces a separate comparison with the incumbent.
- Rehearsal is the default. Only `evolve init --prospective` enables project-local guidance in `step proposal` and new nonhistorical Idea Spark author materials. The host coordinates authors and reviewers. Installed plugins and grading rules stay fixed.
- Use [team lessons](docs/lesson-bridge.md) to test a candidate as a project-local proposal change. Prospective use requires explicit retention and a separate proposal comparison.

**What we measured.** `python3 -m evals.evolution` checks six decisions on 18 scripted tasks and rolls back three changes. In a separate [replay of 104 published AutoML tasks](docs/replay.md), neither strategy change qualified. The retained rule and fixed baseline picked the same method on all 19 final task families. This leaves the effect on scientific creativity open.

See [commands, selection criteria and rollback](docs/evolution.md).

### Idea Spark

![A robot smith compares a glowing coil, a loop and a branching structure on the same blueprint.](docs/assets/idea-spark.webp)

A flat accuracy curve can hide both corrections and regressions. First measure how often each happens. If the goal is to build a method, ask what would allow a recurrent update to correct mistakes while preserving correct answers. Give independent authors the same problem and different starting assumptions.

```mermaid
flowchart TD
    G["Long-term goal"] --> A["Atlas<br/>Observations and gaps"]
    G --> O["Orchestra<br/>Cross-field insights"]
    G --> E["EvoSkills<br/>Rival explanations"]
    G --> W["Research Wiki<br/>Prior evidence"]
    A --> P["Fix a question and a distinguishing observation"]
    O --> P
    E --> P
    W --> P
    P --> T["Idea Spark<br/>Theory"]
    P --> S["Idea Spark<br/>Architecture"]
    P --> L["Idea Spark<br/>Learning dynamics"]
    T --> V["Refine each branch independently<br/>Keep the earlier prediction"]
    S --> V
    L --> V
    V --> D["Derive and compare mechanisms"]
    D -.->|Test an interaction| J["Compare each operation alone<br/>and both together"]
    J --> R
    D --> R["ARIS novelty check and review"]
    R --> F["Authorized training and validation<br/>Test the predicted learning window"]
    F -.-> W
    style P fill:#fff0ce,stroke:#d69e2e,color:#422006
    classDef spark fill:#dbeafe,stroke:#2563eb,color:#172554
    class T,S,L spark
```

The three premises are examples. Record an unverified operation, control and prediction with `spark draft`. Revise selected branches with `spark refine`. If the interaction predicts a distinct outcome, prepare a joint proposal with `spark combine`. Use `--depth experiment` on a selected round to request a native technical review.

`spark prepare` creates local briefs, `spark start` initializes one native run and `spark next` returns the current instruction for its host. `spark status` distinguishes preparation, generated artifacts, failed validation and proposal evidence. `spark synthesize` shows the sources for comparing predictions. A model still needs to carry out the native steps. For diagnosis alone, keep the focus on the explanation.

[Run the example and replay historical problems](docs/spark.md) · [Microsoft's mechanism guidance](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea/skills/idea_spark/SKILL.md#L58-L80) · [Compare training windows](docs/training.md)

### Forge Atlas

If accuracy stays flat over additional iterations, are the same examples still correct? Check paired gains and losses before attributing a plateau to convergence. Compare [answer retention](https://github.com/OceansStill/llm-phenomena-atlas/blob/082dfd947e4a6d970684adcde3083bd5eb058208/differential-diagnosis.md#loop) with [the function of a hidden-state trajectory](https://github.com/OceansStill/llm-phenomena-atlas/blob/082dfd947e4a6d970684adcde3083bd5eb058208/open-questions.md#trajectory).

The separately maintained [LLM Phenomena Atlas](https://github.com/OceansStill/llm-phenomena-atlas/tree/082dfd947e4a6d970684adcde3083bd5eb058208) supplies 66 reported phenomena, 16 diagnostics, 79 papers and technical reports, 98 directed references, 82 diagnostic links and six open questions at the default revision. The local Research Wiki keeps the project's hypotheses, experiments and decisions.

| New `mechanism` step | Forge Atlas skill | Contribution |
| --- | --- | --- |
| `directions` | `phenomena-search` | Find the closest observation and identify a mismatch in model, setting or measurement. |
| `evidence` | `phenomena-connect` | Compare the original sources and shared diagnostics. Identify rival explanations with different predictions. |
| `proposal` | `phenomena-to-mechanism` | Derive a mechanism and a distinguishing test. Specify when a trainable method would be worth investigating. |

```mermaid
flowchart TD
    O["Observed anomaly"] --> A["Read-only Atlas snapshot"]
    A --> S["Find phenomena and check primary evidence"]
    S --> C["Compare connections and competing explanations"]
    C --> M["Derive a mechanism and opposing predictions"]
    M --> T["Design a distinguishing test"]
    T -->|Authorized observations| D{"What did the evidence support?"}
    D --> E["Explanation or new observation"]
    D --> P["Candidate architecture or optimizer"]
    P --> V["Matched training and validation when authorized"]
    V --> W["Local Research Wiki"]
    E --> W
    W -.->|Separate, reviewed contribution| A
```

```bash
python3 forge.py atlas fetch
python3 forge.py atlas search "looped transformer"
python3 forge.py atlas connect latent-overthinking latent-orbits cyclic-fixed-points
python3 forge.py atlas browse atlas.html
```

Only `atlas fetch` retrieves public data. Search and export run locally, with no vector database. For LLM questions, new architecture, optimizer and general plans can also include Atlas search and comparison. See [pinned data, local notes and transfer to a method study](docs/atlas.md). The reader has no public write path.

### From observations to design

When a hidden state returns near an earlier state, is the model more likely to spoil a correct answer? Match the same examples and check the measurement sites in the original studies. Then ask whether one effect can change independently. After building and running `atlas fetch`, try the following example.

```bash
p=../trajectory-study
python3 forge.py init "$p" --question "Design a new architecture for a recurrent language model" --through design
python3 forge.py step "$p" directions --atlas latent-orbits latent-overthinking
python3 forge.py spark prepare "$p" first --atlas latent-orbits latent-overthinking \
  --problem "How can later computation preserve correct answers without losing the ability to correct errors?"
```

This prepares independent briefs with the same reading leads. Once results are available, `step` suggests a follow-up based on the evidence. Insufficient exposure calls for a closer look at the predicted window. Repeated misses under comparable conditions invite a question free of the shared assumption. Use `--lesson ID` on a new `spark prepare` to test a particular revision.

### Start with the question

Suppose two changes to an optimizer both help early and fade later. Which observation would separate a better update direction from a temporarily favorable step size? State the lasting gain worth pursuing and the accuracy or cost that must hold. Make the time of the comparison explicit before choosing an intervention.

If two distinct changes miss the same prediction under comparable conditions, `forge.py step` can flag the [shared premise](docs/discovery.md#repeated-failures) and link both records. In this example, check whether the early lead actually predicts a lasting gain before trying a third change.

```bash
python3 forge.py plan --question "Only reframe the research question about this optimizer"
python3 forge.py plan --question "A new architecture with AdamW" --prompt directions=wish,sharpen
python3 forge.py prompts
python3 forge.py audit-prompts
```

Use `--prompt directions=none` to clear that step's prompt list. For separate drafts, use the optional [Arena and blind prompt comparison](docs/discovery.md#independent-drafts). The [offline checks](evals/offline.json) measure scope selection and failure alerts. Scientific originality still requires assessment of actual proposals.

### Compare competing mechanisms

A recurrent model may learn to preserve useful state selectively. A simpler explanation is that it takes smaller steps on every example. Keep both explanations and ask where their predictions differ after matching the update size. A [candidate record](docs/evidence.md#keep-competing-mechanisms-in-view) can link each draft to its own Idea Spark card, measurements and audit.

```bash
python3 forge.py init ../state-study --question "Design a recurrent cell with a learned state update" --through design
python3 forge.py evidence candidate ../state-study retain \
  --operation "Gate the write using the prior state" --assumption "Useful prior evidence is identifiable" \
  --prediction "Selective gains survive matching update size" --horizon "Compare steps 500 and 1000"
python3 forge.py evidence candidate ../state-study scale \
  --operation "Use a fixed residual multiplier" --assumption "A smaller step explains the benefit" \
  --prediction "Gains vanish after matching update size" --horizon "Compare the same two checkpoints"
python3 forge.py step ../state-study proposal
python3 forge.py step ../state-study design --candidate retain
python3 forge.py train init ../state-study --candidate retain --learning-window 500 1000
```

- A shared question can have several candidates. Select one with `--candidate` for separate handoffs from proposal to decision. Return to the overview when new evidence distinguishes the alternatives.
- [Arena](docs/discovery.md#compare-existing-outputs) can compare existing outputs from three workflows anonymously. Reviewers can group equivalent mechanisms. The mechanism count remains unknown until a reviewer supplies a grouping.
- Set `"learning_window": [500, 1000]` in the [training study](docs/training.md) and include both endpoints in `horizons`. Reports separate completion, window coverage and paired differences by seed. Coverage alone cannot establish a benefit.
- “Skip novelty checks” drops the separate novelty step. Idea Spark can still run its internal retrieval. Say “no external retrieval” for a plan using only supplied material. Check any manual skill overrides.

### Following one question in one or more sessions

Start in one session. A single session can manage several projects. [Cross-session coordination](docs/team.md) is optional. Two, three or more sessions can pick up the same question in turn, share work or explore separate hypotheses in parallel.

For the optimizer example, the key question is whether the early advantage survives once the baseline takes updates of comparable size. Codex writes only the notes relevant to the requested work. Each note gives the next step something concrete to check.

| Note in `handoffs/` | What to record for this study |
| --- | --- |
| `directions.md` | Reframe the problem. Does the direction of each update matter, or just its size? |
| `evidence.md` | Check earlier runs for update norms and validation curves. Flag any missing measurements. |
| `proposal.md` | State a prediction. If direction explains the advantage, matching update norms should leave an early lead. |
| `novelty.md` | Identify which papers already tested that prediction, how their controls differ and where the search was incomplete. |
| `design.md` | Match initialization, data order and token budget. Include a baseline with matched update norms and choose evaluation points in advance. |
| `results.md` | For authorized runs, link the commands, run directories, measured norms, curves and failed attempts. |
| `decision.md` | Decide which explanation the comparison supports and what remains open. A short run leaves long-term performance unresolved. |

When archiving, ARIS links the proposal, papers and experiment records in `research-wiki/`. On the next study, read those cards and record which prediction or control changed. For example, if matching update norms erased the lead, carry that control into the next optimizer comparison. EvoScientist session history stays separate unless explicitly transferred.

### From a candidate to a revised prediction

| Question | How Forge helps |
| --- | --- |
| What competing mechanisms might explain the gap? | General, architecture and optimizer plans combine Orchestra analogies with EvoSkills `research-ideation`. Preserve alternatives with different predictions. Native skills require an existing EvoScientist session. |
| Is the derivation about the same mechanism that was checked for novelty? | `evidence spark` checks native receipts and the candidate revision. Use the same mechanism record for derivations and comparisons. Retain failed validation and search gaps. |
| What if the effect appears late? | [Matched training](docs/training.md) compares baseline, control and candidate across seeds, data order, tuning slots, compute and validation horizons. An existing sealed evaluation has separate native evidence. |
| Which prediction changes next? | `evidence review` links the original claim and audit. After comparing runs with Orchestra, use `evidence learn` to record the change. `step` links applicable records. [Export selected lessons](docs/evidence.md) to local EvoSkills memory explicitly. |

Use `train init PROJECT --demo` for a synthetic example and `train plan PROJECT` to inspect the matrix. Local training starts with `train run PROJECT`. You can also use the optional [PyTorch language model](training/causal_lm.py) or a custom trainer. `train slurm` generates an array script without submitting it.

## Build and install

Use Linux, Git, Python 3.9+ and a Codex CLI with `codex plugin`. The builder uses the standard library. It reads [pinned Git commits](sources.lock.json) and the adapters in this repository. Building and registering the plugins makes no model calls and starts no experiments.

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v3
cd autoresearch-forge-v3
python3 build.py
python3 -m unittest discover -s tests -v
```

**Upgrading from an earlier version?** Keep the previous build and project directories. After the new build passes, run `codex plugin marketplace remove autoresearch-forge` once if the old local marketplace is registered. The CLI needs the original registration removed when the source directory changes. Skip this step on a fresh installation.

Run the commands below from the new repository. Omit any `plugin add` line you do not need. Avoid duplicate copies from other marketplaces. Keep the generated marketplace directory in place and open a new Codex session after registration.

```bash
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add orchestra-ai-research@autoresearch-forge
codex plugin add evoscientist@autoresearch-forge
codex plugin add researchstudio-idea@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
codex plugin add forge-atlas@autoresearch-forge
codex plugin list --marketplace autoresearch-forge --json
```

## Try a project

After building, run these commands from the Forge repository. They only search and preview. For a private question omit `--question` to enter it without putting it into shell history.

```bash
python3 forge.py workflows
python3 forge.py skills --capability design
python3 forge.py skills --provider evoscientist --kind evo-native
python3 forge.py plan --question "Why does an optimizer lead early and fall behind later?" --through design
```

**Compose from scratch.** This example selects two steps. Each combines skills from multiple plugins and passes along the question, relevant Wiki cards and any earlier notes in the plan.

```bash
python3 forge.py plan --workflow custom --question "Which learned parameters explain the benefit of a new block?" \
  --use proposal=researchstudio-idea:idea-spark,aris:formula-derivation \
  --use design=orchestra-ai-research:ml-training-recipes,aris:ablation-planner
```

**Create and refine a project.** `init` writes `question.md`, the [project guide](WORKFLOW.md) as `AGENTS.md`, `forge-plan.json`, an empty `handoffs/` directory and a fresh `research-wiki/` in a new directory. This example replaces the proposal skills and adds ablation planning. `--skip novelty` removes the outer comparison. Idea Spark retains its internal retrieval. Select `aris:formula-derivation` alone for an offline derivation.

```bash
python3 forge.py init ../architecture-study --question "Which states must a recurrent architecture learn?" --through design
python3 forge.py replan ../architecture-study --use proposal=aris:formula-derivation \
  --add design=aris:ablation-planner
python3 forge.py step ../architecture-study design
python3 forge.py status ../architecture-study
python3 forge.py doctor ../architecture-study --stage design
```

- `--use` replaces a selection or adds a new step. `--add` appends skills. Separate IDs with commas and repeat the option for different steps. `--through` includes the named final step. To extend the example, use `replan` with `--through results`. This keeps active selections and restores later steps from the template defaults. An explicit `--workflow` starts over from the chosen template. Replanning preserves old notes. Check their relevance before reuse.
- `step` prints one task and relevant evidence references. `status` marks affected notes as `stale` when the question or earlier steps change. Revisit the original scope before revising those notes.
- `doctor` checks selected files, revisions, Python dependencies, stage compatibility and known native prerequisites. Missing context or readiness gaps produce a nonzero exit. Use `--files-only` for an installation check or `--stage` for one step. Supply `--context` for an existing v3 task or phase directory and `--evo-workspace` for an existing EvoScientist workspace. The presence of a directory cannot confirm an active session, account access or GPU availability. `skills`, `plan`, `step` and `doctor` support `--json`.
- Native skills belong to an authorized application session or campaign phase. The entrypoint identifies the host. Forge never launches a campaign to access an internal skill or synchronizes private histories. If the optional runtime is missing, follow the setup below or use `--use evidence=aris:research-lit` in this example.
- Start `codex` in `../architecture-study` and try “Follow forge-plan.json for design only. Match training budgets and propose an ablation that distinguishes mechanisms. Stop before training.” The project ignores all files in Git by default. Review the actual contents before sharing.

**Migrating an existing project.** `status` reads v2, v3.0, v3.1, v3.2, v3.3, v3.4, v3.5, v3.6, v3.7, v3.8, v3.9, v3.10, v3.11, v3.12, v3.13, v3.14 and v3.15 projects. Continue an existing evolution cohort on its original version. `replan PROJECT --workflow auto` adopts current defaults and backs up the original stock guide. Review local skill selections first. Custom v3 guides remain in place. Projects with a custom guide and no plan require a manual merge. New projects include the read-only ARIS fanout role.

## Runtime setup

The skills are available after registration. Extra software depends on which tools you invoke.

- [Orchestra](adapters/orchestra-ai-research/INSTALL.md) supports ideation directly. Training and evaluation depend on the relevant software and hardware. Autonomous iteration and session recording are opt-in.
- [ResearchStudio Idea](adapters/researchstudio-idea/INSTALL.md) documents Python dependencies, search providers, Idea Spark and PDF extraction. Keep private drafts local and search with public topic terms.
- [ARIS](adapters/aris/INSTALL.md) provides helper setup. External reviewers, search services and compute resources require separate access.
- [EvoScientist](adapters/evoscientist/INSTALL.md) installs missing EvoSkills and the WebUI, then skips starting a persistent server.
- [Agentic Scientist v3](adapters/agentic-scientist-v3/INSTALL.md) builds the run inspector. The full paper and sealed evaluation stages require Docker. The `preview` command runs the bundled circpack example with `--dry-run`. The `doctor` command may report missing prerequisites.

To install the last two applications, run the following from the Forge repository root with [uv](https://docs.astral.sh/uv/), Git, Node.js 22, npm and network access. The installers use separate Python 3.12 environments. To isolate the runtimes, export `RESEARCH_PLUGIN_HOME` before installation and when starting Codex. The default is `~/.local/share/research-plugins`.

```bash
plugins="$PWD/build/marketplace/plugins"
evo="$plugins/evoscientist/scripts/runtime.py"
v3="$plugins/agentic-scientist-v3/scripts/runtime.py"

python3 "$evo" install
python3 "$evo" version
python3 "$evo" skills
python3 "$evo" webui-check

python3 "$v3" install
python3 "$v3" version
python3 "$v3" preview
python3 "$v3" doctor
```

Keep credentials outside the repository. Verify data access, costs, hardware, provider accounts and the actual commands before launching a campaign.

## Rebuild offline

Use `python3 build.py --sources DIR` with Git repositories named `aris`, `agsci`, `orchestra` and `researchstudio` containing the pinned commits. Local working tree changes are ignored. Optional runtime installation still requires separate downloads. The builder preserves existing output. For another build use `--output PATH`, set `FORGE_MARKETPLACE=PATH` for tests and the planner, or pass `--marketplace PATH` for an individual command.

## Cite the integration and the work you used

> Yijia Li (CUHK-SZ). *AutoResearch Forge*, version 3.16.0, 2026. [GitHub](https://github.com/OceansStill/autoresearch-forge)

Use the `autoresearchforge` entry in [references.bib](references.bib) or the [citation metadata](CITATION.cff). Please also cite the original papers and software you used. Review the [adaptation notes](NOTICE.md) and [component licenses](LICENSE.md) before redistributing built material.

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
