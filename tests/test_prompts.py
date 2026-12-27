"""Regression tests for goal construction, prompt selection and read-only inspection."""

import json
import os
from pathlib import Path
import tempfile
import unittest

import forge
import forge_prompts
from forge_plan import compose, validate_plan


class GuidanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )

    def test_framing_limits_the_request(self):
        for text, names in (
            ("只许愿，关于训练架构", ["wish"]),
            ("仅希望明确科研目标，先不训练", ["wish"]),
            ("Just define the research goal for an optimizer", ["wish"]),
            ("只重构研究问题，不要跑超参搜索", ["reframe", "sharpen"]),
            ("Reframe only. What caused the change?", ["reframe", "sharpen"]),
            (
                "Only sharpen a question about parallel experiments.",
                ["reframe", "sharpen"],
            ),
        ):
            with self.subTest(text=text):
                plan = compose(self.skills, text)
                validate_plan(plan)
                (step,) = plan["steps"]
                self.assertEqual(step["stage"], "directions")
                self.assertEqual(list(step["prompts"]), names)
                self.assertEqual([s["kind"] for s in step["skills"]], ["codex"])
        plan = compose(self.skills, "只明确问题", workflow="campaign")
        validate_plan(plan)
        specific = compose(self.skills, "只许愿", through="directions")
        self.assertEqual(list(specific["steps"][0]["prompts"]), ["wish"])
        self.assertEqual([s["stage"] for s in plan["steps"]], ["directions"])
        for text in (
            "不只重构问题，还想要新架构",
            "Not only reframe the problem, also propose an optimizer.",
        ):
            self.assertEqual(compose(self.skills, text)["steps"][-1]["stage"], "memory")

    def test_scoped_defaults_and_overrides(self):
        plan = compose(self.skills, "An architecture trained with AdamW")
        prompts = {
            s["stage"]: list(s["prompts"]) for s in plan["steps"] if "prompts" in s
        }
        self.assertEqual(
            prompts,
            {"directions": ["wish", "reframe", "sharpen"], "results": ["ponytail"]},
        )
        for q in ("Only derive an optimizer", "run a sweep"):
            self.assertFalse(
                any("prompts" in s for s in compose(self.skills, q)["steps"])
            )
        changes = ["directions=none", "proposal=attack-premise,sharpen"]
        revised = compose(self.skills, "q", previous=plan, prompt=changes)
        self.assertNotIn("prompts", revised["steps"][0])
        self.assertEqual(
            list(revised["steps"][2]["prompts"]), ["attack-premise", "sharpen"]
        )
        self.assertEqual(
            compose(self.skills, "q", previous=revised)["steps"], revised["steps"]
        )
        for selection in (
            "directions=unknown",
            "directions=none,wish",
            "writing=wish",
            "directions=wish,wish",
        ):
            with self.assertRaises(ValueError):
                compose(self.skills, "q", prompt=[selection])
        with self.assertRaises(ValueError):
            compose(self.skills, "只许愿", prompt=["results=ponytail"])

    def test_existing_and_custom_plans_do_not_inherit_prompts(self):
        old = compose(self.skills, "q")
        old["version"] = "3.1.0"
        for step in old["steps"]:
            step.pop("prompts", None)
        validate_plan(old)
        self.assertEqual(compose(self.skills, "q", previous=old)["steps"], old["steps"])
        custom = compose(
            self.skills, "q", workflow="custom", use=["directions=aris:idea-creator"]
        )
        self.assertNotIn("prompts", custom["steps"][0])
        custom["steps"][0]["prompts"] = ["unknown"]
        with self.assertRaisesRegex(ValueError, "Invalid prompts"):
            validate_plan(custom)

    def test_audit_reports_locations_without_content_or_writes(self):
        self.assertEqual(
            forge_prompts.audit([])["bytes_by_source"]["WORKFLOW.md"],
            forge.GUIDE.stat().st_size,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            p = "Sensitive material " * 5
            for f in ("a.md", "b.md"):
                (path / f).write_text(f"# {f}\n\n{p}\n\n```\n{p}\n```\n")
            original = {f: f.read_bytes() for f in path.iterdir()}
            report = forge_prompts.audit([path, path / "a.md"])
            self.assertNotIn("Sensitive", json.dumps(report))
            (duplicate,) = report["duplicates"]
            self.assertEqual([x[1] for x in duplicate["locations"]], [3, 3])
            self.assertEqual({f: f.read_bytes() for f in path.iterdir()}, original)
