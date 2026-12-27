# ARIS helpers

The installed plugin contains 88 skills and their supporting files. For a dedicated Linux helper environment, set `PLUGIN` to the generated ARIS plugin root. Use a fresh environment path for a new installation.

From the Forge repository root after running `python3 build.py`, use the commands below. If using a plugin installed elsewhere, substitute its absolute path for the first line.

```bash
PLUGIN="$PWD/build/marketplace/plugins/aris"
export ARIS_REPO="$PLUGIN"
ARIS_ENV="${RESEARCH_PLUGIN_HOME:-$HOME/.local/share/research-plugins}/envs/aris"
uv venv --python 3.12 "$ARIS_ENV"
uv pip install --python "$ARIS_ENV/bin/python" -r "$PLUGIN/requirements.txt"
uv pip check --python "$ARIS_ENV/bin/python"
"$ARIS_ENV/bin/python" "$ARIS_REPO/tools/reviewer_route.py" --help
```

The requirements reflect the tested Linux Python 3.12 baseline. Poster preview via Playwright also needs a compatible browser. If you need that feature, run `"$ARIS_ENV/bin/playwright" install --only-shell chromium`. External review and search services have separate prerequisites. Follow each skill's guidance and your project's access rules.
