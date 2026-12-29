"""Offline evidence, evaluation and sharing boundaries using synthetic data only."""

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import forge_memory
import forge_papers

try:
    from evals import retrieval
except ImportError:
    retrieval = None


class MemoryBoundaries(unittest.TestCase):
    def test_comparisons_keep_uncertainty_and_filter_metrics(self):
        base = dict(
            axis="length",
            metric="accuracy",
            setting="same",
            paper="a",
            direction="higher",
        )
        b = dict(base, paper="b", direction="lower", uncertain=True)
        for axis, focus, total in [
            (None, {"a"}, 1),
            (None, {"missing"}, 0),
            ("length", set(), 1),
            ("depth", {"a"}, 0),
        ]:
            rows = [base, b, dict(b, metric="loss")]
            pairs = forge_memory.differences(rows, focus, axis, 10)
            self.assertEqual(len(pairs), total)
            if total:
                self.assertEqual(pairs[0]["relation"], "uncertain")
                self.assertTrue(pairs[0]["cross_paper"])

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "Optional Wiki importer")
    def test_selected_wikis_only_no_unrelated_material(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "allowed"
            folder.mkdir()
            first = "---\ntype: paper\ntitle: Study\nexternal_ids:\n  arxiv: '1234.56789v3'\n---\n# Study\n\nReading"
            (root / "excluded.md").write_text(first)
            (folder / "paper.md").write_text(first)
            (folder / "other.md").write_text(
                first.replace("1234.56789v3", "9999.99999")
            )
            (folder / "trial.md").write_text(
                first.replace("type: paper", "type: experiment")
            )
            notes = list(
                forge_memory.readings(
                    root, {"1234.56789": {"title": "Study"}}, ["allowed"]
                )
            )
            self.assertEqual([r["paper"] for r in notes], [None, "1234.56789"])
            self.assertTrue(all(r["scope"] == "reading_only" for r in notes))
            self.assertNotIn("excluded", json.dumps(notes))
            (folder / "sym.md").symlink_to(root / "excluded.md")
            with self.assertRaises(ValueError):
                list(forge_memory.readings(root, {}, ["allowed"]))

    def test_source_must_be_inside_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "project").mkdir()
            (root / "note").write_text("not shared")
            with self.assertRaises(ValueError):
                forge_memory.stamp(root / "project", "../note")

    def test_blind_tasks_never_open_shared_memory_or_encoder(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                {
                    "FORGE_PAPERS": tmp,
                    "FORGE_ENCODER": "local",
                    "FORGE_PAPER_MEMORY": "private",
                },
                clear=True,
            ),
            patch.object(forge_papers, "search", side_effect=AssertionError("lookup")),
        ):
            p = Path(tmp)
            for q in (
                "盲审",
                "双留出",
                "holdout evaluation",
                "blind trial",
                "分析材料\n\n2026-01-01 更新。不要检索",
            ):
                (p / "question.md").write_text(q)
                plan = {"question_sha256": sha256(q.encode()).hexdigest()}
                self.assertIsNone(forge_papers.for_step(p, plan, "evidence"))


@unittest.skipIf(retrieval is None, "Optional SQLite")
class Benchmark(unittest.TestCase):
    def test_query_only_and_no_credit_for_incidental_pages(self):
        case = dict(query="small changes", paper="ref", page=8, anchor="sealed label")
        report = dict(
            papers=[dict(arxiv="ref", passages=[dict(page=8, match="companion")])],
            warnings=[],
        )
        with patch.object(forge_papers, "search", return_value=report) as method:
            data = retrieval.run([case], Path("."), None)
            self.assertNotIn("ref", str(method.call_args))
            self.assertNotIn("sealed label", str(method.call_args))
            self.assertEqual(data["page_in_top3"], 0)
            self.assertEqual(data["top1"], 1)
        self.assertEqual(retrieval.scores([case], [[]])["top3"], 0)
        with self.assertRaises(ValueError):
            retrieval.scores([case], [])
        with (
            patch.object(
                forge_papers, "search", return_value={"warnings": ["no index"]}
            ),
            self.assertRaises(ValueError),
        ):
            retrieval.run([case], Path("."), None)
