"""Exercise opt-in paper and step lookups with a disposable catalog and board."""

from contextlib import closing, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge


class PaperUsageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.library = self.root / "papers"
        self.library.mkdir()
        self.catalog = self.library / "catalog.json"
        self.catalog.write_text(json.dumps({"book": {"title": "Routing"}}))
        self.env = dict(
            HOME=tmp.name,
            FORGE_WORKSPACE=str(self.root),
            FORGE_PAPERS=str(self.library),
            FORGE_MEMORY_CATALOG="papers/catalog.json",
        )
        self.project = self.root / "study"
        (self.project / "handoffs").mkdir(parents=True)
        (self.project / "question.md").write_text("Routing")
        key = "aris:research-wiki"
        skill = dict(
            id=key, entrypoint=key, kind="codex", source="aris", path="SKILL.md"
        )
        plan = forge.compose(
            {key: skill}, "Routing", workflow="custom", use=["evidence=" + key]
        )
        forge.snapshot_notes(self.project, plan, None)
        (self.project / forge.PLAN).write_text(json.dumps(plan))

    def cli(self, command, *args):
        argv = ["forge.py", command, "--json", *map(str, args)]
        output = StringIO()
        with patch.dict(os.environ, self.env, clear=True):
            with patch.object(sys, "argv", argv), redirect_stdout(output):
                forge.main()
        return json.loads(output.getvalue())

    def start(self, *args):
        self.cli(
            "usage", "start", "test", "--project", "study", "--before", "Plan A", *args
        )

    def indexed(self):
        try:
            import sqlite3
        except ImportError:
            self.skipTest("PDF search requires sqlite3")
        pdf = self.library / "a.pdf"
        pdf.write_bytes(b"fixture")
        digest = sha256(pdf.read_bytes()).hexdigest()
        book = dict(title="Test", pdf="papers/a.pdf", sha256=digest, pages=2)
        catalog = {"book": book, "other": {"title": "Unrelated"}}
        self.catalog.write_text(json.dumps(catalog))
        with closing(sqlite3.connect(self.library / "pages.sqlite")) as db:
            try:
                db.execute(
                    "CREATE VIRTUAL TABLE pages USING fts5("
                    "path UNINDEXED,page UNINDEXED,content)"
                )
            except sqlite3.OperationalError as exc:
                if "no such module: fts5" in str(exc):
                    self.skipTest("PDF search requires FTS5")
                raise
            db.execute("CREATE TABLE files(path,sha256,n)")
            db.execute("INSERT INTO files VALUES (?,?,2)", (book["pdf"], digest))
            db.executemany(
                "INSERT INTO pages VALUES (?,?,?)",
                [(book["pdf"], 1, "Introduction"), (book["pdf"], 2, "Private excerpt")],
            )
            db.commit()
        return pdf, digest

    def test_verified_page_and_changed_pdf(self):
        pdf, digest = self.indexed()
        self.start()
        result = self.cli(
            "papers", "--paper", "book", "--page", "2", "--record", "test"
        )
        self.assertEqual(result["usage"]["references"], ["paper:book"])
        status = self.cli("usage", "status", "test")
        ref = status["refs"]["paper:book"]
        self.assertEqual((ref["pages"], ref["pdf_sha256"]), ([2], digest))
        self.assertNotIn("Private excerpt", json.dumps(status))
        pdf.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.cli("usage", "status", "test")

    def test_comparison_observations_are_visible_and_pinned(self):
        from forge_memory import save, stamp

        pdf, digest = self.indexed()
        self.cli("team", "register", "owner", "study", "--mode", "independent")
        (self.root / "peer").mkdir()
        self.cli("team", "register", "peer", "peer", "--mode", "collaborative")
        source = self.root / "peer" / "note.md"
        source.write_text("notes")
        record = dict(
            **stamp(self.root, source),
            paper="book",
            axis="history",
            metric="loss",
            pdf_sha256=digest,
        )
        a = dict(
            record,
            setting="first",
            finding="rose",
            direction="higher",
            page=1,
            anchor="Introduction",
        )
        b = dict(
            record,
            setting="second",
            finding="fell",
            direction="lower",
            page=2,
            anchor="Private excerpt",
        )
        memory = self.root / ".forge-local/readings.json"
        self.env["FORGE_PAPER_MEMORY"] = str(memory)
        save(memory, [], observations=[a, b])
        self.start("--as", "owner")
        opts = ("--contrast", "history", "--record", "test", "--as", "owner")
        result = self.cli("papers", *opts)
        self.assertNotIn("Private excerpt", json.dumps(result))
        self.assertEqual(result["usage"]["references"], [])
        self.cli("team", "--as", "owner", "update", "--mode", "collaborative")
        result = self.cli("papers", *opts)
        self.assertEqual(result["usage"]["references"], ["paper:book"])
        status = ("usage", "status", "test", "--as", "owner")
        self.assertEqual(self.cli(*status)["refs"]["paper:book"]["pages"], [1, 2])
        save(memory, [], observations=[a, dict(b, finding="revised")])
        with self.assertRaises(ValueError):
            self.cli(*status)
        save(memory, [], observations=[a, b])
        self.cli(*status)
        pdf.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.cli(*status)

    def test_step_joins_visible_updates_and_metadata_only(self):
        self.cli("team", "register", "owner", "study")
        for actor, mode in (("reader", "collaborative"), ("private", "independent")):
            (self.root / actor).mkdir()
            self.cli("team", "register", actor, actor, "--mode", mode)
            self.cli("team", "--as", actor, "publish", actor, "--status", "hypothesis")
        self.start("--as", "owner")
        step = ("step", self.project, "evidence", "--record", "test")
        with self.assertRaises(ValueError):
            self.cli(*step, "--as", "reader")
        result = self.cli(*step, "--as", "owner")
        pending = result["team"]["pending"]
        self.assertEqual({e["actor"] for e in pending}, {"reader"})
        expected = {"paper:book"} | {"event:" + e["id"] for e in pending}
        self.assertEqual(set(result["usage"]["references"]), expected)
        status = self.cli("usage", "status", "test", "--as", "owner")
        self.assertEqual(set(status["refs"]), expected)
        self.assertNotIn("routing", json.dumps(status).lower())
        self.assertNotIn("pages", status["refs"]["paper:book"])
        self.assertEqual(status["lookups"][0]["channel"], "step.evidence")
        with self.assertRaises(ValueError):
            self.cli("usage", "status", "test", "--as", "reader")
        self.catalog.write_text(json.dumps({"book": {"title": "Changed"}}))
        with self.assertRaises(ValueError):
            self.cli("usage", "status", "test", "--as", "owner")

    def test_unrecorded_and_isolated_lookups_leave_case_untouched(self):
        other = shutil.copytree(self.project, self.root / "other")
        self.start()
        self.assertNotIn("usage", self.cli("papers", "routing"))
        self.assertNotIn("usage", self.cli("step", self.project, "evidence"))
        for args in (
            ("papers", "routing", "--no-memory"),
            ("step", self.project, "evidence", "--no-team"),
            ("step", other, "evidence"),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.cli(*args, "--record", "test")
        self.assertEqual(self.cli("usage", "status", "test")["phase"], "started")

    def test_same_id_from_different_catalog_cannot_be_recorded(self):
        other = self.root / "other"
        other.mkdir()
        catalog = {"book": {"title": "Other routing"}}
        (other / "catalog.json").write_text(json.dumps(catalog))
        self.start()
        with self.assertRaises(ValueError):
            self.cli("papers", "routing", "--library", other, "--record", "test")
        self.env["FORGE_PAPERS"] = str(other)
        with self.assertRaises(ValueError):
            self.cli("step", self.project, "evidence", "--record", "test")
        self.assertEqual(self.cli("usage", "status", "test")["phase"], "started")
