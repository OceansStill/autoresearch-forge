"""Offline tests for skill selection before any plugins are installed."""

import unittest

from forge_recipes import RECIPES, select_recipe


class RecipeTests(unittest.TestCase):
    def test_ordered_stages_and_distinct_skills(self):
        stages = "directions evidence proposal novelty design results decision memory".split()
        self.assertEqual(list(RECIPES["general"]), stages)
        for name, plan in RECIPES.items():
            with self.subTest(recipe=name):
                self.assertEqual(list(plan), [s for s in stages if s in plan])
                self.assertEqual(list(plan)[-2:], ["decision", "memory"])
                used = set()
                for step in plan.values():
                    self.assertTrue(step["goal"].strip())
                    self.assertTrue(step["skills"])
                    for skill in step["skills"]:
                        self.assertNotIn(skill, used)
                        self.assertNotEqual(skill, "researchstudio-idea:idea-quality")
                        used.add(skill)

    def test_scope_varies_by_question(self):
        theory = RECIPES["theory"]
        self.assertFalse({"design", "results"} & theory.keys())
        self.assertIn("aris:proof-checker", theory["decision"]["skills"])
        self.assertEqual(next(iter(RECIPES["improvement"])), "evidence")
        self.assertEqual(next(iter(RECIPES["campaign"])), "design")
        for name in ("architecture", "optimizer", "mechanism"):
            design = RECIPES[name]["design"]["skills"]
            self.assertGreater(len({skill.split(":")[0] for skill in design}), 1)

    def test_bilingual_intent_precedence(self):
        cases = (
            ("证明这个优化器的收敛性", "theory"),
            ("Find a counterexample for this architecture", "theory"),
            ("Run a learning-rate sweep", "campaign"),
            ("针对新架构的超参搜索", "campaign"),
            ("因果机制分析能否解释准确率提升？", "mechanism"),
            ("Why did the validation loss change?", "mechanism"),
            ("设计新的循环模型架构", "architecture"),
            ("Design a new block for a causal architecture", "architecture"),
            ("为什么一个优化器在训练初期领先，随后却落后？", "optimizer"),
            ("Compare two optimisers", "optimizer"),
            ("修复现有架构的精度回退", "improvement"),
            ("Improve the existing system", "improvement"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                recipe, hits = select_recipe(question)
                self.assertEqual(recipe, expected)
                self.assertTrue(hits)

    def test_normalization_and_fallback(self):
        self.assertEqual(
            select_recipe("比较ＡｄａｍＷ和SGD"), ("optimizer", ["adamw", "sgd"])
        )
        self.assertEqual(
            select_recipe("Learning_rate"), ("optimizer", ["learning rate"])
        )
        for query in ("Which prediction changes?", "新方向", "waterproof prefix", ""):
            self.assertEqual(select_recipe(query), ("general", []))
