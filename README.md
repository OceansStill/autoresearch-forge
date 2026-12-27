# AutoResearch Forge

**Three research plugins for Codex, from the first hypothesis to a reproducible experiment.**

[中文说明](README.zh-CN.md) · [Cite this work](CITATION.cff) · [BibTeX](references.bib) · [Credits and modifications](NOTICE.md) · [Licensing](LICENSE.md)

AutoResearch Forge builds a local Codex marketplace for [ARIS](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep), [EvoScientist](https://github.com/EvoScientist/EvoScientist) with [EvoSkills](https://github.com/EvoScientist/EvoSkills), and [Agentic Scientist v3](https://github.com/SakanaAI/AI-Scientist-v3). Install the components you want. You decide when to move from a research question to an experiment or a review.

| Plugin | Useful for | What Forge installs |
| --- | --- | --- |
| **EvoScientist** | Exploring competing explanations and revisiting previous work | One Codex entry point for the EvoScientist runtime, WebUI and 16 native EvoSkills |
| **Agentic Scientist v3** | Preparing a benchmark, previewing a run and inspecting results | An overview, `setup-task` and `run-campaign`, connected to Sakana AI's `agsci` |
| **ARIS** | Literature checks, experiment design, auditing claims and writing | 88 Codex skills with references, templates and helper scripts |

## Example

Suppose a new optimizer leads early in training and falls behind later. Ask EvoScientist for explanations that predict different learning curves. Use v3 to prepare a comparison from the same starting weights, with equal training data and a simple lower-learning-rate baseline. Ask ARIS which conclusions the curves support. A short run can expose a problem with a recipe while leaving its long-run behavior open.

This is an example of a handoff you direct. The plugins remain independent. Installation starts no research campaign and makes no model calls.

## Quick start

Use Linux, Git, Python 3.9+ and a recent Codex CLI with `codex plugin`. The builder uses the Python standard library and fetches tracked files from [pinned Git revisions](sources.lock.json). It does not read your local Codex profile, research directories or conversation history.

```bash
git clone https://github.com/OceansStill/autoresearch-forge.git
cd autoresearch-forge
python3 build.py
codex plugin marketplace add "$PWD/build/marketplace"
codex plugin add evoscientist@autoresearch-forge
codex plugin add agentic-scientist-v3@autoresearch-forge
codex plugin add aris@autoresearch-forge
codex plugin list --marketplace autoresearch-forge --json
```

Keep the generated marketplace directory in place. You can omit individual `plugin add` lines. If a plugin with the same name is already enabled from another marketplace, avoid loading a second copy. Open a new Codex session after registration.

## Install the runtimes you need

Registration alone installs the skill instructions. The next commands install the Python applications and optional web interfaces. They require Git, [uv](https://docs.astral.sh/uv/), Node.js 22 with npm, network access and space for two separate Python 3.12 environments. Run from the repository root.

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

- **EvoScientist** installs missing EvoSkills in its user skill directory and runs setup with the persistent server stage skipped. Use [its setup notes](adapters/evoscientist/INSTALL.md) for sign-in and UI details.
- **Agentic Scientist v3** builds the inspector. `preview` uses the shipped circpack example with `--dry-run`. `doctor` checks the full container workflow and may report missing prerequisites. See [the Docker instructions](adapters/agentic-scientist-v3/INSTALL.md). `native-check` only checks investigation, ablations and posthoc. It never launches an agent.
- **ARIS** has its own [helper environment instructions](adapters/aris/INSTALL.md). Reviewers, paid search and remote compute require separate configuration.

The default runtime root is `~/.local/share/research-plugins`. For a separate installation, set `RESEARCH_PLUGIN_HOME` before invoking the launchers and make it available to Codex. Keep credentials outside the repository. Review generated commands, data permissions, available hardware and budget before launching a live campaign. The upstream container defaults are retained.

## Build and verify

```bash
python3 -m unittest discover -s tests -v
```

The tests inspect the generated marketplace, manifests, licenses, citations, skill count and local launchers. They do not need a model account. To build without fetching sources, pass `--sources DIR` with Git repositories named `aris` and `agsci` containing the locked commits. Local uncommitted changes in those repositories are ignored. The builder refuses to replace an existing output. Use `--output PATH` for a separate build.

## Citation

If you use Forge, cite the [integration](CITATION.cff) and credit the frameworks that contributed to your results. GitHub's **Cite this repository** describes the integration. [references.bib](references.bib) includes separate entries for the three papers and four upstream software repositories.

- [Yang, Li and Li, **ARIS**](https://arxiv.org/abs/2605.03042)
- [Lyu et al., **EvoScientist**](https://arxiv.org/abs/2603.08127v2) for EvoScientist and EvoSkills
- [Lange et al., **The Agentic Scientist**](https://arxiv.org/abs/2610.18933)

This is an independent integration by [OceansStill](https://github.com/OceansStill). See [NOTICE.md](NOTICE.md) for the exact scope of the changes and [LICENSE.md](LICENSE.md) for component terms.
