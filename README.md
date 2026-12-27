# AutoResearch Forge

**v3.0.0 · Choose skills for a research question and combine them across plugins in the same step.**

[中文说明](README.zh-CN.md) · [Research workflow](#research-workflow) · [Install](#build-and-install) · [Try a project](#try-a-project) · [Changes](CHANGELOG.md) · [Cite Forge](CITATION.cff) · [BibTeX](references.bib) · [Credits](NOTICE.md) · [Licensing](LICENSE.md)

Suppose an optimizer wins early in training and falls behind later. What would distinguish a better update rule from a learning rate that simply suits the first few steps? Forge gives Codex tools to develop competing explanations, check related work, design a matched test and remember what the result actually showed.

## Skill sources

| Plugin | Codex skills | How it helps |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | Challenge assumptions, transfer ideas between fields, plan training and evaluation. |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | Explore competing explanations with the EvoScientist application, WebUI and 16 native [EvoSkills](https://github.com/EvoScientist/EvoSkills). |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/063f10088af49909e1a4a7ea8d29efe19633f34e/ResearchStudio-Idea) | 4 | Develop one proposal with Idea Spark, find papers, check overlap or request feedback on an idea. |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | Set up a task, preview an experiment, run an approved campaign and inspect results. |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | Check novelty, audit experiments, evaluate claims and maintain the Research Wiki. |

The [catalog](catalog/skills.tsv) labels **223 upstream skills** across ten capabilities. Codex can use 192 directly. The other 31 run inside their host applications, including two built into EvoScientist, 16 EvoSkills and 13 internal Agentic Scientist v3 skills. Two Forge launchers bring the catalog to **225 entries**, including **194 Codex entrypoints**. The builder writes each skill's source, path, capabilities and entrypoint to `build/marketplace/registry.json`.

## Research workflow

For the optimizer question, derive the update rule with `aris:formula-derivation`. Combine `orchestra-ai-research:ml-training-recipes` and `aris:experiment-plan` in one design step. To isolate the effect of one state variable, add `aris:ablation-planner` to that step.

```mermaid
flowchart TD
    Q["Research question"] --> P["Match a template<br/>or choose skills"]
    K["Catalog<br/>Capability and host"] --> P
    P --> F["forge-plan.json<br/>Skills and handoffs"]
    F --> A["Model or optimizer<br/>Derive and design<br/>matched runs"]
    F --> B["Theory<br/>Prove and check"]
    F --> C["Campaign<br/>Task and budget"]
    A --> D["Deliver the design"]
    C --> D
    D -->|Run authorized| E["Record runs<br/>Assess evidence"]
    E --> W["Research Wiki<br/>Update predictions"]
    B --> W
    W -.-> P
    classDef default fill:#E5F2FF,stroke:#339CFF,color:#155892,stroke-width:1px,rx:14px,ry:14px,font-size:13px
```

The diagram shows three possible combinations. Each project uses only the selected steps. `forge.py plan` suggests one [built-in workflow](forge_recipes.py) using English or Chinese keywords and shows the matching terms. Specify `--workflow` to resolve ambiguous questions. **A request for a design ends with the design.** A plan grants no permission to run an experiment.

| Workflow | How the skills work together |
| --- | --- |
| `architecture` | Combine Idea Spark with a derivation. Design matched training from initialization and ablations. |
| `optimizer` | Derive the update rule. Control for step size, tuning budget and training horizon. |
| `mechanism` | Connect observed behavior to paired interventions and restoration tests. |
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

### Following one question across sessions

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

## Build and install

Use Linux, Git, Python 3.9+ and a Codex CLI with `codex plugin`. The builder uses the standard library. It reads [pinned Git commits](sources.lock.json) and the adapters in this repository. Building and registering the plugins makes no model calls and starts no experiments.

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v3
cd autoresearch-forge-v3
python3 build.py
python3 -m unittest discover -s tests -v
```

**Upgrading from v1 or v2?** Keep the previous build and project directories. After the new build passes, run `codex plugin marketplace remove autoresearch-forge` once if the old local marketplace is registered. The CLI needs the original registration removed when the source directory changes. Skip this step on a fresh installation.

Run the commands below from the new repository. Omit any `plugin add` line you do not need. Avoid duplicate copies from other marketplaces. Keep the generated marketplace directory in place and open a new Codex session after registration.

```bash
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add orchestra-ai-research@autoresearch-forge
codex plugin add evoscientist@autoresearch-forge
codex plugin add researchstudio-idea@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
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

**Create and refine a project.** `init` writes `question.md`, the [project guide](WORKFLOW.md) as `AGENTS.md`, `forge-plan.json`, an empty `handoffs/` directory and a fresh `research-wiki/` in a new directory. This example replaces the proposal skills and adds ablation planning. For early exploration you can omit the literature comparison with `--skip novelty`.

```bash
python3 forge.py init ../architecture-study --question "Which states must a recurrent architecture learn?" --through design
python3 forge.py replan ../architecture-study --use proposal=aris:formula-derivation \
  --add design=aris:ablation-planner
python3 forge.py step ../architecture-study design
python3 forge.py status ../architecture-study
python3 forge.py doctor ../architecture-study
```

- `--use` replaces a selection or adds a new step. `--add` appends skills. Separate IDs with commas and repeat the option for different steps. `--through` includes the named final step. To extend the example, use `replan` with `--through results`. This keeps active selections and restores later steps from the template defaults. An explicit `--workflow` starts over from the chosen template. Replanning preserves old notes. Check their relevance before reuse.
- `step` prints a single task for Codex. `status` reports selections, note presence and Wiki card counts. `doctor` checks selected local files, runtime executables and source revisions. It exits nonzero for missing or mismatched entries. Plugin enablement, credentials, model access and GPU availability remain unchecked. `skills`, `plan`, `step` and `doctor` support `--json`.
- Native skills belong to an authorized application session or campaign phase. The entrypoint identifies the host. Forge never launches a campaign to access an internal skill or synchronizes private histories. If the optional runtime is missing, follow the setup below or use `--use evidence=aris:research-lit` in this example.
- Start `codex` in `../architecture-study` and try “Follow forge-plan.json for design only. Match training budgets and propose an ablation that distinguishes mechanisms. Stop before training.” The project ignores all files in Git by default. Review the actual contents before sharing.

**Migrating an existing project.** `status` can read v2 projects. Running `python3 forge.py replan PATH --workflow auto` explicitly backs up a stock v2 guide as `AGENTS.v2.md` and writes the new guide and plan. Migration stops on a customized guide to preserve local instructions. You can create a fresh project and merge your instructions there.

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

[OceansStill](https://github.com/OceansStill) maintains the independent integration. The upstream authors retain credit for their research and software. Cite [Forge](CITATION.cff) and the sources used in your study. [references.bib](references.bib) contains the integration, four papers and six software entries. Review the [adaptation notes](NOTICE.md) and [component licenses](LICENSE.md) before redistributing built material.

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
