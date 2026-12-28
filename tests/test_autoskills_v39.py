"""Offline fixtures from the pinned EvoScientist proposal format."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest

import forge_autoskills as bridge
from forge_plan import compose


# Captured from native submit_autoskill_proposal on the synthetic skills below.
DIGESTS = {
    "create": "69b1e7bcf556fe9e4697bbc9069f7fb101bc6c4c8d62f71a4b893a6934b47b5c",
    "update": "21cdb4bb759efe30fff8a4a3415b5fabd428b36d840bf850b2b85d78eb158e32",
}
NAME = "fixture-create"
BODY = "Synthetic reviewed body."


class AutoSkillsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.project = self.home / "study"
        self.project.mkdir()
        self.staged = self.project / "autoskills"
        self.memory = self.home / "memories"
        self.drafts = self.memory / "autoskills/proposals"
        (self.project / "question.md").write_text("Synthetic question")
        key = "aris:research-wiki"
        skill = dict(id=key, kind="codex", source="aris", path="wiki", entrypoint=key)
        plan = compose(
            {key: skill}, "Synthetic question", workflow="custom", use=["memory=" + key]
        )
        plan["question_sha256"] = sha256(b"Synthetic question").hexdigest()
        (self.project / "forge-plan.json").write_text(json.dumps(plan))
        self.cli = argparse.ArgumentParser()
        bridge.register(self.cli.add_subparsers())
        for operation in DIGESTS:
            self.proposal(operation)

    def proposal(self, operation):
        name = "fixture-" + operation
        draft = self.drafts / name
        draft.mkdir(parents=True)
        draft.joinpath("SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Synthetic fixture.\n---\n\n{BODY}\n"
        )
        draft.joinpath("RATIONALE.md").write_text("Synthetic reasons.\n")
        meta = dict(
            proposal_id=name,
            skill_name=name,
            description="Synthetic fixture.",
            status="pending",
            operation=operation,
            scope="workspace",
            submitted_scope="workspace",
            workspace_dir=str(self.project),
            project_id="fixture-project",
            cluster_hash="fixture-group",
            source_observation_ids=["obs-alpha", "obs-beta"],
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-01T00:00:00.111Z",
            content_digest=DIGESTS[operation],
        )
        if operation == "update":
            meta["target_skill_name"] = name
        (draft / "manifest.json").write_text(json.dumps(meta))

    def call(self, action, *args):
        argv = [
            "autoskills",
            action,
            str(self.project),
            *args,
            "--memory-dir",
            str(self.memory),
        ]
        parsed = self.cli.parse_args(argv)
        output = StringIO()
        with redirect_stdout(output):
            parsed.handler(parsed)
        return output.getvalue() if action == "stage" else json.loads(output.getvalue())

    def digest(self, *args):
        return self.call("inspect", NAME, *args)["review_sha256"]

    def change(self, **changes):
        path = self.drafts / NAME / "manifest.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))

    def test_create_and_update_only_copy_reviewed_body(self):
        def snapshot():
            return {p: p.read_bytes() for p in self.memory.rglob("*") if p.is_file()}

        before = snapshot()
        rows = self.call("list")
        self.assertEqual([r["operation"] for r in rows], ["create", "update"])
        self.assertNotIn("body", str(rows))
        self.assertNotIn("obs-alpha", str(rows))
        self.assertFalse(self.staged.exists())
        for row in rows:
            name = row["name"]
            shown = self.call("inspect", name)
            self.assertEqual(shown["body"], BODY)
            self.assertEqual(shown["rationale"], "Synthetic reasons.")
            self.assertEqual(shown["observations"], 2)
            args = [name, "--reviewed", shown["review_sha256"]]
            self.call("stage", *args)
            self.assertEqual(bridge.reviewed(self.project, name), BODY)
            self.assertRaises(FileExistsError, self.call, "stage", *args)
            receipt = (self.staged / (name + ".json")).read_text()
            for private in (
                "obs-alpha",
                "Synthetic reasons.",
                "fixture-group",
                "description:",
            ):
                self.assertNotIn(private, receipt)
        self.assertEqual(before, snapshot())
        self.assertFalse(list(self.project.rglob("SKILL.md")))

    def test_explicit_review_and_changed_sources(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.call("stage", NAME)
        digest = self.digest()
        self.assertRaises(ValueError, self.call, "stage", NAME, "--reviewed", "0" * 64)
        rationale = self.drafts / NAME / "RATIONALE.md"
        rationale.write_text("Different reason")
        self.assertRaises(ValueError, self.call, "stage", NAME, "--reviewed", digest)
        self.assertFalse(self.staged.exists())
        self.call("stage", NAME, "--reviewed", self.digest())
        self.change(updated_at="2026-01-02T00:00:00.123Z")
        self.assertRaises(ValueError, bridge.reviewed, self.project, NAME)
        self.call("stage", NAME, "--reviewed", self.digest(), "--as", "revision")
        self.assertEqual(bridge.reviewed(self.project, "revision"), BODY)
        (self.drafts / NAME / "SKILL.md").write_text("replaced")
        self.assertRaisesRegex(
            ValueError, "digest", bridge.reviewed, self.project, "revision"
        )

    def test_wrong_workspace_scope_decision_or_identity(self):
        self.change(workspace_dir=str(self.home))
        self.assertEqual(len(self.call("list")), 1)
        self.assertRaises(ValueError, self.digest)
        self.digest("--evo-workspace", str(self.home))
        manifest = self.drafts / NAME / "manifest.json"
        self.change(workspace_dir=str(self.project))
        original = manifest.read_bytes()
        for change in (
            dict(status="approved"),
            dict(status="rejected"),
            dict(mode="auto"),
            dict(scope="global"),
            dict(submitted_scope="global"),
            dict(approved_by="auto"),
            dict(operation="update"),
            dict(skill_name="other"),
            dict(description="Mismatch"),
            dict(source_observation_ids=[]),
            dict(content_digest=None),
        ):
            with self.subTest(change=change):
                manifest.write_bytes(original)
                self.change(**change)
                self.assertRaises(ValueError, self.digest)
        self.assertRaises(ValueError, self.call, "inspect", "../" + NAME)

    def test_no_attachments_links_or_special_files(self):
        draft = self.drafts / NAME
        extra = draft / "run.py"
        sentinel = self.home / "ran"
        extra.write_text(f"open({str(sentinel)!r}, 'w').close()")
        self.assertRaises(ValueError, self.digest)
        self.assertFalse(sentinel.exists())
        extra.unlink()
        original = self.home / "original"
        skill = draft / "SKILL.md"
        skill.rename(original)
        skill.symlink_to(original)
        self.assertRaises(OSError, self.digest)
        skill.unlink()
        os.link(original, skill)
        self.assertRaises(ValueError, self.digest)
        skill.unlink()
        os.mkfifo(skill)
        self.assertRaises(ValueError, self.digest)
        skill.unlink()
        original.rename(skill)
        draft.rename(original)
        draft.symlink_to(original, target_is_directory=True)
        self.assertRaises(OSError, self.digest)

    def test_linked_destination_local_changes_and_question_drift(self):
        self.staged.symlink_to(self.home, target_is_directory=True)
        args = [NAME, "--reviewed", self.digest()]
        self.assertRaises(OSError, self.call, "stage", *args)
        self.assertFalse((self.home / (NAME + ".json")).exists())
        self.staged.unlink()
        self.call("stage", *args)
        receipt = self.staged / (NAME + ".json")
        data = receipt.read_bytes()
        receipt.write_bytes(data.replace(BODY.encode(), b"Unreviewed"))
        self.assertRaises(ValueError, bridge.reviewed, self.project, NAME)
        receipt.write_bytes(data)
        (self.project / "question.md").write_text("Other question")
        self.assertRaises(ValueError, bridge.reviewed, self.project, NAME)
