"""Offline tests for skill selection before any plugins are installed."""

import unittest

from forge_recipes import RECIPES, plan_request, select_recipe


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

    def test_research_and_synthesis_hooks(self):
        for name in ("general", "architecture", "optimizer"):
            directions = RECIPES[name]["directions"]["skills"]
            self.assertIn("evoskills:research-ideation", directions)
            self.assertTrue(
                any(s.startswith("orchestra-ai-research:") for s in directions)
            )
        for name in ("architecture", "optimizer"):
            proposal = RECIPES[name]["proposal"]
            self.assertIn("researchstudio-idea:idea-spark", proposal["skills"])
            self.assertIn("aris:formula-derivation", proposal["skills"])
            self.assertIn("FAILED VALIDATION", proposal["goal"])
        for recipe in RECIPES.values():
            if "results" in recipe:
                decision = recipe["decision"]
                self.assertIn("orchestra-ai-research:autoresearch", decision["skills"])
                self.assertIn("EXPERIMENT_AUDIT.json", decision["goal"])
                self.assertIn("outer loop", decision["goal"])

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
            ("Design an architecture using AdamW", "architecture"),
            ("Design the architecture using a new optimizer", "architecture"),
            ("使用现有优化器训练循环架构", "architecture"),
            ("在新架构上比较优化器", "optimizer"),
            ("Study the optimizer for a new architecture", "optimizer"),
            ("Design a new optimizer for the existing architecture", "optimizer"),
            ("Propose a new learning mechanism", "architecture"),
            (
                "Don't diagnose a causal mechanism. Design a new architecture.",
                "architecture",
            ),
            ("Run a sweep, not a proof", "campaign"),
            ("不要证明，设计一个可训练的机制", "architecture"),
            ("架构创新，希望查找反例并独立训练", "architecture"),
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

    def test_request_object_and_endpoint_override_related_terms(self):
        for text, target, end in (
            (
                "根据因果干预的结果，设计一个新架构，只做实验设计。",
                "architecture",
                "design",
            ),
            (
                "From results of causal interventions, propose a new architecture.",
                "architecture",
                None,
            ),
            ("为优化器构造新的动量状态更新规则，只做方案。", "optimizer", "design"),
            (
                "解释已有模型中隐状态更新为何引发退化，只写提案。",
                "mechanism",
                "proposal",
            ),
            (
                "Explain why hidden-state updates degrade an existing model. Proposal only.",
                "mechanism",
                "proposal",
            ),
            (
                "Explain the issue and design a new hidden-state update.",
                "architecture",
                None,
            ),
            (
                "给我几个循环模型架构方向就行，到选题为止。",
                "architecture",
                "directions",
            ),
            ("只写新优化器的实验设计。", "optimizer", "design"),
            ("设计一个新优化器的实验，先停在设计阶段。", "optimizer", "design"),
            (
                "Derive the parameter update rule for a new optimizer and stop after the derivation.",
                "optimizer",
                "proposal",
            ),
            (
                "Design a momentum state update and stop after the experimental design.",
                "optimizer",
                "design",
            ),
        ):
            with self.subTest(text=text):
                req = plan_request(text)
                self.assertEqual((req.workflow, req.limit), (target, end))
        self.assertTrue(
            plan_request("给新架构写实验设计，免去查新这一步，不运行实验。").no_novelty
        )

    def test_normalization_and_fallback(self):
        self.assertEqual(
            select_recipe("比较ＡｄａｍＷ和SGD"), ("optimizer", ["adamw", "sgd"])
        )
        self.assertEqual(
            select_recipe("Learning_rate"), ("optimizer", ["learning rate"])
        )
        for query in ("Which prediction changes?", "新方向", "waterproof prefix", ""):
            self.assertEqual(select_recipe(query), ("general", []))

    def test_update_target_and_causal_question(self):
        cases = {
            "architecture": (
                "构造一种可学习的状态更新规则，使循环模型保留已有正确解。",
                "为循环模型的隐状态提出一种新的更新规则。",
                "用隐状态更新模块替代原来的循环单元。",
                "基于机制分析，设计一个新架构。",
                "以机制分析为背景，提出新的循环单元。",
                "Propose a learnable hidden-state update rule for a recurrent model.",
                "Learn an update rule for the hidden state.",
                "For its hidden state, invent a trainable update rule.",
                "Design a recurrent cell based on a mechanistic analysis.",
                "From causal tracing, derive a rule for updating the hidden state.",
            ),
            "optimizer": (
                "为循环架构设计权重更新规则。",
                "基于机制分析，改变训练中的参数更新。",
                "设计优化器的状态更新规则。",
                "Design a parameter update for a recurrent cell.",
                "Study the optimizer's state update rule.",
            ),
            "mechanism": (
                "基于机制分析，设计因果干预检验新架构的隐状态更新。",
                "解释循环神经网络为何退化，做因果干预。",
                "利用因果干预解释新架构的退化。",
                "Use a causal intervention to test a new architecture.",
                "Diagnose why the hidden-state update fails.",
            ),
        }
        for expected, questions in cases.items():
            for question in questions:
                with self.subTest(question=question):
                    self.assertEqual(select_recipe(question)[0], expected)
