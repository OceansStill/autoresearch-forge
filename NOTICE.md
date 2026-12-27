# Acknowledgments and source history

AutoResearch Forge is an independent packaging project maintained by [OceansStill](https://github.com/OceansStill). Credit for each research framework belongs to its authors. The upstream teams have not been asked to endorse this integration. Please cite the upstream projects you actually use alongside this integration. The paper entries and software revisions are in [references.bib](references.bib) and [CITATION.cff](CITATION.cff).

Forge supplies the skill catalog, task recipes and project planning commands. The catalog describes skills at the revisions below. Runtime-only entries point to native files in their original repositories. The two application launchers are Forge additions.

## ARIS

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/tree/444b81d177284fd763db28c91db8f297952b0915) is by wanshuiyin and contributors. Copyright © 2026 wanshuiyin. The MIT license and copyright notice are retained. See [Yang, Li and Li, 2026](https://arxiv.org/abs/2605.03042).

The builder selects ARIS's Codex skills, shared references, scripts and templates. It adds the plugin path instructions and a paragraph in `idea-creator` that separates evidence for a pilot from the case for a larger project. For projects that request ResearchStudio Idea, the adapted `novelty-check` skill describes how to use `scoop-check` with `paper-search` in Phase B. The builder preserves the [posterly attribution](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/444b81d177284fd763db28c91db8f297952b0915/skills/paper-poster-html/NOTICE.md), posterly MIT license and [EtaSkill provenance](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/444b81d177284fd763db28c91db8f297952b0915/skills/proof-orchestrator/NOTICE.md). Individual templates retain their own notices.

## EvoScientist and EvoSkills

[EvoScientist](https://github.com/EvoScientist/EvoScientist/tree/44229a91b1ee090cca0921491b074620050f9607) credits Xi Zhang in its [software citation](https://github.com/EvoScientist/EvoScientist/blob/44229a91b1ee090cca0921491b074620050f9607/CITATION.cff). [EvoSkills](https://github.com/EvoScientist/EvoSkills/tree/3b675e74ec224737fbdb7567bcd3f916418cc805) is the companion collection. Both repositories declare Apache-2.0. The adapter launches EvoScientist and calls its own skill management API. It does not patch either upstream checkout.

Both projects point to the same paper. The author list in the pinned README differs from the revised preprint. The bibliographic entries here follow [Lyu et al., arXiv version 2](https://arxiv.org/abs/2603.08127v2). The separate software entry follows the project's CITATION.cff.

## Agentic Scientist v3

[Sakana AI's AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3/tree/3cc49e150a555551dbca0de88a70f641e081b466) declares Apache-2.0. Its [preferred citation](https://github.com/SakanaAI/AI-Scientist-v3/blob/3cc49e150a555551dbca0de88a70f641e081b466/CITATION.cff) is [Lange, Grillotti, Yamada, Charakorn and Ha, 2026](https://arxiv.org/abs/2610.18933).

OceansStill modified the generated `setup-task` and `run-campaign` instructions to locate the installed checkout. Each changed file identifies the adaptation. The four plugin script entry points delegate to the upstream scripts in that checkout. The builder preserves the reference material, templates and original license. The overview skill, runtime routing and local checks are integration work.

## Orchestra AI Research

Orchestra Research publishes the [AI Research Skills Library](https://github.com/Orchestra-Research/AI-Research-SKILLs/tree/773a52944ba4747a18bd4ae9ade53fff041adcbc). The [software citation](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/CITATION.cff) credits Orchestra Research (2025). The MIT copyright notice credits Claude AI Research Skills Contributors (2025). Forge records the exact source commit separately from the citation year.

Forge places the 98 skills in named Codex skill directories, adjusts paths and generates a routing index. Forge adapts `autoresearch` to the requested research scope and makes the `ara-research-manager` recording step opt-in. The upstream authors retain credit for the original skill content.

The [paper templates](https://github.com/Orchestra-Research/AI-Research-SKILLs/tree/773a52944ba4747a18bd4ae9ade53fff041adcbc/20-ml-paper-writing/ml-paper-writing/templates) include third-party files with their own terms. Before redistributing built files, check the notices in each template. In particular, the [natbib.sty notice](https://github.com/Orchestra-Research/AI-Research-SKILLs/blob/773a52944ba4747a18bd4ae9ade53fff041adcbc/20-ml-paper-writing/ml-paper-writing/templates/colm2025/natbib.sty) requires the original `natbib.dtx` to accompany redistribution.

## ResearchStudio Idea

The [ResearchStudio-Idea component](https://github.com/microsoft/ResearchStudio/tree/063f10088af49909e1a4a7ea8d29efe19633f34e/ResearchStudio-Idea) of Microsoft's ResearchStudio repository requests citation of [Zhao et al., 2026](https://arxiv.org/abs/2607.04439). The [upstream MIT notice](https://github.com/microsoft/ResearchStudio/blob/063f10088af49909e1a4a7ea8d29efe19633f34e/LICENSE) names Happy (2026) as copyright holder. Forge includes the original license alongside separate software and paper references.

Forge adapts the paths for Idea-Spark, Paper-Search, Scoop-Check and the Idea-Quality evaluator. It includes per-skill dependency files and disables implicit searches for `.env` files in ancestor directories in the adapted Python helpers. Explicit process environment settings remain available. ResearchStudio-Reel is outside the scope of this integration.

## Distribution boundary

The source repository contains the adapters, plugin metadata, local builder, optional workflow tools, tests, attribution and license texts. Building downloads selected files from fixed upstream commits. Installing the optional runtimes obtains separate upstream code, Python packages and web assets. Each retains its own terms. The components are independently usable. No improvement in research outcomes is claimed.
