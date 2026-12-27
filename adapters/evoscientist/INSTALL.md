# Runtime installation

The plugin contains the entry points and source lock. Each machine uses a Python environment and a full checkout outside the plugin cache. The default home is `~/.local/share/research-plugins`. Set `RESEARCH_PLUGIN_HOME` for a different location. Use the version check to verify an existing installation.

On a fresh Linux machine with Git, uv, Node.js 22 and npm available, set `PLUGIN` to the generated plugin root. When installation is requested, run the following commands. The installer downloads the pinned source from the listed upstream public repositories, performs a locked sync with Python 3.12, and runs local setup. It preserves checkouts at other revisions. It does not sign in, change an account, or run a research campaign.

From the Forge repository root after running `python3 build.py`, use the commands below. If using a plugin installed elsewhere, substitute its absolute path for the first line.

```bash
PLUGIN="$PWD/build/marketplace/plugins/evoscientist"
python3 "$PLUGIN/scripts/runtime.py" install
python3 "$PLUGIN/scripts/runtime.py" version
python3 "$PLUGIN/scripts/runtime.py" cli --help
```

See `UPSTREAM.json` for revisions and `LICENSE` for terms. The host must be able to reach the relevant package registries. The plugin directory omits credentials, datasets, model weights, environments and caches.

## EvoScientist setup

The installer enables the upstream all-channels, stt and oauth extras, registers missing companion skills through the EvoScientist API and installs the official WebUI. It leaves starting the persistent agent server to a user session. The setup command probes the WebUI on loopback. For a later retry use `python3 "$PLUGIN/scripts/runtime.py" cli setup --skip server --json`. Provider accounts, optional channel credentials, and research data stay outside the plugin. Configure them only for requested tasks. Check `cli configure --help` or `cli login --help`, letting the user complete any interactive sign-in in the application.
