# AutoResearch Forge changes

## 3.0.0

- Added a [catalog](catalog/skills.tsv) with ten capability labels for 223 upstream skills and two Forge launchers. The same five plugins provide 194 Codex entrypoints. The other 31 entries identify native skills in EvoScientist and Agentic Scientist v3.
- Added seven [workflow templates](forge_recipes.py), bilingual keyword matching and fully custom plans. A step can combine skills across plugins. Use `skills` to search, `plan` to preview, and `init` to save a local `forge-plan.json`.
- Added `step` for single-step instructions, `doctor` for local file and runtime checks, and `replan` to change selections while preserving notes. Planning starts no models, campaigns or training.
- Rebuild in a fresh directory using the [upgrade guide](README.md#build-and-install). All upstream revisions remain pinned. V2 projects remain readable via `status`. Explicit migration backs up the old stock guide and preserves customized guides. See [project examples](README.md#try-a-project).

## 2.0.0

- Added 98 Orchestra AI Research skills and all four ResearchStudio Idea skills. The five plugins expose 194 Codex skills. The 16 companion EvoSkills remain available in the EvoScientist application.
- Added an optional [project workflow](WORKFLOW.md). `python3 forge.py init` creates a question file, project instructions, a handoff directory and an empty ARIS Wiki. `python3 forge.py status` reports local note availability and card counts.
- Projects can ask ARIS to use ResearchStudio for the literature comparison. ARIS keeps responsibility for reporting the evidence and search limitations. Idea Quality and Orchestra's experiment loop are opt-in.
- Kept all four existing upstream revisions. Added two [pinned sources](sources.lock.json), original license texts, software and paper references, and the [adaptation notes](NOTICE.md).
- The builder now needs Git checkouts named `orchestra` and `researchstudio` in addition to `aris` and `agsci` when using `--sources`. Use a fresh build directory and follow the [installation and upgrade instructions](README.md#build-and-install). Existing research projects and private plugin configurations are left alone.

## 1.0.0

[Initial marketplace](https://github.com/OceansStill/autoresearch-forge/tree/86c11c3d180fd90d26e4ea91ddb7da8aa88d0439) with independent ARIS, EvoScientist and Agentic Scientist v3 adapters.
