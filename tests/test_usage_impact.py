"""Synthetic, disposable registrations for historical process reporting."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from forge_lineage import build
from forge_team_shared import FILE, read
import forge_usage_impact as impact


class ImpactTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = read(self.root)
        self.state["members"] = {k: dict(mode="collaborative") for k in ("a", "b")}
        (self.root / FILE).parent.mkdir(parents=True)

    def register(self, key, study=None, audit="PASS", **changes):
        folder = self.root / "research_runs" / key
        folder.mkdir(parents=True)
        plan = folder / "aris-plan.json"
        data = {"idea": "same"}
        if study is not None:
            data.update(study_id=study)
        plan.write_text(json.dumps(data))
        row = dict(
            actor="a",
            scope="collaborative",
            status="completed",
            files={},
            plan=plan.relative_to(self.root).as_posix(),
            plan_sha256=sha256(plan.read_bytes()).hexdigest(),
            samples={"hidden-sample": "exploration"},
            model_sha256=None,
            code_sha256=None,
            replicate_of=None,
            overlap=[],
        )
        row.update(changes)
        self.state["runs"][key] = row
        if audit:
            (folder / "EXPERIMENT_AUDIT.json").write_text(
                json.dumps(dict(verdict=audit))
            )
        return folder

    def note(self, folder, **changes):
        report = folder / "checks/reconcile.md"
        report.parent.mkdir(exist_ok=True)
        report.write_text("unpublished discussion")
        note = dict(
            evidence="checks/reconcile.md",
            sha256=sha256(report.read_bytes()).hexdigest(),
            note="private prose",
            recurrence=dict.fromkeys(impact.TAGS, False),
        )
        note.update(changes)
        (folder / impact.NOTE).write_text(json.dumps(note))
        return report

    def view(self):
        (self.root / FILE).write_text(json.dumps(self.state))
        return build(self.root, "a")

    def test_empty_and_unbound_are_unknown_and_read_only(self):
        with TemporaryDirectory() as root:
            self.assertEqual(impact.summarize(build(root))["status"], "unknown")
            self.assertEqual(list(Path(root).iterdir()), [])
        self.note(self.register("one"))
        self.view()
        view = build(self.root)
        self.assertEqual(impact.summarize(view)["studies"], 0)
        self.assertEqual(impact.inspect_run(view, "one")["status"], "unavailable")

    def test_partial_and_current_are_bound_to_original_files(self):
        folder = self.register("one", "s")
        self.assertEqual(impact.inspect_run(self.view(), "one")["status"], "missing")
        report = self.note(
            folder,
            recurrence={"control-gap": True},
            detected_at={"control-gap": "audit"},
            reminders={"control-gap": "missed"},
        )
        view = self.view()
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = impact.inspect_run(view, "one")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["study"], "study:s")
        self.assertEqual(result["detected_at"], {"control-gap": "audit"})
        self.assertIsNone(result["recurrence"]["claim-scope"])
        self.assertRegex(result["digest"], r"^[a-f0-9]{64}$")
        summary = impact.summarize(view)
        self.assertEqual(summary["reminders"]["control-gap"], {"missed": 1})
        for text in ("unpublished", "private prose", "hidden-sample", "reconcile.md"):
            self.assertNotIn(text, json.dumps([result, summary]))
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        )
        report.write_text("changed")
        changed = impact.inspect_run(view, "one")
        self.assertEqual(changed["status"], "recheck")
        self.assertIsNone(changed["digest"])
        self.assertEqual(changed["recurrence"], dict.fromkeys(impact.TAGS))
        self.note(folder)
        full = impact.inspect_run(self.view(), "one")
        self.assertEqual(full["status"], "current")
        self.assertNotEqual(full["digest"], result["digest"])
        (folder / "aris-plan.json").write_text("{}")
        self.assertIsNone(impact.inspect_run(self.view(), "one")["study"])

    def test_one_vote_per_study_and_failed_audit_subset(self):
        for key, audit, stage, feedback in (
            ("first", "FAIL", "post", "missed"),
            ("retry", "PASS", "design", "useful"),
        ):
            self.note(
                self.register(key, "x", audit),
                recurrence={"control-gap": True, "late-review": False},
                detected_at={"control-gap": stage},
                reminders={"control-gap": feedback},
            )
        self.register("no-note", "x", audit=None)
        self.note(self.register("x", audit="WARN"))
        self.note(self.register("other"))
        self.note(self.register("unused", status="withdrawn"))
        summary = impact.summarize(self.view())
        self.assertEqual(summary["status"], "historical")
        self.assertEqual(summary["completed_runs"], 5)
        self.assertEqual(summary["withdrawn_runs"], 1)
        self.assertEqual(
            summary["audit_runs"], {"PASS": 2, "WARN": 1, "FAIL": 1, "unknown": 1}
        )
        self.assertEqual(summary["studies"], 3)
        self.assertEqual(
            summary["feedback_runs"], {"partial": 2, "current": 2, "missing": 1}
        )
        self.assertEqual(
            summary["recurrence"]["control-gap"], dict(events=1, checked=3, unknown=0)
        )
        self.assertEqual(
            summary["recurrence"]["late-review"], dict(events=0, checked=2, unknown=1)
        )
        self.assertEqual(summary["detected_at"]["control-gap"], {"mixed": 1})
        self.assertEqual(
            summary["reminders"]["control-gap"], {"mixed": 1, "unknown": 2}
        )
        failures = summary["failed_audits"]
        self.assertEqual(failures["studies"], 1)
        self.assertEqual(failures["detected_at"]["control-gap"], {"post": 1})
        self.assertEqual(failures["reminders"]["control-gap"], {"missed": 1})

    def test_only_current_visible_completed_registrations_are_read(self):
        for status in ("withdrawn", "failed", "reserved", "observed"):
            self.note(self.register(status, status=status))
        self.note(self.register("peer", actor="b", scope="independent"))
        folder = self.register("hidden")
        self.note(folder)
        (folder / ".no-share").touch()
        self.note(self.register("retired"))
        self.state["events"].append(
            dict(id="e", actor="a", kind="finding", run="retired", status="withdrawn")
        )
        view = self.view()
        with patch.object(impact, "_source", side_effect=AssertionError("opened")):
            for key in [*self.state["runs"], "absent"]:
                self.assertEqual(impact.inspect_run(view, key)["status"], "unavailable")
            summary = impact.summarize(view)
            self.assertEqual(summary["withdrawn_runs"], 2)
            self.assertEqual(summary["completed_runs"], 0)
            self.assertEqual(summary["status"], "unknown")

    def test_missing_sibling_feedback_is_not_a_negative_or_a_disagreement(self):
        self.note(self.register("first", "s"), reminders={"control-gap": "useful"})
        retry = self.register("retry", "s")
        self.note(retry, reminders={"control-gap": "duplicate"})
        (retry / "EXPERIMENT_AUDIT.json").write_text("invalid")
        summary = impact.summarize(self.view())
        self.assertEqual(summary["studies"], 1)
        self.assertEqual(summary["reminders"]["control-gap"], {"useful": 1})
        self.assertEqual(
            summary["recurrence"]["control-gap"], dict(events=0, checked=0, unknown=1)
        )
        self.assertEqual(summary["feedback_runs"], {"current": 1, "recheck": 1})

    def test_frozen_input_cannot_double_as_an_impact_report(self):
        folder = self.register("one")
        report = self.note(folder)
        source = report.relative_to(self.root).as_posix()
        stamp = [*impact._stamp(report), sha256(report.read_bytes()).hexdigest()]
        self.state["runs"]["one"]["files"] = {source: stamp}
        view = self.view()
        with patch.object(impact, "_read", wraps=impact._read) as opened:
            self.assertEqual(impact.inspect_run(view, "one")["status"], "recheck")
            self.assertNotIn(report, [c.args[0] for c in opened.call_args_list])

    def test_invalid_feedback_is_unknown_and_stays_in_the_denominator(self):
        folder = self.register("one", "s")
        for changes in (
            dict(recurrence={"late-review": 1}),
            dict(recurrence={"unrecognized": False}),
            dict(detected_at={"late-review": "audit"}),
            dict(reminders=[]),
            dict(reminders={"late-review": "maybe"}),
            dict(sha256="0" * 64),
            dict(actual_gpu_hours=float("nan")),
            dict(early_stop=1),
            dict(evidence=impact.NOTE),
            dict(evidence="../other.md"),
        ):
            with self.subTest(changes=changes):
                self.note(folder, **changes)
                summary = impact.summarize(self.view())
                self.assertEqual(summary["feedback_runs"], {"recheck": 1})
                self.assertEqual(
                    summary["recurrence"]["late-review"],
                    dict(events=0, checked=0, unknown=1),
                )
        self.note(folder)
        path = folder / impact.NOTE
        path.write_text('{"recurrence":{},' + path.read_text()[1:])
        self.assertEqual(impact.inspect_run(self.view(), "one")["status"], "recheck")

    def test_private_and_sample_paths_are_rejected_before_open(self):
        folder = self.register("one")
        (folder / "restricted").mkdir()
        (folder / "restricted/.no-share").touch()
        (folder / "link").symlink_to(folder / "checks")
        (folder / "sealed").mkdir()
        (folder / "sealed/question.md").write_text("blind evaluation")
        for name in (
            ".codex/evidence.md",
            ".hidden/audit.md",
            "restricted/review.md",
            "sealed/review.md",
            "link/reconcile.md",
            "train.json",
            "training/docs.md",
            "samples.jsonl",
            "holdout.txt",
        ):
            with self.subTest(name=name):
                target = folder / name
                target.parent.mkdir(exist_ok=True)
                if not target.parent.is_symlink():
                    target.write_text("unpublished discussion")
                self.note(folder, evidence=name)
                view = self.view()
                original = Path.open

                def guard(path, *args, **kwargs):
                    self.assertNotEqual(path, target)
                    return original(path, *args, **kwargs)

                with patch.object(Path, "open", guard):
                    result = impact.inspect_run(view, "one")
                    self.assertIsNone(result["digest"])
                    self.assertIn(result["status"], ("recheck", "unavailable"))
