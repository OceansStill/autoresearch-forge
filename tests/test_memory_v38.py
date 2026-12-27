"""Regression projects with disposable mock observations, reviews and study curves."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge
from forge_evidence import LEDGER


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        self.cli("init", self.root, "--question", "Design a new architecture")

    def cli(self, *args):
        out = StringIO()
        with (
            patch.object(sys, "argv", ["forge.py", *map(str, args)]),
            redirect_stdout(out),
        ):
            forge.main()
        return out.getvalue()

    def learn(self, name, after, *args, claim="C1", scope="fixed validation"):
        return self.cli(
            "evidence",
            "learn",
            self.root,
            "--source",
            name,
            "--scope",
            scope,
            "--claim-id",
            claim,
            "--before",
            "Matched gain",
            "--after",
            after,
            *args,
        ).split()[0]

    def note(self, name, after, *args, **kwargs):
        (self.root / name).write_text("Private data " + name)
        return self.learn(name, after, *args, **kwargs)

    def misses(self, prefix=""):
        return [
            self.note(
                prefix + fix,
                "Check " + fix,
                "--reason",
                "failed-prediction",
                "--premise",
                "Selective updates matter",
                "--fix",
                fix,
            )
            for fix in ("gate", "clip")
        ]

    def more(self):
        for i in range(3):
            self.note(f"other{i}", "Other", claim=f"Other{i}")

    def review(self):
        contract = self.root / "docs/research_contract.md"
        contract.parent.mkdir(exist_ok=True)
        if not contract.exists():
            contract.write_text("Private contract")
        files = {
            name: sha256((self.root / name).read_bytes()).hexdigest()
            for name in ("gate", "clip")
        }
        (self.root / "EXPERIMENT_AUDIT.json").write_text(
            json.dumps(
                dict(
                    integrity_status="fail",
                    acceptance_status="provisional",
                    reviewer_family="A",
                    executor_family="B",
                    audited_input_hashes=files,
                    claims=[dict(id="C1", impact="unsupported")],
                )
            )
        )
        return self.cli("evidence", "review", self.root).split()[0]

    def view(self, stage="decision", *args):
        data = json.loads(self.cli("step", self.root, stage, "--json", *args))
        return data["evidence_context"], [
            q for q in data.get("next_questions", []) if q["claim_id"] == "C1"
        ]

    def prepare(self, key, name):
        self.cli(
            "spark",
            "prepare",
            self.root,
            name,
            "--lesson",
            key,
            "--problem",
            "Does selectivity help?",
            "--angle",
            "theory",
        )
        return self.root / "spark" / name

    def export(self, key):
        folder = self.root / "store"
        self.cli("evidence", "export", self.root, key, "--memory-dir", folder)
        return (
            (folder / "experiment-memory.md").read_text().split("## Forge lesson")[-1]
        )

    def blocked(self, key):
        with self.assertRaisesRegex(ValueError, "Select a current"):
            self.export(key)
        with self.assertRaises(ValueError):
            self.prepare(key, "blocked")

    def test_late_review_binds_descendants_and_prepared_round(self):
        first, second = self.misses()
        self.assertEqual(self.view()[1][0]["direction"], "pivot")
        child = self.learn(LEDGER / (first + ".json"), "Check shape", claim="C2")
        last = self.learn(LEDGER / (child + ".json"), "Check scale", claim="C3")
        self.prepare(last, "before")
        review = self.review()
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("spark", "status", self.root, "before")
        folder = self.prepare(last, "after")
        for text in (self.export(last), (folder / "shared.md").read_text()):
            self.assertIn(review, text)
            self.assertIn("C1 unsupported", text)
            self.assertNotIn("Private", text)
        self.assertIn(
            "docs/research_contract.md",
            json.loads((folder / "round.json").read_text())["sources"],
        )
        self.more()
        contract = self.root / "docs/research_contract.md"
        contract.write_text("Edited")
        for key in (first, second, child, last):
            self.blocked(key)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("spark", "status", self.root, "after")
        self.review()
        text, moves = self.view()
        self.assertFalse(moves)
        self.assertIn("Changed evidence", text)
        self.assertIn(review, text)
        self.assertNotIn("attack-premise", text)
        self.blocked(first)
        fresh = self.learn("gate", "Review the audit")
        self.assertIn("C1 unsupported", self.export(fresh))
        contract.write_text("Private contract")
        self.assertIn("C1 unsupported", self.export(last))

    def test_same_content_is_a_provenance_check_only(self):
        self.misses()
        self.review()
        for fix in ("gate", "clip"):
            (self.root / ("copy-" + fix)).write_bytes((self.root / fix).read_bytes())
            key = self.learn(
                "copy-" + fix,
                "Check " + fix,
                "--reason",
                "failed-prediction",
                "--premise",
                "Selective updates matter",
                "--fix",
                fix,
            )
            exported = self.export(key)
            self.assertIn("source_check", exported)
            self.assertNotIn("C1 unsupported", exported)
            self.assertNotIn("copy-", exported)
        text, moves = self.view()
        self.assertNotIn("attack-premise", text)
        self.assertEqual({q["direction"] for q in moves}, {"reconcile"})
        other = self.note("elsewhere", "Read the report")
        self.assertNotIn("source_check", self.export(other))

    def test_stale_contradiction_survives_truncation_until_explicit_resolution(self):
        first, second = self.misses()
        child = self.learn(LEDGER / (first + ".json"), "Check shape", claim="C2")
        objection = self.note(
            "objection", "Inspect rescoring", "--relation", "contradict"
        )
        folder = self.prepare(child, "with-objection")
        self.assertIn(objection, (folder / "shared.md").read_text())
        self.assertIn(
            "objection", json.loads((folder / "round.json").read_text())["sources"]
        )
        self.more()
        (self.root / "objection").write_text("Edited")
        text, moves = self.view()
        self.assertIn("Changed evidence", text)
        self.assertIn("conflict", text)
        self.assertIn(objection, text)
        self.assertNotIn("Inspect rescoring", text)
        self.assertNotIn("attack-premise", text)
        self.assertEqual({q["direction"] for q in moves}, {"reconcile"})
        for key in (first, second, child):
            self.blocked(key)
        separate = self.note("large", "Use another split", scope="other split")
        self.assertNotIn("conflict", self.export(separate))
        corrected = self.note("fix", "Corrected result", "--relation", "correct")
        self.assertIn(objection, self.export(corrected))
        self.assertNotIn("conflict", self.export(corrected))
        self.blocked(first)

    def test_compare_old_revisions_without_merging_scope_or_copy(self):
        first = self.note("one", "Match scale")
        self.note("other", "Vary window", scope="other")
        (self.root / "copy").write_bytes((self.root / "one").read_bytes())
        self.learn("copy", "Use a copy")
        self.assertTrue(all(len(m["lessons"]) == 1 for m in self.view()[1]))
        (self.root / "copy").unlink()
        second = self.note("two", "Match direction")
        self.note("fixture", "Artificial", "--synthetic")
        self.more()
        for stage in ("directions", "decision"):
            (move,) = self.view(stage)[1]
            self.assertEqual(move["direction"], "deepen")
            self.assertEqual(move["lessons"], [first, second])
            for phrase in (
                "Match scale",
                "Match direction",
                "researcher notes",
                "different outcomes",
            ):
                self.assertIn(phrase, move["question"])
        self.assertNotIn("attack-premise", self.view()[0])
        self.assertFalse(self.view("design")[1])
        (self.root / "one").write_text("Edited")
        self.assertFalse(self.view()[1])

    def study(self, name, domain):
        variants = dict(baseline="base", control="small", candidate=name)
        rows = [
            dict(step=i, order=str(i), compute=i, exposure=i, value=1) for i in [1, 2]
        ]
        trials = [
            dict(seed=s, tune=0, variant=v, curve=rows)
            for s in [1, 2]
            for v in variants
        ]
        data = dict(
            kind="architecture",
            source_revision="v1",
            synthetic=False,
            status="complete",
            variants=variants,
            study_id=name,
            splits=dict(train="train", validation=domain, holdout="test"),
            metric="loss",
            direction="min",
            compute_tolerance=0,
            tuning=[{}],
            trials=trials,
            learning_window=[1, 2],
            horizons=[1, 2],
            exposure_unit="tokens",
            compute_unit="FLOP",
            window_coverage={"status": "covered"},
        )
        (self.root / (name + ".json")).write_text(json.dumps(data))
        return self.learn(name + ".json", "Check " + name)

    def test_different_measurements_require_reconciliation(self):
        a = self.study("first", "news")
        b = self.study("second", "code")
        (move,) = self.view()[1]
        self.assertEqual(move["lessons"], [a, b])
        self.assertEqual(move["direction"], "reconcile")
        self.assertEqual(move["differing_conditions"], ["splits"])
        self.assertIn("splits", move["question"])
        c = self.study("third", "code")
        (move,) = [q for q in self.view()[1] if len(q["lessons"]) == 2]
        self.assertEqual(move["lessons"], [b, c])
        self.assertEqual(move["direction"], "deepen")
        self.assertIn("validation loss", move["question"])
