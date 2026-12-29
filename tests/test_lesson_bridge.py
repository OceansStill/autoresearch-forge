"""Disposable team records and a mock field verifier. No research runs or models."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import forge_discovery
import forge_evidence as wiki
import forge_evolution as evolution
from forge_lesson_bridge import export_lesson
from forge_mutation import diagnose, synthesize
import forge_team_shared as team


class LessonBridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "projects/a"
        self.ledger = self.project / wiki.LEDGER
        self.ledger.parent.mkdir(parents=True)
        (self.root / "projects/b").mkdir()
        question = self.project / "question.md"
        question.write_text("Private project question")
        self.registry = {
            k: dict(id=k, entrypoint=k, kind="codex", source="aris", path="SKILL.md")
            for k in ("aris:formula-derivation", "aris:research-refine")
        }
        step = dict(
            stage="proposal",
            goal="Propose an operation",
            output="handoffs/proposal.md",
            skills=list(self.registry.values()),
        )
        plan = dict(
            version="3.13.0",
            workflow="architecture",
            matched=[],
            steps=[step],
            question_sha256=wiki._sha(question),
        )
        (self.project / "forge-plan.json").write_text(json.dumps(plan))
        self.analysis = self.root / "external-analysis.md"
        self.analysis.write_text("Private source for the mock verifier")
        self.candidate = dict(
            id="f1",
            actor="a",
            project="projects/a",
            run="private-run",
            rule="coverage",
            scope="Private design observation",
            before="Inspect the mean",
            after="Inspect joint eligibility",
            fingerprint=wiki._sha(self.analysis),
            status="proposed",
        )
        with team.transaction(self.root) as state:
            state["members"] = {
                name: dict(projects=["projects/" + name], mode="independent")
                for name in "ab"
            }
            state["bindings"][team.actor_key("peer")] = "b"
            state["candidate"] = self.candidate
        self.vault = self.root / "vault"
        (self.vault / "batch").mkdir(parents=True)
        for name in ("one", "two"):
            (self.vault / "batch" / (name + ".md")).write_text("Holdout " + name)
        self.parser = argparse.ArgumentParser()
        actions = self.parser.add_subparsers()
        evolution.register(actions, lambda _: self.registry)
        wiki.register(actions)
        module = SimpleNamespace(current_candidate=self.verify)
        mock = patch.dict(sys.modules, {"forge_field": module})
        mock.start()
        self.addCleanup(mock.stop)

    def verify(self, root, state, actor, key):
        item = state["candidate"]
        if (
            (root, actor, key) != (self.root, item["actor"], item["id"])
            or item["status"] not in ("proposed", "holdout_passed", "retained")
            or item["fingerprint"] != wiki._sha(self.analysis)
        ):
            raise ValueError("Ineligible team source")
        return item

    def update(self, **fields):
        with team.transaction(self.root) as state:
            state["candidate"].update(fields)
            self.candidate = state["candidate"]

    def export(self):
        state = team.read(self.root)
        return export_lesson(self.root, state, "a", self.candidate)["lesson"]

    def cli(self, kind, action, *args):
        args = self.parser.parse_args(
            [kind, action, str(self.project), *map(str, args)]
        )
        out = StringIO()
        with redirect_stdout(out):
            args.handler(args)
        return out.getvalue()

    def start(self, *args):
        self.cli(
            "evolve", "init", "--model", "fixture", "--holdouts", self.vault, *args
        )

    def test_idempotent_local_record_and_explicit_view_inside_writer(self):
        with patch.dict(os.environ, CODEX_THREAD_ID="peer"):
            with (
                team.transaction(self.root) as state,
                evolution._locked(self.project, True),
            ):
                key = export_lesson(self.root, state, "a", self.candidate)["lesson"]
            self.assertEqual(self.export(), key)
            self.assertEqual(team.current(team.read(self.root)), "b")
            with self.assertRaises(ValueError):
                diagnose(self.project, [key])
        with patch.dict(os.environ, CODEX_THREAD_ID=""):
            self.assertEqual(self.export(), key)
            result = diagnose(self.project, [key])
        self.assertEqual(result["ranking"][0], "separate-predictions")
        self.assertEqual(len(list(self.ledger.glob("*.json"))), 1)
        self.assertEqual(
            (self.ledger.parent / "log.md").read_text().count(f"[{key}]"), 1
        )
        self.assertEqual(list((self.root / "projects/b").iterdir()), [])
        for path in self.ledger.rglob("*.json"):
            text = path.read_text()
            for private in (
                str(self.root),
                "private-run",
                "external-analysis",
                "projects/b",
            ):
                self.assertNotIn(private, text)
        self.assertIn("process_candidate", self.cli("evidence", "list"))

    def test_local_only_bounded_prompts_and_no_followup_or_derivation(self):
        skills = set()
        for rule in ("coverage", "control", "positive_control", "balance"):
            self.update(rule=rule, id=rule)
            key = self.export()
            diagnosis = diagnose(self.project, [key])
            skill = synthesize(diagnosis["ranking"][0], diagnosis, "", 1)["skill"]
            self.assertNotIn("Inspect joint eligibility", skill)
            self.assertNotIn("Private", skill)
            skills.add(skill)
        self.assertEqual(len(skills), 4)
        self.assertFalse(wiki.step_context(self.project, "proposal"))
        ideas = []
        self.assertFalse(
            wiki.step_context(self.project, "decision", next_questions=ideas)
        )
        self.assertEqual(ideas, [])
        with self.assertRaises(ValueError):
            forge_discovery.lesson_brief(wiki.Sources(self.project), key)
        with self.assertRaises(ValueError):
            wiki._export(self.project, SimpleNamespace(id=key))
        record = self.ledger / f"{key}.json"
        for source in (record, self.project / wiki._read(record)["sources"][0]):
            with self.assertRaisesRegex(ValueError, "process candidate"):
                self.cli(
                    "evidence",
                    "learn",
                    "--source",
                    source,
                    "--scope",
                    "test",
                    "--before",
                    "A",
                    "--after",
                    "B",
                )

    def test_existing_ordinary_lesson_survives_withdrawal_and_missing_board(self):
        (self.project / "note").write_text("Original notes")
        older = self.cli(
            "evidence",
            "learn",
            "--source",
            "note",
            "--scope",
            "study",
            "--before",
            "old",
            "--after",
            "new",
        ).split()[0]
        before = diagnose(self.project, [older])
        key = self.export()
        self.update(status="withdrawn")
        self.assertEqual(diagnose(self.project, [older]), before)
        with self.assertRaises(ValueError):
            diagnose(self.project, [older, key])
        (self.root / team.FILE).unlink()
        self.assertIn("changed", self.cli("evidence", "list"))
        self.assertEqual(diagnose(self.project, [older]), before)

    def test_invalid_or_restricted_inputs_create_no_wiki_record(self):
        state = team.read(self.root)
        for changes in (
            dict(project="projects/b"),
            dict(after="changed"),
            dict(actor="b"),
        ):
            with self.assertRaises(ValueError):
                export_lesson(self.root, state, "a", dict(self.candidate, **changes))
        for status in (
            "FAIL",
            "WARN",
            "synthetic",
            "withdrawn",
            "rejected",
            "rolled_back",
        ):
            self.update(status=status)
            with self.assertRaises(ValueError):
                self.export()
        self.assertFalse(self.ledger.exists())
        self.update(status="proposed")
        self.ledger.symlink_to(self.root / "projects/b", target_is_directory=True)
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(list((self.root / "projects/b").iterdir()))

    def test_offline_proposal_and_recheck_before_opening(self):
        key = self.export()
        self.start()
        result = json.loads(self.cli("evolve", "propose", "trial", "--lesson", key))
        self.assertEqual(result["source_type"], "fixture")
        self.assertIsNone(evolution.active_arm(self.project))
        self.analysis.write_text("Changed source")
        with self.assertRaises(ValueError):
            self.cli("evolve", "open", "trial", "--holdouts", self.vault)
        self.assertFalse((self.project / "evolution/trials").exists())
        self.assertIn("changed", self.cli("evidence", "list"))

    def test_indirect_process_dependency_stays_inside_the_project(self):
        diagnosis = diagnose(self.project, [self.export()])
        self.start()
        source = evolution.History(self.project / "evolution")
        # Model the verified dependency list of a selector trained on a prior
        # process trial, even if its latest diagnosis cites an ordinary lesson.
        source.trials = {
            "prior": dict(diagnosis=diagnosis),
            "selector": dict(kind="meta", diagnosis=dict(signal="narrow-search")),
        }
        source.active = ["selector"]
        source.checked = {"prior": None, "selector": None}
        target = SimpleNamespace(config=source.config, lineage=())
        with (
            patch.object(evolution, "History", return_value=source),
            patch.object(source, "verify"),
            self.assertRaisesRegex(ValueError, "stays in its project"),
        ):
            evolution._borrow(target, self.project, "narrow-search")

    def test_prospective_requires_retention_at_proposal_and_every_use(self):
        key = self.export()
        self.start("--prospective")
        for status in ("proposed", "holdout_passed"):
            self.update(status=status)
            with self.assertRaisesRegex(ValueError, "retained"):
                self.cli("evolve", "propose", "test", "--lesson", key)
        self.update(status="retained")
        self.assertEqual(self.export(), key)
        self.cli("evolve", "propose", "test", "--lesson", key)
        # Isolate revalidation of active versions from the ordinary ballot tests.
        with patch.object(evolution, "_evaluate", return_value=({}, {"retain": True})):
            self.cli("evolve", "decide", "test")
            self.assertTrue(evolution.active_arm(self.project))
            for status in ("holdout_passed", "rolled_back"):
                self.update(status=status)
                with self.assertRaisesRegex(ValueError, "retained"):
                    evolution.active_arm(self.project)
            self.update(status="retained", scope="Changed scope")
            with self.assertRaises(ValueError):
                evolution.active_arm(self.project)

    def test_copied_project_and_tampered_receipt_fail_closed(self):
        key = self.export()
        other = self.root / "projects/b"
        shutil.copytree(self.project, other, dirs_exist_ok=True)
        with self.assertRaises(ValueError):
            diagnose(other, [key])
        receipt = next((self.ledger / "process").glob("*.json"))
        receipt.write_text("{}")
        with self.assertRaises(ValueError):
            self.export()
        self.assertEqual(len(list(self.ledger.glob("*.json"))), 1)
