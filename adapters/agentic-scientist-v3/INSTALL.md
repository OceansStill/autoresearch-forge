# Runtime installation

The plugin contains the entry points and source lock. Each machine uses a Python environment and a full checkout outside the plugin cache. The default home is `~/.local/share/research-plugins`. Set `RESEARCH_PLUGIN_HOME` for a different location. Use the version check to verify an existing installation.

On a fresh Linux machine with Git, uv, Node.js 22 and npm available, set `PLUGIN` to the generated plugin root. When installation is requested, run the following commands. The installer downloads the pinned source from the listed upstream public repositories, performs a locked sync with Python 3.12, and runs local setup. It preserves checkouts at other revisions. It does not sign in, change an account, or run a research campaign.

From the Forge repository root after running `python3 build.py`, use the commands below. If using a plugin installed elsewhere, substitute its absolute path for the first line.

```bash
PLUGIN="$PWD/build/marketplace/plugins/agentic-scientist-v3"
python3 "$PLUGIN/scripts/runtime.py" install
python3 "$PLUGIN/scripts/runtime.py" version
python3 "$PLUGIN/scripts/runtime.py" cli --help
```

See `UPSTREAM.json` for revisions and `LICENSE` for terms. The host must be able to reach the relevant package registries. The plugin directory omits credentials, datasets, model weights, environments and caches.

## Container and agent setup

The install command builds the local inspector. Real campaigns need the selected agent CLI and credentials, and may require additional task dependencies and GPUs. For the standard container workflow use a Docker-capable machine. With authorization to build on that machine use the upstream procedure below.

```bash
AGSCI="$(python3 "$PLUGIN/scripts/runtime.py" root)"
(cd "$AGSCI" && docker build -t agentic-scientist/agent-cli:latest -f src/docker/agent-cli/Dockerfile .)
python3 "$PLUGIN/scripts/runtime.py" doctor
```

The paper stage and sealed final evaluation require the container. The native preflight in the overview skill checks only investigation, ablations and posthoc. It does not run research code. A scheduler job must see the checkout, its .venv, agent CLI, Node 22 and npm cache. Use the host's environment helper when available.
