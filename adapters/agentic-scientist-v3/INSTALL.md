# Runtime installation

The plugin contains the entry points and source lock. Each machine uses a Python environment and a full checkout outside the plugin cache. The default home is `~/.local/share/research-plugins`. Set `RESEARCH_PLUGIN_HOME` for a different location. Use the version check to verify an existing installation.

On a fresh Linux machine with Git, uv, Node.js 22 and npm available, set `PLUGIN` to the generated plugin root. When installation is requested, run the following commands. The installer downloads the pinned source from the listed upstream public repositories, performs a locked sync with Python 3.12, and runs local setup. If the original checkout has a different revision, the installer uses a separate directory and environment suffixed with the first 12 characters of the pinned commit. Use `runtime.py root` to find the active checkout. It does not sign in, change an account, or run a research campaign.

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
export FORGE_CONTAINER_ENGINE=docker
python3 "$PLUGIN/scripts/runtime.py" docker version
python3 "$PLUGIN/scripts/runtime.py" build-image
python3 "$PLUGIN/scripts/runtime.py" doctor
```

`build-image` runs the Dockerfile from the pinned commit with an empty build context. It downloads base images and software and updates the local tag `agentic-scientist/agent-cli:latest`. Check Docker endpoint and engine permissions before building. A reachable server alone leaves image availability, resource controls, mounts and hardware untested.

The default uses the Docker CLI on PATH, falling back to `$RESEARCH_PLUGIN_HOME/docker-cli/bin/docker`. When explicitly configured with `FORGE_CONTAINER_ENGINE=podman`, the launcher uses a temporary, local [rootless Podman API](https://docs.podman.io/en/latest/markdown/podman-system-service.1.html) socket and the real Docker CLI. Alternatively save `podman` in `container-engine` under the runtime home. Existing `DOCKER_HOST` or `DOCKER_CONTEXT` takes precedence. The socket closes when the command exits. Podman compatibility is provisional. Check user mappings, storage and cgroup support on the actual worker. Keep the evaluator's isolation and resource settings intact. If these checks fail, use a provisioned Docker worker.

`preview` performs a dry run. `native-check` checks investigation, ablations and posthoc prerequisites. The paper stage and sealed final evaluation require the container. Run the full `doctor` on the target node to check its prerequisites. A scheduler job must see the checkout, its .venv, agent CLI, Node 22 and npm cache. Use the host's environment helper when available.
