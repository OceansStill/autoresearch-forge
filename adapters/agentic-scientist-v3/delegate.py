"""OceansStill adapter. Delegate this entry point to the original Sakana AI script."""

import os
from pathlib import Path
import subprocess
import sys

root = (
    Path(os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins"))
    .expanduser()
    .resolve()
)
launcher = Path(__file__).resolve().parents[3] / "scripts/runtime.py"
repo = Path(
    subprocess.check_output([sys.executable, launcher, "root"], text=True).strip()
)
py = repo / ".venv/bin/python"
script = (
    repo
    / "skills"
    / Path(__file__).resolve().parents[1].name
    / "scripts"
    / Path(__file__).name
)
if __name__ == "__main__":
    if not (py.exists() and script.is_file()):
        raise SystemExit("See the plugin INSTALL.md to install the full harness.")
    os.environ["AGSCI"] = str(repo)
    os.environ["PATH"] = os.pathsep.join(
        [
            str(root / "node/node_modules/.bin"),
            str(py.parent),
            os.environ.get("PATH", ""),
        ]
    )
    os.environ["npm_config_cache"] = str(root / "cache/npm")
    os.execv(str(py), [str(py), str(script), *sys.argv[1:]])
