"""Read-only checks for a plan's local files and runtime revisions."""

from functools import cache
import os
from pathlib import Path
import subprocess


RUNTIMES = {
    "evoscientist": ("evoscientist", "EvoSci"),
    "agentic-scientist-v3": ("agsci", "agsci"),
}


def source_dir(home, source, pins):
    """Resolve the same side-by-side agsci installation as the plugin launcher."""
    if source == "agsci":
        version = pins.get(source, {}).get("commit", "")[:12]
        pinned = home / "src" / f"agsci-{version}"
        if version and pinned.exists():
            return pinned
    return home / "src" / source


def inspect_skills(skills, marketplace, pins, home=None):
    """Check registry entries without importing plugins or starting their CLIs."""
    marketplace = Path(marketplace)
    if home is None:
        home = os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins")
    home = Path(home).expanduser()

    @cache
    def checkout(source):
        repo = source_dir(home, source, pins)
        if not (repo / ".git").exists():
            return "missing", f"{source} checkout missing"
        try:
            head = subprocess.check_output(
                ["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            return "missing", f"Cannot verify {source} revision with Git"
        if head != pins.get(source, {}).get("commit"):
            return "mismatch", f"{source} HEAD differs from sources.lock.json"
        return None

    @cache
    def runtime(provider):
        package, command = RUNTIMES[provider]
        plugin = marketplace / "plugins" / provider
        if not (plugin / "scripts/runtime.py").is_file():
            return "missing", "Runtime adapter missing from marketplace"
        problem = checkout(package)
        if problem:
            return problem
        path = source_dir(home, package, pins)
        cli = home / "envs" / path.name / "bin" / command
        python = path / ".venv/bin/python"
        for executable in (cli, python):
            if not executable.is_file() or not os.access(executable, os.X_OK):
                return (
                    "missing",
                    f"{package} {executable.name} missing or not executable",
                )
        return None

    def check(skill):
        provider = skill["provider"]
        namespace, _, name = skill["entrypoint"].partition(":")
        if namespace != provider or not name:
            return "mismatch", "Codex entrypoint does not match provider"
        entry = Path("plugins") / provider / "skills" / name / "SKILL.md"
        native = skill["kind"] in ("evo-native", "v3-native")
        path = Path(skill["path"])
        if path.is_absolute() or ".." in path.parts or (not native and path != entry):
            return "mismatch", "Skill path does not match registry layout"
        if not (marketplace / entry).is_file():
            return "missing", f"Missing Codex entrypoint {skill['entrypoint']}"
        if (
            provider == "forge-atlas"
            and not (marketplace / "plugins" / provider / "scripts/atlas.py").is_file()
        ):
            return "missing", "Atlas reader missing from marketplace"
        if provider in RUNTIMES:
            problem = runtime(provider)
            if problem:
                return problem
        if native:
            source = skill["source"]
            problem = checkout(source)
            if problem:
                return problem
            if not (source_dir(home, source, pins) / path).is_file():
                return "missing", "Native SKILL.md missing from checkout"
        if provider in RUNTIMES:
            return "present", "Skill files, runtime executables and pinned HEAD found"
        return "present", "Codex SKILL.md found in marketplace"

    results = []
    for skill in skills:
        status, detail = check(skill)
        results.append({"id": skill["id"], "status": status, "detail": detail})
    return results
