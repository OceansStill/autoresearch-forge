"""Exercise the offline doctor against isolated local files and Git repositories."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from forge_availability import inspect_skills


def entry(provider, name, source, kind="codex", *, native_id=None, path=None):
    point = f"{provider}:{name}"
    return {
        "id": native_id or point,
        "provider": provider,
        "source": source,
        "kind": kind,
        "entrypoint": point,
        "path": path or f"plugins/{provider}/skills/{name}/SKILL.md",
    }


ARIS = entry("aris", "research-wiki", "aris")
V3 = entry("agentic-scientist-v3", "run-campaign", "agsci")
IDEA = entry(
    V3["provider"],
    "run-campaign",
    "agsci",
    "v3-native",
    native_id="agentic-scientist-v3:create-idea",
    path="src/agents/skills/create-idea/SKILL.md",
)
EVO = entry("evoscientist", "evoscientist", "forge", "launcher")
MEMORY = entry(
    "evoscientist",
    "evoscientist",
    "evoskills",
    "evo-native",
    native_id="evoskills:evo-memory",
    path="skills/evo-memory/SKILL.md",
)


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.market = self.home / "marketplace"
        self.pins = {}
        for record in (ARIS, V3, EVO):
            self.file(self.market / record["path"])

    def file(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return path

    def repo(self, source):
        repo = self.home / "src" / source
        repo.mkdir(parents=True)

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

        git("init", "-q")
        git(
            "-c",
            "user.name=fixture",
            "-c",
            "user.email=test@example.org",
            "commit",
            "--no-gpg-sign",
            "--allow-empty",
            "-qm",
            "fixture",
        )
        self.pins[source] = {"commit": git("rev-parse", "HEAD")}
        return repo

    def runtime(self, record, package, command):
        repo = self.repo(package)
        self.file(self.market / "plugins" / record["provider"] / "scripts/runtime.py")
        self.file(repo / ".venv/bin/python").chmod(0o755)
        cli = self.file(self.home / "envs" / package / "bin" / command)
        cli.write_text(f"#!/bin/sh\ntouch '{self.home}/invoked'\n")
        cli.chmod(0o755)
        return cli

    def statuses(self, *entries):
        results = inspect_skills(entries, self.market, self.pins, self.home)
        self.assertEqual([r["id"] for r in results], [e["id"] for e in entries])
        self.assertNotIn(str(self.home), str(results))
        self.assertFalse((self.home / "invoked").exists())
        return [r["status"] for r in results]

    def test_codex_entrypoints(self):
        wrong = dict(MEMORY, entrypoint=ARIS["entrypoint"])
        self.assertEqual(
            self.statuses(ARIS, wrong, V3), ["present", "mismatch", "missing"]
        )
        (self.market / ARIS["path"]).unlink()
        self.assertEqual(self.statuses(ARIS), ["missing"])

    def test_v3_requires_registered_entrypoint_and_runtime(self):
        cli = self.runtime(V3, "agsci", "agsci")
        self.assertEqual(self.statuses(V3, IDEA), ["present", "missing"])
        self.file(self.home / "src/agsci" / IDEA["path"])
        self.assertEqual(self.statuses(V3, IDEA), ["present", "present"])
        cli.chmod(0o644)
        self.assertEqual(self.statuses(V3, IDEA), ["missing", "missing"])
        cli.chmod(0o755)
        (self.market / V3["path"]).unlink()
        self.assertEqual(self.statuses(IDEA), ["missing"])

    def test_evo_companion_and_runtime_are_pinned_independently(self):
        self.runtime(EVO, "evoscientist", "EvoSci")
        self.assertEqual(self.statuses(EVO, MEMORY), ["present", "missing"])
        self.file(self.repo("evoskills") / MEMORY["path"])
        with patch.dict(os.environ, RESEARCH_PLUGIN_HOME=str(self.home)):
            result = inspect_skills([MEMORY], self.market, self.pins)
            self.assertEqual(result[0]["status"], "present")
        self.pins["evoskills"]["commit"] = "0" * 40
        self.assertEqual(self.statuses(EVO, MEMORY), ["present", "mismatch"])
        self.pins["evoscientist"]["commit"] = "0" * 40
        self.assertEqual(self.statuses(EVO, MEMORY), ["mismatch", "mismatch"])
