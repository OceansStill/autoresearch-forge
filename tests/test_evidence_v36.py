"""Evidence boundary regressions. Curves are disposable software fixtures."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge_checks as checks
import forge_evidence as evidence
import forge_training as training


class EvidenceBoundaryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "research-wiki").mkdir()
        self.write("question.md", "How does state affect loss?")
        self.plan = {"workflow": "architecture", "steps": []}
        checks.snapshot_notes(self.root, self.plan, None)
        self.write("forge-plan.json", self.plan)
        self.parser = argparse.ArgumentParser()
        evidence.register(self.parser.add_subparsers())

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return path

    def cli(self, action, *args):
        opts = self.parser.parse_args(["evidence", action, str(self.root), *args])
        out = StringIO()
        with redirect_stdout(out):
            opts.handler(opts)
        return out.getvalue().split()[0]

    def miss(self, source, fix, *args):
        return self.cli(
            "learn",
            "--source",
            source,
            "--fix",
            fix,
            "--scope",
            "loss",
            "--premise",
            "scale",
            "--before",
            "gain",
            "--after",
            "test saturation",
            "--reason",
            "failed-prediction",
            *args,
        )

    def card(self, track):
        return self.cli(
            "candidate",
            track,
            "--operation",
            track,
            "--assumption",
            "A",
            "--prediction",
            "gain",
            "--horizon",
            "late",
        )

    def context(self, track=None):
        return evidence.step_context(self.root, "decision", track)

    def doctor(self, step, candidate=None):
        key = step["skills"][0]["id"]
        selected = {key: dict(provider="aris", kind="skill")}
        args = argparse.Namespace(stage=None, candidate=candidate, context=None)
        row = dict(id=key, status="present", detail="Fixture")
        checks.check_context(
            self.root, dict(self.plan, steps=[step]), selected, [row], args
        )
        return row

    def test_review_qualifiers_and_paths_reach_step_and_doctor(self):
        step = dict(
            stage="decision",
            skills=[{"id": "aris:result-to-claim"}],
            inputs=[],
            output="handoffs/decision.md",
        )
        contract = self.write("docs/research_contract.md", "C1, C2")
        audit = dict(
            integrity_status="pass",
            acceptance_status="provisional",
            reviewer_family="B",
            executor_family="A",
            audited_input_hashes={"docs/research_contract.md": evidence._sha(contract)},
            claims=[
                dict(id="C1", impact="supported", text="private claim"),
                dict(id="C2", impact="unsupported"),
            ],
        )
        self.write("EXPERIMENT_AUDIT.json", audit)
        self.cli("review")
        report = self.doctor(step)
        self.assertEqual(report["status"], "check-claims")
        for text in (self.context(), report["detail"]):
            for token in (
                "integrity=pass",
                "acceptance=provisional",
                "C2 unsupported",
                "docs/research_contract.md",
                "EXPERIMENT_AUDIT.json",
            ):
                self.assertIn(token, text)
            self.assertNotIn("private claim", text)
        audit["acceptance_status"] = "accepted"
        self.write("EXPERIMENT_AUDIT.json", audit)
        self.cli("review")
        self.assertEqual(self.doctor(step)["status"], "check-claims")
        audit["claims"][1]["impact"] = "supported"
        self.write("EXPERIMENT_AUDIT.json", audit)
        self.cli("review")
        self.assertEqual(self.doctor(step)["status"], "present")

    def test_replan_tracks_each_candidate_until_its_note_changes(self):
        old = dict(
            stage="proposal",
            skills=[{"id": "aris:formula-derivation"}],
            inputs=[],
            output="handoffs/proposal.md",
        )
        new = dict(old, skills=[{"id": "aris:proof-checker"}])
        design = dict(
            stage="design",
            skills=[{"id": "aris:experiment-plan"}],
            inputs=[old["output"]],
            output="handoffs/design.md",
        )
        for track in ("gate", "scale"):
            self.card(track)
            self.write(f"handoffs/candidates/{track}/proposal.md", track)
        before = dict(self.plan, steps=[old, design])
        self.plan["steps"] = [new, design]
        checks.snapshot_notes(self.root, self.plan, before)
        for track in ("gate", "scale"):
            report = self.doctor(design, track)
            self.assertEqual(report["status"], "stale")
            self.assertIn(f"handoffs/candidates/{track}/proposal.md", report["detail"])
        self.write("handoffs/candidates/gate/proposal.md", "revised")
        self.assertEqual(self.doctor(design, "gate")["status"], "present")
        self.assertEqual(self.doctor(design, "scale")["status"], "stale")

    def test_candidate_binding_and_shared_control(self):
        original = self.card("gate")
        self.card("scale")
        study = dict(study_id="run", status="complete", synthetic=False)
        self.write("old.json", study)
        self.miss("old.json", "old", "--candidate", "gate")
        self.assertIn("retrospective", self.context("gate"))
        with self.assertRaisesRegex(ValueError, "before training"):
            self.miss("old.json", "old", "--candidate", "gate", "--role", "tested")
        self.write("bound.json", dict(study, track="gate", candidate_record=original))
        self.miss("bound.json", "one")
        self.assertIn("role=tested", self.context("gate"))
        with self.assertRaisesRegex(ValueError, "another candidate"):
            self.miss("bound.json", "two", "--candidate", "scale")
        self.miss(
            "bound.json", "two", "--candidate", "scale", "--role", "shared-control"
        )
        self.assertIn("role=shared-control", self.context("scale"))
        self.assertNotIn("attack-premise", self.context())
        self.write("wrong.json", dict(study, track="gate", candidate_record="changed"))
        with self.assertRaisesRegex(ValueError, "candidate record"):
            self.miss("wrong.json", "three")

    def test_markdown_fixture_legacy_and_export(self):
        destination = str(self.root / "memory")
        for i, text in enumerate(
            (
                "---\nsynthetic: true\n---\nDemo",
                "# Synthetic fixture only",
                "Other data",
            )
        ):
            name = f"test-{i}.md"
            self.write(name, text)
            key = self.miss(name, str(i), *(["--synthetic"] if i == 2 else []))
            if i == 0:
                path = self.root / evidence.LEDGER / (key + ".json")
                old = json.loads(path.read_text())
                old.pop("source_types")
                old["limits"] = []
                key = evidence._digest(old)[:16]
                path.unlink()
                self.write(evidence.LEDGER / (key + ".json"), old)
            with self.assertRaisesRegex(ValueError, "synthetic"):
                self.cli("export", key, "--memory-dir", destination)
        self.assertNotIn("attack-premise", self.context())
        self.assertFalse(Path(destination).exists())
        self.write("note.md", "Researcher observation")
        key = self.miss("note.md", "manual")
        self.cli("export", key, "--memory-dir", destination)
        self.assertIn(
            "researcher_note", (Path(destination) / "experiment-memory.md").read_text()
        )

    def test_mixed_sources_protect_the_whole_lesson(self):
        self.write("sample.md", "---\nsynthetic: true\n---\nExample")
        self.write("observation.md", "Observed change")
        key = self.miss("observation.md", "mixed", "--source", "sample.md")
        self.assertIn("Synthetic fixture", self.context())
        with self.assertRaisesRegex(ValueError, "synthetic"):
            self.cli("export", key, "--memory-dir", str(self.root / "memory"))

    def test_report_cannot_relabel_the_local_snapshot_or_trial(self):
        study_id = "1234567890abcdef"
        card = self.card("gate")
        report = self.report(study_id)
        self.write(
            f"training/runs/{study_id}/study.json",
            dict(synthetic=False, track="gate", candidate_record=card),
        )
        self.write("renamed.json", report)
        with self.assertRaisesRegex(ValueError, "snapshot"):
            self.miss("renamed.json", "one")
        report.update(track="gate", candidate_record=card)
        receipt = dict(status="finished", study_id=study_id, synthetic=False)
        report["trials"][0]["receipt"] = receipt
        self.write("renamed.json", report)
        with self.assertRaisesRegex(ValueError, "receipt"):
            self.miss("renamed.json", "one")
        receipt.update(track="gate", candidate_record=card)
        self.write("renamed.json", report)
        self.miss("renamed.json", "one")
        self.assertIn("role=tested", self.context("gate"))

    def report(self, key, domain="news", control="small", batch=256, order="data"):
        study = dict(
            kind="architecture",
            synthetic=False,
            source_revision="test",
            project_context=training.project_context(self.root),
            variants=dict(baseline="base", control=control, candidate=key),
            splits=dict(train="train", validation=domain, holdout="test"),
            metric="loss",
            direction="min",
            seeds=[1, 2],
            tuning=[{}],
            horizons=[500, 1000],
            learning_window=[500, 1000],
            compute_unit="FLOP",
            exposure_unit="tokens",
            compute_tolerance=0,
        )
        trials = list(training.matrix(study, key))
        for trial in trials:
            self.write(f"{key}/{trial['index']}/receipt.json", {})

        def fake(folder, trial):
            value = 2
            if trial["variant"] == "candidate":
                value += 0.4 if trial["seed"] == 1 else -0.39
            return {}, [
                dict(
                    step=h,
                    order=order + str(h),
                    exposure=h * batch,
                    compute=4 * h,
                    value=value,
                )
                for h in study["horizons"]
            ]

        with patch.object(training, "verified_curve", side_effect=fake):
            return training.report(self.root / key, study, trials)

    def test_measured_grid_must_match_and_unknowns_do_not_pool(self):
        for key, changes in (
            ("initial", {}),
            ("domain", dict(domain="code")),
            ("control", dict(control="scaled")),
            ("batch", dict(batch=4096)),
            ("order", dict(order="other")),
            ("missing1", {}),
            ("missing2", {}),
            ("matched", {}),
        ):
            report = self.report(key, **changes)
            if key.startswith("missing"):
                report["trials"][0]["curve"][0].pop("exposure")
            self.write(f"{key}.json", report)
            self.miss(f"{key}.json", key)
            text = self.context()
            self.assertEqual("attack-premise" in text, key == "matched", key)
            if key == "batch":
                for message in (
                    "Different study conditions",
                    "validation=code",
                    "control=scaled",
                    "4096000",
                    "disagree across seeds",
                ):
                    self.assertIn(message, text)
            if key.startswith("missing"):
                self.assertIn("comparison_unknown", text)

    def test_stale_lessons_do_not_hide_current_revision(self):
        for i in range(4):
            path = self.write(f"{i}.md", str(i))
            key = self.miss(path.name, str(i))
            if not i:
                first = key
            else:
                path.write_text("changed")
        self.assertIn(first, self.context())
        self.assertIn("Changed evidence", self.context())
