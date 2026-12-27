#!/usr/bin/env python3
"""Invoke a pinned, user-local research framework from its Codex plugin."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

plugin = Path(__file__).resolve().parents[1]
meta = json.loads((plugin / "UPSTREAM.json").read_text(encoding="utf-8"))
home = (
    Path(os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins"))
    .expanduser()
    .resolve()
)
package = meta["runtime"]
repo = home / "src" / package
env = home / "envs" / package
agsci = package == "agsci"
cli = env / "bin" / ("agsci" if agsci else "EvoSci")


def configure():
    prefix = [
        home / "node/node_modules/.bin",
        home / "tooling/bin",
        Path.home() / ".local/bin",
    ]
    if agsci:
        prefix.insert(1, env / "bin")
        os.environ["AGSCI"] = str(repo)
    os.environ["PATH"] = os.pathsep.join(
        [str(p) for p in prefix if p.is_dir()] + [os.environ.get("PATH", "")]
    )
    os.environ["npm_config_cache"] = str(home / "cache/npm")
    os.environ["npm_config_update_notifier"] = "false"
    os.environ["UV_CACHE_DIR"] = str(home / "cache/uv")
    os.environ["UV_PYTHON_INSTALL_DIR"] = str(home / "python")
    os.environ["UV_PROJECT_ENVIRONMENT"] = str(env)


def ensure_source(name, spec):
    """Fetch an exact commit. Preserve checkouts owned or modified by the user."""
    path = home / "src" / name
    rev = spec["commit"]
    if path.is_symlink():
        raise SystemExit(f"Refusing to sync a linked project: {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            source = Path(tmp) / "source"
            subprocess.run(["git", "init", "-q", str(source)], check=True)

            def git(*args):
                subprocess.run(["git", "-C", str(source), *args], check=True)

            git("remote", "add", "origin", spec["repository"] + ".git")
            git("fetch", "--depth=1", "origin", rev)
            git("checkout", "--detach", rev)
            source.rename(path)

    def inspect(*args):
        return subprocess.check_output(
            ["git", "-C", str(path), *args], text=True
        ).strip()

    if (
        not (path / ".git").is_dir()
        or inspect("rev-parse", "HEAD") != rev
        or inspect("status", "--porcelain", "--untracked-files=no")
    ):
        raise SystemExit(
            f"Preserving a different or modified checkout: {path}. Choose another RESEARCH_PLUGIN_HOME."
        )
    return path


def install():
    os.umask(0o077)
    home.mkdir(parents=True, exist_ok=True)
    if not shutil.which("uv") or not shutil.which("git"):
        raise SystemExit("Install Git and uv on this host first.")
    ensure_source(package, meta)
    if not agsci:
        ensure_source("evoskills", meta["companion"])
    if (repo / ".venv").is_symlink() or (repo / ".venv").exists():
        if (repo / ".venv").resolve() != env:
            raise SystemExit(
                f"Preserving the existing {repo}/.venv. Choose a new RESEARCH_PLUGIN_HOME."
            )
    if env.is_symlink() or (env.exists() and not (repo / ".venv").is_symlink()):
        raise SystemExit(
            f"Preserving an unrelated environment at {env}. Choose another RESEARCH_PLUGIN_HOME."
        )
    (home / "envs").mkdir(exist_ok=True)
    args = ["uv", "sync", "--locked", "--python", "3.12"]
    if not agsci:
        args += ["--extra", "all-channels", "--extra", "stt", "--extra", "oauth"]
    if not (repo / ".venv").is_symlink():
        (repo / ".venv").symlink_to(env, target_is_directory=True)
    subprocess.run(args, cwd=repo, check=True)
    subprocess.run(
        ["uv", "pip", "check", "--python", str(env / "bin/python")], check=True
    )
    if agsci:
        subprocess.run([str(cli), "inspect", "build"], cwd=repo, check=True)
    else:
        subprocess.run(
            [
                str(env / "bin/python"),
                str(plugin / "scripts/skills.py"),
                str(home),
                "--install",
            ],
            check=True,
        )
        subprocess.run(
            [str(cli), "setup", "--skip", "server", "--json"], cwd=repo, check=True
        )
    print(f"Installed {cli}")


def main():
    command, *args = sys.argv[1:] or ["help"]
    configure()
    if command in ("help", "--help", "-h"):
        print(
            "runtime.py root | version | cli [OPTIONS] | install | "
            + ("preview | doctor | native-check" if agsci else "skills | webui-check")
        )
        return
    if command == "install":
        install()
        return
    if not cli.is_file() or not (repo / ".venv/bin/python").is_file():
        raise SystemExit(
            f"Runtime missing under {home}. See INSTALL.md in this plugin."
        )
    if command == "root":
        print(repo)
        return
    if command == "version":
        actual = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
        print(package, actual, flush=True)
        if actual != meta["commit"]:
            raise SystemExit(
                "The source revision differs from the one pinned by the plugin."
            )
        args = ["--help"] if agsci else ["--version"]
    elif command == "cli":
        pass
    elif agsci and command in ("doctor", "preview", "native-check"):
        if args:
            raise SystemExit(
                "Use cli for custom arguments. Built-in checks use the shipped circpack demo."
            )
        args = [
            "run" if command == "preview" else "doctor",
            str(repo / "examples/circpack"),
            "agent.name=codex",
        ]
        if command == "preview":
            args.insert(2, "--dry-run")
        elif command == "native-check":
            args.extend(
                [
                    "execution.phases='investigation,ablations,posthoc'",
                    "container.enabled=false",
                ]
            )
        os.chdir(repo)
    elif not agsci and command == "skills":
        py = str(env / "bin/python")
        os.execv(py, [py, str(plugin / "scripts/skills.py"), str(home)])
    elif not agsci and command == "webui-check":
        py = str(env / "bin/python")
        os.execv(
            py,
            [
                py,
                "-c",
                "from EvoScientist.setup.webui import recorded_webui; w=recorded_webui(); print(w); raise SystemExit(0 if w and w.server_entry.is_file() else 1)",
            ],
        )
    else:
        raise SystemExit("Unknown action. See runtime.py help")
    os.environ.pop("UV_PROJECT_ENVIRONMENT", None)
    os.execv(str(cli), [str(cli), *args])


if __name__ == "__main__":
    main()
