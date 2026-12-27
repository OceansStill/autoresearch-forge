"""Native draft, inert evidence and optional CPU probes. No search or training."""

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge_training as train
from training import prepare_v3
from training.causal_lm import check_signature


class TaskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name).resolve() / "study folder"
        (self.project / "handoffs").mkdir(parents=True)
        (self.project / "question.md").write_text("Do gates help?")
        train.save(self.project / "forge-plan.json", {"workflow": "architecture"})

    def invoke(self, action, *args, ok=True):
        result = subprocess.run(
            [
                sys.executable,
                train.ROOT / "forge.py",
                "train",
                action,
                self.project,
                *args,
            ],
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if not ok:
            return result.stderr
        return json.loads(result.stdout) if "--json" in args else result.stdout

    def test_draft_is_bound_repeatable_and_does_not_launch_search(self):
        self.invoke("init", "--demo", "--learning-window", "32", "512")
        args = ("prepare-v3", "--cycles", "2", "--json")
        data = self.invoke(*args)
        self.assertEqual(data, self.invoke(*args))
        self.assertEqual(data["study_id"], self.invoke("plan", "--json")["study_id"])
        self.assertEqual(data["planned_window_coverage"]["status"], "uncovered")
        self.assertIn("--dry-run", data["preview_command"])
        self.assertNotIn("final_evaluation", data["phases"])
        self.assertFalse(Path(data["run_dir"]).exists())
        self.assertFalse((self.project / "training/runs").exists())
        task = Path(data["task_dir"]) / "task.md"
        self.assertEqual(train.digest_file(task), data["task_sha256"])
        for phrase in (
            "Do gates help?",
            "combined_score",
            "negative mean",
            "512",
            "control",
        ):
            self.assertIn(phrase, task.read_text())
        self.assertNotIn("synthetic-holdout", task.read_text())
        task.write_text("edited")
        self.assertIn("changed native task", self.invoke(*args, ok=False))
        self.assertEqual(task.read_text(), "edited")

    def test_optimizer_method_requires_opt_in_and_never_executes(self):
        self.invoke("init", "--kind", "optimizer", "--demo")
        folder = self.project / "training"
        source = b"raise RuntimeError('must never run')\ndef make_optimizer(params, lr): pass\n"
        (folder / "candidate.py").write_bytes(source)
        study = train.read(folder / "study.json")
        study.update(implementation_sha256=sha256(source).hexdigest())
        train.save(folder / "study.json", study)
        args = ("prepare-v3", "--cycles", "1", "--json")
        for flags in ([], ["--include-method"]):
            data = self.invoke(*args, *flags)
            text = (Path(data["task_dir"]) / "task.md").read_text()
            self.assertIn("candidate optimizer", text)
            self.assertEqual("must never run" in text, bool(flags))
        (folder / "candidate.py").write_bytes(b"edited")
        self.assertIn("implementation changed", self.invoke(*args, ok=False))

    def test_no_new_output_for_invalid_limit_or_linked_directory(self):
        self.invoke("init", "--demo")
        folder = self.project / "training/v3"
        self.assertIn("positive", self.invoke("prepare-v3", "--cycles", "0", ok=False))
        self.assertFalse(folder.exists())
        folder.symlink_to(self.project / "handoffs", target_is_directory=True)
        self.assertIn("linked", self.invoke("prepare-v3", "--cycles", "2", ok=False))
        self.assertFalse(list((self.project / "handoffs").iterdir()))

    def test_native_preview_checks_actual_dry_run_events(self):
        start = dict(
            dry_run=True,
            phases=prepare_v3.PHASES,
            **{"paths.results_dir": "example", "execution.max_idea_cycles": 2},
        )
        events = [dict(event="pipeline_start", fields=start)] + [
            dict(event="phase_start", fields=dict(phase_name=name))
            for name in prepare_v3.PHASES
        ]
        command = ["agsci", "run", "--dry-run"]
        with (
            patch.object(
                prepare_v3, "native_runtime", return_value=(self.project, "pin")
            ),
            patch.object(subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            for dry in (True, False):
                start["dry_run"] = dry
                run.return_value.stdout = "\n".join(map(json.dumps, events))
                if dry:
                    data = prepare_v3.native_preview(command, 2, Path("example"))
                    self.assertEqual(data["native_preview"], start)
                    self.assertEqual(run.call_args.args[0][-2:], command[1:])
                else:
                    with self.assertRaisesRegex(ValueError, "Unexpected"):
                        prepare_v3.native_preview(command, 2, Path("example"))

    def test_campaign_keeps_verified_usage_and_episode_status_without_metrics(self):
        run = self.project / "inert"
        for name in ("task", "investigation", "final_evaluation"):
            (run / name).mkdir(parents=True)
        (run / "task/task.md").write_text("Fixture")
        train.save(run / "investigation/best_program_manifest.json", {})
        train.save(
            run / ".investigation_completion.json",
            dict(
                schema_version=1,
                status="completed",
                outcome="winner",
                manifest_sha256=sha256(train.encode({})).hexdigest(),
            ),
        )
        train.save(run / "final_evaluation/invocation.json", {})
        train.save(
            run / "final_evaluation/final_manifest.json", dict(outcome="qualified")
        )
        self.assertNotIn("compute_usage", train.import_v3(run, False))
        for status in ("available", "unavailable"):
            verified = dict(
                validator_revision="pin",
                task_tree_sha256="task",
                program_tree_sha256="program",
                final_evaluation="qualified",
                evaluation_evidence=dict(status=status),
                compute_usage=dict(elapsed_seconds=1),
                sealed_metrics=dict(private_metric=0.45),
            )
            with patch.object(train, "native_check", return_value=verified):
                report = train.campaign(self.project, run, True)
            self.assertEqual(report["evaluation_evidence"]["status"], status)
            self.assertEqual(report["compute_usage"], verified["compute_usage"])
            self.assertNotIn("private_metric", json.dumps(report))

    def test_static_signature(self):
        for args in ("a", "a,b,c", "a,b,*,c"):
            with self.assertRaisesRegex(ValueError, "two positional"):
                check_signature(f"def combine({args}): pass", "combine", "test.py")
        check_signature("def combine(a,b,c=0): pass", "combine", "test.py")


@unittest.skipUnless(importlib.util.find_spec("torch"), "Optional CPU tensor probes")
class TensorTests(unittest.TestCase):
    def test_layernorm_future_dependence_in_either_input(self):
        import torch
        from training.probe import architecture_probe

        torch.set_num_threads(1)

        def leak(x):
            return torch.nn.functional.layer_norm(x, (x.size(-1),)).mean(
                1, keepdim=True
            )

        for operation, expected in (
            (lambda a, b: a.sigmoid() * b, set()),
            (lambda a, b: a.cumsum(1) * b, set()),
            (lambda a, b: leak(a).sigmoid() * b, {"a"}),
            (lambda a, b: leak(b).sigmoid() * a, {"b"}),
            (lambda a, b: a + b if torch.is_grad_enabled() else leak(b) * a, {"b"}),
        ):
            _, _, report = architecture_probe(operation, 128)
            checks = report["prefix_checks"]
            self.assertEqual(len(checks), 20)
            self.assertEqual(report["earlier_outputs_changed"], bool(expected))
            self.assertEqual({r["input"] for r in checks if r["changed"]}, expected)

    def test_invalid_hooks(self):
        from training.probe import architecture_probe, optimizer_probe

        for operation in (
            lambda a, b: a[:, 0],
            lambda a, b: a.detach(),
            lambda a, b: a / 0,
        ):
            with self.assertRaises(ValueError):
                architecture_probe(operation, 4)
        with self.assertRaisesRegex(ValueError, "zero_grad"):
            optimizer_probe(lambda params, lr: None, 0.1)
