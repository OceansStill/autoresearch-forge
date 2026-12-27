This Codex adaptation uses the installed harness. Set `PLUGIN` to the absolute plugin root two levels above this skill directory. If unavailable, consult `../../INSTALL.md`.

```bash
AGSCI="$(python3 "$PLUGIN/scripts/runtime.py" root)"
export AGSCI
export PATH="$AGSCI/../../node/node_modules/.bin:$AGSCI/.venv/bin:$HOME/.local/bin:$PATH"
export npm_config_cache="$AGSCI/../../cache/npm"
```

Use the project's authorization, evidence and compute rules. Carry forward existing decisions. Ask only for missing material choices. Keep the active task's scope. Use `$AGSCI/.venv/bin/python` to run these scripts from the checkout.
