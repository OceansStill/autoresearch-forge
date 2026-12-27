"""Local packet-integrity tests only. No real authors, calls or judgments."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge
import forge_arena as arena
from evals import discovery


def cli(entry, *args):
    with (
        patch.object(sys, "argv", ["test", *map(str, args)]),
        redirect_stdout(StringIO()),
    ):
        entry()


class PanelDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "project"
        self.folder = self.root / "comparisons/demo"
        self.pair = self.root / "arena/demo-plain"
        cli(
            forge.main,
            "init",
            self.root,
            "--question",
            "Design an optimizer",
            "--through",
            "proposal",
        )
        (self.root / "reading.md").write_text("A gain was observed.")
        (self.root / "later.md").write_text("Matching exposure removes the gain.")
        self.runs = {
            arm: dict(status="missing", reason="Unavailable") for arm in discovery.ARMS
        }
        for arm in ("plain", "forge"):
            (self.root / f"{arm}.log").write_text(f"Private trace for {arm}")
            self.runs[arm] = dict(
                status="submitted", trace=f"{arm}.log", usage="1", coverage="packet"
            )
        (self.root / "runs.json").write_text(json.dumps(self.runs))

    def run_step(self, action, *args):
        cli(discovery.main, action, self.root, "demo", *args)

    def prepare(self, kind="prospective"):
        settings = dict(
            kind=kind,
            model="test",
            effort="test",
            tools="none",
            budget="equal",
            reviewer="test",
            as_of="2025-01-01",
        )
        (self.root / "conditions.json").write_text(json.dumps(settings))
        self.run_step(
            "prepare", "--conditions", "conditions.json", "--source", "reading.md"
        )
        self.respond(self.folder, "initial.md")

    def respond(self, folder, filename):
        for arm in ("plain", "forge"):
            packet = folder / arm / "brief.md"
            packet.with_name("sent.md").write_bytes(packet.read_bytes())
            packet.with_name(filename).write_text(f"Prediction {arm[-1]} in {filename}")

    def update(self):
        self.run_step("update", "--observation", "later.md")
        self.respond(self.folder / "update", "revision.md")

    def pairs(self):
        self.run_step("pairs", "--runs", "runs.json")

    def test_changed_or_unrecorded_initial_delivery(self):
        self.prepare()
        path = self.folder / "forge/sent.md"
        body = path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "sent.md"):
            self.update()
        path.write_bytes(body.rstrip())
        with self.assertRaisesRegex(ValueError, "sent.md"):
            self.update()
        path.unlink()
        os.link(path.with_name("brief.md"), path)
        with self.assertRaisesRegex(ValueError, "sent.md"):
            self.update()
        path.unlink()
        path.write_bytes(body)
        (self.folder / "studio/brief.md").write_text("Changed for missing arm")
        with self.assertRaisesRegex(ValueError, "brief.md"):
            self.update()
        self.assertFalse((self.folder / "update").exists())

    def test_changed_revision_and_late_answers_block_before_publishing(self):
        self.prepare("replay")
        self.update()
        for key in (
            "forge/brief.md",
            "forge/sent.md",
            "studio/initial.md",
            "update/studio/revision.md",
            "update/forge/brief.md",
            "update/forge/sent.md",
            "update/studio/brief.md",
        ):
            path = self.folder / key
            path.parent.mkdir(exist_ok=True)
            body = path.read_bytes() if path.exists() else None
            with self.subTest(key=key):
                path.write_text("Matching exposure preserves the gain.")
                with self.assertRaises(ValueError):
                    self.pairs()
                self.assertFalse((self.folder / "pairs").exists())
                self.assertFalse(self.pair.exists())
            if body is None:
                path.unlink()
            else:
                path.write_bytes(body)
        (self.folder / "update/forge/sent.md").unlink()
        with self.assertRaisesRegex(ValueError, "sent.md"):
            self.pairs()

    def test_fixture_checks_both_briefs_even_if_sent_copies_match_them(self):
        self.prepare("fixture")
        self.update()
        for key in ("forge", "update/forge"):
            packet = self.folder / key / "brief.md"
            body = packet.read_bytes()
            with self.subTest(key=key):
                for name in ("brief.md", "sent.md"):
                    packet.with_name(name).write_bytes(body + b"changed")
                with self.assertRaisesRegex(ValueError, "brief.md"):
                    self.pairs()
                for name in ("brief.md", "sent.md"):
                    packet.with_name(name).write_bytes(body)

    def test_trace_cannot_be_reused_across_separate_contrasts(self):
        self.prepare()
        self.update()
        self.runs["studio"]["trace"] = self.runs["plain"]["trace"]
        (self.root / "runs.json").write_text(json.dumps(self.runs))
        with self.assertRaisesRegex(ValueError, "distinct trace"):
            self.pairs()
        self.assertFalse((self.folder / "pairs").exists())

    def test_report_binds_inputs_and_absences_without_disclosing_traces(self):
        self.prepare()
        self.update()
        self.pairs()
        self.assertNotIn("sent.md", (self.pair / "review.md").read_text())
        row = arena._row(self.pair)
        self.assertEqual(row["delivery"]["status"], "sent_copies_checked")
        self.assertEqual(set(row["delivery"]["arms"]), {"forge", "plain"})
        missing = arena._row(self.root / "arena/demo-studio")
        self.assertIsNone(
            missing["delivery"]["arms"]["studio"]["initial"]["answer_sha256"]
        )
        self.assertIsNone(
            missing["delivery"]["arms"]["studio"]["revision"]["brief_sha256"]
        )
        for path in [
            self.root / "runs.json",
            *(
                self.folder / name
                for name in (
                    "design.json",
                    "update/snapshot.json",
                    "forge/brief.md",
                    "forge/initial.md",
                    "forge/sent.md",
                    "update/forge/brief.md",
                    "update/forge/sent.md",
                    "update/forge/revision.md",
                    "studio/initial.md",
                    "studio/sent.md",
                    "pairs/panel.json",
                )
            ),
        ]:
            original = path.read_bytes() if path.exists() else None
            with self.subTest(path=path):
                path.write_bytes((original or b"") + b" ")
                with self.assertRaises(ValueError):
                    arena._row(self.pair)
            if original is None:
                path.unlink()
            else:
                path.write_bytes(original)

    def test_old_review_is_readable_and_excluded_without_bound_packets(self):
        self.prepare("fixture")
        self.update()
        self.pairs()
        meta = self.pair / "round.json"
        data = json.loads(meta.read_text())
        data["inputs"].pop(data.pop("panel"))
        meta.write_text(json.dumps(data))
        row = arena._row(self.pair)
        self.assertEqual(row["delivery"]["status"], "unverified")
        row.update(status="reviewed", outcomes={}, distinct_mechanisms=None)
        self.assertEqual(arena.paired.summarize([row])["groups"][0]["counted_pairs"], 0)
