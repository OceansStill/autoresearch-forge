# AutoResearch Forge

**v2.0.0 · Five research plugins for Codex, with a shared local research notebook.**

[中文说明](README.zh-CN.md) · [Research workflow](#research-workflow) · [Install](#build-and-install) · [Try a project](#try-a-project) · [Changes](CHANGELOG.md) · [Cite Forge](CITATION.cff) · [BibTeX](references.bib) · [Credits](NOTICE.md) · [Licensing](LICENSE.md)

Suppose an optimizer wins early in training and falls behind later. What would distinguish a better update rule from a learning rate that simply suits the first few steps? Forge gives Codex tools to develop competing explanations, check related work, design a matched test and remember what the result actually showed.

## Choose the tools you need

| Plugin | Codex skills | How it helps |
| --- | ---: | --- |
| [Orchestra AI Research](https://github.com/Orchestra-Research/AI-Research-SKILLs) | 98 | Challenge assumptions, transfer ideas between fields, plan training and evaluation. |
| [EvoScientist](https://github.com/EvoScientist/EvoScientist) | 1 | Explore competing explanations with the EvoScientist application, WebUI and 16 native [EvoSkills](https://github.com/EvoScientist/EvoSkills). |
| [ResearchStudio Idea](https://github.com/microsoft/ResearchStudio/tree/063f10088af49909e1a4a7ea8d29efe19633f34e/ResearchStudio-Idea) | 4 | Develop one proposal with Idea Spark, find papers, check overlap or request feedback on an idea. |
| [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3) | 3 | Set up a task, preview an experiment, run an approved campaign and inspect results. |
| [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep) | 88 | Check novelty, audit experiments, evaluate claims and maintain the Research Wiki. |

The marketplace has **194 Codex skills**. The 16 EvoSkills run inside EvoScientist and are counted separately. Each plugin works independently.

## Research workflow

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

Start with the question in `question.md`. Codex uses the [project instructions](WORKFLOW.md) to coordinate the plugins you need. You can start at any step. **A request for a design ends with the plan.** Experiments run only within the scope you authorize.

<details>
<summary>When does the workflow stop at design?</summary>

```mermaid
flowchart TD
    Q["Research question"] --> A["Orchestra AI Research<br/>Reframe the problem"]
    Q --> B["EvoScientist<br/>Compare explanations"]
    A --> P["ResearchStudio Idea<br/>Propose a mechanism"]
    B --> P
    P --> N["ARIS + ResearchStudio<br/>Check novelty"]
    N --> D["Agentic Scientist v3<br/>Design the test"]
    D -->|Design only| S["Deliver the plan"]
    D -->|Run authorized| R["Agentic Scientist v3<br/>Run the test"]
    R --> V["ARIS<br/>Assess the evidence"]
    V --> W[("Research Wiki")]
    W -.->|Next study| Q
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
git clone https://github.com/OceansStill/autoresearch-forge.git autoresearch-forge-v2
cd autoresearch-forge-v2
python3 build.py
python3 -m unittest discover -s tests -v
```

**Upgrading from v1?** Keep the previous build and project directories. After the new build passes, run `codex plugin marketplace remove autoresearch-forge` once if the old local marketplace is registered. The CLI needs the original registration removed when the source directory changes. Skip this step on a fresh installation.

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

This optional step creates a **new** directory containing `question.md`, `AGENTS.md`, an empty `handoffs/` directory and a fresh ARIS `research-wiki/`. For a private question omit `--question` to enter it without putting it into shell history.

```bash
python3 forge.py init ../optimizer-study --question "Why does an optimizer lead early and fall behind later?"
python3 forge.py status ../optimizer-study
cd ../optimizer-study
codex
```

Try this request inside Codex.

> Use Forge to reframe the question from two perspectives. Develop one mechanism and a test that separates it from a learning-rate explanation. Stop at the experiment design. Mark anything you could not verify.

This request stops at `handoffs/design.md`. For novelty work, ARIS consults ResearchStudio's Scoop Check and Paper Search when available. Idea Quality is optional. A preview or an overlap score cannot establish that a mechanism works.

The notes and Wiki carry evidence between sessions. The CLI only creates the project and lists the files it finds. It does not run the models, synchronize private histories or grade research. The project includes a local Git ignore rule for all its contents. Review what you intend to share before changing it.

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

Use `python3 build.py --sources DIR` with Git repositories named `aris`, `agsci`, `orchestra` and `researchstudio` containing the pinned commits. Local working tree changes are ignored. Optional runtime installation still requires separate downloads. The builder preserves existing output. For another build use `--output PATH`, set `FORGE_MARKETPLACE=PATH` for tests and pass `--marketplace PATH` to `forge.py init`.

## Cite the integration and the work you used

[OceansStill](https://github.com/OceansStill) maintains the independent integration. The upstream authors retain credit for their research and software. Cite [Forge](CITATION.cff) and the sources used in your study. [references.bib](references.bib) contains the integration, four papers and six software entries. Review the [adaptation notes](NOTICE.md) and [component licenses](LICENSE.md) before redistributing built material.

- [ARIS](https://arxiv.org/abs/2605.03042) · Yang, Li & Li
- [EvoScientist / EvoSkills](https://arxiv.org/abs/2603.08127v2) · Lyu et al.
- [The Agentic Scientist](https://arxiv.org/abs/2610.18933) · Lange et al.
- [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) · Orchestra Research
- [ResearchStudio-Idea](https://arxiv.org/abs/2607.04439) · Zhao et al.
