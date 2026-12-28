# Acknowledgments and source history

AutoResearch Forge is an independent packaging project maintained by [OceansStill](https://github.com/OceansStill). Credit for each research framework belongs to its authors. The upstream teams have not been asked to endorse this integration. Please cite the upstream projects you actually use alongside this integration. The paper entries and software revisions are in [references.bib](references.bib) and [CITATION.cff](CITATION.cff).

Forge supplies the skill catalog, task recipes and project planning commands. The catalog describes skills at the revisions below. Runtime-only entries point to native files in their original repositories. The two application launchers are Forge additions.

## ARIS

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/tree/d2d74840ad3f5937f4c7b0a16492a1438b5d6a49) is by wanshuiyin and contributors. Copyright © 2026 wanshuiyin. The MIT license and copyright notice are retained. See [Yang, Li and Li, 2026](https://arxiv.org/abs/2605.03042).

The builder selects ARIS's Codex skills, shared references, scripts, templates and the read-only fanout agent definition. It adds the plugin path instructions and a paragraph in `idea-creator` that separates evidence for a pilot from the case for a larger project. For projects that request ResearchStudio Idea, the adapted `novelty-check` skill describes how to use `scoop-check` with `paper-search` in Phase B. The builder preserves the [posterly attribution](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/d2d74840ad3f5937f4c7b0a16492a1438b5d6a49/skills/paper-poster-html/NOTICE.md), posterly MIT license and [EtaSkill provenance](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/d2d74840ad3f5937f4c7b0a16492a1438b5d6a49/skills/proof-orchestrator/NOTICE.md). Individual templates retain their own notices.

## EvoScientist and EvoSkills

[EvoScientist](https://github.com/EvoScientist/EvoScientist/tree/44229a91b1ee090cca0921491b074620050f9607) credits Xi Zhang in its [software citation](https://github.com/EvoScientist/EvoScientist/blob/44229a91b1ee090cca0921491b074620050f9607/CITATION.cff). [EvoSkills](https://github.com/EvoScientist/EvoSkills/tree/3b675e74ec224737fbdb7567bcd3f916418cc805) is the companion collection. Both repositories declare Apache-2.0. The adapter launches EvoScientist and calls its own skill management API. It does not patch either upstream checkout.

Both projects point to the same paper. The author list in the pinned README differs from the revised preprint. The bibliographic entries here follow [Lyu et al., arXiv version 2](https://arxiv.org/abs/2603.08127v2). The separate software entry follows the project's CITATION.cff.

## Agentic Scientist v3

[Sakana AI's AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3/tree/1ea57cf8aa1780ecd21660391e8c3429b308d50c) declares Apache-2.0. Its [preferred citation](https://github.com/SakanaAI/AI-Scientist-v3/blob/1ea57cf8aa1780ecd21660391e8c3429b308d50c/CITATION.cff) is [Lange, Grillotti, Yamada, Charakorn and Ha, 2026](https://arxiv.org/abs/2610.18933).

OceansStill modified the generated `setup-task` and `run-campaign` instructions to locate the installed checkout. Each changed file identifies the adaptation. The four plugin script entry points delegate to the upstream scripts in that checkout. The builder preserves the reference material, templates and original license. The overview skill, runtime routing, optional container endpoint selection and local checks are integration work.

## Orchestra AI Research

Orchestra Research publishes the [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/tree/773a52944ba4747a18bd4ae9ade53fff041adcbc). The [software citation](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) credits Orchestra Research (2025). The MIT copyright notice credits Claude AI Research Skills Contributors (2025). Forge records the exact source commit separately from the citation year.

Forge places the 98 skills in named Codex skill directories, adjusts paths and generates a routing index. Forge adapts `autoresearch` to the requested research scope and makes the `ara-research-manager` recording step opt-in. The upstream authors retain credit for the original skill content.

The [paper templates](https://github.com/Orchestra-Research/AI-Research-SKILLs/tree/773a52944ba4747a18bd4ae9ade53fff041adcbc/20-ml-paper-writing/ml-paper-writing/templates) include third-party files with their own terms. Before redistributing built files, check the notices in each template. In particular, the [natbib.sty notice](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/20-ml-paper-writing/ml-paper-writing/templates/colm2025/natbib.sty) requires the original `natbib.dtx` to accompany redistribution.

## ResearchStudio Idea

The [ResearchStudio-Idea component](https://github.com/microsoft/ResearchStudio/tree/e1aa159942687f5828b935eace36c02fb64ad7f3/ResearchStudio-Idea) of Microsoft's ResearchStudio repository requests citation of [Zhao et al., 2026](https://arxiv.org/abs/2607.04439). The [upstream MIT notice](https://github.com/microsoft/ResearchStudio/blob/e1aa159942687f5828b935eace36c02fb64ad7f3/LICENSE) names Happy (2026) as copyright holder. Forge includes the original license alongside separate software and paper references.

Forge adapts the paths for Idea-Spark, Paper-Search, Scoop-Check and the Idea-Quality evaluator. It includes per-skill dependency files, selects a dedicated interpreter for Paper Search and Idea Spark when present, and disables implicit searches for `.env` files in ancestor directories in the adapted Python helpers. Explicit process environment settings remain available. ResearchStudio-Reel is outside the scope of this integration.

## Forge Atlas

The three skills and local reader in `forge-atlas` are Forge contributions. The separately maintained [LLM Phenomena Atlas](https://github.com/OceansStill/llm-phenomena-atlas/tree/082dfd947e4a6d970684adcde3083bd5eb058208) by OceansStill provides the reading material. The [reader](https://github.com/OceansStill/autoresearch-forge/blob/main/forge_atlas.py) selects that revision by default. The source package and marketplace omit the dataset. The optional local HTML export contains Atlas content.

Cite the Atlas revision actually used and the original papers behind each observation. Links between phenomena are editorial references. Forge does not review those papers, certify causal relationships or publish project materials through this connector.

## Workflow design credits

Two papers influenced the project-local evolution experiments. [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) motivated versioned trials with empirical selection. [Hyperagents](https://arxiv.org/abs/2603.19461) motivated testing changes to the improvement process itself. Forge implements a bounded choice of proposal skills and selection rules. Its independent evaluation code remains fixed. The optional AutoSkills reader uses the [EvoScientist proposal format](https://github.com/EvoScientist/EvoScientist/blob/44229a91b1ee090cca0921491b074620050f9607/EvoScientist/memory/autoskills/proposals.py) and leaves native installation to EvoScientist.

Forge draws on Wishful Research for setting ambitious, measurable goals. [Lauren Tan (poteto)'s pstack](https://github.com/cursor/plugins/tree/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack) inspired the Reframe, Sharpen, Attack the Premise, No Prose and Arena adaptations. [DietrichGebert's Ponytail](https://github.com/DietrichGebert/ponytail/tree/v5.3.3) inspired the emphasis on small, complete implementation changes.

The short instructions, evidence matching, packet format and evaluation code are original Forge work. Forge distributes no files from these design references and requires no additional plugins. The five framework integrations above keep their own attribution.

## Distribution boundary

The source repository contains the adapters, plugin metadata, local builder, optional workflow tools, tests, attribution and license texts. Building downloads selected files from fixed upstream commits. Installing the optional runtimes obtains separate upstream code, Python packages and web assets. Each retains its own terms. The components are independently usable. No improvement in research outcomes is claimed.

## Offline replay data

The optional [archive importer](evals/amlb.py) reads the [2021Q3 results](https://github.com/PGijsbers/amlb-results/blob/43a87ff4c44f847f5c785ca1c8714c8e9ddfb7f0/data/amlb_2021Q3.csv) from Gijsbers and colleagues. Please cite [AMLB, JMLR 2024](https://www.jmlr.org/papers/v25/22-0493.html) when using this example. Download the CSV separately. Forge supplies its own grouping, ranking and replay procedure. The example assesses selection among archived methods only.
