"""Feasibility is an opt-in, read-only screen on distinct pilot units."""

import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import forge_feasibility as feasibility
import forge_team_runs as runs


class FeasibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "run.json"
        self.folder = self.root / "pilot"
        self.folder.mkdir()
        self.source = self.folder / "observations.jsonl"
        self.spec_file = self.folder / "checks.json"
        self.usage = {
            "source": "targets.json",
            "role": "confirmation",
            "arms": ["baseline", "test"],
        }
        self.plan = {"feasibility": "pilot/checks.json", "usage": [self.usage]}
        self.path.write_text(json.dumps(self.plan))
        self.targets = [
            {"dataset": "toy", "split": "pool", "sample_id": i} for i in range(100)
        ]
        (self.root / "targets.json").write_text(json.dumps(self.targets))
        self.pilot = [
            {
                "dataset": "toy",
                "split": "pool",
                "sample_id": i + 100,
                "cue": 1,
                "sham": 0,
                "stable": int(i < 80),
                "matched": int(i >= 20),
                "distance": (i % 2) / 10,
            }
            for i in range(100)
        ]
        self.write_pilot()
        self.rules = [
            {"kind": "positive_control", "field": "cue", "stat": "rate", "gt": 0.5},
            {"kind": "control", "field": "sham", "stat": "rate", "le": 0.1},
            {
                "kind": "coverage",
                "field": ["stable", "matched"],
                "stat": "rate",
                "ge": 40,
            },
            {
                "kind": "balance",
                "field": "distance",
                "stat": "mean",
                "bounds": [0, 1],
                "le": 0.25,
            },
        ]
        self.spec = {
            "source": self.source.name,
            "role": "pilot",
            "timing": "prospective",
            "independent": True,
            "checks": self.rules,
        }
        self.spec_file.write_text(json.dumps(self.spec))

    def write_pilot(self):
        self.source.write_text("".join(json.dumps(r) + "\n" for r in self.pilot))

    def inspect(self, **changes):
        self.spec_file.write_text(json.dumps(dict(self.spec, **changes)))
        return feasibility.check_plan(self.plan, self.root)

    def cli(self, expected=0):
        command = [
            sys.executable,
            "-B",
            str(Path(feasibility.__file__).with_name("forge.py")),
            "feasibility",
            "--plan",
            str(self.path),
            "--json",
        ]
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=20
        )
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_no_write_and_reproducible_input_hashes(self):
        def hashes():
            return {
                str(p.relative_to(self.root)): hashlib.sha256(
                    p.read_bytes()
                ).hexdigest()
                for p in self.root.rglob("*")
                if p.is_file()
            }

        before = hashes()
        report = self.cli()
        self.assertEqual(hashes(), before)
        self.assertEqual(before.pop("run.json"), report.pop("plan_sha256"))
        self.assertEqual(before, report["inputs"])
        self.assertEqual(report, feasibility.check_plan(self.plan, self.root))
        self.assertTrue(report["allowed"])
        self.assertEqual(report["per_check_alpha"], 0.05 / 4)
        self.assertEqual(report["checks"][0]["interval"][1], 1)
        self.assertEqual(report["checks"][1]["interval"][0], 0)
        self.assertEqual(report["checks"][3]["method"], "Hoeffding")
        self.assertNotIn("sample_id", json.dumps(report))
        self.pilot[0]["sham"] = 1
        self.write_pilot()
        self.assertNotEqual(report["inputs"], self.inspect()["inputs"])

    def test_joint_coverage_counts_distinct_units_and_uses_lower_limit(self):
        self.plan["usage"].append(dict(self.usage, arms=["repeat"]))
        check = self.inspect()["checks"][2]
        self.assertEqual(check["target_n"], 100)
        self.assertEqual(check["successes"], 60)
        self.assertEqual(check["estimate"], 60)
        self.assertLess(check["interval"][0], 60)
        self.assertGreater(check["interval"][1], 60)
        self.rules[2]["ge"] = 55
        report = self.inspect()
        self.assertEqual(report["checks"][2]["status"], "uncertain")
        self.assertFalse(report["allowed"])
        self.assertEqual(self.inspect(target_n=50)["checks"][2]["estimate"], 30)
        with self.assertRaisesRegex(ValueError, "target_n"):
            self.inspect(target_n=101)

    def test_controls_and_matching_report_all_failures(self):
        for i, row in enumerate(self.pilot):
            row.update(cue=int(i < 50), sham=1, stable=0, distance=0.8)
        self.write_pilot()
        report = self.inspect()
        self.assertFalse(report["allowed"])
        self.assertEqual([c["status"] for c in report["checks"]], ["fail"] * 4)
        self.assertEqual(report["checks"][2]["estimate"], 0)
        self.assertGreater(report["checks"][2]["interval"][1], 0)
        self.assertEqual(len(report["blockers"]), 4)

    def test_count_equal_to_threshold_survives_roundoff(self):
        self.rules[2].update(field="stable", ge=29)
        for i, row in enumerate(self.pilot):
            row["stable"] = int(i < 29)
        self.write_pilot()
        coverage = self.inspect()["checks"][2]
        self.assertEqual(coverage["estimate"], 29)
        self.assertEqual(coverage["status"], "uncertain")

    def test_missing_data_and_unestimated_variance_cannot_pass(self):
        self.pilot[0].pop("cue")
        self.pilot[1]["cue"] = None
        self.write_pilot()
        self.rules[3].pop("bounds")
        report = self.inspect()
        self.assertEqual(report["checks"][0]["status"], "missing")
        self.assertEqual(report["checks"][0]["missing"], 2)
        self.assertEqual(report["checks"][3]["method"], "normal approximation")
        self.pilot = self.pilot[-1:]
        self.write_pilot()
        report = self.inspect()
        self.assertFalse(report["allowed"])
        self.assertEqual(report["checks"][3]["status"], "uncertain")
        self.assertIsNone(report["checks"][3]["interval"])

    def test_mixed_target_roles_need_a_population_for_projection(self):
        self.usage["slice"] = [0, 65]
        self.plan["usage"].append(dict(self.usage, role="training", slice=[65, 100]))
        report = self.inspect()
        self.assertEqual(report["checks"][2]["status"], "missing")
        self.assertFalse(report["allowed"])
        report = self.inspect(target_role="confirmation")
        self.assertEqual(report["target_n"], 65)
        self.assertEqual(report["checks"][2]["estimate"], 39)
        del self.plan["usage"]
        self.assertFalse(self.inspect()["allowed"])

    def test_posthoc_and_unknown_provenance_never_clear(self):
        for role in feasibility.ROLES:
            self.assertTrue(self.inspect(role=role)["allowed"])
        report = self.inspect(timing="retrospective")
        self.assertEqual(report["status"], "retrospective")
        self.assertFalse(report["allowed"])
        self.assertTrue(all(r["status"] == "pass" for r in report["checks"]))
        self.assertFalse(self.inspect(independent=False)["allowed"])
        del self.spec["timing"]
        del self.spec["independent"]
        self.assertFalse(self.inspect()["allowed"])
        with self.assertRaisesRegex(ValueError, "pilot"):
            self.inspect(role="confirmation")

    def test_identity_reuse_suppresses_confirmation_statistics(self):
        self.pilot[0].update(sample_id="1", kind="alternate")
        self.write_pilot()
        report = self.inspect()
        self.assertEqual(report["overlap_n"], 1)
        self.assertFalse(report["allowed"])
        self.assertEqual(report["checks"], [])
        self.usage["role"] = "exploration"
        report = self.inspect()
        self.assertFalse(report["allowed"])
        self.assertEqual(len(report["checks"]), 4)
        self.pilot[0].update(sample_id=self.pilot[1]["sample_id"])
        self.write_pilot()
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.inspect()

    def test_source_provenance_cannot_override_protection(self):
        path = self.folder / "source.json"
        for metadata in (
            {"role": "confirmation"},
            {"timing": "retrospective"},
            {"independent": False},
        ):
            path.write_text(json.dumps(dict(metadata, samples=self.pilot)))
            report = self.inspect(source=path.name)
            self.assertFalse(report["allowed"])
            self.assertEqual(report["checks"], [])
        self.pilot[1]["role"] = "evaluation"
        self.write_pilot()
        self.assertEqual(self.inspect()["checks"], [])

    def test_untrusted_inputs_fail_closed(self):
        (self.folder / "link.jsonl").symlink_to(self.source)
        for changes in (
            {"source": "../targets.json"},
            {"source": str(self.source)},
            {"source": "link.jsonl"},
            {"checks": []},
            {"checks": [dict(self.rules[0], ge=0.6)]},
            {"checks": [dict(self.rules[0], gt=1.5)]},
            {"checks": [dict(self.rules[2], ge=True)]},
            {"checks": [dict(self.rules[3], bounds=[0, 0.01])]},
            {"checks": [dict(self.rules[3], bounds=[0, float("inf")], field="absent")]},
            {"checks": [dict(self.rules[3], le=float("nan"))]},
            {"checks": [dict(self.rules[3], filter="only certain rows")]},
            {"independent": "yes"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.inspect(**changes)
        self.pilot[0]["cue"] = 0.5
        self.write_pilot()
        with self.assertRaisesRegex(ValueError, "binary"):
            self.inspect()
        self.assertEqual(self.cli(expected=1)["status"], "invalid")

    def test_opt_in_and_frozen_reader_contract(self):
        self.assertIsNone(feasibility.check_plan({"usage": []}, self.root))
        parser = argparse.ArgumentParser()
        runs.add_commands(parser.add_subparsers(required=True))
        args = parser.parse_args(["check-run", "--plan", self.path.name])
        candidate = runs._freeze(self.root, args)
        self.assertTrue(candidate["_feasibility"]["allowed"])
        self.assertEqual(len(candidate["pilot_samples"]), 100)
        self.assertTrue(
            candidate["files"].keys()
            >= {"pilot/checks.json", "pilot/observations.jsonl"}
        )
        self.assertFalse(runs._changed(self.root, candidate))
        self.source.write_text("[]")
        self.assertTrue(runs._changed(self.root, candidate))
        self.path.write_text("{}")
        self.assertEqual(self.cli(expected=1)["status"], "undeclared")

    def test_local_adapter_identity_rules_cover_both_manifests(self):
        self.pilot[0].pop("split")
        self.pilot[0].update(sample_id=0)
        self.write_pilot()
        parser = argparse.ArgumentParser()
        feasibility.register(parser.add_subparsers(required=True))
        args = parser.parse_args(["feasibility", "--plan", str(self.path), "--json"])
        args.sample_rules = {"toy": ("pool", "v1")}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(args.handler(args), 1)
        self.assertEqual(json.loads(output.getvalue())["overlap_n"], 1)
