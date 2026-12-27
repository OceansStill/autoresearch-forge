"""The requested research object should survive an account of earlier work."""

import os
from pathlib import Path
import unittest

import forge
from forge_recipes import plan_request


class FocusTransferTests(unittest.TestCase):
    def test_motivation_and_target_have_different_roles(self):
        registry = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )
        for contexts, tasks in [
            (
                (
                    "",
                    "昨天我们做完了机制诊断。",
                    "（前期工作是机制诊断。）",
                    "之前的因果干预发现了深层退化。",
                ),
                (
                    "现在请设计一个新的网络架构。",
                    "现在请设计一个新的优化器。",
                    "现在请重新设计循环模型的前向计算单元。",
                    "现在请重新设计参数更新规则。",
                ),
            ),
            (
                (
                    "",
                    "Yesterday we completed the causal analysis. ",
                    "(The previous work was causal tracing.) ",
                    "Earlier causal interventions revealed degradation at depth. ",
                ),
                (
                    "Please design a new network architecture now.",
                    "Please design a new optimizer now.",
                    "Please redesign the forward computation of the recurrent block now.",
                    "Please redesign the parameter update rule now.",
                ),
            ),
        ]:
            for i, task in enumerate(tasks):
                for context in contexts:
                    with self.subTest(context=context, task=task):
                        plan = forge.compose(registry, context + task, through="design")
                        self.assertEqual(
                            plan["workflow"], ("architecture", "optimizer")[i % 2]
                        )
                        steps = {
                            s["stage"]: {x["id"] for x in s["skills"]}
                            for s in plan["steps"]
                        }
                        self.assertIn(
                            "orchestra-ai-research:ml-training-recipes", steps["design"]
                        )
                        self.assertIn(
                            "researchstudio-idea:idea-spark", steps["proposal"]
                        )

    def test_real_diagnosis_is_not_background(self):
        for q in [
            "请解释之前的因果干预为何失败，再诊断这个新架构。",
            "以前的干预发现了异常。现在用因果分析验证新架构。",
            "How did the earlier causal analysis explain the optimizer's failure?",
            "Use activation patching to diagnose the new forward computation.",
            "之前的因果干预发现了退化。只解释这个现象。",
            "Explain what the prior causal interventions revealed about the new optimizer.",
        ]:
            with self.subTest(q=q):
                self.assertEqual(plan_request(q).workflow, "mechanism")
        r = plan_request(
            "以往的机制分析表明长序列退化。设计新优化器，只写提案，不检索。"
        )
        self.assertEqual(
            (r.workflow, r.limit, r.no_retrieval), ("optimizer", "proposal", True)
        )
        self.assertIn("mechanism", r.background)
        self.assertEqual(
            plan_request(
                "Prior causal tracing showed a shortcut. Propose a new architecture."
            ).workflow,
            "architecture",
        )
        self.assertEqual(
            plan_request("设计新的前向计算单元，禁止训练。").limit, "design"
        )
