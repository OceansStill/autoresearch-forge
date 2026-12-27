"""Offline setup and readiness tests. No dependency on PyTorch or a scheduler."""

import json
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build import ROOT

CLI = [sys.executable, ROOT / "forge.py"]
LM = [sys.executable, ROOT / "training/causal_lm.py"]


class ByteStudyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.project = self.home / "new study"
        self.run_cli(
            CLI
            + [
                "init",
                self.project,
                "--question",
                "New architecture",
                "--workflow",
                "architecture",
            ]
        )
        self.setup_args = LM + [self.project, "--synthetic", "--length", "8"]
        for i, name in enumerate(("train", "validation", "holdout")):
            self.setup_args += ["--" + name, name]
            (self.project / name).write_bytes(bytes([i]) * 77)

    def run_cli(self, cmd, *, ok=True):
        result = subprocess.run(
            cmd,
            cwd=self.home,
            env=dict(os.environ, HOME=str(self.home)),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout if ok else result.stderr

    def test_plan_uses_matching_inputs_and_hides_holdout(self):
        self.run_cli(self.setup_args)
        result = json.loads(
            self.run_cli(CLI + ["train", "plan", self.project, "--json"])
        )
        self.assertEqual(len(result["trials"]), 12)
        self.assertEqual(result["study"]["project_context"]["workflow"], "architecture")
        for job in result["trials"]:
            self.assertTrue(job["synthetic"])
            self.assertEqual(set(job["tuning"]["data_hashes"]), {"train", "validation"})
            self.assertNotIn("holdout", json.dumps(job))
        self.assertFalse((self.project / "training/runs").exists())
        self.assertIn("Preserving", self.run_cli(self.setup_args, ok=False))

    def test_bind_the_byte_study_to_the_registered_operation(self):
        config = self.setup_args + ["--candidate", "multiply"]
        self.run_cli(config, ok=False)
        self.assertFalse((self.project / "training").exists())
        record = self.run_cli(
            CLI
            + [
                "evidence",
                "candidate",
                self.project,
                "multiply",
                "--operation",
                "multiplicative SiLU",
                "--assumption",
                "interaction matters",
                "--prediction",
                "lower loss versus additive SiLU",
                "--horizon",
                "step 1000",
            ]
        ).split()[0]
        self.run_cli(config)
        plan = json.loads(self.run_cli(CLI + ["train", "plan", self.project, "--json"]))
        self.assertEqual(plan["study"]["candidate_record"], record)
        for trial in plan["trials"]:
            self.assertEqual(trial["track"], "multiply")
            self.assertEqual(trial["candidate_record"], record)

    def test_prediction_window_on_optimizer_configuration(self):
        args = self.setup_args + ["--kind", "optimizer", "--learning-window"]
        self.assertIn("learning_window", self.run_cli(args + ["8", "8"], ok=False))
        self.assertFalse((self.project / "training").exists())
        self.run_cli(args + ["500", "2000"])
        plan = json.loads(self.run_cli(CLI + ["train", "plan", self.project, "--json"]))
        self.assertEqual(plan["study"]["learning_window"], [500, 2000])
        self.assertEqual(plan["planned_window_coverage"]["status"], "uncovered")
        self.assertEqual(plan["study"]["horizons"], [100, 500, 1000])
        self.assertFalse((self.project / "training/runs").exists())

    def test_custom_method_is_frozen_without_importing_it(self):
        method = self.project / "operation.py"
        method.write_text(
            "raise RuntimeError('not at setup')\ndef combine(a,b): return a - b\n"
        )
        digest = sha256(method.read_bytes()).hexdigest()
        self.run_cli(self.setup_args + ["--implementation", method.name])
        method.write_text("def combine(a,b): return a + b\n")
        plan = json.loads(self.run_cli(CLI + ["train", "plan", self.project, "--json"]))
        self.assertEqual(plan["study"]["implementation_sha256"], digest)
        self.assertEqual({t["implementation_sha256"] for t in plan["trials"]}, {digest})
        self.run_cli(CLI + ["train", "slurm", self.project])
        folder = self.project / "training"
        config = folder / "study.json"
        config.write_text(
            json.dumps(
                {k: v for k, v in plan["study"].items() if k != "implementation_sha256"}
            )
        )
        self.assertIn(
            "revision differs",
            self.run_cli(CLI + ["train", "plan", self.project], ok=False),
        )
        config.write_text(json.dumps(plan["study"]))
        frozen = folder / "runs" / plan["study_id"] / "candidate.py"
        self.assertEqual(sha256(frozen.read_bytes()).hexdigest(), digest)
        frozen.write_text("changed")
        self.assertIn(
            "implementation changed",
            self.run_cli(CLI + ["train", "report", self.project], ok=False),
        )
        (folder / "candidate.py").write_text("changed")
        self.assertIn(
            "implementation changed",
            self.run_cli(CLI + ["train", "plan", self.project], ok=False),
        )

    def test_optimizer_uses_its_own_matched_control(self):
        method = self.project / "opt.py"
        args = self.setup_args + [
            "--kind",
            "optimizer",
            "--implementation",
            method.name,
        ]
        method.write_text("def combine(a,b): return a + b\n")
        self.assertIn("make_optimizer", self.run_cli(args, ok=False))
        method.write_text("def make_optimizer(params,lr): return None\n")
        self.run_cli(args)
        study = json.loads((self.project / "training/study.json").read_text())
        self.assertIn("candidate update norm", study["variants"]["control"])
        self.assertIn("make_optimizer", study["variants"]["candidate"])

    def test_data_files_cannot_supply_python_code(self):
        os.link(self.project / "holdout", self.project / "impl.py")
        for name in ("train", "validation", "holdout", "impl.py"):
            result = self.run_cli(
                self.setup_args + ["--implementation", name], ok=False
            )
            self.assertIn("separate from every data split", result)
            self.assertFalse((self.project / "training").exists())

    def test_separate_splits_and_trainer_dimensions(self):
        self.assertIn(
            "divisible", self.run_cli(self.setup_args + ["--width", "5"], ok=False)
        )
        self.assertIn(
            "disjoint", self.run_cli(self.setup_args + ["--holdout", "train"], ok=False)
        )
        (self.project / "validation").write_bytes((self.project / "train").read_bytes())
        self.assertIn("identical", self.run_cli(self.setup_args, ok=False))
        self.assertFalse((self.project / "training").exists())

    def test_doctor_distinguishes_missing_synthetic_and_old_studies(self):
        check = CLI + ["doctor", self.project, "--stage", "results", "--json"]

        def status(ok=False):
            result = subprocess.run(
                check, capture_output=True, text=True, cwd=self.home
            )
            self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
            return json.loads(result.stdout)[0]

        self.assertEqual(status()["status"], "needs-input")
        self.run_cli(self.setup_args)
        self.assertIn("Synthetic fixture", status(ok=True)["detail"])
        self.run_cli(CLI + ["replan", self.project, "--workflow", "optimizer"])
        self.assertEqual(status()["status"], "check-study")
