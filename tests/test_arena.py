"""Exercise local handoffs without calling a model, campaign or network service."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import forge
import forge_arena
from forge_plan import compose


class ArenaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.round = self.root / "arena" / "one"
        self.question = self.root / "question.md"
        self.question.write_text("A private question")
        self.plan = self.root / "forge-plan.json"
        skills = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )
        plan = compose(skills, "A private question")
        plan["question_sha256"] = sha256(self.question.read_bytes()).hexdigest()
        self.plan.write_text(json.dumps(plan))
        self.parser = argparse.ArgumentParser()
        forge_arena.register(self.parser.add_subparsers())

    def cli(self, action, *extra):
        out = io.StringIO()
        args = self.parser.parse_args(["arena", action, str(self.root), "one", *extra])
        with redirect_stdout(out):
            args.handler(args)
        self.assertNotIn("private question", out.getvalue())
        return out.getvalue()

    def answers(self, values=("draft one", "draft two", "draft three")):
        for number, value in enumerate(values, 1):
            (self.round / str(number) / "answer.md").write_text(value)

    def test_local_independent_packets_and_blind_decision(self):
        (self.root / "data.md").write_text("Shared observation")
        self.cli("prepare", "--source", "data.md")
        roles = list(forge_arena.ANGLES.values())
        for i in ("1", "2", "3"):
            packet = (self.round / i / "brief.md").read_text()
            self.assertIn("Shared observation", packet)
            self.assertEqual(sum(text in packet for text in roles), 1)
            for field in (
                "Core operation",
                "Assumption",
                "Prediction",
                "strongest simple control",
                "Learning horizon",
                "Evidence",
            ):
                self.assertIn(field, packet)
            self.assertNotIn("draft", packet)
        with self.assertRaisesRegex(ValueError, "preserve"):
            self.cli("prepare")
        self.answers()
        self.cli("compare")
        review = (self.round / "review.md").read_text()
        self.assertIn("alternative explanations", review)
        self.assertIn("Join equivalent labels", review)
        for role in roles:
            self.assertNotIn(role, review)
        for text in ("draft one", "draft two", "draft three", "Shared observation"):
            self.assertEqual(review.count(text), 1)
        with self.assertRaisesRegex(ValueError, "Already compared"):
            self.cli("compare")
        verdict = json.loads(
            self.cli("reveal", "--choice", "none", "--reason", "Unsupported claims")
        )
        self.assertEqual(verdict["outcome"], "none")
        self.assertIsNone(verdict["mechanism_groups"])
        self.assertIsNone(verdict["distinct_mechanisms"])
        self.assertEqual(set(verdict["mapping"].values()), set(forge_arena.ANGLES))
        with self.assertRaises(FileExistsError):
            self.cli("reveal", "--choice", "B", "--reason", "Change")

    def test_ablations_keep_repeated_answers(self):
        self.cli("prepare", "--mode", "ablation")
        meta = json.loads((self.round / "round.json").read_text())
        variants = {
            k: (self.round / str(i) / "brief.md").read_text()
            for i, k in enumerate(meta["order"], 1)
        }
        self.assertTrue(variants["full"].startswith(variants["domain"]))
        self.assertTrue(variants["domain"].startswith(variants["minimal"]))
        self.assertGreater(len(variants["full"]), len(variants["domain"]))
        self.assertGreater(len(variants["domain"]), len(variants["minimal"]))
        self.assertNotIn(forge_arena.IDEA_FORMAT, variants["full"])
        self.answers(("Same",) * 3)
        self.cli("compare")
        self.assertIn("prompt variants", (self.round / "review.md").read_text())
        with self.assertRaisesRegex(ValueError, "Identical"):
            self.cli("reveal", "--choice", "A", "--reason", "Guess")
        record = json.loads(
            self.cli("reveal", "--choice", "tie", "--reason", "Equivalent")
        )
        self.assertEqual(set(record["mapping"].values()), set(variants))
        self.assertEqual(record["outcome"], "tie")
        self.assertEqual(record["distinct_answers"], 1)
        self.assertIsNone(record["distinct_mechanisms"])

    def test_convergent_drafts_are_retained(self):
        self.cli("prepare")
        self.answers(("one", "two", " TWO  "))
        self.cli("compare")
        self.assertIn("convergence", (self.round / "review.md").read_text())
        record = json.loads(
            self.cli("reveal", "--choice", "tie", "--reason", "Overlap")
        )
        self.assertEqual(record["distinct_answers"], 2)
        self.assertIsNone(record["distinct_mechanisms"])

    def test_reviewer_can_pick_one_statement_of_a_shared_mechanism(self):
        self.cli("prepare")
        self.answers(("将输入加倍", "把输入乘以二", "输出等于输入的两倍"))
        self.cli("compare")
        review = (self.round / "review.md").read_text()
        record = json.loads(
            self.cli(
                "reveal",
                "--choice",
                "B",
                "--reason",
                "All compute 2x. B is clearest.",
                "--mechanisms",
                "A+B+C",
            )
        )
        self.assertEqual(record["distinct_answers"], 3)
        self.assertEqual(record["distinct_mechanisms"], 1)
        self.assertEqual(record["mechanism_source"], "reviewer")
        self.assertEqual(record["mechanism_groups"], [["A", "B", "C"]])
        self.assertEqual(record["outcome"], record["mapping"]["B"])
        for label, path in record["answers"].items():
            body = (self.round / path).read_text()
            self.assertIn(f"## Answer {label}\n\n{body}", review)

    def test_groups_must_partition_the_blind_labels(self):
        self.cli("prepare")
        self.answers()
        self.cli("compare")
        reveal = ("reveal", "--choice", "tie", "--reason", "Paired", "--mechanisms")
        for groups in ("A+B", "A+B,B+C", "A+B,D", "AB,C", "A+,B,C", ""):
            with self.subTest(groups=groups):
                with self.assertRaisesRegex(ValueError, "exactly once"):
                    self.cli(*reveal, groups)
                self.assertFalse((self.round / "verdict.json").exists())
        record = json.loads(self.cli(*reveal, "C, B+A"))
        self.assertEqual(record["mechanism_groups"], [["A", "B"], ["C"]])
        self.assertEqual(record["distinct_mechanisms"], 2)

    def test_blind_review_of_existing_outputs(self):
        shared = self.root / "shared.md"
        shared.write_text("Shared early observation")
        entries = {
            "private-forge": "One answer",
            "private-native": "Second answer",
            "private-other": "Withheld due to missing data",
        }
        options = ["--mode", "external", "--stage", "decision", "--source", shared.name]
        for name, body in entries.items():
            (self.root / f"{name}.md").write_text(body)
            options.extend(["--answer", f"{name}={name}.md"])
        self.cli("prepare", *options)
        self.assertFalse(list(self.round.rglob("brief.md")))
        meta = json.loads((self.round / "round.json").read_text())
        self.assertEqual(meta["submissions"], {k: f"{k}.md" for k in entries})
        source = self.root / "private-native.md"
        source.write_text("Revised")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("compare")
        source.write_text(entries["private-native"])
        self.cli("compare")
        review = (self.round / "review.md").read_text()
        self.assertIn("existing submissions", review)
        self.assertEqual(review.count("Shared early observation"), 1)
        self.assertEqual(review.count("A private question"), 1)
        for name, body in entries.items():
            self.assertNotIn(name, review)
            self.assertEqual(review.count(body), 1)
        reveal = ("reveal", "--choice", "A", "--reason", "Most precise")
        shared.write_text("Later evidence")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli(*reveal)
        shared.write_text("Shared early observation")
        record = json.loads(self.cli(*reveal))
        self.assertEqual(record["mode"], "external")
        self.assertEqual(record["stage"], "decision")
        self.assertEqual(set(record["mapping"].values()), set(entries))
        self.assertIn(f"## Answer A\n\n{entries[record['outcome']]}", review)

    def test_external_requires_three_separate_local_answers(self):
        for name, body in (("x", "x"), ("y", "y"), ("blank", "   ")):
            (self.root / name).write_text(body)
        (self.root / "linked").symlink_to(self.root / "x")
        with self.assertRaisesRegex(ValueError, "requires --mode external"):
            self.cli("prepare", "--answer", "one=x")
        args = (
            "prepare",
            "--mode",
            "external",
            "--answer",
            "one=x",
            "--answer",
            "two=y",
        )
        with self.assertRaisesRegex(ValueError, "three"):
            self.cli(*args)
        for item in (
            "one=z",
            "none=z",
            "three=./x",
            "three=question.md",
            "three=../x",
            "three=linked",
            "three=blank",
            "invalid",
        ):
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    self.cli(*args, "--answer", item)
                self.assertFalse(self.round.exists())

    def test_reject_changed_material_and_empty_ideas(self):
        self.cli("prepare")
        self.answers(("1", "2", " "))
        with self.assertRaisesRegex(ValueError, "nonempty"):
            self.cli("compare")
        self.answers()
        self.question.write_text("Changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("compare")
        self.question.write_text("A private question")
        self.cli("compare")
        (self.round / "2" / "answer.md").write_text("another")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("reveal", "--choice", "B", "--reason", "Best")

    def test_no_linked_answers_or_parent_traversal(self):
        with self.assertRaises(ValueError):
            self.cli("prepare", "--source", "../question.md")
        self.cli("prepare")
        (self.round / "1" / "answer.md").symlink_to(self.question)
        with self.assertRaisesRegex(ValueError, "unlinked"):
            self.cli("compare")
