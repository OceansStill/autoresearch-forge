"""Exercise the real board, experimental receipts and lesson bridge on toy data."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge_field
import forge_mutation
import forge_team
from forge_team_shared import read


class FieldTests(unittest.TestCase):
    def save(self, path, data):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(data, sort_keys=True))
        return sha256(dest.read_bytes()).hexdigest()

    def call(self, actor, *args):
        options = self.cli.parse_args(
            ["team", "--root", str(self.root), "--as", actor, *args]
        )
        options.sample_rules = {"toy": ("test", "r1")}
        with redirect_stdout(StringIO()) as result:
            self.assertEqual(forge_team.run(options), 0)
        return json.loads(result.getvalue())

    def plan(self, folder, name, valid=False, timing="prospective"):
        samples = [
            dict(dataset="toy", sample_id=f"{name}-{i}", split="test")
            for i in range(12)
        ]
        self.save(f"{folder}/items.json", samples)
        pilot = [
            dict(dataset="toy", sample_id=f"{name}-pilot-{i}", eligible=int(valid))
            for i in range(12)
        ]
        if timing == "retrospective":
            pilot = [dict(row, eligible=int(valid)) for row in samples]
        self.save(f"{folder}/pilot.json", pilot)
        self.save(
            f"{folder}/checks.json",
            dict(
                source="pilot.json",
                role="development",
                timing=timing,
                independent=timing == "prospective",
                checks=[dict(kind="coverage", field="eligible", stat="rate", ge=4)],
            ),
        )
        usage = [dict(source="items.json", role="exploration", arms=["old", "new"])]
        path = f"{folder}/pilot-plan.json"
        self.save(path, dict(feasibility="checks.json", usage=usage))
        self.save(f"{folder}/aris-plan.json", dict(model="toy@1", usage=usage))
        return path

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(
            os.environ, FORGE_WORKSPACE=str(self.root), CODEX_THREAD_ID="unbound"
        )
        env.start()
        self.addCleanup(env.stop)
        self.cli = argparse.ArgumentParser()
        forge_team.register(self.cli.add_subparsers())
        (self.root / "a/research-wiki").mkdir(parents=True)
        self.call("a", "register", "a", "a")
        (self.root / "a/question.md").write_text("Check a design")
        self.save("a/forge-plan.json", {"workflow": "mechanism"})
        pilot = self.plan("archive", "dev", timing="retrospective")
        self.call("a", "import-run", "dev", "--plan", "archive/aris-plan.json")
        self.save("archive/aris-results.json", dict(units=12))
        self.save(
            "archive/EXPERIMENT_AUDIT.json",
            dict(verdict="PASS", review_scope_complete=True, integrity_status="pass"),
        )
        (self.root / "archive/CLAIMS_FROM_RESULTS.md").write_text("Claim support `no`")
        report = self.call(
            "a",
            "finish-run",
            "dev",
            "--status",
            "completed",
            "--learn-project",
            "a",
            "--pilot-plan",
            pilot,
        )
        (self.key,) = report["learning"]["policies"]
        # A second member can join after the solo researcher's candidate exists.
        (self.root / "b/research-wiki").mkdir(parents=True)
        self.call("b", "register", "b", "b")

    def batch(self, phase, *, names=None, project=None, wrong=False):
        rows = []
        outcomes = dict(independent=True, labels={}, evidence={}, sha256={})
        for i in range(2):
            name = f"{phase}-{i}"
            label = "viable" if i or wrong else "defect"
            path = self.plan(name, names[i] if names else name, valid=bool(i))
            rows.append(
                dict(id=name, project=project or name, plan=path, baseline="pass")
            )
            evidence = f"{name}/assessment.json"
            outcomes["labels"][name] = label
            outcomes["evidence"][name] = evidence
            outcomes["sha256"][name] = self.save(
                evidence, dict(unit=name, verdict=label)
            )
        self.save(phase + ".json", dict(cases=rows))
        return self.save(phase + "-out.json", outcomes)

    def open(self, phase, digest):
        return self.call(
            "a",
            "freeze-policy",
            self.key,
            "--phase",
            phase,
            "--cases",
            phase + ".json",
            *(["--commitment", digest] if phase == "holdout" else []),
        )

    def score(self, phase, actor="b"):
        return self.call(
            actor, "score-policy", self.key, "--outcomes", phase + "-out.json"
        )

    def complete(self):
        for phase, expected in [("holdout", "holdout_passed"), ("shadow", "ready")]:
            self.open(phase, self.batch(phase))
            self.assertEqual(self.score(phase)["status"], expected)
        self.assertEqual(
            self.call("a", "retain-policy", self.key)["status"], "retained"
        )

    def test_transfer_and_live_recheck(self):
        before = read(self.root)
        self.assertEqual(self.call("a", "policies", self.key)["status"], "proposed")
        self.assertEqual(read(self.root), before)
        lesson = self.call("a", "export-lesson", self.key)
        self.assertEqual(self.call("a", "export-lesson", self.key), lesson)
        forge_mutation.diagnose(self.root / "a", [lesson["lesson"]])
        self.complete()
        self.assertNotIn("design_guidance", forge_team.context(self.root / "a"))
        self.assertNotIn(
            "design_guidance", forge_team.context(self.root / "b", design=True)
        )
        self.assertEqual(
            forge_team.context(self.root / "a", design=True)["design_guidance"][0][
                "id"
            ],
            self.key,
        )
        self.save("shadow-0/assessment.json", dict(verdict="corrected"))
        self.assertEqual(self.call("a", "policies", self.key)["status"], "recheck")
        self.assertNotIn(
            "design_guidance", forge_team.context(self.root / "a", design=True)
        )
        with self.assertRaises(ValueError):
            forge_mutation.diagnose(self.root / "a", [lesson["lesson"]])

    def test_memory_keeps_an_export_separate_from_adoption(self):
        from forge_lineage import build

        question = (self.root / "a/question.md").read_bytes()
        self.save(
            "a/forge-plan.json",
            dict(workflow="mechanism", question_sha256=sha256(question).hexdigest()),
        )
        lesson = self.call("a", "export-lesson", self.key)["lesson"]
        before = read(self.root)
        view = build(self.root, "a")
        record = view.trace(lesson, 2)["nodes"]
        self.assertEqual(record["lesson:a#" + lesson]["status"], "export_record")
        self.assertEqual(record["policy:" + self.key]["status"], "proposed")
        self.assertIn("run:dev", record)
        self.assertNotIn("lesson:a#" + lesson, build(self.root, "b").nodes)
        self.assertEqual(before, read(self.root))
        self.complete()
        self.assertEqual(
            build(self.root, "a").overview()["policy_stages"], {"retained": 1}
        )
        self.call("a", "rollback-policy", self.key, "--reason", "Invalid scope")
        updated = build(self.root, "a")
        self.assertEqual(updated.overview()["policy_stages"], {"rolled_back": 1})
        self.assertNotIn("lesson:a#" + lesson, updated.nodes)

    def test_retention_requires_both_panels_and_rollback_withdraws_advice(self):
        self.complete()
        self.call("a", "rollback-policy", self.key, "--reason", "Review changed")
        self.assertEqual(self.call("b", "policies", self.key)["status"], "rolled_back")
        self.assertNotIn(
            "design_guidance", forge_team.context(self.root / "a", design=True)
        )
        with self.assertRaises(ValueError):
            self.call("a", "retain-policy", self.key)

    def test_independent_visibility_and_retraction(self):
        self.call("a", "update", "--mode", "independent")
        self.assertEqual(self.call("b", "policies")["policies"], [])
        with self.assertRaises(ValueError):
            self.call("b", "policies", self.key)
        self.call("a", "finish-run", "dev", "--status", "withdrawn")
        self.assertEqual(self.call("a", "policies", self.key)["status"], "recheck")
        with self.assertRaises(ValueError):
            self.call("a", "export-lesson", self.key)

    def test_replay_is_only_diagnostic(self):
        self.batch("historical")
        out = self.call(
            "a",
            "replay-policy",
            self.key,
            "--cases",
            "historical.json",
            "--outcomes",
            "historical-out.json",
        )
        self.assertTrue(out["score"]["passed"])
        self.assertFalse(out["eligible"])
        self.assertEqual(out["status"], "proposed")
        with self.assertRaises(ValueError):
            self.call("a", "retain-policy", self.key)
        with self.assertRaises(ValueError):
            self.open("holdout", self.batch("holdout", names=["historical-0", "other"]))

    def test_protected_exposures_and_projects(self):
        with self.assertRaises(ValueError):
            self.open("holdout", self.batch("holdout", names=["dev", "other"]))
        with self.assertRaises(ValueError):
            self.open("holdout", self.batch("holdout", project="a"))
        self.open("holdout", self.batch("holdout"))
        self.score("holdout")
        with self.assertRaises(ValueError):
            self.open("shadow", self.batch("shadow", names=["fresh", "holdout-0"]))
        with self.assertRaises(ValueError):
            self.open("shadow", self.batch("shadow", project="holdout-0"))
        with self.assertRaises(ValueError):
            self.call("a", "retain-policy", self.key)

    def test_self_review_and_commitment_mismatch_preserve_state(self):
        with self.assertRaises(ValueError):
            self.open("shadow", self.batch("shadow"))
        self.open("holdout", self.batch("holdout"))
        state = read(self.root)
        with self.assertRaises(ValueError):
            self.score("holdout", "a")
        self.save("holdout-0/assessment.json", dict(verdict="new evidence"))
        with self.assertRaisesRegex(ValueError, "declared digest"):
            self.score("holdout")
        self.save("holdout-out.json", dict(forged=True))
        with self.assertRaisesRegex(ValueError, "commitment"):
            self.score("holdout")
        self.assertEqual(read(self.root), state)

    def test_private_inputs_are_unavailable_to_a_comparison(self):
        self.call("b", "update", "--mode", "independent")
        with self.assertRaisesRegex(ValueError, "private team input"):
            self.open("holdout", self.batch("holdout", project="b"))
        self.call("b", "update", "--mode", "collaborative")
        (self.root / "c").mkdir()
        self.call("c", "register", "c", "c")
        self.call("c", "update", "--mode", "independent")
        self.open("holdout", self.batch("holdout"))
        (self.root / "holdout-out.json").rename(self.root / "c/verdict.json")
        with self.assertRaisesRegex(ValueError, "private team input"):
            self.call("b", "score-policy", self.key, "--outcomes", "c/verdict.json")

    def test_rejected_control_never_advances(self):
        self.open("holdout", self.batch("holdout", wrong=True))
        self.assertEqual(self.score("holdout")["status"], "rejected")
        self.assertIn("coverage", self.call("a", "lessons")["prior_decisions"])
        with self.assertRaises(ValueError):
            self.open("shadow", self.batch("shadow"))

    def test_changed_source_does_not_recompute_a_new_strategy(self):
        self.save("archive/pilot.json", [])
        with self.assertRaises(ValueError):
            forge_field.current_candidate(self.root, read(self.root), "a", self.key)
        with self.assertRaises(ValueError):
            self.call("a", "export-lesson", self.key)

    def test_revision_changes_only_the_new_advisory_flag(self):
        self.open("holdout", self.batch("holdout", wrong=True))
        self.score("holdout")
        original = self.key
        revision = self.call("a", "revise-policy", original)
        self.assertEqual(revision["variant"], "interval")
        self.assertEqual(revision["parent"], original)
        self.assertEqual(revision["status"], "proposed")
        self.key = revision["id"]
        with self.assertRaises(ValueError):
            self.open("holdout", self.batch("repeat", names=["holdout-0", "holdout-1"]))
        commitment = self.batch("next")
        pilot = self.root / "next-0/pilot.json"
        units = json.loads(pilot.read_text())
        for row in units[:3]:
            row["eligible"] = 1
        self.save(pilot, units)
        self.call(
            "a",
            "freeze-policy",
            self.key,
            "--phase",
            "holdout",
            "--cases",
            "next.json",
            "--commitment",
            commitment,
        )
        first = read(self.root)["field_policies"][self.key]["trials"]["holdout"][
            "frozen"
        ]["cases"][0]
        self.assertEqual(first["checks"], ["fail"])
        self.assertEqual(first["candidate"], "pass")
        self.call(
            "a", "rollback-policy", original, "--reason", "Labels require rechecking"
        )
        self.assertEqual(self.call("a", "policies", self.key)["status"], "recheck")
