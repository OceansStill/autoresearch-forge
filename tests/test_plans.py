"""Verify the public CLI and the catalog as a single offline interface."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build import PINS, ROOT, VERSION
from forge_plan import check_recipes, compose
from forge_recipes import RECIPES
from forge_registry import build_registry

MARKET = Path(os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace")).resolve()


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = build_registry(MARKET, PINS)

    def preview(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    ROOT / "forge.py",
                    *args,
                    "--json",
                    "--marketplace",
                    MARKET,
                ],
                cwd=tmp,
                env=dict(os.environ, HOME=tmp, PYTHONDONTWRITEBYTECODE="1"),
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertFalse(list(Path(tmp).iterdir()))
            return json.loads(result.stdout)

    def test_shipped_registry_and_routes(self):
        index = json.loads((MARKET / "registry.json").read_text())
        self.assertEqual(index, {"version": VERSION, "skills": self.skills})
        check_recipes(self.skills)
        with self.assertRaisesRegex(ValueError, "aris:research-wiki"):
            check_recipes(
                {k: v for k, v in self.skills.items() if k != "aris:research-wiki"}
            )
        for workflow, recipe in RECIPES.items():
            plan = compose(self.skills, "This text mentions proof", workflow=workflow)
            self.assertEqual(plan["workflow"], workflow)
            self.assertEqual(plan["matched"], [])
            self.assertEqual([s["stage"] for s in plan["steps"]], list(recipe))
            for step in plan["steps"]:
                self.assertEqual(
                    [s["id"] for s in step["skills"]], recipe[step["stage"]]["skills"]
                )

    def test_search_and_native_origins(self):
        rows = self.preview(
            "skills", "--kind", "evo-native", "--provider", "evoscientist"
        )
        self.assertEqual(len(rows), 18)
        self.assertTrue(
            all(row["entrypoint"] == "evoscientist:evoscientist" for row in rows)
        )
        formulas = self.preview("skills", "FORMULA", "--capability", "theory")
        self.assertIn("aris:formula-derivation", {row["id"] for row in formulas})

    def test_architecture_preview(self):
        question = "设计一个可训练的新架构"
        plan = self.preview(
            "plan",
            "--question",
            question,
            "--through",
            "design",
            "--add",
            "design=aris:ablation-planner",
        )
        self.assertNotIn(question, json.dumps(plan, ensure_ascii=False))
        self.assertEqual(plan["workflow"], "architecture")
        self.assertIn("架构", plan["matched"])
        self.assertEqual(plan["steps"][-1]["stage"], "design")
        self.assertEqual(plan["steps"][-1]["skills"][-1]["id"], "aris:ablation-planner")
        second = compose(self.skills, question)
        self.assertEqual(len(second["steps"][4]["skills"]), 2)

    def test_custom_order_and_inputs(self):
        plan = self.preview(
            "plan",
            "--question",
            "Theory",
            "--workflow",
            "custom",
            "--use",
            "proposal=aris:formula-derivation,researchstudio-idea:idea-spark",
            "--use",
            "evidence=agentic-scientist-v3:retrieve-references",
            "--use",
            "writing=aris:paper-write",
        )
        steps = plan["steps"]
        self.assertEqual(
            [s["stage"] for s in steps], ["proposal", "evidence", "writing"]
        )
        self.assertEqual(
            steps[1]["skills"][0]["entrypoint"], "agentic-scientist-v3:run-campaign"
        )
        self.assertEqual(
            steps[-1]["inputs"],
            [
                "question.md",
                "research-wiki/",
                "handoffs/proposal.md",
                "handoffs/evidence.md",
            ],
        )
        self.assertEqual(steps[-1]["output"], "handoffs/writing.md")

    def test_every_skill_can_be_selected_alone(self):
        for key, skill in self.skills.items():
            plan = compose(
                self.skills, "Example", workflow="custom", use=[f"proposal={key}"]
            )
            self.assertEqual(len(plan["steps"]), 1)
            (selected,) = plan["steps"][0]["skills"]
            self.assertEqual(selected["id"], key)
            self.assertEqual(selected["entrypoint"], skill["entrypoint"])

    def test_invalid_changes_rejected(self):
        for options in (
            dict(workflow="custom"),
            dict(workflow="theory", through="results"),
            dict(through="design", skip=["design"]),
            dict(use=["proposal=aris:missing"]),
            dict(use=["proposal=aris:paper-write,aris:paper-write"]),
            dict(use=["../something=aris:paper-write"]),
            dict(use=["proposal=aris:paper-write", "proposal=aris:paper-plan"]),
            dict(through="design", add=["results=aris:paper-write"]),
            dict(workflow="theory", add=["results=aris:run-experiment"]),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                compose(self.skills, "Example", **options)
