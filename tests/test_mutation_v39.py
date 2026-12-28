"""Exercise skill composition with disposable ledger records, never research results."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import forge_evidence
from forge_mutation import OPERATORS, diagnose, synthesize
from forge_plan import STAGES
from forge_registry import _catalog


class MutationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "research-wiki").mkdir()
        (self.root / "question.md").write_text("PRIVATE question")
        (self.root / "forge-plan.json").write_text('{"workflow":"architecture"}')
        self.parser = argparse.ArgumentParser()
        forge_evidence.register(self.parser.add_subparsers())

    def record(self, action, *args):
        opts = self.parser.parse_args(["evidence", action, str(self.root), *args])
        text = io.StringIO()
        with redirect_stdout(text):
            opts.handler(opts)
        return text.getvalue().split()[0]

    def learn(self, name, *args, body=None, scope="PRIVATE scope"):
        if body is not None or not (self.root / name).exists():
            (self.root / name).write_text(body or "PRIVATE answer " + name)
        return self.record(
            "learn",
            "--source",
            name,
            "--scope",
            scope,
            "--before",
            "PRIVATE premise",
            "--after",
            "PRIVATE instruction",
            *args,
        )

    def missed(self, name, **kwargs):
        return self.learn(
            name,
            "--reason",
            "failed-prediction",
            "--premise",
            "PRIVATE assumption",
            "--fix",
            name,
            **kwargs,
        )

    def test_only_selected_matched_misses_can_share_a_premise(self):
        first = self.missed("one")
        other = self.missed("other", scope="other setting")
        copy = self.missed("copy", body=(self.root / "one").read_text())
        second = self.missed("two")
        for ids in ([first], [first, copy], [first, other]):
            result = diagnose(self.root, ids)
            self.assertEqual(result["ranking"][0], "separate-predictions")
            self.assertNotIn("two", result["files"])
        paired = diagnose(self.root, [first, second])
        self.assertEqual(paired["signal"], "shared-premise")
        self.assertEqual(paired["ranking"][0], "recode-state")
        for key in (first, second):
            self.assertIn(key, paired["rationale"])
        self.assertNotIn("other", paired["files"])

    def test_evidence_drives_ranking_and_distinct_invention_steps(self):
        bodies = set()
        for reason, preferred in (
            ("observation", "construct-mechanism"),
            ("strategy", "transfer-structure"),
            ("inconclusive", "separate-predictions"),
            ("undertrained", "trace-learning"),
        ):
            key = self.learn(reason, "--reason", reason)
            result = diagnose(self.root, [key])
            self.assertEqual(result, diagnose(self.root, [key]))
            self.assertEqual(result["lessons"], [key])
            self.assertEqual(result["ranking"][0], preferred)
            self.assertCountEqual(result["ranking"], OPERATORS)
            self.assertIn(key, result["rationale"])
            self.assertIn(f"research-wiki/forge/{key}.json", result["files"])
            bodies.add(synthesize("construct-mechanism", result, "", 1)["skill"])
        self.assertEqual(len(bodies), 4)
        self.assertIn("remains open", result["rationale"])

    def test_late_reviews_claim_updates_and_edits_apply_to_descendants(self):
        first = self.learn("one", "--claim-id", "C1")
        child = self.learn(f"research-wiki/forge/{first}.json")
        second = self.learn("two", "--claim-id", "C1")
        result = diagnose(self.root, [child])
        self.assertIn(f"research-wiki/forge/{second}.json", result["files"])
        for name in ("one", "two", "question.md"):
            digest = sha256((self.root / name).read_bytes()).hexdigest()
            self.assertEqual(result["files"][name], digest)
        (self.root / "contract").write_text("review")
        (self.root / "audit.json").write_text(
            json.dumps(
                dict(
                    integrity_status="fail",
                    audited_input_hashes={"two": result["files"]["two"]},
                )
            )
        )
        self.record("review", "--contract", "contract", "--audit", "audit.json")
        for key in (first, child, second):
            with self.assertRaisesRegex(ValueError, "audit_limited"):
                diagnose(self.root, [key])
        (self.root / "one").write_text("revised")
        with self.assertRaisesRegex(ValueError, "current"):
            diagnose(self.root, [child])

    def test_stale_conflicted_and_replaced_lessons(self):
        first = self.learn("initial", "--claim-id", "C1")
        self.learn("rival", "--claim-id", "C1", "--relation", "contradict")
        with self.assertRaisesRegex(ValueError, "conflict"):
            diagnose(self.root, [first])
        fresh = self.learn("revision", "--claim-id", "C1", "--relation", "correct")
        with self.assertRaisesRegex(ValueError, "current"):
            diagnose(self.root, [first])
        self.assertIn("revision", diagnose(self.root, [fresh])["files"])
        (self.root / "revision").write_text("changed")
        with self.assertRaisesRegex(ValueError, "current"):
            diagnose(self.root, [fresh])

    def test_no_partial_fallback_for_synthetic_or_unusable_inputs(self):
        good = self.learn("ok")
        fixture = self.learn("mock.md", body="# Synthetic fixture\nno data")
        derived = self.learn(f"research-wiki/forge/{fixture}.json")
        unknown = self.learn("detached.json", body='{"mode":"paired"}')
        declared = self.learn("demo", "--synthetic")
        for keys in (
            [],
            [good, good],
            ["missing"],
            [good, fixture],
            [derived],
            [declared],
            [unknown],
        ):
            with self.assertRaises(ValueError):
                diagnose(self.root, keys)

    def test_recursion_is_bounded_and_never_copies_untrusted_prose(self):
        key = self.learn("PRIVATE-path")
        diag = diagnose(self.root, [key])
        catalog = {name: (kind, caps) for name, kind, caps, _ in _catalog()}
        bodies = set()
        parent = synthesize("transfer-structure", diag, "", 1)["skill"]
        for op in OPERATORS:
            result = synthesize(op, diag, parent + "PRIVATE answer", 2)
            body = result["skill"]
            bodies.add(body)
            self.assertEqual(result, synthesize(op, diag, parent, 2))
            self.assertNotIn(key, json.dumps(result))
            self.assertNotIn("PRIVATE", json.dumps(result))
            self.assertNotIn("---", body)
            self.assertIn("another field", body)
            self.assertIn("prediction", body)
            self.assertIn("control", body)
            self.assertIn("unseen", result["prediction"])
            self.assertTrue(1 <= len(result["skills"]) <= 3)
            for name in result["skills"]:
                kind, tags = catalog[name]
                self.assertEqual(kind, "codex")
                self.assertTrue(set(tags).intersection(STAGES["proposal"]))
        self.assertEqual(len(bodies), len(OPERATORS))
        for gen in range(2, 20):
            child = synthesize("recode-state", diag, parent, gen)["skill"]
            self.assertNotEqual(parent, child)
            self.assertLess(len(child.split()), 200)
            parent = child
        with self.assertRaises(ValueError):
            synthesize("unknown", diag, "", 1)
        with self.assertRaises(ValueError):
            synthesize("trace-learning", diag, "", 0)
