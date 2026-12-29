"""Offline page retrieval with no dependency on a private library or PDF reader."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge_papers as papers

try:
    import sqlite3
except ImportError:
    sqlite3 = None


class OptionalSQLiteTests(unittest.TestCase):
    def test_metadata_survives_missing_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = {"example": {"title": "Cross-layer routing"}}
            (Path(tmp) / "catalog.json").write_text(json.dumps(catalog))
            with patch.dict(sys.modules, {"sqlite3": None}):
                report = papers.search(tmp, "routing")
            self.assertEqual(report["metadata_only"][0]["arxiv"], "example")
            self.assertFalse(report["papers"])
            self.assertIn("sqlite3", report["warnings"][0])


@unittest.skipIf(sqlite3 is None, "PDF search requires sqlite3")
class PaperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(content)")
        except sqlite3.OperationalError as error:
            if "no such module: fts5" in str(error):
                raise unittest.SkipTest("SQLite has no FTS5 support") from error
            raise
        finally:
            db.close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.library = base / "local papers"
        self.library.mkdir()
        self.pdf = self.library / "a.pdf"
        self.pdf.write_bytes(b"fixture")
        self.path = self.pdf.relative_to(base).as_posix()
        self.digest = sha256(self.pdf.read_bytes()).hexdigest()
        self.pages = [
            "A study of recurrence. See Appendix A.1. We discuss the test.",
            "Block output and block update are different. d = f(x) - x. (1)",
            "Table 3: two interventions, compared at the same depth.",
            "6 LIMITATIONS This study is limited to two interventions.",
            "References [1] A reference-only diagnosis. [2] A second work.",
            "A. Experimental Setup Table 9: activation patching on long inputs.",
            "Additional controls. Using a single random seed does not establish robustness.",
        ]
        self.catalog = {
            "1111.22222": {
                "title": "A study",
                "pdf": self.path,
                "sha256": self.digest,
                "version": "1111.22222v2",
                "pages": len(self.pages),
            },
            "1111.33333": {"title": "Another paper", "abstract": "Activation patching"},
        }
        self.save_catalog()
        self.index = self.library / "pages.sqlite"
        self.update_db()
        self.project = base / "project"
        self.project.mkdir()

    def save_catalog(self):
        (self.library / "catalog.json").write_text(json.dumps(self.catalog))

    def update_db(self):
        db = sqlite3.connect(self.index)
        try:
            db.executescript(
                "CREATE TABLE files(path,sha256,n);"
                "CREATE VIRTUAL TABLE pages USING fts5(path UNINDEXED,page UNINDEXED,content);"
            )
            db.execute(
                "INSERT INTO files VALUES (?,?,?)",
                (self.path, self.digest, len(self.pages)),
            )
            db.executemany(
                "INSERT INTO pages VALUES (?,?,?)",
                (
                    (self.path, number, text)
                    for number, text in enumerate(self.pages, 1)
                ),
            )
            db.commit()
        finally:
            db.close()

    def test_late_page_body_only_and_metadata_only(self):
        report = papers.search(self.library, "activation patching")
        self.assertEqual(report["pages"], 7)
        self.assertEqual(report["metadata_only"][0]["arxiv"], "1111.33333")
        (book,) = report["papers"]
        self.assertEqual(book["version"], "1111.22222v2")
        self.assertEqual(book["sha256"], self.digest)
        first = book["passages"][0]
        self.assertEqual((first["page"], first["match"]), (6, "direct"))
        self.assertTrue(all(p["match"] == "companion" for p in book["passages"][1:]))
        for hit in book["passages"]:
            self.assertIn(hit["anchor"], self.pages[hit["page"] - 1])
        self.assertFalse(papers.search(self.library, "diagnosis")["papers"])
        self.assertFalse(papers.search(self.library, "unseenXYZ")["papers"])

    def test_kind_needs_same_page_and_appendix_is_not_a_citation(self):
        for query, kind, number in (
            ("block update", "formula", 2),
            ("interventions", "experiment", 3),
            ("study", "limitations", 4),
            ("activation patching", "appendix", 6),
            ("random seed", "appendix", 7),
        ):
            with self.subTest(kind=kind):
                (book,) = papers.search(self.library, query, kind=kind)["papers"]
                self.assertEqual(book["passages"][0]["page"], number)
        self.assertFalse(
            papers.search(self.library, "study", kind="appendix")["papers"]
        )
        self.assertFalse(
            papers.search(self.library, "activation patching", kind="formula")["papers"]
        )

    def test_exact_version_and_page(self):
        report = papers.search(self.library, paper="1111.22222v2", page=6)
        self.assertEqual(report["papers"][0]["passages"][0]["anchor"], self.pages[5])
        for kwargs in (
            {"paper": "1111.22222v1"},
            {"paper": "1111.22222", "page": 8},
            {"page": 0},
        ):
            with self.assertRaises(ValueError):
                papers.search(self.library, **kwargs)

    def test_distinct_experiments_and_running_headers(self):
        self.pages[3] = (
            "Alpha test results. " + "details " * 60 + "Limitations of the Beta test."
        )
        self.pages[4] = "Model analysis report References [1] Some work."
        self.pages[5] = "Model analysis report A. Limitations of activation patching."
        self.index.unlink()
        self.update_db()
        self.assertFalse(
            papers.search(self.library, "Alpha", kind="limitations")["papers"]
        )
        (book,) = papers.search(self.library, "activation patching", kind="appendix")[
            "papers"
        ]
        self.assertEqual(book["passages"][0]["page"], 6)
        self.assertEqual(papers.concepts("Loop-µP", None), [("loop",), ("μp",)])

    def test_unknown_version_and_untrusted_paths(self):
        self.catalog["1111.22222"]["version"] = ""
        self.save_catalog()
        self.assertIsNone(papers.search(self.library, "block")["papers"][0]["version"])
        external = self.library.parent / "external.pdf"
        self.pdf.rename(external)
        self.pdf.symlink_to(external)
        report = papers.search(self.library, "block")
        self.assertTrue(report["warnings"])
        self.assertFalse(report["papers"])

    def test_stale_index_or_pdf_does_not_supply_evidence(self):
        self.pdf.write_bytes(b"changed")
        report = papers.search(self.library, "block")
        self.assertTrue(report["warnings"])
        self.assertFalse(report["papers"])
        self.catalog["1111.22222"]["sha256"] = sha256(self.pdf.read_bytes()).hexdigest()
        self.save_catalog()
        self.assertFalse(papers.search(self.library, "block")["papers"])

    def test_no_index_creation_or_metadata_upgrade(self):
        self.index.unlink()
        report = papers.search(self.library, "activation patching")
        self.assertTrue(report["warnings"])
        self.assertFalse(report["papers"])
        self.assertEqual(len(report["metadata_only"]), 1)
        self.assertFalse(self.index.exists())
        self.index.write_bytes(b"bad index")
        self.assertTrue(papers.search(self.library, "block")["warnings"])

    def test_step_is_scoped_and_does_not_echo_the_question(self):
        def question(text):
            raw = ("# Research question\n\n" + text).encode()
            (self.project / "question.md").write_bytes(raw)
            return {"question_sha256": sha256(raw).hexdigest()}

        with patch.dict(os.environ, {"FORGE_PAPERS": str(self.library)}, clear=True):
            plan = question("activation patching secretXYZ")
            for name in ("directions", "evidence"):
                report = papers.for_step(self.project, plan, name)
                self.assertTrue(report["papers"])
                self.assertNotIn("secretxyz", json.dumps(report).casefold())
            for name in ("proposal", "design", "novelty", "decision"):
                self.assertIsNone(papers.for_step(self.project, plan, name))
            for text in (
                "只用给定材料 activation patching",
                "仅使用给定的材料 activation patching",
                "Only use the provided text about activation patching",
                "不要检索 activation patching",
                "盲评 activation patching",
            ):
                self.assertIsNone(
                    papers.for_step(self.project, question(text), "directions")
                )
            self.assertIsNone(papers.for_step(self.project, plan, "directions"))
            os.environ["FORGE_PAPER_PROJECTS"] = str(self.library)
            self.assertIsNone(
                papers.for_step(self.project, question("block"), "directions")
            )
