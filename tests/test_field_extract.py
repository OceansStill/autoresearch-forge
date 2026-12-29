"""Synthetic registered runs and retrospective replays in a disposable workspace."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import forge_claims as claims
import forge_feasibility as feasibility
from forge_field_extract import scan
import forge_team_runs as runs
from forge_team_shared import read, signature


class FieldExtractTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = read(self.root)
        self.state["members"] = {k: {"mode": "integration"} for k in ("a", "b")}
        self.run_dir = self.root / "run"
        self.replay = self.root / "replay"
        self.run_dir.mkdir()
        self.replay.mkdir()
        self.rows = [dict(dataset="toy", sample_id=f"unit-{i}") for i in range(8)]
        self.usage = dict(
            source="units.json", role="exploration", arms=["left", "right"]
        )
        self.plan = dict(
            usage=[self.usage], implementation=["method.py"], model="local"
        )
        (self.run_dir / "method.py").write_text("raise AssertionError('do not run')")
        self.freeze()
        self.audit()
        self.target = self.rows[4:]
        self.pilot = [
            dict(item, cue=0.25, keep=int(i == 0)) for i, item in enumerate(self.target)
        ]
        self.spec = dict(
            source="pilot.json",
            role="development",
            timing="retrospective",
            independent=False,
            checks=[
                dict(
                    kind="positive_control",
                    stat="mean",
                    field="cue",
                    gt=0.5,
                    bounds=[0, 1],
                ),
                dict(kind="coverage", stat="rate", field="keep", ge=3),
            ],
        )
        self.replay_plan = dict(usage=[self.usage.copy()], feasibility="checks.json")
        self.write_replay()

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data))

    def freeze(self, *, legacy=True, rules=None):
        self.write(self.run_dir / "units.json", self.rows)
        self.write(self.run_dir / "aris-plan.json", self.plan)
        args = SimpleNamespace(
            plan="run/aris-plan.json", model=None, replicate_of=None, sample_rules=rules
        )
        row = runs._freeze(self.root, args, legacy=legacy)
        self.state["runs"]["one"] = dict(
            {k: v for k, v in row.items() if not k.startswith("_")},
            actor="a",
            status="completed",
            scope="collaborative",
            overlap=[],
        )

    def audit(self, verdict="PASS", support="no", **extra):
        self.write(self.run_dir / claims.AUDIT, dict(verdict=verdict, **extra))
        self.write(self.run_dir / claims.RESULTS, dict(measurements=4))
        (self.run_dir / claims.REPORT).write_text(f"Claim support `{support}`\n")

    def write_replay(self):
        self.write(self.replay / "plan.json", self.replay_plan)
        self.write(self.replay / "units.json", self.target)
        self.write(self.replay / "pilot.json", self.pilot)
        self.write(self.replay / "checks.json", self.spec)

    def replay_scan(self, **options):
        return scan(
            self.root,
            self.state,
            "b",
            run_id="one",
            pilot_plan="replay/plan.json",
            **options,
        )

    def files(self):
        return {
            p.relative_to(self.root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in self.root.rglob("*")
            if p.is_file()
        }

    def assertBlocked(self, report):
        self.assertEqual({r["status"] for r in report}, {"blocked"})
        self.assertFalse(any(r["rule"] in feasibility.KINDS for r in report))

    def test_recompute_subset_with_full_lineage_and_no_writes(self):
        audit = feasibility.check_plan(self.replay_plan, self.replay)
        self.write(self.replay / "report.json", audit)
        (self.replay / "inputs.sha256").write_text(
            "".join(f"{digest}  {name}\n" for name, digest in self.files().items())
        )
        saved, files = json.dumps(self.state), self.files()
        rows = self.replay_scan()
        self.assertEqual(
            [row["rule"] for row in rows], ["positive_control", "coverage"]
        )
        self.assertIn("0.25 <= 0.5", rows[0]["before"])
        self.assertIn("1/4", rows[1]["before"])
        self.assertIn("1 < 3", rows[1]["before"])
        for row in rows:
            self.assertEqual(
                (row["run"], row["actor"], row["audit"], row["status"]),
                ("one", "a", "PASS", "eligible"),
            )
            self.assertEqual(row["digests"], files)
            self.assertEqual(
                row["sample_keys"], sorted(self.state["runs"]["one"]["samples"])
            )
            self.assertNotIn("unit-", json.dumps(row))
            for key in ("scope", "field", "before", "after", "reason"):
                self.assertTrue(isinstance(row[key], str) and row[key])
        self.assertEqual(rows, self.replay_scan())
        self.assertEqual(saved, json.dumps(self.state))
        self.assertEqual(files, self.files())
        for name in (
            "replay/pilot.json",
            "replay/report.json",
            "run/" + claims.RESULTS,
        ):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            self.assertBlocked(self.replay_scan())
            path.write_bytes(original)

    def test_no_candidate_from_bare_report_or_ambiguous_replay(self):
        with self.assertRaises(ValueError):
            scan(self.root, self.state, "b", pilot_plan="replay/plan.json")
        fake = dict(
            status="retrospective", checks=[dict(status="fail", kind="control")]
        )
        self.write(self.replay / "report.json", fake)
        self.assertEqual(len(self.replay_scan()), 2)
        for path in (
            "replay/report.json",
            str(self.replay / "plan.json"),
            "../plan.json",
        ):
            self.assertBlocked(
                scan(self.root, self.state, "b", run_id="one", pilot_plan=path)
            )
        (self.replay / "plan.json").write_text('{"usage":[],"usage":[]}')
        self.assertBlocked(self.replay_scan())
        self.spec["timing"] = "prospective"
        self.write_replay()
        self.assertBlocked(self.replay_scan())
        path = self.replay / "pilot.json"
        path.unlink()
        path.symlink_to(self.replay / "units.json")
        self.assertBlocked(self.replay_scan())

    def test_exact_identity_membership_including_legacy_fixed_split(self):
        rules = {"toy": ("test", "fixed")}
        for row in self.pilot:
            row.update(dataset_split="test", revision="fixed")
        self.write_replay()
        result = self.replay_scan(sample_rules=rules)
        self.assertEqual(result[0]["status"], "eligible")
        self.assertEqual(len(result[0]["sample_keys"]), 4 * len(self.rows))
        self.assertBlocked(self.replay_scan())
        for row, key in ((self.pilot[0], "revision"), (self.target[0], "sample_id")):
            old = row[key]
            row[key] = "foreign"
            self.write_replay()
            self.assertBlocked(self.replay_scan(sample_rules=rules))
            row[key] = old
        self.write_replay()
        self.usage.update(role="confirmation")
        self.freeze()
        self.assertBlocked(self.replay_scan(sample_rules=rules))

    def test_explicit_replay_cannot_surface_a_private_source(self):
        self.state["members"]["c"] = dict(mode="independent", projects=["replay"])
        rows = self.replay_scan()
        self.assertBlocked(rows)
        self.assertNotIn("replay/plan.json", rows[0]["digests"])
        self.state["members"]["c"]["mode"] = "integration"
        self.assertEqual(self.replay_scan()[0]["status"], "eligible")
        self.state["runs"]["other"] = dict(
            actor="c",
            scope="independent",
            plan="other/plan.json",
            files={"replay/pilot.json": []},
            status="completed",
        )
        rows = self.replay_scan()
        self.assertBlocked(rows)
        self.assertNotIn("replay/pilot.json", rows[0]["digests"])

    def test_default_scan_distinguishes_claim_parts_and_visibility(self):
        self.audit(
            "WARN",
            "partial",
            claims=[
                dict(id="direction", impact="unsupported"),
                dict(id="size", impact="supported"),
            ],
        )
        self.assertEqual({x["status"] for x in self.replay_scan()}, {"review"})
        runs_by_id = self.state["runs"]
        runs_by_id["other"] = dict(runs_by_id["one"], actor="b", overlap=["one"])
        with patch.object(runs, "_freeze", wraps=runs._freeze) as freeze:
            result = scan(self.root, self.state, "a", run_id="one")
            self.assertEqual(
                freeze.call_count, 2
            )  # Only one run, both identity schemas.
        gaps = {x["field"]: x["before"] for x in result if x["rule"] == "claim_gap"}
        self.assertIn("unsupported", gaps["direction"])
        self.assertIn("provisional", gaps["size"])
        self.assertEqual(
            {x["rule"] for x in result},
            {"claim_gap", "audit", "shared_samples", "no_pilot"},
        )
        runs_by_id["other"].update(scope="independent", plan="private/missing")
        result = scan(self.root, self.state, "a")
        self.assertEqual({x["run"] for x in result}, {"one"})
        self.assertNotIn("shared_samples", {x["rule"] for x in result})
        with self.assertRaisesRegex(ValueError, "visible"):
            scan(self.root, self.state, "a", run_id="other")
        (self.run_dir / claims.AUDIT).unlink()
        self.assertEqual(scan(self.root, self.state, "a")[0]["rule"], "missing_reports")

    def test_audit_integrity_withdrawal_and_drift(self):
        self.audit("FAIL")
        self.assertBlocked(self.replay_scan())
        self.audit(audited_input_hashes={claims.RESULTS: "0" * 64})
        self.assertBlocked(self.replay_scan())
        self.audit()
        initial = self.replay_scan()
        events = self.state["events"]
        events.append(dict(id="e1", actor="a", run="one", status="observation"))
        self.assertEqual(initial, self.replay_scan())
        events.append(dict(id="e2", actor="a", status="withdrawn", supersedes="e1"))
        self.assertBlocked(self.replay_scan())
        events.clear()
        row = self.state["runs"]["one"]
        row["status"] = "withdrawn"
        self.assertBlocked(self.replay_scan())
        row["status"] = "completed"
        (self.run_dir / "method.py").write_text("pass")
        self.assertBlocked(self.replay_scan())

    def test_declared_software_exercises_are_quarantined(self):
        self.plan.update(study_id="run", synthetic=True)
        self.freeze()
        self.assertBlocked(self.replay_scan())
        self.plan.pop("synthetic")
        self.plan["materials"] = {"synthetic": True}
        self.freeze()
        self.assertEqual(self.replay_scan()[0]["status"], "eligible")
        self.write(self.run_dir / claims.RESULTS, {"software_fixture_only": True})
        self.assertBlocked(self.replay_scan())
        self.audit(rehearsal=True)
        self.assertBlocked(self.replay_scan())
        self.audit(overall_verdict="warn")
        self.assertBlocked(self.replay_scan())
        self.audit()
        self.replay_plan["synthetic"] = True
        self.write_replay()
        self.assertBlocked(self.replay_scan())

    def test_missing_or_imprecise_measurements_stay_in_review(self):
        self.spec["checks"].extend(
            [
                dict(kind="balance", field="absent", stat="mean", le=1),
                dict(kind="control", field="cue", stat="mean", lt=0.5),
            ]
        )
        self.write_replay()
        rows = {row["rule"]: row for row in self.replay_scan()}
        self.assertEqual(rows["balance"]["status"], "review")
        self.assertIn("missing", rows["balance"]["before"])
        self.assertEqual(rows["control"]["status"], "review")
        self.assertIn("uncertain", rows["control"]["before"])

    def test_visible_index_detects_drift_without_using_draft_text(self):
        self.state["papers"]["a/first"] = dict(
            actor="a",
            scope="integration",
            parents=[],
            evidence=[],
            claims=["Do not copy this draft into any policy."],
        )
        link = dict(
            actor="a",
            scope="integration",
            version="a/first",
            run="one",
            claim=1,
            plan_sha256=signature(self.root, "run/aris-plan.json"),
            digests=claims.findings(self.root, "run")["digests"],
        )
        self.state["claim_links"] = [link]
        result = self.replay_scan()
        self.assertEqual(result[0]["status"], "eligible")
        self.assertNotIn("copy this draft", json.dumps(result))
        self.audit(support="yes")
        self.assertBlocked(self.replay_scan())
        self.state["claim_links"].append(
            dict(link, digests=claims.findings(self.root, "run")["digests"])
        )
        self.assertEqual(self.replay_scan()[0]["status"], "eligible")

    def test_inline_feasibility_reuses_the_registered_inputs(self):
        self.plan["feasibility"] = "checks.json"
        self.spec.update(
            timing="prospective",
            independent=True,
            checks=[dict(kind="balance", stat="rate", field="aligned", ge=0.5)],
        )
        pilots = [dict(dataset="toy", sample_id=100 + i, aligned=1) for i in range(20)]
        self.write(self.run_dir / "checks.json", self.spec)
        self.write(self.run_dir / "pilot.json", pilots)
        self.freeze(legacy=False)
        result = scan(self.root, self.state, "a")
        self.assertIn("pilot", {x["rule"] for x in result})
        self.assertFalse(any(x["status"] == "eligible" for x in result))
        self.assertEqual(len(result[0]["sample_keys"]), len(pilots) + len(self.rows))
        self.assertIn("run/pilot.json", result[0]["digests"])
        self.write(self.run_dir / "pilot.json", pilots[:-1])
        self.assertBlocked(scan(self.root, self.state, "a"))
