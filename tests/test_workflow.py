"""Exercise the opt-in project handoffs and the real ARIS Wiki helper offline."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import forge

ROOT = Path(__file__).resolve().parents[1]
MARKET = Path(os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace")).resolve()


class ProjectTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.folder = Path(home.name)
        self.project = self.folder / "test study"
        self.question = "Which prediction changes? 训练预算是多少？"

    def cli(self, *args, check=True):
        return subprocess.run(
            [sys.executable, str(ROOT / "forge.py"), *map(str, args)],
            cwd=self.folder,
            capture_output=True,
            text=True,
            check=check,
            env=dict(os.environ, HOME=str(self.folder)),
        )

    def create(self):
        self.cli(
            "init", self.project, "--question", self.question, "--marketplace", MARKET
        )

    def test_workflow_points_to_real_skills(self):
        self.create()
        guide = (self.project / "AGENTS.md").read_text()
        references = re.findall(r"`([a-z0-9-]+):([a-z0-9-]+)`", guide)
        self.assertEqual({name for name, _ in references}, set(forge_build_plugins()))
        for name, skill in references:
            self.assertTrue(
                (MARKET / "plugins" / name / "skills" / skill / "SKILL.md").is_file(),
                skill,
            )
        for name, _, _ in forge.HANDOFFS:
            self.assertIn(f"handoffs/{name}.md", guide)
        self.assertIn(self.question, (self.project / "question.md").read_text())
        self.assertNotIn(self.question, guide)
        self.assertEqual((self.project / ".gitignore").read_text().strip(), "*")
        self.assertEqual(list((self.project / "handoffs").iterdir()), [])

    def test_preserve_existing_directories(self):
        self.project.mkdir()
        marker = self.project / "AGENTS.md"
        marker.write_text("local rules")
        blocked = self.cli(
            "init",
            self.project,
            "--question",
            "Other",
            "--marketplace",
            MARKET,
            check=False,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("Preserving", blocked.stderr)
        self.assertEqual(marker.read_text(), "local rules")
        self.assertEqual(list(self.project.iterdir()), [marker])

    def test_missing_inputs_leave_no_partial_study(self):
        for question, marketplace in (
            (" ", MARKET),
            ("Example", self.folder / "absent"),
        ):
            blocked = self.cli(
                "init",
                self.project,
                "--question",
                question,
                "--marketplace",
                marketplace,
                check=False,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertFalse(self.project.exists())

    def test_wiki_links_an_experiment_to_a_proposal(self):
        self.create()
        wiki = self.project / "research-wiki"
        helper = MARKET / "plugins/aris/tools/research_wiki.py"

        def record(action, *args):
            subprocess.run(
                [sys.executable, str(helper), action, str(wiki), *args],
                cwd=self.project,
                capture_output=True,
                text=True,
                check=True,
                env=dict(os.environ, HOME=str(self.folder)),
            )

        record("upsert_idea", "--slug", "example", "--title", "Example hypothesis")
        results = self.project / "handoffs/results.md"
        results.write_text("Synthetic fixture for a link test.")
        record(
            "add_experiment",
            "--slug",
            "trial",
            "--idea",
            "idea:example",
            "--verdict",
            "partial",
            "--provenance",
            "handoffs/results.md",
        )
        edges = [
            json.loads(line)
            for line in (wiki / "graph/edges.jsonl").read_text().splitlines()
        ]
        self.assertIn(
            ("idea:example", "tested_by", "exp:trial"),
            [(e["from"], e["type"], e["to"]) for e in edges],
        )
        report = self.cli("status", self.project).stdout
        self.assertIn("Wiki ideas · 1", report)
        self.assertIn("Wiki experiments · 1", report)
        self.assertIn("found  results.md", report)
        self.assertNotIn("found  decision.md", report)
        self.assertNotIn(self.question, report)
        self.assertNotIn(results.read_text(), report)


def forge_build_plugins():
    manifest = json.loads((MARKET / ".agents/plugins/marketplace.json").read_text())
    return [item["name"] for item in manifest["plugins"]]
