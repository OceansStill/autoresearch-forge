"""Exercise the opt-in project handoffs and the real ARIS Wiki helper offline."""

import json
import os
from pathlib import Path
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
            env=dict(os.environ, HOME=str(self.folder), FORGE_MARKETPLACE=str(MARKET)),
        )

    def create(self):
        self.cli(
            "init", self.project, "--question", self.question, "--marketplace", MARKET
        )

    def test_focus_keeps_competing_derivations_and_shared_evidence_separate(self):
        self.cli("init", self.project, "--question", "New architecture")
        for name in ("delay", "mix"):
            self.cli(
                "evidence",
                "candidate",
                self.project,
                name,
                "--operation",
                name,
                "--assumption",
                "memory matters",
                "--prediction",
                f"gain for {name}",
                "--horizon",
                "step 500",
            )
        both = self.cli("step", self.project, "proposal").stdout
        self.assertIn("gain for delay", both)
        self.assertIn("gain for mix", both)
        view = json.loads(
            self.cli(
                "step", self.project, "design", "--candidate", "delay", "--json"
            ).stdout
        )
        self.assertEqual(view["output"], "handoffs/candidates/delay/design.md")
        self.assertIn("handoffs/candidates/delay/proposal.md", view["inputs"])
        self.assertIn("handoffs/evidence.md", view["inputs"])
        self.assertNotIn("gain for mix", view["evidence_context"])
        self.assertFalse((self.project / view["output"]).exists())
        self.cli("replan", self.project, "--workflow", "optimizer")
        err = self.cli(
            "step", self.project, "design", "--candidate", "delay", check=False
        )
        self.assertIn("changed candidate", err.stderr)

    def test_workflow_points_to_real_skills(self):
        self.create()
        guide = (self.project / "AGENTS.md").read_text()
        self.assertIn(forge.PLAN, guide)
        plan = forge.read_plan(self.project)
        self.assertEqual(plan["workflow"], "general")
        references = [
            s["entrypoint"].split(":") for step in plan["steps"] for s in step["skills"]
        ]
        self.assertEqual(
            {name for name, _ in references},
            set(forge_build_plugins()) - {"forge-atlas"},
        )
        for name, skill in references:
            self.assertTrue(
                (MARKET / "plugins" / name / "skills" / skill / "SKILL.md").is_file(),
                skill,
            )
        for step in plan["steps"]:
            self.assertIn(step["output"], guide)
        self.assertIn(self.question, (self.project / "question.md").read_text())
        self.assertNotIn(self.question, guide)
        self.assertEqual((self.project / ".gitignore").read_text().strip(), "*")
        self.assertEqual(list((self.project / "handoffs").iterdir()), [])

    def test_replan_preserves_notes_and_active_selections(self):
        self.cli(
            "init",
            self.project,
            "--question",
            "模型架构",
            "--through",
            "design",
            "--skip",
            "novelty",
            "--add",
            "design=aris:ablation-planner",
        )
        guide = self.project / "AGENTS.md"
        guide.write_text("Private local instructions")
        result = self.project / "handoffs/design.md"
        result.write_text("Original notes")
        card = self.project / "research-wiki/ideas/example.md"
        card.write_text("First proposal")
        self.cli("replan", self.project, "--use", "proposal=aris:formula-derivation")
        plan = forge.read_plan(self.project)
        self.assertEqual(plan["steps"][-1]["stage"], "design")
        self.assertEqual(plan["steps"][-1]["skills"][-1]["id"], "aris:ablation-planner")
        self.assertEqual(len(plan["steps"][2]["skills"]), 1)
        self.cli("replan", self.project, "--through", "results")
        expanded = forge.read_plan(self.project)
        self.assertEqual(expanded["steps"][:-1], plan["steps"])
        self.assertEqual(expanded["steps"][-1]["stage"], "results")
        self.assertNotIn("handoffs/novelty.md", expanded["steps"][-1]["inputs"])
        self.assertEqual(result.read_text(), "Original notes")
        self.assertEqual(card.read_text(), "First proposal")
        self.assertEqual(guide.read_text(), "Private local instructions")
        bad = self.cli(
            "replan", self.project, "--use", "design=no:such-skill", check=False
        )
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(forge.read_plan(self.project), expanded)

    def test_legacy_status_and_custom_guide_protection(self):
        self.create()
        (self.project / forge.PLAN).unlink()
        guide = self.project / "AGENTS.md"
        guide.write_text("Local instructions")
        (self.project / "handoffs/results.md").write_text("Prior results")
        self.assertIn("found  results.md", self.cli("status", self.project).stdout)
        error = self.cli("replan", self.project, check=False)
        self.assertIn("Preserving custom AGENTS.md", error.stderr)
        self.assertEqual(guide.read_text(), "Local instructions")
        self.assertFalse((self.project / forge.PLAN).exists())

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
                [sys.executable, "-B", str(helper), action, str(wiki), *args],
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
