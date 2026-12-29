"""Run coordination against small private fixtures, with no experiment execution."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge_team_runs as runs
from forge_team_shared import FILE


class TeamRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = {
            "members": {
                name: {"mode": "collaborative", "project": name}
                for name in ("alice", "bob")
            },
            "runs": {},
        }
        self.parser = argparse.ArgumentParser()
        runs.add_commands(self.parser.add_subparsers(required=True))
        (self.root / "config.json").write_text("{}")
        self.rows = [
            dict(dataset="toy", dataset_split="train", sample_id=i, kind="mc")
            for i in range(4)
        ]
        for actor in self.state["members"]:
            base = self.root / actor
            base.mkdir()
            (base / "method.py").write_text("raise AssertionError('never execute')")
            (base / "design.md").write_text("Frozen protocol")
            self.manifest(actor, self.rows)
            self.plan(actor)

    def manifest(self, actor, rows):
        (self.root / actor / "data.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in rows)
        )

    def plan(self, actor, **changes):
        value = {
            "experiment": actor,
            "plan": "design.md",
            "implementation": ["data.jsonl", "method.py"],
            "workspace_implementation": ["config.json"],
            "usage": [self.use("exploration")],
            "conditions": {"seed": 1, "depth": 8},
            "model": "org/toy@1",
        }
        value.update(changes)
        (self.root / actor / "aris-plan.json").write_text(json.dumps(value))

    @staticmethod
    def use(role, start=0, end=4):
        return dict(
            source="data.jsonl",
            kind="mc",
            slice=[start, end],
            role=role,
            arms=["B", "T"],
            reserve=role == "confirmation",
        )

    def command(self, actor, action, *argv):
        if action not in ("finish-run", "verify-run"):
            argv += ("--plan", f"{actor}/aris-plan.json")
        args = self.parser.parse_args([action, *argv])
        self.assertTrue(args.team_run)
        self.assertEqual(args.write, action not in ("check-run", "verify-run"))
        return runs.run(args, self.root, self.state, actor)

    def finish(self, key="one", status="completed", actor="alice"):
        return self.command(actor, "finish-run", key, "--status", status)

    def warnings(self, key="one"):
        return " ".join(runs.evidence_warnings(self.root, self.state, key))

    def test_named_shards_are_shared_across_legacy_manifests(self):
        a = runs._rows(
            json.dumps(
                {"source": "local/part-01", "samples": [{"doc": 9, "role": "fit"}]}
            ),
            ".json",
        )
        b = runs._rows(
            json.dumps({"shard": "part-01", "doc": 9, "kind": "test"}), ".jsonl"
        )
        c = runs._rows(
            json.dumps({"shard": "part-02", "doc": 9, "kind": "test"}), ".jsonl"
        )
        self.assertEqual(a[0][0], "fit")
        self.assertEqual(a[0][1], b[0][1])
        self.assertNotEqual(a[0][1], c[0][1])
        with self.assertRaises(ValueError):
            runs._rows(json.dumps({"doc": 9, "kind": "test"}), ".jsonl")

    def test_import_protects_existing_work_without_claiming_completion(self):
        result = self.command("alice", "import-run", "one")
        self.assertEqual(result["status"], "observed")
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.finish()
        self.assertTrue(runs.summary(self.root, self.state, "bob")[0]["imported"])

    def test_copies_and_explicit_replication(self):
        original = self.command("alice", "reserve", "one")
        before = json.dumps(self.state)
        self.manifest("bob", reversed(self.rows))
        report = self.command("bob", "check-run")
        self.assertFalse(report["allowed"])
        self.assertEqual(report["fingerprint"], original["fingerprint"])
        self.assertEqual(report["matches"][0]["shared_samples"], 4)
        self.assertFalse(report["matches"][0]["review_for_reuse"])
        for extra in ([], ["--replicate-of", "missing"]):
            with self.assertRaisesRegex(ValueError, "Same experiment"):
                self.command("bob", "reserve", "copy", *extra)
        self.assertEqual(before, json.dumps(self.state))
        self.finish()
        report = self.command("bob", "check-run")
        self.assertFalse(report["allowed"])
        self.assertTrue(report["matches"][0]["review_for_reuse"])
        self.command("bob", "reserve", "copy", "--replicate-of", "one")
        self.assertIn("Shared samples", self.warnings())
        self.assertIn("replication", self.warnings("copy"))
        self.finish(status="withdrawn")
        self.assertIn("withdrawn", self.warnings("copy"))

    def test_distinguish_shared_data_and_same_experiment(self):
        self.command("alice", "reserve", "one")
        for field, changes in (
            ("same_model", {"model": "org/toy@2"}),
            ("same_settings", {"conditions": {"seed": 2, "depth": 8}}),
            (
                "same_settings",
                {"usage": [dict(self.use("exploration"), arms=["B", "C"])]},
            ),
        ):
            self.plan("bob", **changes)
            report = self.command("bob", "check-run")
            self.assertTrue(report["allowed"])
            self.assertFalse(report["matches"][0]["same_experiment"])
            self.assertFalse(report["matches"][0][field])
            self.assertTrue(report["matches"][0]["same_samples"])
            self.assertIn("development", " ".join(report["warnings"]))
        self.plan("bob")
        (self.root / "bob/method.py").write_text("pass")
        report = self.command("bob", "check-run")
        self.assertTrue(report["allowed"])
        self.assertFalse(report["matches"][0]["same_code"])
        self.command("bob", "reserve", "two")
        for key in ("one", "two"):
            self.assertIn("Shared samples", self.warnings(key))

    def test_blind_conflicts_in_both_directions_and_within_plan(self):
        dev = self.use("exploration", 0, 1)
        blind = self.use("confirmation", 1, 3)
        self.plan("alice", usage=[dev, blind])
        self.command("alice", "reserve", "one")
        self.plan("bob", usage=[self.use("training", 2, 4)])
        with self.assertRaisesRegex(ValueError, "protects"):
            self.command("bob", "reserve", "two", "--replicate-of", "one")
        self.plan("bob", usage=[self.use("confirmation", 0, 1)])
        for stage in ("reserved", "completed", "withdrawn"):
            if stage != "reserved":
                self.finish(status=stage)
            with self.assertRaisesRegex(ValueError, "Blind samples already"):
                self.command("bob", "reserve", "two")
        self.plan("bob", usage=[self.use("confirmation", 3, 4)])
        self.assertTrue(self.command("bob", "check-run")["allowed"])
        self.plan("bob", usage=[self.use("selection"), blind])
        with self.assertRaisesRegex(ValueError, "overlap another role"):
            self.command("bob", "check-run")

    def test_split_and_kind_filter_before_slicing(self):
        self.manifest("alice", [dict(self.rows[0], sample_id=7, kind="qa"), *self.rows])
        self.plan("alice", usage=[self.use("selection", 0, 1)])
        self.command("alice", "reserve", "one")
        self.plan("bob", usage=[self.use("confirmation", 0, 1)])
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.manifest("bob", [dict(self.rows[0], dataset_split="test")])
        self.assertEqual(self.command("bob", "check-run")["matches"], [])

    def test_frozen_inputs_and_lightweight_board(self):
        self.command("alice", "reserve", "one")
        frozen = json.dumps(self.state["runs"])
        with patch.object(runs, "_read", side_effect=AssertionError):
            self.assertEqual(len(runs.summary(self.root, self.state, "bob")), 1)
        for name in (
            "alice/aris-plan.json",
            "alice/design.md",
            "alice/data.jsonl",
            "alice/method.py",
            "config.json",
        ):
            path = self.root / name
            before = path.read_bytes()
            path.write_bytes(b"!" + before[1:])
            self.assertIn("changed", self.warnings())
            with self.assertRaisesRegex(ValueError, "changed"):
                self.finish()
            self.assertEqual(frozen, json.dumps(self.state["runs"]))
            path.write_bytes(before)
        self.finish()
        self.assertEqual(self.warnings(), "")
        (self.root / "config.json").unlink()
        self.assertIn("unavailable", self.warnings())
        self.finish(status="withdrawn")
        self.assertIn("withdrawn", self.warnings())

    def test_owner_immutable_id_and_terminal_status(self):
        self.command("alice", "reserve", "one")
        with self.assertRaisesRegex(ValueError, "owner"):
            self.finish(actor="bob")
        self.finish(status="failed")
        with self.assertRaisesRegex(ValueError, "transition"):
            self.finish()
        with self.assertRaisesRegex(ValueError, "already in use"):
            self.command("bob", "reserve", "one")
        self.assertTrue(self.command("bob", "check-run")["allowed"])
        self.plan("bob", usage=[self.use("confirmation")])
        self.assertFalse(self.command("bob", "check-run")["allowed"])

    def test_isolation_keeps_collision_checks(self):
        self.state["members"]["alice"]["mode"] = "independent"
        self.command("alice", "reserve", "private-id")
        self.state["members"]["alice"]["mode"] = "collaborative"
        self.assertEqual(runs.summary(self.root, self.state, "bob"), [])
        report = self.command("bob", "check-run")
        self.assertFalse(report["allowed"])
        self.assertEqual(report["matches"], [])
        self.assertNotIn("private-id", json.dumps(report))
        self.assertNotIn("alice", json.dumps(report))
        self.plan("bob", model="other")
        self.command("bob", "reserve", "two")
        self.state["members"]["alice"]["mode"] = "independent"
        self.assertEqual(
            [r["run_id"] for r in runs.summary(self.root, self.state, "alice")],
            ["private-id"],
        )

    def test_model_completion_for_existing_plans(self):
        path = self.root / "alice/aris-plan.json"
        plan = json.loads(path.read_text())
        plan.pop("model")
        path.write_text(json.dumps(plan))
        self.assertIn(
            "Model unspecified",
            " ".join(self.command("alice", "check-run")["warnings"]),
        )
        self.command("alice", "reserve", "one", "--model", "org/toy@1")
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.assertTrue(self.command("alice", "verify-run", "one")["allowed"])
        wrong = self.command("alice", "verify-run", "one", "--model", "other")
        self.assertFalse(wrong["allowed"])
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.command("bob", "check-run", "--model", "other")

    def test_verify_run_rebuilds_declarations_and_never_changes_board(self):
        reservation = self.command("alice", "reserve", "one")
        row = self.state["runs"]["one"]
        before = json.dumps(self.state)
        verified = self.command("alice", "verify-run", "one")
        self.assertTrue(verified["allowed"])
        for key in ("model_sha256", "code_sha256", "plan_sha256", "samples_sha256"):
            self.assertEqual(verified[key], reservation[key])
        denied = self.command("bob", "verify-run", "one")
        self.assertFalse(denied["allowed"])
        self.assertNotIn("alice", json.dumps(denied))
        for flag, value in (("--model", "other"), ("--plan", "bob/aris-plan.json")):
            self.assertFalse(
                self.command("alice", "verify-run", "one", flag, value)["allowed"]
            )
        for key in (
            "plan_sha256",
            "code_sha256",
            "model_sha256",
            "settings_sha256",
            "samples",
            "fingerprint",
            "sample_schema",
            "sample_rules_sha256",
        ):
            with self.subTest(key=key), patch.dict(row, {key: "mismatch"}):
                self.assertFalse(self.command("alice", "verify-run", "one")["allowed"])
        for name in row["files"]:
            path = self.root / name
            data = path.read_bytes()
            path.write_bytes(b"#" + data[1:])
            with self.subTest(name=name):
                self.assertFalse(self.command("alice", "verify-run", "one")["allowed"])
            path.write_bytes(data)
        self.assertTrue(self.command("alice", "verify-run", "one")["allowed"])
        self.assertEqual(before, json.dumps(self.state))

    def test_verify_requires_live_ownership_and_replication_sources(self):
        self.command("alice", "reserve", "one")
        self.command("bob", "reserve", "two", "--replicate-of", "one")
        for name, actor in (("one", "alice"), ("two", "bob")):
            self.assertTrue(self.command(actor, "verify-run", name)["allowed"])
        self.finish()
        self.assertFalse(self.command("alice", "verify-run", "one")["allowed"])
        self.finish(status="withdrawn")
        self.assertFalse(self.command("bob", "verify-run", "two")["allowed"])
        self.finish("two", status="failed", actor="bob")
        self.assertFalse(self.command("bob", "verify-run", "two")["allowed"])
        self.command("alice", "import-run", "history")
        self.assertFalse(self.command("alice", "verify-run", "history")["allowed"])

    def test_revisions_and_fixed_split_rules_preserve_legacy_reservations(self):
        self.rows = [dict(dataset="fixed", sample_id=i, kind="mc") for i in range(4)]
        self.manifest("alice", [dict(row, split="test") for row in self.rows])
        self.manifest("bob", self.rows)
        self.plan("alice", usage=[self.use("confirmation")])
        self.command("alice", "reserve", "old")
        old = self.state["runs"]["old"]
        for key in ("sample_schema", "sample_rules_sha256", "sample_aliases"):
            del old[key]
        self.assertIn(runs._digest(["fixed", "test", "0"]), old["samples"])
        self.parser.set_defaults(sample_rules={"fixed": ("test", "rev1")})
        self.assertTrue(self.command("alice", "verify-run", "old")["allowed"])
        (self.root / "alice/data.jsonl").unlink()
        for extra in ({}, {"split": "test"}, {"revision": "rev1"}):
            self.manifest("bob", [dict(row, **extra) for row in self.rows])
            result = self.command("bob", "check-run")
            self.assertFalse(result["allowed"])
            self.assertTrue(result["matches"][0]["same_experiment"])
            self.assertEqual(result["matches"][0]["shared_samples"], 4)
        self.manifest("bob", [dict(row, split="train") for row in self.rows])
        with self.assertRaisesRegex(ValueError, "fixed dataset split"):
            self.command("bob", "check-run")

    def test_distinct_revisions_and_unlisted_splits_stay_distinct(self):
        self.parser.set_defaults(sample_rules={"toy": ("train", "rev1")})
        self.command("alice", "reserve", "one")
        self.manifest("bob", [dict(row, revision="rev1") for row in self.rows])
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.manifest("bob", [dict(row, revision="rev2") for row in self.rows])
        self.assertEqual(self.command("bob", "check-run")["matches"], [])
        self.parser.set_defaults(sample_rules={})
        self.manifest("bob", self.rows)
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.manifest("bob", [dict(row, dataset_split="test") for row in self.rows])
        self.assertTrue(self.command("bob", "check-run")["allowed"])

    def test_verification_rechecks_newly_visible_legacy_duplicates(self):
        self.manifest("alice", [dict(item, dataset_split="") for item in self.rows])
        self.command("alice", "reserve", "one")
        self.command("bob", "reserve", "two")
        for row in self.state["runs"].values():
            for key in ("sample_schema", "sample_rules_sha256", "sample_aliases"):
                del row[key]
        self.parser.set_defaults(sample_rules={"toy": ("train", "pinned")})
        for actor, run_id in (("alice", "one"), ("bob", "two")):
            blocked = self.command(actor, "verify-run", run_id)
            self.assertFalse(blocked["allowed"])
            self.assertIn("Same experiment", " ".join(blocked["blockers"]))

    def pilot(self, actor, split="pilot"):
        spec = dict(
            source="pilot.jsonl",
            role="pilot",
            timing="prospective",
            independent=True,
            checks=[dict(kind="positive_control", field="ok", stat="rate", ge=0.5)],
        )
        (self.root / actor / "feasibility.json").write_text(json.dumps(spec))
        path = self.root / actor / "pilot.jsonl"
        path.write_text(
            "".join(
                json.dumps(dict(dataset="toy", split=split, sample_id=i, ok=1)) + "\n"
                for i in range(20)
            )
        )
        self.plan(actor, feasibility="feasibility.json")
        return path

    def test_declared_pilot_frozen_and_protected_across_runs(self):
        pilot = self.pilot("alice")
        report = self.command("alice", "reserve", "one")
        self.assertTrue(report["feasibility"]["allowed"])
        self.assertTrue(self.command("alice", "verify-run", "one")["allowed"])
        row = self.state["runs"]["one"]
        self.assertIn("feasibility_sha256", row)
        self.assertNotIn("checks", json.dumps(row))
        self.manifest("bob", [dict(item, dataset_split="pilot") for item in self.rows])
        self.plan("bob", usage=[self.use("confirmation")])
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        pilot.write_text(pilot.read_text().replace('"ok": 1', '"ok": 0'))
        self.assertFalse(self.command("alice", "verify-run", "one")["allowed"])
        self.assertFalse(self.command("alice", "check-run")["feasibility"]["allowed"])

    def test_protected_pilot_measurements_are_withheld(self):
        self.manifest(
            "alice", [dict(item, dataset_split="pilot") for item in self.rows]
        )
        self.plan("alice", usage=[self.use("confirmation")])
        self.state["members"]["alice"]["mode"] = "independent"
        self.command("alice", "reserve", "private-reservation")
        self.pilot("bob")
        report = self.command("bob", "check-run")
        self.assertFalse(report["allowed"])
        self.assertEqual(report["feasibility"]["checks"], [])
        self.assertNotIn("private-reservation", json.dumps(report))
        self.assertNotIn("estimate", json.dumps(report))

    def test_regrouped_manifest_and_changed_replication_ancestor(self):
        self.command("alice", "reserve", "one")
        self.finish()
        self.plan("bob", usage=[self.use("training", 0, 2), self.use("training", 2, 4)])
        self.assertFalse(self.command("bob", "check-run")["allowed"])
        self.command("bob", "reserve", "two", "--replicate-of", "one")
        self.finish("two", actor="bob")
        self.command("bob", "reserve", "three", "--replicate-of", "two")
        self.assertNotIn("source is incomplete", self.warnings("three"))
        (self.root / "alice/method.py").write_text("pass")
        self.assertIn("source is incomplete", self.warnings("three"))

    def test_json_samples_cannot_be_bypassed_by_a_renamed_export(self):
        self.command("alice", "reserve", "one")
        (self.root / "bob/subset.json").write_text(
            json.dumps(
                {
                    "samples": [
                        {"task": "toy", "split": "train", "doc": "2", "kind": "mc"}
                    ]
                }
            )
        )
        self.plan(
            "bob", usage=[dict(self.use("confirmation", 0, 1), source="subset.json")]
        )
        report = self.command("bob", "check-run")
        self.assertFalse(report["allowed"])
        self.assertFalse(report["matches"][0]["same_samples"])
        self.assertEqual(report["matches"][0]["shared_samples"], 1)

    def test_reject_unbounded_linked_or_incomplete_inputs(self):
        (self.root / "alice/link").symlink_to("method.py")
        with (self.root / "alice/large").open("wb") as stream:
            stream.truncate(runs.MAX_FILE + 1)
        for fields in (
            {"implementation": ["../config.json"]},
            {"implementation": ["link"]},
            {"implementation": ["large"]},
            {"usage": []},
            {"usage": [self.use("typo")]},
            {"usage": [self.use("exploration", 0, 5)]},
            {"usage": [dict(self.use("training"), reserve=True)]},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.plan("alice", **fields)
                self.command("alice", "reserve", "one")
        self.assertFalse(self.state["runs"])

    def test_two_writers_and_read_only_exit_code(self):
        cli = [
            sys.executable,
            str(Path(runs.__file__).with_name("forge.py")),
            "team",
            "--root",
            str(self.root),
            "--json",
        ]
        for actor in self.state["members"]:
            subprocess.run(
                cli + ["register", actor, actor], check=True, capture_output=True
            )
        writers = [
            subprocess.Popen(
                cli
                + ["--as", name, "reserve", name, "--plan", f"{name}/aris-plan.json"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for name in self.state["members"]
        ]
        messages = [process.communicate(timeout=30) for process in writers]
        self.assertEqual(sorted(p.returncode for p in writers), [0, 1], messages)
        board = self.root / FILE
        before = board.read_bytes()
        self.assertEqual(len(json.loads(before)["runs"]), 1)
        result = subprocess.run(
            cli + ["--as", "alice", "check-run", "--plan", "alice/aris-plan.json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["allowed"])
        self.assertEqual(board.read_bytes(), before)
        owner = next(iter(json.loads(before)["runs"]))
        verify = cli + ["--as", owner, "verify-run", owner]
        result = subprocess.run(verify, capture_output=True, text=True, check=True)
        self.assertTrue(json.loads(result.stdout)["allowed"])
        (self.root / owner / "method.py").write_text("pass")
        result = subprocess.run(verify, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["allowed"])
        self.assertEqual(board.read_bytes(), before)
