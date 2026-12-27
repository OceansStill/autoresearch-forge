"""Offline CLI regressions. All measurements, reviews and local stores are temporary."""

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
from forge_evidence import LEDGER, _digest


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        self.memory = self.root / "scratch-memory"
        self.cli("init", self.root, "--question", "Design a new architecture")

    def cli(self, *args):
        out = StringIO()
        with (
            patch.object(sys, "argv", ["forge.py", *map(str, args)]),
            redirect_stdout(out),
        ):
            forge.main()
        return out.getvalue()

    def write(self, name, obj):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(obj if isinstance(obj, str) else json.dumps(obj))
        return path

    def entry(self, key):
        return json.loads((self.root / LEDGER / (key + ".json")).read_text())

    def learn(self, name, *args, scope="Fixed data", after="Try Z"):
        return self.cli(
            "evidence",
            "learn",
            self.root,
            "--scope",
            scope,
            "--source",
            name,
            "--before",
            "Predict Y",
            "--after",
            after,
            *args,
        ).split()[0]

    def decision(self):
        return json.loads(self.cli("step", self.root, "decision", "--json"))[
            "evidence_context"
        ]

    def export(self, key):
        self.cli("evidence", "export", self.root, key, "--memory-dir", self.memory)
        return (self.memory / "experiment-memory.md").read_text()

    def prepare(self, key, name="next"):
        self.cli(
            "spark",
            "prepare",
            self.root,
            name,
            "--problem",
            "Does Y hold?",
            "--lesson",
            key,
            "--angle",
            "theory",
        )
        return self.root / "spark" / name

    def blocked(self, key):
        with self.assertRaises(ValueError):
            self.prepare(key, "blocked")
        with self.assertRaises(ValueError):
            self.export(key)
        self.assertFalse((self.root / "spark/blocked").exists())

    def test_paired_arena_fixture_is_local_even_without_explicit_conditions(self):
        arms = {}
        args = []
        for arm in ("native", "ordinary"):
            self.write(f"{arm}.md", f"answer {arm}")
            self.write(f"{arm}.log", f"trace {arm}")
            arms[arm] = dict(
                status="submitted", trace=f"{arm}.log", usage="0", coverage="none"
            )
            args.extend(["--answer", f"{arm}={arm}.md"])
        self.write(
            "runs.json",
            dict(
                kind="fixture",
                model="none",
                effort="none",
                budget="none",
                reviewer="none",
                tools="none",
                arms=arms,
                as_of="2024-01-01",
            ),
        )
        self.cli(
            "arena",
            "prepare",
            self.root,
            "pair",
            "--mode",
            "paired",
            "--stage",
            "proposal",
            "--conditions",
            "runs.json",
            *args,
        )
        self.cli("arena", "compare", self.root, "pair")
        pair = self.root / "arena/pair"
        form = json.loads((pair / "assessment.json").read_text())
        packet = (pair / "review.md").read_text()
        quotes = {
            k: packet.split(f"## Answer {k}\n\n")[1].splitlines()[0] for k in "AB"
        }
        form.update(mechanisms="unknown", group_reason="Insufficient data")
        for item in form["criteria"].values():
            item.update(choice="none", reason="No comparison", quotes=quotes)
        self.write(pair / "assessment.json", form)
        self.cli(
            "arena", "reveal", self.root, "pair", "--assessment", "assessment.json"
        )
        self.write("summary.json", self.cli("arena", "report", pair))
        for name in (
            "summary.json",
            "runs.json",
            "arena/pair/verdict.json",
            "arena/pair/review.md",
        ):
            key = self.learn(name)
            self.assertIn("synthetic", self.entry(key)["limits"])
            self.blocked(key)
        self.assertFalse(self.memory.exists())
        self.write("runs.json", dict(kind="prospective"))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.learn("arena/pair/verdict.json")

    def test_legacy_summary_is_reclassified_without_rewriting_it(self):
        self.write(
            "mix.json",
            dict(
                groups=[
                    dict(conditions=dict(kind=kind)) for kind in ("replay", "fixture")
                ]
            ),
        )
        old = self.entry(self.learn("mix.json"))
        for field in ("parents", "audits"):
            old.pop(field)
        old.update(source_types={"mix.json": "researcher_note"}, limits=[])
        key = _digest(old)[:16]
        path = self.write(LEDGER / (key + ".json"), old)
        content = path.read_bytes()
        self.blocked(key)
        child = self.learn(path)
        self.blocked(child)
        self.assertEqual(path.read_bytes(), content)

    def test_derived_receipts_bind_the_entire_chain(self):
        original = self.write("raw.md", "Private measurement")
        first = self.learn("raw.md", "--reason", "undertrained")
        child = self.learn(LEDGER / (first + ".json"))
        last = self.learn(LEDGER / (child + ".json"))
        self.assertIn("raw.md", self.entry(last)["files"])
        self.assertIn("undertrained", self.entry(last)["limits"])
        shared = (self.prepare(last) / "shared.md").read_text()
        self.assertIn(child, shared)
        self.assertNotIn("Private measurement", shared)
        original.write_text("New measurement")
        self.assertEqual(self.cli("evidence", "list", self.root).count("changed"), 3)
        self.blocked(last)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("spark", "status", self.root, "next")
        with self.assertRaisesRegex(ValueError, "current parent"):
            self.learn(LEDGER / (first + ".json"))

    def test_audit_judgments_survive_all_handoffs_without_raw_claims(self):
        raw = self.write("observation.md", "Private observation")
        self.write("docs/research_contract.md", "Private contract")
        self.write(
            "EXPERIMENT_AUDIT.json",
            dict(
                integrity_status="fail",
                acceptance_status="provisional",
                reviewer_family="A",
                executor_family="A",
                audited_input_hashes={
                    "observation.md": sha256(raw.read_bytes()).hexdigest()
                },
                claims=[dict(id="C1", impact="unsupported", text="Private claim")],
            ),
        )
        direct = self.learn("EXPERIMENT_AUDIT.json")
        review = self.cli("evidence", "review", self.root).split()[0]
        linked = self.learn("observation.md")
        child = self.learn(LEDGER / (linked + ".json"))
        self.write("unrelated.md", "Other data")
        self.assertNotIn(
            "audit_limited", self.entry(self.learn("unrelated.md"))["limits"]
        )
        for key in (direct, linked, child, self.learn(LEDGER / (review + ".json"))):
            self.assertIn("audit_limited", self.entry(key)["limits"])
            folder = self.prepare(key, key)
            for text in (
                (folder / "shared.md").read_text(),
                (folder / "theory/brief.md").read_text(),
                self.export(key).split(f"## Forge lesson {key}")[1],
            ):
                for token in (
                    "integrity=fail",
                    "acceptance=provisional",
                    "C1 unsupported",
                    "families=same",
                ):
                    self.assertIn(token, text)
                for token in ("Private", "EXPERIMENT_AUDIT.json", "observation.md"):
                    self.assertNotIn(token, text)
        raw.write_text("Corrected")
        self.blocked(child)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.learn("EXPERIMENT_AUDIT.json")

    def test_later_review_changes_the_next_export_and_invalidates_the_round(self):
        note = self.write("measured.md", "Measurement")
        key = self.learn("measured.md")
        old = self.export(key)
        self.prepare(key)
        self.write("docs/research_contract.md", "C1")
        self.write(
            "EXPERIMENT_AUDIT.json",
            dict(
                integrity_status="warn",
                audited_input_hashes={
                    "measured.md": sha256(note.read_bytes()).hexdigest()
                },
                claims=[dict(id="C1", impact="unsupported")],
            ),
        )
        self.cli("evidence", "review", self.root)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("spark", "status", self.root, "next")
        revised = self.export(key)
        self.assertTrue(revised.startswith(old))
        self.assertIn("C1 unsupported", revised)
        self.assertEqual(revised, self.export(key))

    def test_a_review_cannot_turn_a_fixture_into_a_research_note(self):
        note = self.write("runs.json", dict(kind="fixture"))
        self.write("docs/research_contract.md", "C1")
        self.write(
            "EXPERIMENT_AUDIT.json",
            dict(
                integrity_status="pass",
                audited_input_hashes={
                    "runs.json": sha256(note.read_bytes()).hexdigest()
                },
            ),
        )
        self.blocked(self.learn("EXPERIMENT_AUDIT.json"))
        review = self.cli("evidence", "review", self.root).split()[0]
        self.blocked(self.learn(LEDGER / (review + ".json")))

    def misses(self):
        result = []
        for fix in ("first", "second"):
            self.write(fix, f"Missed Y with {fix}")
            result.append(
                self.learn(
                    fix,
                    "--claim-id",
                    "C1",
                    "--reason",
                    "failed-prediction",
                    "--premise",
                    "X",
                    "--fix",
                    fix,
                )
            )
        self.assertIn("attack-premise", self.decision())
        return result

    def more_notes(self):
        for i in range(3):
            self.write(f"more-{i}", f"Unrelated {i}")
            self.learn(f"more-{i}")

    def test_updates_stay_with_the_advisory_beyond_the_last_three_notes(self):
        first, second = self.misses()
        self.write("detail", "New detail")
        update = self.learn("detail", "--claim-id", "C1", after="Check scoring")
        self.assertEqual(self.entry(update)["targets"], [first, second])
        self.more_notes()
        text = self.decision()
        for token in ("Check scoring", "attack-premise", update):
            self.assertIn(token, text)
        self.write("other", "Opposing evidence")
        other = self.learn(
            "other", "--claim-id", "C1", "--relation", "contradict", after="Y observed"
        )
        self.more_notes()
        text = self.decision()
        self.assertIn("Y observed", text)
        self.assertNotIn("attack-premise", text)
        self.assertIn("conflict", self.export(first))
        folder = self.prepare(second)
        self.assertIn(other, (folder / "shared.md").read_text())
        self.assertIn(
            "other", json.loads((folder / "round.json").read_text())["sources"]
        )

    def test_corrections_retire_only_scoped_receipts_and_their_descendants(self):
        first, second = self.misses()
        self.write("fix", "Scoring error")
        child = self.learn(LEDGER / (first + ".json"))
        args = ("--claim-id", "C1", "--relation", "correct")
        with self.assertRaisesRegex(ValueError, "scope"):
            self.learn("fix", *args, scope="Another test")
        with self.assertRaisesRegex(ValueError, "fixture"):
            self.learn("fix", *args, "--synthetic")
        other = self.learn("fix", "--claim-id", "C1", scope="Another test")
        correction = self.learn("fix", *args, after="Y corrected")
        self.more_notes()
        self.assertNotIn("attack-premise", self.decision())
        self.assertIn("Y corrected", self.decision())
        listing = self.cli("evidence", "list", self.root)
        self.assertIn(f"{other} learn observation current", listing)
        self.assertIn(f"{child} learn observation changed", listing)
        for key in (first, second):
            self.assertIn(f"{key} learn failed-prediction superseded", listing)
            self.blocked(key)
        self.blocked(child)
        self.write("replacement", "A new analysis")
        new = self.learn("replacement", "--claim-id", "C1", "--relation", "supersede")
        self.assertEqual(self.entry(new)["targets"], [correction])
        self.blocked(correction)
        self.assertIn(correction, self.export(new))

    def test_implementation_mismatch_rejects_study_receipt(self):
        receipt = dict(study_id="example", status="finished", synthetic=False)
        report = dict(
            study_id="example",
            status="complete",
            synthetic=False,
            implementation_sha256="a" * 64,
            trials=[dict(receipt=receipt)],
        )
        for value in (None, "b" * 64):
            if value:
                receipt["implementation_sha256"] = value
            self.write("report.json", report)
            with self.assertRaisesRegex(ValueError, "receipt"):
                self.learn("report.json")
        receipt["implementation_sha256"] = "a" * 64
        self.write("report.json", report)
        self.learn("report.json")
