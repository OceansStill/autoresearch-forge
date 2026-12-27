# Acknowledgments and source history

AutoResearch Forge is an independent packaging project maintained by [OceansStill](https://github.com/OceansStill). Credit for each research framework belongs to its authors. The upstream teams have not been asked to endorse this integration. Please cite the upstream projects you actually use alongside this integration. The paper entries and software revisions are in [references.bib](references.bib) and [CITATION.cff](CITATION.cff).

## ARIS

[ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/tree/444b81d177284fd763db28c91db8f297952b0915) is by wanshuiyin and contributors. Copyright © 2026 wanshuiyin. The MIT license and copyright notice are retained. See [Yang, Li and Li, 2026](https://arxiv.org/abs/2605.03042).

The builder selects ARIS's Codex skills, shared references, scripts and templates. It adds the plugin path instructions and a paragraph in `idea-creator` that separates evidence for a pilot from the case for a larger project. It preserves the [posterly attribution](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/444b81d177284fd763db28c91db8f297952b0915/skills/paper-poster-html/NOTICE.md), posterly MIT license and [EtaSkill provenance](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/444b81d177284fd763db28c91db8f297952b0915/skills/proof-orchestrator/NOTICE.md). Individual templates retain their own notices.

## EvoScientist and EvoSkills

[EvoScientist](https://github.com/EvoScientist/EvoScientist/tree/44229a91b1ee090cca0921491b074620050f9607) credits Xi Zhang in its [software citation](https://github.com/EvoScientist/EvoScientist/blob/44229a91b1ee090cca0921491b074620050f9607/CITATION.cff). [EvoSkills](https://github.com/EvoScientist/EvoSkills/tree/3b675e74ec224737fbdb7567bcd3f916418cc805) is the companion collection. Both repositories declare Apache-2.0. The adapter launches EvoScientist and calls its own skill management API. It does not patch either upstream checkout.

Both projects point to the same paper. The author list in the pinned README differs from the revised preprint. The bibliographic entries here follow [Lyu et al., arXiv version 2](https://arxiv.org/abs/2603.08127v2). The separate software entry follows the project's CITATION.cff.

## Agentic Scientist v3

[Sakana AI's AI-Scientist-v3](https://github.com/SakanaAI/AI-Scientist-v3/tree/3cc49e150a555551dbca0de88a70f641e081b466) declares Apache-2.0. Its [preferred citation](https://github.com/SakanaAI/AI-Scientist-v3/blob/3cc49e150a555551dbca0de88a70f641e081b466/CITATION.cff) is [Lange, Grillotti, Yamada, Charakorn and Ha, 2026](https://arxiv.org/abs/2610.18933).

OceansStill modified the generated `setup-task` and `run-campaign` instructions to locate the installed checkout. Each changed file identifies the adaptation. The four plugin script entry points delegate to the upstream scripts in that checkout. The builder preserves the reference material, templates and original license. The overview skill, runtime routing and local checks are integration work.

## Distribution boundary

The source repository contains the adapter code, plugin metadata, local builder, tests, attribution and license texts. Building downloads selected files from fixed upstream commits. Installing the optional runtimes obtains separate upstream code, Python packages and web assets. Each retains its own terms. The components are independently usable. No improvement in research outcomes is claimed.
