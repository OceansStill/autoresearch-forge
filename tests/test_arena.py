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
            self.assertNotIn("draft", packet)
        with self.assertRaisesRegex(ValueError, "preserve"):
            self.cli("prepare")
        self.answers()
        self.cli("compare")
        review = (self.round / "review.md").read_text()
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
        self.answers(("Same",) * 3)
        self.cli("compare")
        with self.assertRaisesRegex(ValueError, "Identical"):
            self.cli("reveal", "--choice", "A", "--reason", "Guess")
        record = json.loads(
            self.cli("reveal", "--choice", "tie", "--reason", "Equivalent")
        )
        self.assertEqual(set(record["mapping"].values()), set(variants))
        self.assertEqual(record["outcome"], "tie")
        self.assertEqual(record["distinct_answers"], 1)

    def test_convergent_drafts_are_retained(self):
        self.cli("prepare")
        self.answers(("one", "two", " two  "))
        self.cli("compare")
        self.assertIn("convergence", (self.round / "review.md").read_text())
        record = json.loads(
            self.cli("reveal", "--choice", "tie", "--reason", "Overlap")
        )
        self.assertEqual(record["distinct_answers"], 2)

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
