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

    def test_query_coverage_and_dated_update(self):
        terms = self.library / "terms.json"
        terms.write_text(json.dumps({"激活替换": ["activation patching"]}))
        result = papers.search(self.library, "激活替换 量子噪声", terms=terms)
        self.assertEqual(result["coverage"]["unmapped"], ["量子噪声"])
        self.assertEqual(result["papers"][0]["passages"][0]["match"], "partial")
        text = "激活替换\n\n2026-01-02 更新。archive/v2"
        self.assertEqual(papers.question_text(text), "激活替换")
        self.assertEqual(papers.question_text("two\n\ntopics"), "two\n\ntopics")

    def test_evidence_roles_and_offsets(self):
        self.pages[2] = (
            "Table 3: Accuracy rose compared with the baseline after 10 steps."
        )
        self.index.unlink()
        self.update_db()
        book = papers.search(self.library, paper="1111.22222", evidence=True)["papers"][
            0
        ]
        evidence = book["evidence"]
        self.assertEqual(
            set(evidence), {"experiment", "control", "formula", "limitations"}
        )
        self.assertEqual(evidence["control"]["metrics"], ["Accuracy"])
        self.assertIn("10 steps", evidence["experiment"]["conditions"])
        for row in evidence.values():
            self.assertEqual(row["status"], "candidate")
            self.assertEqual(
                self.pages[row["page"] - 1][row["start"] : row["stop"]], row["anchor"]
            )
        with self.assertRaises(ValueError):
            papers.search(self.library, paper="1111.22222", page=1, evidence=True)

    def test_vectors_never_certify_a_literal_or_a_changed_file(self):
        hit = (self.path, 2, 0, 12, 0.83)
        with patch("forge_vectors.nearest", return_value=[hit]):
            opts = dict(encoder="unused", vectors="unused")
            report = papers.search(self.library, "unknown", **opts)
            self.assertEqual(report["mode"], "hybrid")
            source = report["papers"][0]
            self.assertEqual(source["passages"][0]["match"], "semantic")
            self.assertEqual(source["passages"][0]["anchor"], self.pages[1][:12])
            self.assertEqual(source["ranks"], {"semantic": 1})
            self.assertFalse(
                papers.search(self.library, "unknown", kind="formula", **opts)["papers"]
            )
            self.assertFalse(
                papers.search(self.library, "unknown", paper="1111.33333", **opts)[
                    "papers"
                ]
            )
            self.pdf.write_bytes(b"wrong")
            self.assertFalse(papers.search(self.library, "unknown", **opts)["papers"])

    def test_fallback_is_lexical_and_atomic(self):
        clean = papers.search(self.library, "activation patching")
        with patch(
            "forge_vectors.nearest",
            return_value=[(self.path, 4, 0, 14, 0.63), (self.path, 2, 0, 999, 0.5)],
        ):
            report = papers.search(
                self.library, "activation patching", encoder="x", vectors="y"
            )
        self.assertEqual(report["mode"], "lexical")
        self.assertTrue(report["warnings"])
        self.assertEqual(report["papers"], clean["papers"])

    def test_atomic_build_search_and_changed_model(self):
        from types import SimpleNamespace
        import forge_vectors

        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional vector backend")

        class Dummy:
            def encode(self, text):
                return SimpleNamespace(
                    ids=[int("interventions" in text)],
                    offsets=[(0, len(text))],
                    overflowing=[],
                )

        def embed(batch):
            return np.array([[0, 1] if x[0] else [1, 0] for x in batch], dtype="<f4")

        path = self.library / "vec"
        cfg = dict(encoder="unused", vectors=path)
        with patch.object(
            forge_vectors, "load", return_value=(Dummy(), embed, "fixed")
        ):
            forge_vectors.build(self.library, "unused", path)
            result = papers.search(self.library, "interventions", **cfg)
            self.assertEqual(result["mode"], "hybrid")
            self.assertEqual(
                result["papers"][0]["ranks"], {"lexical": 1, "semantic": 1}
            )
            with sqlite3.connect(path) as db:
                self.assertEqual(
                    db.execute("select count(*) from spans where page=5").fetchone()[0],
                    0,
                )
            original = path.read_bytes()
            self.pdf.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                forge_vectors.build(self.library, "unused", path)
            self.assertEqual(path.read_bytes(), original)
            self.pdf.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                forge_vectors.build(self.library, "unused", self.index)
        with patch.object(
            forge_vectors, "load", return_value=(Dummy(), embed, "updated")
        ):
            result = papers.search(self.library, "interventions", **cfg)
            self.assertEqual(result["mode"], "lexical")
            self.assertTrue(result["warnings"])

    def test_snapshot_does_not_turn_unreviewed_text_into_results(self):
        import forge_memory

        memo = self.project / "reading.md"
        memo.write_text("Some evidence")
        mark = forge_memory.stamp(self.library.parent, memo)
        reading = dict(
            **mark,
            title="Other work",
            paper=None,
            summary="patching",
            scope="reading_only",
        )
        gate = self.project / "audit"
        gate.write_text("v1")
        note = dict(
            **mark,
            title="Measured patching",
            scope="pilot",
            verdict="no",
            action="stop",
            summary="No effect",
            checks={"project/audit": sha256(b"v1").hexdigest()},
        )
        memory = self.library / "private.json"
        forge_memory.save(
            memory,
            [reading, reading],
            [dict(note, audit="warn"), dict(note, audit="fail", source="missing")],
        )

        def fetch():
            return papers.search(self.library, "patching", memory=memory)

        report = fetch()
        self.assertFalse(report["warnings"])
        self.assertEqual(len(report["memory"]["readings"]), 1)
        self.assertEqual([v["audit"] for v in report["memory"]["lessons"]], ["warn"])
        gate.write_text("revoked")
        self.assertFalse(fetch()["memory"]["lessons"])
        memo.write_text("changed")
        self.assertFalse(fetch()["memory"]["readings"])
        self.assertTrue(fetch()["warnings"])

    def test_preserve_both_settings_and_check_page_and_hash(self):
        import forge_memory

        memo = self.project / "observation"
        memo.write_text("Manually reviewed settings")
        mark = forge_memory.stamp(self.library.parent, memo)
        shared = dict(
            mark,
            paper="1111.22222",
            pdf_sha256=self.digest,
            metric="loss",
            axis="history",
        )
        a = dict(
            shared,
            setting="with",
            direction="higher",
            finding="rose",
            page=3,
            anchor="Table 3",
        )
        b = dict(
            shared,
            setting="without",
            direction="lower",
            finding="fell",
            page=4,
            anchor="LIMITATIONS",
        )
        path = self.library / "memory.json"
        forge_memory.save(path, [], observations=[a, b, dict(b, metric="accuracy")])
        data = papers.search(self.library, axis="history", memory=path)
        self.assertEqual(len(data["memory"]["comparisons"]), 1)
        pair = data["memory"]["comparisons"][0]
        self.assertEqual(pair["relation"], "opposite_estimates")
        self.assertFalse(pair["same_setting"])
        self.assertTrue(pair["requires_review"])
        self.assertFalse(data["papers"])
        for change in [dict(anchor="invented"), dict(pdf_sha256="wrong"), dict(page=1)]:
            forge_memory.save(path, [], observations=[a, dict(b, **change)])
            result = papers.search(self.library, "patching", memory=path)
            self.assertFalse(result["memory"]["comparisons"])
            self.assertTrue(result["warnings"])

    def test_curated_pages_do_not_leak_into_search_scores(self):
        import forge_memory

        note = self.project / "anchor"
        note.write_text("Reviewed")
        item = dict(
            forge_memory.stamp(self.library.parent, note),
            paper="1111.22222",
            pdf_sha256=self.digest,
            page=2,
            anchor="Block output",
        )
        path = self.library / "memory"
        forge_memory.save(path, [], anchors=[item, dict(item, page=3)])
        options = dict(memory=path, evidence=True)
        with_refs = papers.search(self.library, "activation patching", **options)
        raw = papers.search(self.library, "activation patching", evidence=True)
        self.assertEqual(raw["papers"], with_refs["papers"])
        self.assertEqual(with_refs["memory"]["checked_pages"], [item])
        self.assertTrue(with_refs["warnings"])
        self.assertFalse(
            papers.search(self.library, "activation patching", memory=path)["memory"][
                "checked_pages"
            ]
        )
