"""End-to-end offline training checks with temporary, synthetic data only."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import forge_training as train


class TrainingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "study folder"
        (self.project / "handoffs").mkdir(parents=True)
        (self.project / "question.md").write_text("Example")
        (self.project / "forge-plan.json").write_text('{"workflow":"architecture"}')
        self.folder = self.project / "training"
        self.parser = argparse.ArgumentParser()
        train.register(self.parser.add_subparsers())

    def call(self, action, *args):
        stream = StringIO()
        opts = self.parser.parse_args(
            ["train", action, str(self.project), *map(str, args)]
        )
        with redirect_stdout(stream):
            opts.handler(opts)
        return json.loads(stream.getvalue()) if "--json" in args else stream.getvalue()

    def test_public_train_command(self):
        cmd = [sys.executable, str(train.ROOT / "forge.py"), "train"]
        subprocess.run(
            [*cmd, "init", self.project, "--demo"], check=True, capture_output=True
        )
        run = subprocess.run(
            [*cmd, "plan", self.project, "--json"],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertEqual(json.loads(run.stdout)["study"]["kind"], "architecture")
        self.assertFalse((self.folder / "runs").exists())

    def test_architecture_demo_partial_resume_and_drift(self):
        self.call("init", "--demo")
        p = self.call("plan", "--json")
        self.assertEqual(len(p["trials"]), 12)
        self.assertEqual(p["planned_window_coverage"]["status"], "covered")
        self.assertFalse((self.folder / "runs").exists())
        root = self.folder / "runs" / p["study_id"]
        self.call("run", "--index", 0)
        request = train.read(root / "0/request.json")
        self.assertNotIn("synthetic-holdout", str(request))
        partial = self.call("report", "--json")
        self.assertEqual(partial["status"], "incomplete")
        self.assertEqual(partial["window_coverage"]["status"], "uncovered")
        self.assertFalse(partial["window_coverage"]["matched_steps"])
        self.assertFalse(partial["comparisons"])
        self.assertFalse(partial["development_choices"])
        self.call("run")
        r = self.call("report", "--json")
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["learning_window"], [32, 128])
        self.assertEqual(
            r["window_coverage"],
            {
                "status": "covered",
                "matched_steps": [8, 32, 128],
                "seed_count": 2,
                "limits": [],
            },
        )
        self.assertTrue(r["synthetic"])
        self.assertEqual(r["final_evaluation"], "unmeasured")
        self.assertEqual(r["trials"][0], partial["trials"][0])
        self.assertEqual(len(r["comparisons"]), 6)
        for v, choice in r["development_choices"].items():
            self.assertEqual(
                choice["validation_mean"],
                min(c["means"][v] for c in r["comparisons"] if c["step"] == 128),
            )
        self.assertEqual(len(list(root.glob("report-*.json"))), 2)
        for row in r["comparisons"]:
            self.assertIn(row["step"], [8, 32, 128])
            self.assertEqual(set(row["means"]), {"baseline", "control", "candidate"})
            self.assertEqual([p["seed"] for p in row["paired_deltas"]], [7, 19])
            for ref in ("baseline", "control"):
                key = "candidate_minus_" + ref
                a, b = (p[key] for p in row["paired_deltas"])
                self.assertAlmostEqual((a + b) / 2, row[key])
                self.assertAlmostEqual(abs(a - b) / 2**0.5, row["paired_sd"][key])
        data = root / "0/metrics.jsonl"
        records = [json.loads(line) for line in data.read_text().splitlines()]
        records[0]["value"] += 1
        data.write_text("".join(json.dumps(row) + "\n" for row in records))
        with self.assertRaisesRegex(ValueError, "Trial data changed"):
            self.call("report")

    def test_explicit_window_does_not_expand_the_study(self):
        with self.assertRaisesRegex(ValueError, "learning_window"):
            self.call("init", "--demo", "--learning-window", "0", "60")
        self.assertFalse(self.folder.exists())
        self.call("init", "--demo", "--learning-window", "32", "256")
        plan = self.call("plan", "--json")
        self.assertEqual(plan["study"]["learning_window"], [32, 256])
        self.assertEqual(plan["study"]["horizons"], [8, 32, 128])
        self.assertEqual(plan["planned_window_coverage"]["limits"], ["missing_end"])
        self.assertFalse((self.folder / "runs").exists())

    def test_window_is_advisory_and_counts_distinct_steps(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        study = train.read(path)
        study.update(learning_window=[4, 8], tuning=[{"lr": 0.01}])
        for steps, seeds, status, limits in (
            ([2, 4], [7, 19], "uncovered", ["missing_end"]),
            ([2, 10], [7, 19], "uncovered", ["missing_start", "missing_end"]),
            ([8], [7, 19], "uncovered", ["missing_start", "single_horizon"]),
            ([4, 8], [7], "limited", ["single_seed"]),
        ):
            with self.subTest(steps=steps, seeds=seeds):
                train.save(path, dict(study, seeds=seeds, horizons=steps))
                plan = self.call("plan", "--json")
                self.assertEqual(plan["planned_window_coverage"]["limits"], limits)
                self.assertIn(status, self.call("plan"))
                self.call("run")
                data = self.call("report", "--json")
                self.assertEqual(data["status"], "complete")
                self.assertTrue(data["development_choices"])
                coverage = data["window_coverage"]
                self.assertEqual(coverage["status"], status)
                self.assertEqual(coverage["matched_steps"], steps)
                self.assertEqual(coverage["limits"], limits)
                self.assertIn(status, data["scope"])
                if len(seeds) == 1:
                    summary = self.call("report")
                    self.assertIn("candidate minus control · seed 7", summary)
                    self.assertIn("paired SD unavailable", summary)
                    for row in data["comparisons"]:
                        self.assertEqual(set(row["paired_sd"].values()), {None})

    def test_window_contract_and_existing_study_id(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        study = train.read(path)
        for bad in (8, "8,32", [], [8], [8, 8], [8, 4], [0, 8], [True, 8], [2, 8.5]):
            with (
                self.subTest(bad=bad),
                self.assertRaisesRegex(ValueError, "learning_window"),
            ):
                train.check(dict(study, learning_window=bad))
        train.check(dict(study, learning_window=None))
        del study["learning_window"]
        train.save(path, study)
        trainer = (self.folder / "trainer.py").read_bytes()
        old_id = sha256(train.encode(study) + trainer).hexdigest()[:16]
        self.assertEqual(self.call("plan", "--json")["study_id"], old_id)
        self.call("run", "--expect", old_id)
        data = self.call("report", "--json")
        self.assertEqual(data["study_id"], old_id)
        self.assertEqual(data["status"], "complete")
        self.assertIsNone(data["learning_window"])
        self.assertEqual(data["window_coverage"]["status"], "undeclared")
        self.assertEqual(data["window_coverage"]["matched_steps"], study["horizons"])
        self.assertIn("Longer training", data["scope"])
        self.assertEqual(train.read(path), study)
        train.save(path, dict(study, learning_window=[32, 128]))
        self.assertNotEqual(self.call("plan", "--json")["study_id"], old_id)
        with self.assertRaisesRegex(ValueError, "No runs"):
            self.call("report")

    def test_paired_deltas_keep_opposite_seed_effects_visible(self):
        study = {"seeds": [2, 9], "variants": ["candidate", "baseline", "control"]}
        values = {2: [10, 9, 8], 9: [30, 31, 28]}
        measured = {
            (0, seed, 4, variant): {"value": value}
            for seed, row in values.items()
            for variant, value in zip(study["variants"], row)
        }
        row = train.compare(study, measured, 0, 4)
        key = "candidate_minus_baseline"
        self.assertEqual(row[key], 0)
        self.assertEqual([d[key] for d in row["paired_deltas"]], [1, -1])
        self.assertAlmostEqual(row["paired_sd"][key], 2**0.5)
        self.assertEqual(row["paired_sd"]["candidate_minus_control"], 0)

    def test_optimizer_slurm_is_only_a_script(self):
        self.call("init", "--kind", "optimizer", "--demo")
        p = self.call("plan", "--json")
        root = self.folder / "runs" / p["study_id"]
        self.assertEqual(p["study"]["kind"], "optimizer")
        self.call("slurm")
        script = root / "array.sh"
        subprocess.run(["bash", "-n", script], check=True)
        self.assertIn("#SBATCH --array=0-11", script.read_text())
        self.assertIn(p["study_id"], script.read_text())
        self.assertFalse((root / "0").exists())
        self.call("run", "--index", 1)
        record = json.loads((root / "1/metrics.jsonl").read_text().splitlines()[0])
        self.assertGreater(record["update_norm"], 0)
        with (self.folder / "trainer.py").open("a") as f:
            print("# new trainer revision", file=f)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.call("run", "--expect", p["study_id"])

    def test_undertraining_and_unmatched_evidence(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        study = train.read(path)
        study.update(tuning=[{"lr": 0.01}], seeds=[17])
        train.save(path, study)
        trainer = self.folder / "trainer.py"
        for old, new, status, last in (
            (
                'if step in item["horizons"]:',
                'if step in item["horizons"] and step <= 32:',
                "undertrained",
                32,
            ),
            (
                '"exposure": step,',
                '"exposure": step + (variant=="candidate" and step > 8),',
                "unmatched",
                8,
            ),
            (
                '"compute": step * len(weights),',
                '"compute": step + (variant=="candidate" and step > 8),',
                "unmatched",
                8,
            ),
            ('"order": f"synthetic-v1-', '"order": f"{variant}-', "unmatched", None),
        ):
            with self.subTest(change=old):
                original = train.DEMO.read_text()
                self.assertIn(old, original)
                trainer.write_text(original.replace(old, new))
                self.call("run")
                data = self.call("report", "--json")
                self.assertEqual(data["status"], status)
                self.assertEqual(data["window_coverage"]["status"], "uncovered")
                self.assertIn("missing_end", data["window_coverage"]["limits"])
                self.assertEqual(
                    max((r["step"] for r in data["comparisons"]), default=None), last
                )

    def test_tuning_grid_requires_comparable_budgets(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        study = train.read(path)
        study.update(seeds=[7], horizons=[8])
        train.save(path, study)
        trainer = self.folder / "trainer.py"
        for old, new in (
            (
                '"compute": step * len(weights),',
                '"compute": step * (item["tune"] + 1),',
            ),
            ('"exposure": step,', '"exposure": step * (item["tune"] + 1),'),
            ('"order": f"synthetic-v1-', '"order": f"{item[\'tune\']}-'),
        ):
            with self.subTest(change=old):
                original = train.DEMO.read_text()
                self.assertIn(old, original)
                trainer.write_text(original.replace(old, new))
                self.call("run")
                data = self.call("report", "--json")
                self.assertEqual(data["status"], "unmatched")
                self.assertFalse(data["development_choices"])
                self.assertEqual(len(data["comparisons"]), 2)
                self.assertEqual(data["window_coverage"]["matched_steps"], [])
                self.assertEqual(
                    data["unmatched"],
                    [{"scope": "across_tuning", "seed": 7, "step": 8}],
                )

    def test_study_binding_and_finished_receipt(self):
        self.call("init", "--demo")
        plan = self.call("plan", "--json")
        root = self.folder / "runs" / plan["study_id"]
        self.call("run", "--index", 0)
        report = self.call("report", "--json")
        saved = (root / "report.json").read_bytes()
        path = root / "0/receipt.json"
        receipt = train.read(path)
        for data in (plan["study"], plan["trials"][0], receipt, report):
            self.assertIs(data["synthetic"], True)
            self.assertEqual(
                data["project_context"], train.project_context(self.project)
            )
        for change in ({"exit_code": 7}, {"synthetic": False}, {"project_context": {}}):
            train.save(path, {**receipt, **change})
            with self.assertRaises(ValueError):
                self.call("report")
        train.save(path, receipt)
        for name, replacement in (
            ("question.md", "Changed"),
            ("forge-plan.json", '{"workflow":"optimizer"}'),
        ):
            with self.subTest(name=name):
                changed = self.project / name
                previous = changed.read_bytes()
                changed.write_text(replacement)
                for action in ("plan", "run", "slurm"):
                    with self.assertRaisesRegex(ValueError, "question or workflow"):
                        self.call(action)
                data = self.call("report", "--json")
                self.assertEqual(data["status"], "historical")
                self.assertEqual(data["historical_status"], "incomplete")
                self.assertEqual((root / "report.json").read_bytes(), saved)
                self.assertFalse((root / "1").exists())
                self.assertFalse((root / "array.sh").exists())
                changed.write_bytes(previous)

    def test_legacy_study_remains_readable(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        study = train.read(path)
        del study["project_context"]
        del study["learning_window"]
        train.save(path, study)
        source = (self.folder / "trainer.py").read_bytes()
        run_id = sha256(train.encode(study) + source).hexdigest()[:16]
        root = self.folder / "runs" / run_id
        root.mkdir(parents=True)
        train.save(root / "study.json", study)
        (root / "trainer.py").write_bytes(source)
        self.assertEqual(self.call("report", "--json")["status"], "historical")
        self.assertFalse((root / "report.json").exists())
        with self.assertRaisesRegex(ValueError, "unbound"):
            self.call("run")

    def test_contract_and_holdout_protection(self):
        self.call("init")
        with self.assertRaisesRegex(ValueError, "source_revision"):
            self.call("plan")
        with self.assertRaises(FileExistsError):
            self.call("init")
        units = {"metric": "loss", "compute_unit": "FLOP", "exposure_unit": "tokens"}
        item = {"validation_split": "dev", "horizons": [4, 8], **units}
        path = self.folder / "metrics.jsonl"
        row = {
            "step": 4,
            "compute": 24,
            "exposure": 4,
            "order": "A",
            "value": 0.1,
            "split": "dev",
            **units,
        }
        path.write_text(json.dumps(row))
        self.assertEqual(train.curve(self.folder, item), [row])
        for change in (
            {"metric": "accuracy"},
            {"compute_unit": "seconds"},
            {"exposure_unit": "examples"},
            {"split": "holdout"},
            {"step": 9},
            {"value": float("nan")},
            {"compute": 0},
        ):
            path.write_text(json.dumps({**row, **change}))
            with self.assertRaises(ValueError):
                train.curve(self.folder, item)

    def test_bad_split_and_failed_trainer(self):
        self.call("init", "--demo")
        path = self.folder / "study.json"
        data = train.read(path)
        data["splits"]["holdout"] = data["splits"]["validation"]
        train.save(path, data)
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.call("plan")
        data["splits"]["holdout"] = "test"
        train.save(path, data)
        (self.folder / "trainer.py").write_text("raise SystemExit(7)\n")
        with self.assertRaisesRegex(ValueError, "Trainer failed"):
            self.call("run")
        r = self.call("report", "--json")
        self.assertEqual(r["trials"][0]["receipt"]["exit_code"], 7)
        self.assertEqual(r["status"], "incomplete")
        with self.assertRaisesRegex(ValueError, "Preserving unfinished"):
            self.call("run")

    def test_v3_receipt_preserves_no_winner_and_unverified_final(self):
        run = self.project / "example-run"
        (run / "investigation").mkdir(parents=True)
        (run / "task").mkdir()
        (run / "task/task.md").write_text("Synthetic task")
        best = run / "investigation/best_program_manifest.json"
        train.save(best, {"correct": None, "combined_score": None})
        train.save(
            run / ".investigation_completion.json",
            {
                "schema_version": 1,
                "status": "completed",
                "outcome": "completed_no_winner",
                "manifest_sha256": sha256(train.encode(train.read(best))).hexdigest(),
            },
        )
        r = self.call("import-v3", run, "--json")
        self.assertEqual(r["project_context"], train.project_context(self.project))
        self.assertEqual(r["run_id"], run.name)
        self.assertEqual(r["reported_search_outcome"], "completed_no_winner")
        self.assertEqual(r["final_evaluation"], "unmeasured")
        with self.assertRaisesRegex(ValueError, "No final manifest"):
            self.call("import-v3", run, "--verify-final")
        (run / "final_evaluation").mkdir()
        train.save(
            run / "final_evaluation/final_manifest.json", {"outcome": "qualified"}
        )
        r = self.call("import-v3", run, "--json")
        self.assertEqual(r["final_evaluation"], "unverified")
        train.save(best, {"correct": True})
        with self.assertRaisesRegex(ValueError, "stale"):
            self.call("import-v3", run)
