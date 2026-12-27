"""Offline tests for method handoffs. Fixtures never call models or retrieval."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build import ROOT

MARKET = Path(os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace")).resolve()
SPARK = "researchstudio-idea:idea-spark"


class SparkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / "local study"
        self.folder = self.project / "spark/one"
        self.env = dict(
            os.environ,
            FORGE_MARKETPLACE=str(MARKET),
            FORGE_ATLAS_REPO=str(self.root / "missing"),
        )
        self.cli(
            "init",
            self.project,
            "--workflow",
            "architecture",
            "--question",
            "Design a recurrent LLM architecture",
        )

    def cli(self, *args, fail=False):
        result = subprocess.run(
            [sys.executable, ROOT / "forge.py", *args],
            env=self.env,
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, not fail, result.stderr)
        return result.stderr if fail else result.stdout

    def spark(self, action, *args, fail=False):
        return self.cli("spark", action, self.project, "one", *args, fail=fail)

    def test_revise_by_lesson_without_forwarding_raw_experiment_files(self):
        note = self.project / "run.md"

        def learn(body):
            note.write_text(body)
            result = self.cli(
                "evidence",
                "learn",
                self.project,
                "--source",
                "run.md",
                "--scope",
                "validation",
                "--before",
                "earlier gain",
                "--after",
                "test after warmup",
                "--reason",
                "undertrained",
            )
            return result.split()[0]

        plan = ("--problem", "When do the curves diverge?", "--lesson")
        key = learn("Synthetic fixture")
        self.spark("prepare", *plan, key, fail=True)
        key = learn("Private context")
        self.spark("prepare", *plan, key, "--as-of", "2024-01-01", fail=True)
        self.spark("prepare", *plan, key)
        self.assertIn("first diverge", self.cli("step", self.project, "directions"))
        for angle in ("theory", "architecture", "learning"):
            arm = self.folder / angle
            brief = (arm / "brief.md").read_text()
            self.assertIn("test after warmup", brief)
            self.assertIn("undertrained", brief)
            self.assertIn("researcher_note", brief)
            self.assertNotIn("Private context", brief)
            self.assertNotIn("test after warmup", (arm / "query.txt").read_text())
        self.assertIn(key, self.spark("synthesize"))
        note.write_text("New result")
        self.assertIn("changed", self.spark("status", fail=True))
        self.cli("spark", "prepare", self.project, "two", *plan, key, fail=True)
        self.assertFalse((self.project / "spark/two").exists())

    def test_problem_discovery_is_separate(self):
        for workflow in ("general", "architecture", "optimizer"):
            plan = json.loads(
                self.cli(
                    "plan",
                    "--question",
                    "Develop a new method for 大语言模型",
                    "--workflow",
                    workflow,
                    "--json",
                )
            )
            self.assertIn("forge-atlas:phenomena-search", str(plan["steps"][0]))
            self.assertIn("forge-atlas:phenomena-connect", str(plan["steps"][1]))
            self.assertNotIn(SPARK, str(plan["steps"][:2]))
            self.assertIn(SPARK, str(plan["steps"][2]))
        for question in (
            "只要几个科学问题，研究循环模型",
            "Why does a looped transformer repeat errors?",
            "只解释循环模型的异常，不设计新架构",
            "Why did it fail? Design an experiment to distinguish explanations.",
        ):
            plan = self.cli("plan", "--question", question, "--json")
            self.assertNotIn(SPARK, plan)
        self.cli("replan", self.project, "--through", "directions")
        self.spark("prepare", "--problem", "P", fail=True)
        self.assertFalse(self.folder.exists())

    def test_screen_and_novelty_do_not_invoke_generation(self):
        for text, phase, skill in (
            ("只筛选已有想法", "decision", "aris:research-review"),
            ("只查新现有优化器的机制", "novelty", "aris:novelty-check"),
            ("Only check novelty of this update", "novelty", "aris:novelty-check"),
        ):
            plan = json.loads(self.cli("plan", "--question", text, "--json"))
            self.assertEqual([s["stage"] for s in plan["steps"]], [phase])
            self.assertEqual(plan["steps"][0]["skills"][0]["id"], skill)
            self.assertNotIn(SPARK, str(plan))
        for text, active in (
            ("为什么 Looped Transformer 增加循环次数后会把正确答案改错？", False),
            (
                "从动力系统出发构造一种新的可学习状态更新机制，使循环模型保留正确解",
                True,
            ),
            ("只构思一个新架构，不要联网", False),
        ):
            self.assertEqual(
                SPARK in self.cli("plan", "--question", text, "--json"), active
            )

    def test_separate_arms_and_historical_controls(self):
        (self.project / "q").write_text("Does the gap persist?")
        src = self.project / "research-wiki/archived.md"
        src.write_text("Pre-cutoff observation only.")
        self.spark(
            "prepare",
            "--problem-file",
            "q",
            "--source",
            "research-wiki/archived.md",
            "--as-of",
            "2024-06-30",
            "--angle",
            "theory",
            "--angle",
            "other=Different lens",
        )
        self.assertEqual(
            [i["status"] for i in json.loads(self.spark("status"))], ["prepared"] * 2
        )
        arm = self.folder / "theory"
        shared = (arm / "brief.md").read_text()
        self.assertIn("2024-06-30", shared)
        self.assertIn(src.read_text(), shared)
        self.assertNotIn("Different lens", shared)
        self.assertNotIn(src.read_text(), (arm / "query.txt").read_text())
        for name in ("baseline", "objects"):
            self.assertTrue((arm / f"{name}.md").read_text().endswith(shared))
        self.spark("prepare", "--problem", "Other", fail=True)
        src.write_text("Later evidence")
        self.assertIn("changed", self.spark("status", fail=True))

    def test_native_navigation(self):
        self.spark(
            "prepare",
            "--problem",
            "How can a recurrent update preserve correct answers?",
            "--as-of",
            "2025-01-01",
        )
        ids = set()
        for angle in ("architecture", "learning"):
            # Exercise the upstream navigator up to its first retrieval instruction.
            log = self.spark("start", angle)
            self.assertIn("quality_init", log)
            self.assertIn("phase0", self.spark("next", angle))
            run = self.folder / angle / "native"
            self.assertFalse((run / "phase0").exists())
            contract = json.loads((run / "run_contract.json").read_text())
            self.assertEqual(contract["as_of"], "2025-01-01")
            self.assertEqual(
                json.loads((run / "context/cross_run.json").read_text())["entries"], []
            )
            ids.add(contract["run_id"])
        self.assertEqual(len(ids), 2)
        self.spark("start", "architecture", fail=True)
        statuses = [r["status"] for r in json.loads(self.spark("status"))]
        self.assertEqual(statuses, ["prepared", "initialized", "initialized"])
        run = self.folder / "architecture/native"
        (run / "context/user_query.txt").write_text("Unrelated question")
        self.spark("next", "architecture", fail=True)
        self.assertIn("incomplete_or_changed", self.spark("synthesize"))

    def test_generation_is_not_publication(self):
        self.spark("prepare", "--problem", "Q", "--angle", "theory")
        arm = self.folder / "theory"
        run = arm / "native"

        def write(name, data):
            path = run / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data if isinstance(data, str) else json.dumps(data))
            return sha256(path.read_bytes()).hexdigest()

        query = (arm / "query.txt").read_text()
        write("context/user_query.txt", query)
        inputs = {
            "run_contract.json": write(
                "run_contract.json",
                dict(run_id="example", depth="idea", contract_version=2),
            ),
            "phase0/user_query.txt": write("phase0/user_query.txt", query),
            "context/cross_run.json": write("context/cross_run.json", dict(entries=[])),
        }
        for name in (
            "phase1/phase1_output.json",
            "phase0/lit_table.md",
            "phase2_generate/closest_abstracts.json",
        ):
            inputs[str(run / name)] = write(name, {})
        outputs = {
            name: write(name, {})
            for name in (
                "phase2_select/phase2_select_output.json",
                "phase2_generate/phase2_generate_output.json",
            )
        }
        write(
            ".quality/generation/receipt.json",
            dict(
                contract_version=2,
                request_id="r",
                inputs_sha256=inputs,
                outputs_sha256=outputs,
            ),
        )
        self.assertEqual(json.loads(self.spark("status"))[0]["status"], "generated")
        self.assertNotIn("proposal_only", self.spark("synthesize"))
        write("phase4/idea.detail.en.md", "A card alone is insufficient.")
        self.assertIn("incomplete_or_changed", self.spark("status"))
        write("phase4/work/failed_card.json", dict(reason="fixture"))
        self.assertIn("failed_validation", self.spark("status"))
        self.cli("evidence", "spark", self.project, "spark/one/theory/native")
        record = json.loads(
            next((self.project / "research-wiki/forge").glob("*.json")).read_text()
        )
        self.assertEqual((record["round"], record["angle"]), ("one", "theory"))
        write("phase2_generate/phase2_generate_output.json", dict(changed=True))
        self.assertIn("incomplete_or_changed", self.spark("status"))
        self.assertIn("changed", self.cli("evidence", "list", self.project))
        self.cli(
            "evidence", "spark", self.project, "spark/one/theory/native", fail=True
        )

    def test_paths_and_invalid_input(self):
        outside = self.root / "private"
        outside.write_text("Private")
        (self.project / "link").symlink_to(outside)
        for invalid in (
            ("--source", "link"),
            ("--angle", "../unsafe=Hi"),
            ("--as-of", "2025-02-29"),
            ("--angle", "theory", "--angle", "theory"),
        ):
            self.spark("prepare", "--problem", "Question", *invalid, fail=True)
        self.assertFalse(self.folder.exists())
        self.spark("prepare", "--problem", "Question")
        (self.folder / "theory/brief.md").write_text("Another problem")
        self.spark("start", "theory", fail=True)
        self.assertFalse((self.folder / "theory/native").exists())
        self.assertIn("incomplete_or_changed", self.spark("status"))
