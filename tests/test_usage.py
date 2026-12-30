"""Exercise explicit local cases, without rewriting any historical records."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge
from forge_lineage import SNAPSHOT
from forge_memory import save, stamp
from forge_team_shared import FILE, read
from forge_usage_report import _followups


class UsageTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        env = patch.dict(os.environ, FORGE_WORKSPACE=str(self.root), CODEX_THREAD_ID="")
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("FORGE_MEMORY_CATALOG", None)
        question = self.file("project/question.md", "How do controls affect estimates?")
        self.file("project/forge-plan.json", dict(question_sha256=question["sha256"]))
        cards = [
            dict(
                **self.file("wiki/" + k + ".md", "Reference " + k),
                title="Contrast reference " + k,
                id="idea:" + k,
            )
            for k in ("x", "y")
        ]
        (self.root / SNAPSHOT).parent.mkdir(parents=True)
        save(self.root / SNAPSHOT, [], cards=cards)
        self.folder = self.root / ".forge-local/usage"

    def file(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            value if isinstance(value, str) else json.dumps(value), encoding="utf-8"
        )
        return stamp(self.root, path)

    def call(self, *args, text=False):
        with (
            patch.object(
                sys, "argv", ["forge.py", *args, *([] if text else ["--json"])]
            ),
            redirect_stdout(StringIO()) as out,
        ):
            forge.main()
        return out.getvalue() if text else json.loads(out.getvalue())

    def begin(self, name="design", *options):
        return self.call(
            "usage",
            "start",
            name,
            "--project",
            "project",
            "--before",
            "Skip the pilot",
            "--tag",
            "control-gap",
            *options,
        )

    def lookup(self, name="design", *options):
        return self.call(
            "memory", "search", "contrast", "--limit", "1", "--record", name, *options
        )

    def report(self, *options):
        return self.call("usage", "report", *options)["prospective"]

    def test_read_only_until_opt_in_and_exact_result_limit(self):
        self.call("memory", "search", "contrast")
        self.assertIn("Opt-in cases 0", self.call("usage", "report", text=True))
        self.assertIsNone(self.report()["decisions"]["change_rate"])
        self.assertFalse(self.folder.exists())
        with self.assertRaises(ValueError):
            self.lookup()
        self.begin()
        with self.assertRaises(ValueError):
            self.begin()
        with self.assertRaises(ValueError):
            self.call("usage", "decide", "design", "--unchanged", "--reason", "Done")
        shown = self.lookup()
        self.assertEqual(shown["total"], 2)
        self.assertEqual(shown["usage"]["references"], ["idea:x"])
        self.call("memory", "trace", "idea:x", "--record", "design")
        self.call("memory", "search", "no private query stored", "--record", "design")
        data = self.report()
        self.assertEqual(data["lookups"]["calls"], 3)
        self.assertEqual(data["lookups"]["without_eligible_refs"], 1)
        self.assertEqual(data["lookups"]["returns"], 2)
        self.assertEqual(data["references"]["all"]["unclassified"], 1)
        self.assertNotIn("private query", (self.folder / "solo.json").read_text())
        for selection in (
            ["--read", "idea:y"],
            ["--reject", "idea:x", "--read", "idea:x"],
        ):
            with self.assertRaises(ValueError):
                self.call(
                    "usage",
                    "decide",
                    "design",
                    "--reason",
                    "Already checked",
                    *selection,
                )
        self.call(
            "usage",
            "decide",
            "design",
            "--defer",
            "idea:x",
            "--reason",
            "Different protocol",
        )
        with self.assertRaises(ValueError):
            self.lookup()
        self.assertEqual(self.report()["references"]["by_kind"]["idea"]["defer"], 1)

    def test_adoption_requires_a_changed_cited_decision_and_separate_follow_up(self):
        self.begin()
        self.lookup()
        proof = "project/decision.md"
        self.file(proof, "Run a pilot.\nInspect controls.")
        self.file("project/archive.md", "Record a concern")
        decide = (
            "usage",
            "decide",
            "design",
            "--adopt",
            "idea:x",
            "--reason",
            "Improve controls",
        )
        for args in (
            [],
            ["--after", "Missing text", "--evidence", proof],
            ["--after", "Reference x", "--evidence", "wiki/x.md"],
            ["--after", "Skip the pilot", "--evidence", proof],
        ):
            with self.assertRaises(ValueError):
                self.call(*decide, *args)
        self.call(*decide, "--after", "Run a pilot.", "--evidence", proof)
        decision = self.report()["decisions"]
        self.assertEqual(decision["changed"], 1)
        self.assertEqual(decision["awaiting_outcome"], 1)
        follow = ("usage", "outcome", "design")
        with self.assertRaises(ValueError):
            self.call(*follow, "--evidence", proof, "--note", "Run a pilot.")
        self.call(
            *follow,
            "--evidence",
            "project/archive.md",
            "--note",
            "Record a concern",
            "--feedback",
            "useful",
            "--recurrence",
            "yes",
        )
        data = self.report()["outcomes"]
        self.assertEqual(data["manual_feedback"], {"useful": 1})
        self.assertEqual(data["manual_recurrence"], {"yes": 1})
        self.assertEqual((data["linked_cases"], data["study_tags"]), (0, 0))
        self.assertIsNone(data["recurrence"]["changed"]["rate"])
        self.file(proof, "Revised")
        self.assertEqual(self.report()["excluded"]["recheck"], 1)
        self.assertEqual(self.report()["decisions"]["changed"], 0)
        self.call("usage", "retract", "design", "--reason", "Superseded")
        self.assertEqual(self.report()["excluded"], {"retracted": 1, "recheck": 0})
        with self.assertRaises(ValueError):
            self.begin()

    def test_preexisting_reference_is_not_a_separate_decision(self):
        card = dict(
            **self.file("project/reference.md", "Reference x"),
            title="Contrast",
            id="idea:x",
        )
        save(self.root / SNAPSHOT, [], cards=[card])
        self.begin()
        self.lookup()
        with self.assertRaises(ValueError):
            self.call(
                "usage",
                "decide",
                "design",
                "--adopt",
                "idea:x",
                "--reason",
                "Control",
                "--after",
                "Reference x",
                "--evidence",
                "project/reference.md",
            )

    def test_visibility_loss_and_content_drift_suppress_old_references(self):
        self.begin()
        self.lookup()
        hidden = self.root / "wiki/.no-share"
        hidden.touch()
        with self.assertRaises(ValueError):
            self.call("usage", "status", "design")
        report = self.call("usage", "report")
        self.assertNotIn("idea:x", str(report))
        self.assertEqual(report["prospective"]["cases"], 0)
        hidden.unlink()
        self.file("wiki/x.md", "New source")
        self.assertEqual(self.report()["excluded"]["recheck"], 1)

    def test_linked_outcome_requires_the_frozen_plan_and_current_feedback(self):
        state = read(self.root)
        state["members"]["a"] = dict(
            mode="collaborative", projects=["project"], project="project"
        )
        self.file(FILE, state)
        who = ("--as", "a")
        self.begin("design", *who)
        self.lookup("design", *who)
        base = "research_runs/trial/"
        plan = self.file(base + "aris-plan.json", dict(study_id="pilot"))
        decision = (
            "usage",
            *who,
            "decide",
            "design",
            "--unchanged",
            "--reason",
            "Usual protocol",
            "--plan",
            plan["source"],
        )
        stale = self.root / base / "aris-results.json"
        stale.write_text("{}")
        with self.assertRaises(ValueError):
            self.call(*decision)
        stale.unlink()
        self.call(*decision)
        with self.assertRaises(ValueError):
            self.call(
                "usage",
                "outcome",
                "design",
                *who,
                "--evidence",
                "project/result.md",
                "--note",
                "Fixture",
            )
        review = self.file(base + "review.md", "Missed one control")
        self.file(
            base + "aris-impact.json",
            dict(
                evidence="review.md",
                sha256=review["sha256"],
                recurrence={"control-gap": True},
                detected_at={"control-gap": "audit"},
                reminders={"control-gap": "missed"},
            ),
        )
        self.file(base + "EXPERIMENT_AUDIT.json", dict(verdict="PASS"))
        row = dict(
            actor="a",
            scope="collaborative",
            status="completed",
            files={},
            samples={},
            overlap=[],
            model_sha256=None,
            code_sha256=None,
            replicate_of=None,
            plan=plan["source"],
            plan_sha256=plan["sha256"],
            updated="2099-01-01T00:00:00+00:00",
        )
        outcome = ("usage", *who, "outcome", "design", "--run", "trial")
        for status in ("withdrawn", "failed"):
            state["runs"]["trial"] = dict(row, status=status)
            self.file(FILE, state)
            result = self.report(*who)
            self.assertEqual(result["excluded"]["recheck"], 1)
            self.assertEqual(result["decisions"]["awaiting_outcome"], 0)
        for update in (
            dict(imported=True),
            dict(updated="2020-01-01T00:00:00+00:00"),
            dict(plan_sha256="0" * 64),
        ):
            state["runs"]["trial"] = dict(row, **update)
            self.file(FILE, state)
            with self.assertRaises(ValueError):
                self.call(*outcome)
        state["runs"]["trial"] = row
        self.file(FILE, state)
        self.call(*outcome)
        result = self.call("usage", "report", *who)
        values = result["prospective"]["outcomes"]
        self.assertEqual(values["linked_feedback"], {"missed": 1})
        self.assertEqual(values["by_tag"]["control-gap"]["unchanged"]["checked"], 1)
        self.assertEqual(values["recurrence"]["unchanged"]["rate"], 1)
        self.assertEqual(result["memory"]["awaiting_archive"], ["trial"])
        self.assertEqual(result["impact"]["studies"], 1)
        self.assertNotIn("Missed one control", str(result))
        self.file(base + "review.md", "Changed")
        self.assertEqual(self.report(*who)["excluded"]["recheck"], 1)

    def test_repeated_studies_mixed_decisions_and_absent_feedback(self):
        rows = _followups(
            {
                ("study", "claim-scope"): [("changed", True), ("changed", True)],
                ("study", "control-gap"): [("changed", False), ("unchanged", False)],
                ("study2", "control-gap"): [("unchanged", False), ("unchanged", None)],
            }
        )
        self.assertEqual(rows["changed"]["recurrences"], 1)
        self.assertEqual(rows["mixed"]["rate"], 0)
        self.assertIsNone(rows["unchanged"]["rate"])
        self.assertEqual(rows["unchanged"]["unknown"], 1)
