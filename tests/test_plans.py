"""Verify the public CLI and the catalog as a single offline interface."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build import PINS, ROOT, VERSION
from forge_plan import check_recipes, compose, validate_plan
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

    def test_routing_regressions(self):
        cases = [
            ("设计一个从零训练的新架构", "architecture", "memory"),
            ("设计一个用 AdamW 训练的新架构", "architecture", "memory"),
            ("提出一种能从零训练的新学习机制", "architecture", "memory"),
            ("设计新架构，不做机制诊断", "architecture", "memory"),
            ("只推导新优化器，不做超参搜索", "optimizer", "proposal"),
            ("只想推导新优化器，不运行实验", "optimizer", "proposal"),
            ("证明优化器的收敛定理", "theory", "memory"),
            ("为什么这个模型只在推理时退化？", "mechanism", "memory"),
            ("只设计一个新架构的训练方案，不运行实验", "architecture", "design"),
            ("不要训练只设计新架构", "architecture", "design"),
            ("I only want to derive an update rule", "optimizer", "proposal"),
            (
                "Not only design but evaluate a new architecture",
                "architecture",
                "memory",
            ),
            (
                "Design a new optimizer without running experiments",
                "optimizer",
                "design",
            ),
            ("只要研究方向，不做实验", "general", "directions"),
            ("只给我几个科学问题，涉及批量实验", "general", "directions"),
            ("Architecture ideas only", "architecture", "directions"),
        ]
        for question, expected, last in cases:
            with self.subTest(question=question):
                plan = compose(self.skills, question)
                self.assertEqual(plan["workflow"], expected)
                self.assertEqual(plan["steps"][-1]["stage"], last)
                validate_plan(plan)

    def test_derivation_only_keeps_retrieval_out_of_the_plan(self):
        plan = self.preview("plan", "--question", "只推导新优化器，不做超参搜索")
        (proposal,) = plan["steps"]
        (formula,) = proposal["skills"]
        self.assertEqual(formula["id"], "aris:formula-derivation")
        self.assertEqual(proposal["inputs"], ["question.md", "research-wiki/"])
        self.assertNotIn("campaign", plan["routing_note"])

    def test_explain_ambiguity_and_honor_explicit_options(self):
        question = "Design a new architecture with AdamW. No training."
        plan = compose(self.skills, question)
        self.assertIn("optimizer", plan["routing_note"])
        self.assertIn("design", plan["routing_note"])
        chosen = compose(self.skills, question, workflow="theory", through="proposal")
        self.assertEqual(chosen["workflow"], "theory")
        self.assertEqual(chosen["steps"][-1]["stage"], "proposal")
        self.assertEqual(chosen["matched"], [])
        research = compose(self.skills, question, through="memory", skip=["novelty"])
        self.assertEqual(research["steps"][-1]["stage"], "memory")
        self.assertIn("internal retrieval", research["routing_note"])

    def test_keep_v3_plan_until_reconsidered(self):
        question = "设计一个用 AdamW 训练的新架构"
        old = compose(self.skills, question, workflow="optimizer", through="design")
        old["version"] = "3.0.0"
        old.pop("routing_note")
        validate_plan(old)
        same = compose(self.skills, question, previous=old)
        self.assertEqual(same["steps"], old["steps"])
        self.assertEqual(same["version"], VERSION)
        reconsidered = compose(self.skills, question, previous=old, workflow="auto")
        self.assertEqual(reconsidered["workflow"], "architecture")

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
