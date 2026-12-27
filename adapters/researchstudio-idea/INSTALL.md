# ResearchStudio Idea

This independent adapter builds four skills from the [Microsoft ResearchStudio repository](https://github.com/microsoft/ResearchStudio). Each skill can be used on its own. Registration starts no search, model call or experiment.

| Skill | When to use it |
| --- | --- |
| `idea-spark` | Develop one proposal with a specific mechanism, grounding and a test that could refute it. |
| `paper-search` | Retrieve published work using public topic terms. |
| `scoop-check` | Compare a claim with the closest papers. It uses Paper Search and can extract PDF text. |
| `idea-quality` | Request feedback on a draft or compare two proposals. Scoring is optional and uses only the supplied material. |

## Local setup

Idea Quality needs no extra Python packages. For the two retrieval tools and Idea Spark, run these commands from the Forge repository root after building. Substitute the actual plugin path for a custom build. Use a fresh environment and keep it outside the repository.

```bash
PLUGIN="$PWD/build/marketplace/plugins/researchstudio-idea"
VENV="${RESEARCH_PLUGIN_HOME:-$HOME/.local/share/research-plugins}/envs/researchstudio-idea"
uv venv --python 3.12 "$VENV"
uv pip install --python "$VENV/bin/python" \
  -r "$PLUGIN/skills/paper-search/requirements.txt" \
  -r "$PLUGIN/skills/idea-spark/requirements.txt"
uv pip check --python "$VENV/bin/python"
source "$VENV/bin/activate"
python "$PLUGIN/skills/paper-search/scripts/search_papers.py" --help
python "$PLUGIN/skills/idea-spark/scripts/run.py" --help
```

Use the same Python environment when running the skills. Start Codex from this shell or give it the interpreter path. The two help commands perform no live search. Database access may be limited by credentials, throttling or network policy. This build reads settings from the process environment and disables automatic discovery of `.env` files. Keep optional secrets outside the repository and plugin cache. Only pass public search terms to remote services.

## Running individual skills

For Paper Search or Scoop Check, set `SKILL_DIR` to the absolute folder containing the relevant `SKILL.md`. Set `CLAUDE_PROJECT_DIR` to a fresh writable output directory for that task. This is the upstream variable for results even under Codex. PDF extraction requires Bash, `file`, curl or wget, and either `pdftotext` or PyMuPDF. Report unavailable sources and any remaining uncertainty about overlap.

For Idea Spark, use a fresh `RUN_DIR` per topic. Its full workflow needs a model backend and independent contexts for specific production and review steps. Use approved model settings and budgets. A compute profile such as `IDEASPARK_DEFAULT_COMPUTE` describes planning limits only. Optional PDF output requires XeLaTeX or Tectonic. Keep run artifacts in the research workspace.
