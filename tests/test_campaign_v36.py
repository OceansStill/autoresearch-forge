"""Offline CLI coverage for native campaign recovery and preregistered trials."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import forge_training as train


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve() / "my project"
        for folder in ("handoffs", "research-wiki"):
            (self.project / folder).mkdir(parents=True)
        (self.project / "question.md").write_text("Do added features help?")
        train.save(self.project / "forge-plan.json", {"workflow": "architecture"})
        self.run_dir = self.project.parent / "native run"
        self.task = self.run_dir / "task"
        self.task.mkdir(parents=True)
        (self.task / "task.md").write_text("Synthetic fixture")
        self.search = self.run_dir / "investigation"
        self.search.mkdir()
        self.final = self.run_dir / "final_evaluation"
        self.training = self.project / "training"

    def cli(self, action, *args, group="train", fails=False):
        result = subprocess.run(
            [
                sys.executable,
                train.ROOT / "forge.py",
                group,
                action,
                self.project,
                *map(str, args),
            ],
            capture_output=True,
            text=True,
            env=dict(os.environ, RESEARCH_PLUGIN_HOME=str(self.project / "missing")),
        )
        if fails:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if "--json" in args else result.stdout

    def inspect(self, *args, **kwargs):
        return self.cli("campaign", self.run_dir, "--json", *args, **kwargs)

    def complete(self, winner=True):
        best = (
            {"correct": True, "combined_score": 0.8}
            if winner
            else {"correct": None, "combined_score": None}
        )
        train.save(self.search / "best_program_manifest.json", best)
        train.save(
            self.run_dir / ".investigation_completion.json",
            {
                "schema_version": 1,
                "status": "completed",
                "outcome": "winner" if winner else "completed_no_winner",
                "manifest_sha256": sha256(train.encode(best)).hexdigest(),
            },
        )

    def test_latest_session_and_workers_are_separate_and_read_only(self):
        events = self.run_dir / "pipeline_events.jsonl"
        events.write_text(
            '{"event":"pipeline_start"}\n'
            '{"event":"phase_end","fields":{"phase_name":"ablations","status":"failed"}}\n'
            '{"event":"pipeline_end","fields":{"status":"failed"}}\n'
            '{"event":"pipeline_start","fields":{"execution.max_idea_cycles":3}}\n'
            '{"event":"phase_start","fields":{"phase_name":"investigation"}}\n'
        )
        for cycle in (1, 2):
            folder = self.search / f"worker_01/round_{cycle:03d}"
            folder.mkdir(parents=True)
            train.save(
                folder / "outer_state.json",
                {
                    "current_cycle": cycle,
                    "failure_streak": 1,
                    "best_combined_score": 0.5,
                    "best_correct": True,
                },
            )
            (folder / "attempts_history.jsonl").write_text(
                '{"attempt_status":"failed"}\n' * cycle
            )
        before = {p: p.read_bytes() for p in self.run_dir.rglob("*") if p.is_file()}
        data = self.inspect()
        self.assertEqual(data["next_action"], "monitor")
        self.assertEqual(
            data["pipeline"],
            {
                "sessions": 2,
                "cycle_budget": 3,
                "status": "open",
                "phases": {"investigation": "started"},
            },
        )
        self.assertEqual(
            [row["attempts"] for row in data["workers"]], [{"failed": 1}, {"failed": 2}]
        )
        self.assertIn("worker_01/round_002", self.cli("campaign", self.run_dir))
        self.assertEqual(data["workers"][0]["best_search_score"], 0.5)
        self.assertTrue(data["workers"][0]["best_correct"])
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.run_dir.rglob("*") if p.is_file()}
        )
        self.assertFalse(self.training.exists())

    def test_partial_append_waits_and_malformed_row_fails(self):
        history = self.search / "attempts_history.jsonl"
        history.write_text('{"attempt_status":"failed"}\n{"attempt_status":')
        data = self.inspect()
        self.assertEqual(data["next_action"], "monitor")
        self.assertEqual(data["partial_journals"], [str(history)])
        history.write_text("{oops\n")
        self.assertIn("Invalid journal row", self.inspect(fails=True))

    def test_recovery_needs_real_native_validation(self):
        self.assertEqual(self.inspect()["next_action"], "inspect_search")
        train.save(self.search / "outer_state.json", {"current_cycle": 1})
        self.assertEqual(self.inspect()["next_action"], "check_checkpoint")
        self.assertIn("pinned", self.inspect("--check-native", fails=True))
        self.assertFalse(self.training.exists())

    def test_receipt_and_fallback_never_claim_a_frozen_winner(self):
        self.complete(winner=False)
        train.save(
            self.run_dir / ".downstream_selection.json", {"selection_kind": "baseline"}
        )
        data = self.inspect()
        self.assertEqual(data["reported_search_outcome"], "completed_no_winner")
        self.assertEqual(data["selection"], "unchecked")
        self.assertEqual(data["next_action"], "check_selection")
        train.save(self.search / "best_program_manifest.json", {"combined_score": 1})
        self.assertIn("stale", self.inspect(fails=True))

    def test_once_only_invocation_and_unverified_metrics(self):
        self.complete()
        self.final.mkdir()
        train.save(self.final / "invocation.json", {"status": "started"})
        data = self.inspect("--check-native")
        self.assertTrue(data["invocation_present"])
        self.assertEqual(data["next_action"], "inspect_final")
        self.assertEqual(data["final_evaluation"], "incomplete")
        train.save(
            self.final / "final_manifest.json",
            {"outcome": "qualified", "metrics": {"private_score": 123}},
        )
        data = self.inspect()
        self.assertEqual(data["next_action"], "verify_final")
        self.assertEqual(data["final_evaluation"], "unverified")
        self.assertNotIn("private_score", json.dumps(data))
        self.assertIn("pinned", self.inspect("--check-native", fails=True))
        self.assertFalse(self.training.exists())

    def test_prior_exposure_survives_a_new_round_or_lost_invocation(self):
        self.complete()
        train.save(self.task / "task_contract.json", {"fixture": "holdout-a"})
        self.final.mkdir()
        invocation = self.final / "invocation.json"
        train.save(invocation, {"status": "started"})
        self.cli("import-v3", self.run_dir)
        invocation.unlink()
        self.assertEqual(self.inspect()["next_action"], "review_reuse")
        other = self.run_dir.with_name("next round")
        (other / "task").mkdir(parents=True)
        (other / "task/task.md").write_text("Synthetic fixture")
        contract = other / "task/task_contract.json"
        train.save(contract, {"fixture": "holdout-a"})
        data = self.cli("campaign", other, "--json")
        self.assertEqual(data["next_action"], "review_reuse")
        self.assertEqual(len(data["prior_final_indexes"]), 1)
        train.save(contract, {"fixture": "holdout-b"})
        self.assertEqual(
            self.cli("campaign", other, "--json")["prior_final_indexes"], []
        )

    def test_redirected_artifacts_are_rejected(self):
        self.complete()
        self.final.symlink_to(self.task, target_is_directory=True)
        self.assertIn("run-local", self.inspect(fails=True))
        self.assertIn("run-local", self.cli("import-v3", self.run_dir, fails=True))
        self.final.unlink()
        (self.search / "worker_00").symlink_to(self.project, target_is_directory=True)
        self.assertIn("run-local", self.inspect(fails=True))

    def test_freeze_fingerprint_binds_decision_inputs_and_excludes_later_results(self):
        self.complete()
        self.assertIn(
            "--verify-final",
            self.cli("import-v3", self.run_dir, "--expect-frozen", "old", fails=True),
        )
        self.assertFalse(self.training.exists())
        context = train.project_context(self.project)
        search = dict(
            train.import_v3(self.run_dir, verify=False),
            task_tree_sha256="task",
            program_tree_sha256="program",
            validator_revision="fixture",
        )
        fingerprint = train.frozen_id(context, search)
        paths = search["paths"]
        final = dict(
            search, paths={**paths, "final_evaluation/final_manifest.json": "result"}
        )
        self.assertEqual(fingerprint, train.frozen_id(context, final))
        for key in (
            "source",
            "validator_revision",
            "reported_search_outcome",
            "task_tree_sha256",
            "program_tree_sha256",
        ):
            self.assertNotEqual(
                fingerprint, train.frozen_id(context, dict(search, **{key: "changed"}))
            )
        changed = dict(
            search, paths={**paths, "investigation/attempts_history.jsonl": "new"}
        )
        self.assertNotEqual(fingerprint, train.frozen_id(context, changed))
        self.assertNotEqual(
            fingerprint, train.frozen_id(dict(context, workflow="optimizer"), search)
        )

    def test_candidate_is_bound_before_training_and_rechecked(self):
        self.assertIn(
            "candidate", self.cli("init", "--candidate", "gate", "--demo", fails=True)
        )
        self.assertFalse(self.training.exists())
        source = self.project / "handoffs/hypothesis.md"
        source.write_text("Preserve the gate.")
        self.cli(
            "candidate",
            "gate",
            "--operation",
            "Gate",
            "--assumption",
            "Independent features",
            "--prediction",
            "Lower error",
            "--horizon",
            "32 to 128",
            "--source",
            "handoffs/hypothesis.md",
            group="evidence",
        )
        self.cli("init", "--candidate", "gate", "--demo")
        plan = self.cli("plan", "--json")
        card = next((self.project / "research-wiki/forge").glob("*.json"))
        self.cli("run", "--index", 0)
        report = self.cli("report", "--json")
        root = self.training / "runs" / plan["study_id"]
        snapshot = (root / "report.json").read_bytes()
        for data in (
            plan["study"],
            *plan["trials"],
            train.read(root / "0/request.json"),
            train.read(root / "0/receipt.json"),
            report,
        ):
            self.assertEqual(data["track"], "gate")
            self.assertEqual(data["candidate_record"], card.stem)
        source.write_text("Replace the gate.")
        for action in ("plan", "run", "slurm"):
            self.assertIn("candidate", self.cli(action, fails=True))
        self.assertEqual(self.cli("report", "--json")["status"], "historical")
        self.assertEqual((root / "report.json").read_bytes(), snapshot)
        self.assertFalse((root / "array.sh").exists())

    def test_partial_candidate_binding_is_not_a_legacy_study(self):
        self.cli("init", "--demo")
        study = self.training / "study.json"
        train.save(study, dict(train.read(study), track="gate"))
        self.assertIn("candidate_record", self.cli("plan", fails=True))
