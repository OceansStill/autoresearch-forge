"""Counterfactual routing and evidence-led discovery on disposable projects."""

import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

import forge
from forge_plan import compose
from forge_recipes import plan_request


class FocusTests(unittest.TestCase):
    def test_completed_context_keeps_new_method_and_its_training_design(self):
        registry = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )
        for prefixes, requests in [
            (
                [
                    "",
                    "基于机制分析，",
                    "机制分析已完成。",
                    "我们已经做完因果干预。",
                    "完成了现有方法的诊断，",
                ],
                ["请设计一个新架构。", "请设计一个新优化器。"],
            ),
            (
                [
                    "",
                    "Based on a causal analysis, ",
                    "Causal analysis is complete. ",
                    "We have finished causal tracing. ",
                    "Activation patching was completed. ",
                ],
                ["Please design a new architecture.", "Please design a new optimizer."],
            ),
        ]:
            for name, task in zip(["architecture", "optimizer"], requests):
                for prefix in prefixes:
                    with self.subTest(request=prefix + task):
                        plan = compose(registry, prefix + task, through="design")
                        self.assertEqual(plan["workflow"], name)
                        self.assertIn(
                            "orchestra-ai-research:ml-training-recipes",
                            [s["id"] for s in plan["steps"][-1]["skills"]],
                        )

    def test_active_diagnosis_and_explicit_scope_survive(self):
        for q in [
            "新架构已完成。请做因果干预。",
            "We finished a new optimizer. Diagnose the causal effect.",
            "Use causal tracing to test the new architecture.",
            "请设计因果干预来验证新架构。",
        ]:
            self.assertEqual(plan_request(q).workflow, "mechanism")
        r = plan_request("因果分析已完成。提出新架构，只写提案，不联网。")
        self.assertEqual(
            (r.workflow, r.limit, r.no_retrieval), ("architecture", "proposal", True)
        )
        self.assertIn("mechanism", r.background)


class NextQuestionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "example"
        self.cli("init", self.root, "--question", "Design a new architecture")

    def cli(self, *args):
        return subprocess.check_output(
            [sys.executable, "-B", forge.ROOT / "forge.py", *args], text=True
        )

    def learn(self, filename, reason, *args):
        (self.root / filename).write_text("Software test input " + filename)
        return self.cli(
            "evidence",
            "learn",
            self.root,
            "--scope",
            "same corpus",
            "--before",
            "state lasts",
            "--after",
            "compare at matched norm",
            "--reason",
            reason,
            "--source",
            filename,
            *args,
        ).split()[0]

    def questions(self, stage="decision"):
        view = json.loads(self.cli("step", self.root, stage, "--json"))
        return view.get("next_questions", [])

    def test_pivot_uses_the_matched_pair_only(self):
        ids = [
            self.learn(
                name,
                "failed-prediction",
                "--premise",
                "state is stable",
                "--fix",
                name,
                "--claim-id",
                "C1",
            )
            for name in ["delay", "gate"]
        ]
        (move,) = self.questions()
        self.assertEqual(move["direction"], "pivot")
        self.assertEqual(move["lessons"], ids)
        for value in ("delay", "gate", "state is stable"):
            self.assertIn(value, move["question"])
        self.assertEqual(self.questions("directions"), [move])
        self.assertFalse(self.questions("results"))
        self.learn(
            "revision", "observation", "--claim-id", "C1", "--relation", "correct"
        )
        self.assertNotIn("pivot", [m["direction"] for m in self.questions()])
        self.assertFalse((self.root / "handoffs/decision.md").exists())

    def test_uncertain_horizon_and_invalid_material(self):
        self.learn("note", "undertrained")
        self.learn("fixture", "strategy", "--synthetic")
        (move,) = self.questions()
        self.assertEqual(move["direction"], "deepen")
        self.assertIn("compare at matched norm", move["question"])
        (self.root / "note").write_text("corrected")
        self.assertFalse(self.questions())

    def test_contradiction_and_transfer(self):
        self.learn("before", "observation", "--claim-id", "C1")
        self.assertEqual(self.questions()[0]["direction"], "broaden")
        self.learn(
            "after", "observation", "--claim-id", "C1", "--relation", "contradict"
        )
        self.assertEqual({r["direction"] for r in self.questions()}, {"reconcile"})
