"""Offline native-final routing. The tests never execute a search or evaluator."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import forge_training as train


class NativeFinalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.project = root / "project"
        (self.project / "training/imports").mkdir(parents=True)
        (self.project / "question.md").write_text("Example")
        self.run_dir = root / "native run"
        self.setup_task(self.run_dir)
        self.final = self.run_dir / "outputs/sealed final"
        self.events = self.run_dir / "pipeline_events.jsonl"

    def setup_task(self, run):
        (run / "task").mkdir(parents=True)
        (run / "task/task.md").write_text("Fixture")
        train.save(run / "task/task_contract.json", {"task": "example"})
        (run / "investigation").mkdir()
        best = {"correct": True, "combined_score": 0.5}
        train.save(run / "investigation/best_program_manifest.json", best)
        train.save(
            run / ".investigation_completion.json",
            {
                "schema_version": 1,
                "status": "completed",
                "outcome": "winner",
                "manifest_sha256": sha256(train.encode(best)).hexdigest(),
            },
        )

    def record_final(self, folder, *, invoked_only=False):
        folder.mkdir(parents=True)
        train.save(folder / "invocation.json", {"status": "started"})
        if not invoked_only:
            train.save(
                folder / "final_manifest.json",
                {
                    "outcome": "qualified",
                    "metrics": {"sealed_score": 0.75},
                },
            )

    def completed(self):
        self.events.write_text(
            '{"event":"pipeline_start"}\n'
            '{"event":"phase_end","fields":{"phase_name":"final_evaluation",'
            '"status":"completed","outcome":"qualified"}}\n'
            '{"event":"pipeline_end","fields":{"status":"completed"}}\n'
        )

    def retain(self, index):
        index["project_context"] = train.project_context(self.project)
        train.save(train.import_path(self.project, index), index)

    def test_custom_path_survives_verification_and_reuse_without_revealing_scores(self):
        hashes = dict(
            validator_revision="example",
            task_tree_sha256="task",
            program_tree_sha256="program",
        )
        with patch.object(
            train, "native_check", return_value=dict(hashes, selection="frozen")
        ):
            before = train.campaign(self.project, self.run_dir, True)
        self.assertEqual(before["next_action"], "review_final")
        self.record_final(self.final)
        self.completed()
        plain = train.import_v3(self.run_dir, verify=False)
        self.assertEqual(plain["final_evaluation"], "unverified")
        self.assertEqual(plain["final_dir"], "outputs/sealed final")
        for name in train.FINAL_FILES:
            self.assertEqual(
                plain["paths"][f"outputs/sealed final/{name}"],
                train.digest_file(self.final / name),
            )
        self.retain(plain)
        other = self.run_dir.with_name("next")
        self.setup_task(other)
        next_round = train.campaign(self.project, other)
        self.assertEqual(next_round["next_action"], "review_reuse")
        self.assertEqual(len(next_round["prior_final_indexes"]), 1)
        verified = dict(
            hashes, final_evaluation="qualified", sealed_metrics={"sealed_score": 0.75}
        )
        with patch.object(train, "native_check", return_value=verified) as validator:
            self.retain(train.import_v3(self.run_dir, verify=True))
            validator.assert_called_once_with(self.run_dir, final_dir=self.final)
            validator.reset_mock()
            report = train.campaign(self.project, self.run_dir, True)
            validator.assert_called_once_with(self.run_dir, final_dir=self.final)
        self.assertEqual(report["final_evaluation"], "qualified")
        self.assertEqual(report["frozen_id"], before["frozen_id"])
        self.assertEqual(report["next_action"], "review_outcome")
        self.assertNotIn("sealed_score", json.dumps(report))

    def test_invocation_only_blocks_retry_and_survives_removal(self):
        self.record_final(self.final, invoked_only=True)
        self.assertEqual(
            train.campaign(self.project, self.run_dir, True)["next_action"],
            "inspect_final",
        )
        self.retain(train.import_v3(self.run_dir, verify=False))
        (self.final / "invocation.json").unlink()
        self.assertEqual(
            train.campaign(self.project, self.run_dir)["next_action"], "review_reuse"
        )

    def assert_conflict(self):
        with patch.object(train, "native_check") as validator:
            report = train.campaign(self.project, self.run_dir, True)
            self.assertEqual(report["next_action"], "inspect_final")
            self.assertEqual(report["final_evaluation"], "conflict")
            self.assertIn("paths.final_evaluation_dir", report["guidance"])
            self.assertNotIn("sealed_score", json.dumps(report))
            with self.assertRaisesRegex(ValueError, "paths.final_evaluation_dir"):
                train.import_v3(self.run_dir, verify=True)
            validator.assert_not_called()
        plain = train.import_v3(self.run_dir, verify=False)
        self.assertEqual(plain["final_evaluation"], "conflict")
        self.retain(plain)

    def test_missing_final_after_restart_is_a_conflict_even_in_next_round(self):
        self.completed()
        with self.events.open("a") as stream:
            stream.write('{"event":"pipeline_start"}\n')
        self.assert_conflict()
        other = self.run_dir.with_name("next")
        self.setup_task(other)
        self.assertEqual(
            train.campaign(self.project, other)["next_action"], "review_reuse"
        )

    def test_duplicate_directories_never_select_default_or_most_recent(self):
        self.record_final(self.run_dir / "final_evaluation")
        self.record_final(self.final)
        self.assert_conflict()

    def test_custom_subdirectory_does_not_count_its_parent_twice(self):
        self.record_final(self.run_dir / "final_evaluation/first")
        self.completed()
        report = train.campaign(self.project, self.run_dir)
        self.assertEqual(report["final_directories"], ["final_evaluation/first"])
        self.assertEqual(report["next_action"], "verify_final")

    def test_journal_disagreement_does_not_disclose_outcome(self):
        self.completed()
        self.record_final(self.final)
        train.save(self.final / "final_manifest.json", {"outcome": "not_qualified"})
        self.assert_conflict()

    def test_legacy_manifest_and_unreadable_outcome(self):
        self.completed()
        self.record_final(self.final)
        manifest = self.final / "final_manifest.json"
        train.save(manifest, {"schema_version": 1, "correct": True})
        self.assertEqual(
            train.campaign(self.project, self.run_dir)["next_action"], "verify_final"
        )
        manifest.write_text("{")
        self.assert_conflict()

    def test_failed_phase_with_retained_manifest_requires_review(self):
        self.record_final(self.final)
        self.events.write_text(
            '{"event":"phase_end","fields":{"phase_name":"final_evaluation","status":"failed"}}\n'
        )
        self.assert_conflict()

    def test_new_directory_during_verification_invalidates_snapshot(self):
        self.record_final(self.final)

        def changed(*args, **kwargs):
            self.record_final(self.run_dir / "second")
            return {"final_evaluation": "qualified"}

        with patch.object(train, "native_check", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "changed"):
                train.import_v3(self.run_dir, verify=True)

    def test_never_scans_task_program_or_linked_output(self):
        self.completed()
        self.record_final(self.run_dir / "task/resources/final")
        self.record_final(self.run_dir / "investigation/best_program")
        self.setup_task(self.run_dir / "archive")
        self.record_final(self.run_dir / "archive/sealed_final")
        self.record_final(self.project / "outside")
        (self.run_dir / "redirect").symlink_to(self.project / "outside")
        self.assert_conflict()
        self.assertFalse(
            train.campaign(self.project, self.run_dir)["invocation_present"]
        )

    def test_symlinked_invocation_rejected(self):
        self.final.mkdir(parents=True)
        (self.final / "invocation.json").symlink_to(self.run_dir / "task/task.md")
        with self.assertRaisesRegex(ValueError, "run-local"):
            train.import_v3(self.run_dir, verify=False)
