"""Check doctor and step against custom plans without a marketplace build."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import forge


WIKI = "aris:research-wiki"
MEMORY = "evoskills:evo-memory"
LAUNCHER = "evoscientist:evoscientist"
REGISTRY = {
    WIKI: {
        "id": WIKI,
        "provider": "aris",
        "kind": "codex",
        "source": "aris",
        "entrypoint": WIKI,
        "path": "plugins/aris/skills/research-wiki/SKILL.md",
    },
    MEMORY: {
        "id": MEMORY,
        "provider": "evoscientist",
        "kind": "evo-native",
        "source": "evoskills",
        "entrypoint": LAUNCHER,
        "path": "skills/evo-memory/SKILL.md",
    },
}


class ProjectAccessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.market = self.home / "market"
        self.project = self.home / "custom project"
        (self.project / "handoffs").mkdir(parents=True)
        (self.project / "question.md").write_text("Private question")
        self.plan = self.project / forge.PLAN
        for name in (
            REGISTRY[WIKI]["path"],
            "plugins/evoscientist/skills/evoscientist/SKILL.md",
            "plugins/evoscientist/scripts/runtime.py",
        ):
            path = self.market / name
            path.parent.mkdir(parents=True)
            path.touch()
        (self.market / "registry.json").write_text(
            json.dumps({"version": forge.VERSION, "skills": REGISTRY})
        )

    def custom(self, *assignments):
        plan = forge.compose(
            REGISTRY, "Private question", workflow="custom", use=assignments
        )
        self.plan.write_text(json.dumps(plan))
        return plan

    def cli(self, command, *args, code=0):
        before = self.plan.read_bytes()
        proc = subprocess.run(
            [sys.executable, forge.__file__, command, self.project, *args],
            cwd=self.home,
            capture_output=True,
            text=True,
            env=dict(
                os.environ,
                HOME=str(self.home),
                FORGE_MARKETPLACE=str(self.market),
                RESEARCH_PLUGIN_HOME=str(self.home / "empty-runtime"),
                PYTHONDONTWRITEBYTECODE="1",
            ),
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        self.assertEqual(self.plan.read_bytes(), before)
        self.assertNotIn("Private question", proc.stdout + proc.stderr)
        self.assertFalse((self.home / "empty-runtime").exists())
        return proc

    def test_doctor_only_checks_distinct_selected_skills(self):
        self.custom(f"evidence={WIKI}", f"memory={WIKI}")
        report = json.loads(self.cli("doctor", "--json").stdout)
        self.assertEqual([(r["id"], r["status"]) for r in report], [(WIKI, "present")])

    def test_doctor_missing_native_runtime(self):
        self.custom(f"evidence={MEMORY},{WIKI}")
        report = json.loads(self.cli("doctor", "--json", code=1).stdout)
        self.assertEqual(
            [(r["id"], r["status"]) for r in report],
            [(MEMORY, "missing"), (WIKI, "present")],
        )
        self.assertNotIn(str(self.home), str(report))

    def test_doctor_rejects_changed_entrypoint(self):
        plan = self.custom(f"evidence={MEMORY}")
        plan["steps"][0]["skills"][0]["entrypoint"] = WIKI
        self.plan.write_text(json.dumps(plan))
        error = self.cli("doctor", code=1).stderr
        self.assertIn("registry", error)
        self.assertIn(MEMORY, error)

    def test_step_reads_saved_plan_without_a_marketplace(self):
        plan = self.custom(f"evidence={WIKI}", f"proposal={MEMORY}")
        self.market.rename(self.home / "offline")
        step = json.loads(self.cli("step", "proposal", "--json").stdout)
        self.assertEqual(step, plan["steps"][1])
        self.assertIn("handoffs/evidence.md", step["inputs"])
        text = self.cli("step", "proposal").stdout
        for term in (MEMORY, LAUNCHER, "handoffs/proposal.md"):
            self.assertIn(term, text)
        self.assertNotIn(WIKI, text)
        self.assertIn("results", self.cli("step", "results", code=1).stderr)
