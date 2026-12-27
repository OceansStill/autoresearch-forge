"""Offline handoffs using synthetic Idea Spark v2 and ARIS artifacts."""

import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import forge_evidence as bridge


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "study"
        self.run = self.root / "spark"
        self.ledger = self.root / bridge.LEDGER
        self.ledger.parent.mkdir(parents=True)
        self.write("question.md", "Private question")
        self.write("forge-plan.json", {"workflow": "architecture"})
        self.parser = argparse.ArgumentParser()
        bridge.register(self.parser.add_subparsers())

    def write(self, name, obj):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
        path.write_text(text, encoding="utf-8")
        return path

    def cli(self, action, *args):
        options = self.parser.parse_args(
            ["evidence", action, str(self.root), *map(str, args)]
        )
        output = io.StringIO()
        with redirect_stdout(output):
            options.handler(options)
        self.assertNotIn("Private question", output.getvalue())
        return output.getvalue()

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def receipt(self, stage, inputs, outputs):
        self.write(
            self.run / ".quality" / stage / "receipt.json",
            {
                "contract_version": 2,
                "request_id": "deterministic",
                "inputs_sha256": {
                    str(self.run / name): self.sha(self.run / name) for name in inputs
                },
                "outputs_sha256": {name: self.sha(self.run / name) for name in outputs},
            },
        )

    def spark_fixture(self):
        candidate = "phase3_revise/final_candidate.json"
        payload = {"title": "新方案", "core_mechanism": "A"}
        version = hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ).encode()
        ).hexdigest()
        mechanism = "phase4/work/mechanism_record.json"
        hits = "phase3_collision/collision_hits.json"
        skeleton = "phase4/work/phase4_skeleton.json"
        technical = "phase4/work/technical_expansion.json"
        expansion = "phase4/work/phase4_expansion.json"
        render = "phase4/work/render_status.json"
        card = "phase4/idea.detail.en.md"
        for file, data in {
            "run_contract.json": {
                "contract_version": 2,
                "run_id": "r1",
                "depth": "idea",
                "as_of": "2023-01-01",
            },
            candidate: payload,
            hits: [{"title": "Prior method"}],
            mechanism: {
                "candidate_sha256": version,
                "dataflow_status": "stale_since_revision",
            },
            skeleton: {},
            technical: {},
            expansion: {"retrieval_coverage": ["one unavailable source"]},
            render: {"validation_findings": []},
            card: "Proposal only",
        }.items():
            self.write(self.run / file, data)
        self.receipt("collision", [candidate], [hits])
        self.receipt("skeleton", [candidate, hits], [mechanism, skeleton])
        self.receipt("technical_assemble", [skeleton], [technical])
        self.receipt("final_assemble", [technical], [expansion])
        self.receipt("publication", [expansion], [card, render])
        return version

    def candidate(self, track, *args):
        return self.cli(
            "candidate",
            track,
            "--operation",
            f"State change {track}",
            "--assumption",
            "A useful signal survives",
            "--prediction",
            f"Detect {track} at equal cost",
            "--horizon",
            "After warmup",
            *args,
        )

    def test_named_mechanisms_bind_separate_spark_runs_lessons_and_reviews(self):
        for name in ("early", "late"):
            self.candidate(name)
            self.run = self.root / name
            self.spark_fixture()
            self.cli("spark", name, "--candidate", name)
            self.write(f"{name}.md", name)
            self.cli("review", "--contract", f"{name}.md", "--candidate", name)
            self.cli(
                "learn",
                "--source",
                f"{name}.md",
                "--candidate",
                name,
                "--scope",
                "one task",
                "--before",
                "old",
                "--after",
                "new",
            )
        overview = bridge.step_context(self.root, "decision")
        self.assertEqual(overview.count("proposal_only"), 2)
        self.assertIn("Detect early", overview)
        self.assertIn("Detect late", overview)
        self.assertIsNone(bridge.review_context(self.root))
        self.assertEqual(
            bridge.review_context(self.root, "early")["contract"], "early.md"
        )
        early = bridge.step_context(self.root, "decision", "early")
        self.assertNotIn("late ·", early)
        self.assertIn("Detect early", early)
        self.assertEqual(early.count("proposal_only"), 1)
        self.assertEqual(len(self.cli("list", "--candidate", "early").splitlines()), 4)
        with self.assertRaisesRegex(ValueError, "Preserving"):
            self.candidate("early")
        with self.assertRaises(ValueError):
            self.candidate("../outside")

    def test_prior_unlabelled_spark_run_is_still_visible(self):
        for name in ("v1", "v2"):
            self.run = self.root / name
            self.spark_fixture()
            self.cli("spark", name)
        self.assertEqual(
            bridge.step_context(self.root, "proposal").count("proposal_only"), 2
        )

    def test_changed_candidate_invalidates_dependent_lessons(self):
        source = self.write("answer.md", "First draft")
        self.candidate("gate", "--source", "answer.md")
        self.write("result.md", "Observed")
        self.cli(
            "learn",
            "--candidate",
            "gate",
            "--source",
            "result.md",
            "--scope",
            "one",
            "--before",
            "gain",
            "--after",
            "no evidence",
        )
        source.write_text("Draft changed")
        self.assertEqual(self.cli("list", "--candidate", "gate").count("changed"), 2)
        with self.assertRaisesRegex(ValueError, "changed candidate"):
            bridge.step_context(self.root, "proposal", "gate")
        with self.assertRaisesRegex(ValueError, "changed candidate"):
            self.cli("review", "--contract", "result.md", "--candidate", "gate")

    def test_claim_aliases_and_punctuation_preserve_scope(self):
        for i in range(4):
            self.write(f"{i}.md", str(i))
        self.miss("0.md", "one", prediction="Lower NLL")
        self.miss("1.md", "two", prediction="Lower nll.")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "proposal"))
        self.miss("2.md", "three", prediction="Lower NLL。")
        self.assertIn("attack-premise", bridge.step_context(self.root, "proposal"))
        self.candidate("B")

        def add(i, scope):
            self.cli(
                "learn",
                "--candidate",
                "B",
                "--source",
                f"{i}.md",
                "--before",
                ["fast", "lower latency", "reduced delay"][i],
                "--after",
                "change the test",
                "--premise",
                str(i),
                "--scope",
                scope,
                "--reason",
                "failed-prediction",
                "--fix",
                str(i),
                "--claim-id",
                "latency-at-128",
            )

        add(0, "128")
        add(1, "512")
        self.assertNotIn(
            "attack-premise", bridge.step_context(self.root, "proposal", "B")
        )
        add(2, "128")
        self.assertIn("attack-premise", bridge.step_context(self.root, "proposal", "B"))

    def test_window_coverage_and_metric_bound_the_premise(self):
        def record(key, status="covered", window=(12, 24), metric="loss"):
            self.write(
                key + ".json",
                dict(
                    study_id=key,
                    synthetic=False,
                    status="complete",
                    learning_window=window,
                    window_coverage={"status": status},
                    metric=metric,
                ),
            )
            self.miss(key + ".json", key)

        record("base")
        for other in ("limited", "undeclared", "uncovered"):
            record(other, other)
        record("later", window=(24, 36))
        record("task", metric="accuracy")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "proposal"))
        record("matched")
        self.assertIn("attack-premise", bridge.step_context(self.root, "proposal"))

    def test_qualified_final_requires_explicit_recheck_and_interpretation(self):
        from unittest.mock import patch
        from forge_training import project_context

        def record(name, program, task="task", stale=False, recheck=True):
            run = self.root / name
            index = dict(
                source=str(run),
                backend="agsci",
                status="imported",
                run_id=name,
                final_evaluation="qualified",
                sealed_metrics={"score": 1},
                validator_revision="test",
                task_tree_sha256=task,
                program_tree_sha256=program,
            )
            self.write(
                name + ".json", dict(index, project_context=project_context(self.root))
            )
            if stale:
                index["sealed_metrics"] = {"score": 2}
            with patch("forge_training.import_v3", return_value=index) as validator:
                opts = (
                    [
                        "--verify-run",
                        str(run),
                        "--test-rationale",
                        "Matched score did not rise.",
                    ]
                    if recheck
                    else []
                )
                self.cli(
                    "learn",
                    "--source",
                    name + ".json",
                    "--reason",
                    "failed-prediction",
                    "--fix",
                    name,
                    "--premise",
                    "scaling",
                    "--scope",
                    "end score",
                    "--before",
                    "higher",
                    "--after",
                    "test saturation",
                    *opts,
                )
                if recheck:
                    validator.assert_called_once_with(run, verify=True)
                else:
                    validator.assert_not_called()

        record("first", "p1")
        record("copy", "p1")
        record("other", "p2", task="different")
        record("index", "p3", recheck=False)
        with self.assertRaisesRegex(ValueError, "changed"):
            record("changed", "p4", stale=True)
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "decision"))
        record("second", "p2")
        self.assertIn("attack-premise", bridge.step_context(self.root, "decision"))

    def test_spark_tracks_candidate_and_collision_drift(self):
        version = self.spark_fixture()
        out = self.cli("spark", "spark")
        self.assertIn("proposal_only", out)
        record = json.loads(next(self.ledger.glob("*.json")).read_text())
        self.assertEqual(record["candidate_sha256"], version)
        self.assertEqual(record["dataflow"], "stale_since_revision")
        self.assertEqual(record["retrieval_coverage"], ["one unavailable source"])
        self.assertEqual(record["as_of"], "2023-01-01")
        self.assertIn(version[:12], bridge.step_context(self.root, "novelty"))
        self.write(self.run / "phase3_collision/collision_hits.json", [])
        self.assertIn("changed", self.cli("list"))
        self.assertNotIn(version[:12], bridge.step_context(self.root, "proposal"))
        with self.assertRaisesRegex(ValueError, "receipt mismatch"):
            self.cli("spark", "spark")

    def test_spark_does_not_promote_failed_or_unbound_cards(self):
        self.spark_fixture()
        self.cli("spark", "spark")
        self.write(self.run / "phase4/work/failed_card.json", {"stage": "audit"})
        self.assertIn("changed", self.cli("list"))
        self.assertIn("failed_validation", self.cli("spark", "spark"))
        self.assertIn("diagnostic", bridge.step_context(self.root, "proposal"))
        self.write(self.run / "do_not_generate.md", "No question")
        self.assertIn("do_not_generate", self.cli("spark", "spark"))
        self.assertEqual(len(list(self.ledger.glob("*.json"))), 3)

    def test_spark_rejects_missing_receipt(self):
        self.spark_fixture()
        (self.run / ".quality/publication/receipt.json").unlink()
        with self.assertRaisesRegex(ValueError, "Missing or empty"):
            self.cli("spark", "spark")

    def test_review_checks_asserted_input_hashes(self):
        self.assertIsNone(bridge.review_context(self.root))
        self.write("idea-stage/docs/research_contract.md", "Claim")
        src = self.write("results/eval.json", {"metric": 1})
        self.assertIn("unavailable", self.cli("review"))
        self.assertFalse(bridge.review_context(self.root)["has_audit"])
        self.assertIn("Provisional only", bridge.step_context(self.root, "decision"))
        self.write(
            "EXPERIMENT_AUDIT.json",
            {
                "integrity_status": "warn",
                "verdict_id": "fixture",
                "executor_family": "OpenAI",
                "reviewer_family": "openai",
                "audited_input_hashes": {
                    "results/eval.json": "sha256:" + self.sha(src)
                },
                "claims": [{"id": "C1", "impact": "needs_qualifier"}],
            },
        )
        self.assertIn("warn", self.cli("review"))
        self.assertIn("warn", bridge.step_context(self.root, "decision"))
        review = bridge.review_context(self.root)
        self.assertEqual(review["families"], "same")
        self.assertTrue(review["inputs_bound"])
        self.assertNotIn("claims", review)
        src.write_text("{}")
        self.assertIsNone(bridge.review_context(self.root))
        self.assertIn("Changed evidence", bridge.step_context(self.root, "decision"))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.cli("review")

    def test_audit_does_not_silently_transfer_to_new_workflow(self):
        self.write("docs/research_contract.md", "Original contract")
        self.write("EXPERIMENT_AUDIT.json", {"integrity_status": "fail"})
        self.cli("review")
        self.assertIn("Integrity failed", bridge.step_context(self.root, "decision"))
        self.write("forge-plan.json", {"workflow": "optimizer"})
        self.assertIsNone(bridge.review_context(self.root))
        self.assertIn("Changed evidence", bridge.step_context(self.root, "decision"))

    def lesson(self, *sources):
        args = [x for path in sources for x in ("--source", path)]
        return self.cli(
            "learn",
            *args,
            "--scope",
            "short training",
            "--before",
            "A",
            "--after",
            "match step norm",
        ).split()[0]

    def test_scoped_transfer_and_explicit_export(self):
        self.write(
            "first.json",
            {"study_id": "a", "status": "undertrained", "synthetic": False},
        )
        self.write(
            "second.json",
            {
                "study_id": "b",
                "status": "complete",
                "synthetic": False,
                "comparisons": [
                    {"tune": 0, "step": 1, "candidate_minus_baseline": 0.4},
                    {"tune": 0, "step": 5, "candidate_minus_baseline": -0.2},
                ],
            },
        )
        key = self.lesson("first.json", "second.json")
        self.assertIn(key, (self.ledger.parent / "log.md").read_text())
        info = bridge.step_context(self.root, "directions")
        self.assertIn("undertrained", info)
        self.assertIn("horizon_sensitive", info)
        self.assertIn("short training · A → match step norm", info)
        folder = self.root.parent / "memory"
        self.assertFalse(folder.exists())
        folder.mkdir()
        path = folder / "experiment-memory.md"
        path.write_text("Prior memory")
        for _ in range(2):
            self.cli("export", key, "--memory-dir", folder)
        text = path.read_text()
        self.assertIn("Prior memory", text)
        self.assertEqual(text.count(key), 1)
        self.assertIn("match step norm", text)
        self.assertIn("undertrained", text)
        self.assertIn("validation_only", text)
        self.assertIn("final_evaluation=unmeasured", text)
        self.assertNotIn("Private question", text)
        self.assertNotIn("second.json", text)
        self.write("first.json", {})
        self.assertNotIn(
            "match step norm", bridge.step_context(self.root, "directions")
        )
        with self.assertRaisesRegex(ValueError, "current"):
            self.cli("export", key, "--memory-dir", folder)

    def test_synthetic_reports_stay_local(self):
        self.write(
            "demo.json", {"study_id": "x", "status": "complete", "synthetic": True}
        )
        key = self.lesson("demo.json")
        self.assertIn("Synthetic fixture", bridge.step_context(self.root, "evidence"))
        with self.assertRaisesRegex(ValueError, "synthetic"):
            self.cli("export", key, "--memory-dir", self.root.parent / "memory")

    def test_single_trials_never_stand_in_for_a_study_report(self):
        trial = {"study_id": "x", "index": 0, "status": "finished"}
        for source, extra in (
            ("training/runs/x/0/receipt.json", {}),
            ("training/runs/x/0/request.json", {"synthetic": True}),
            ("training/runs/x/0/log.txt", {}),
            ("copied.json", {}),
            ("renamed.json", {"synthetic": False}),
        ):
            self.write(source, dict(trial, **extra))
            with self.assertRaisesRegex(ValueError, "study report"):
                self.lesson(source)
        self.assertFalse(self.ledger.exists())

    def miss(
        self, name, fix, scope="same test", prediction="expected effect", premise="P"
    ):
        return self.cli(
            "learn",
            "--source",
            name,
            "--reason",
            "failed-prediction",
            "--scope",
            scope,
            "--before",
            prediction,
            "--after",
            "alternative",
            "--premise",
            premise,
            "--fix",
            fix,
        ).split()[0]

    def test_two_misses_revisit_a_shared_premise_only(self):
        self.write("a.md", "first observation")
        self.write("b.md", "second observation")
        self.write("copy.md", "first observation")
        self.write("other.md", "same fix repeated")
        first = self.miss("a.md", "larger")
        self.miss("copy.md", "smaller")
        self.miss("other.md", "LARGER")
        self.miss("b.md", "smaller", scope="different test")
        self.miss("b.md", "smaller", prediction="other effect")
        self.miss("b.md", "smaller", premise="Q")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "proposal"))
        second = self.miss("b.md", "smaller")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "results"))
        for stage in ("directions", "evidence", "proposal", "decision"):
            info = bridge.step_context(self.root, stage)
            self.assertIn("attack-premise", info)
            self.assertIn(first, info)
            self.assertIn(second, info)
        self.write("b.md", "changed")
        self.write("copy.md", "changed copy")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "directions"))
        self.write("b.md", "second observation")
        self.write("forge-plan.json", {"workflow": "theory"})
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "directions"))

    def test_weak_or_duplicate_evidence_does_not_count_as_a_second_failure(self):
        study = dict(study_id="x", synthetic=False, status="complete")
        self.write("one.json", study)
        self.miss("one.json", "one")
        for i, extra in enumerate(
            (
                dict(status="undertrained"),
                dict(status="incomplete"),
                dict(status="unmatched"),
                dict(synthetic=True),
                dict(study_id="x", more="duplicate"),
                dict(
                    comparisons=[
                        {"tune": 1, "step": 1, "candidate_minus_baseline": 1},
                        {"tune": 1, "step": 2, "candidate_minus_baseline": -1},
                    ]
                ),
            )
        ):
            key = f"two-{i}.json"
            self.write(key, {**study, "study_id": str(i), **extra})
            self.miss(key, "two")
            self.assertNotIn(
                "attack-premise", bridge.step_context(self.root, "decision")
            )
        self.write("two.json", {**study, "study_id": "y"})
        self.miss("two.json", "two")
        self.assertIn("attack-premise", bridge.step_context(self.root, "decision"))
        self.write("question.md", "new question")
        self.assertNotIn("attack-premise", bridge.step_context(self.root, "decision"))

    def test_failed_prediction_requires_a_premise_and_fix(self):
        self.write("a.md", "observation")
        for args in [("", "P"), ("patch", " ")]:
            with self.assertRaisesRegex(ValueError, "--premise"):
                self.miss("a.md", args[0], premise=args[1])

    def test_legacy_receipt_lessons_require_rebinding(self):
        source = self.write(
            "receipt.json", {"study_id": "x", "index": 0, "status": "finished"}
        )
        legacy = {
            "files": {"receipt.json": self.sha(source)},
            "kind": "learn",
            "limits": ["unknown"],
            "recorded": "2026-01-01",
            "workflow": "architecture",
            "status": "observation",
            "runs": [{"source": "receipt.json", "id": "x", "status": "finished"}],
        }
        key = bridge._digest(legacy)[:16]
        self.write(self.ledger / (key + ".json"), legacy)
        self.assertIn("changed", self.cli("list"))
        with self.assertRaisesRegex(ValueError, "current"):
            self.cli("export", key, "--memory-dir", self.root.parent / "memory")

    def test_missing_synthetic_provenance_stays_local(self):
        self.write(
            "old.json",
            {"study_id": "x", "status": "complete", "final_evaluation": "qualified"},
        )
        key = self.lesson("old.json")
        text = bridge.step_context(self.root, "directions")
        self.assertIn("synthetic_unknown", text)
        self.assertIn("final_evaluation=unmeasured", text)
        self.assertNotIn("qualified", text)
        with self.assertRaisesRegex(ValueError, "synthetic"):
            self.cli("export", key, "--memory-dir", self.root.parent / "memory")

    def test_study_context_must_match_current_question_and_workflow(self):
        source = "training/runs/x/report-abcdef.json"
        context = {
            "question_sha256": self.sha(self.root / "question.md"),
            "workflow": "architecture",
        }
        self.write(
            source,
            {
                "study_id": "x",
                "status": "complete",
                "synthetic": False,
                "project_context": context,
            },
        )
        key = self.lesson(source)
        self.write("forge-plan.json", {"workflow": "optimizer"})
        with self.assertRaisesRegex(ValueError, "different question or workflow"):
            self.lesson(source)
        with self.assertRaisesRegex(ValueError, "current"):
            self.cli("export", key, "--memory-dir", self.root.parent / "memory")
        self.write("forge-plan.json", {"workflow": "architecture"})
        self.write("question.md", "New question")
        with self.assertRaisesRegex(ValueError, "different question or workflow"):
            self.lesson(source)

    def test_native_qualification_and_limits_survive_export(self):
        for final in ("unverified", "unmeasured", "not_qualified", "qualified"):
            source = f"training/imports/{final}.json"
            folder = self.root.parent / final
            self.write(
                source,
                {
                    "backend": "agsci",
                    "status": "imported",
                    "run_id": "native",
                    "final_evaluation": final,
                },
            )
            key = self.lesson(source)
            self.cli("export", key, "--memory-dir", folder)
            text = (folder / "experiment-memory.md").read_text()
            expected = "unverified" if final == "qualified" else final
            self.assertIn("final_evaluation=" + expected, text)
            self.assertIn("native_index", text)
            self.assertNotIn("final_evaluation=qualified", text)

    def test_paths_and_immutable_records(self):
        self.assertEqual(bridge.step_context(self.root, "proposal"), "")
        outside = self.root.parent / "other.md"
        outside.write_text("Private")
        (self.root / "alias.md").symlink_to(outside)
        for name in ("../other.md", "alias.md", outside):
            with self.assertRaises(ValueError):
                self.lesson(name)
        self.write("local.md", "Comparison")
        key = self.lesson("local.md")
        (self.ledger / (key + ".json")).write_text("{}")
        with self.assertRaisesRegex(ValueError, "Changed evidence record"):
            self.cli("list")
