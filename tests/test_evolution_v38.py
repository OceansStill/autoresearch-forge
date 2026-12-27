"""Real native initialization and independent, local rounds without model calls."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from build import ROOT
from forge_comparison import shared_task
from forge_evidence import Sources


class EvolutionTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = Path(t.name).resolve() / "study"
        self.s = self.p / "spark"
        self.run_cli(
            "init",
            self.p,
            "--workflow",
            "architecture",
            "--question",
            "Design a new block",
        )
        self.action("prepare", "base", "--problem", "What preserves sign?")

    def run_cli(self, *args, fail=False):
        x = subprocess.run(
            [sys.executable, ROOT / "forge.py", *args],
            cwd=self.p.parent,
            text=True,
            capture_output=True,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        )
        self.assertEqual(x.returncode == 0, not fail, x.stderr or x.stdout)
        return x.stderr if fail else x.stdout

    def action(self, action, name, *args, **kwargs):
        return self.run_cli("spark", action, self.p, name, *args, **kwargs)

    def draft(self, round_name, branch, op, *extra, fail=False):
        return self.action(
            "draft",
            round_name,
            branch,
            "--operation",
            op,
            "--control",
            "linear map",
            "--prediction",
            "retains the sign",
            *extra,
            fail=fail,
        )

    def test_selective_depth_and_native_resumption(self):
        self.action(
            "prepare",
            "deep",
            "--problem",
            "Where is sign lost?",
            "--depth",
            "experiment",
            "--angle",
            "theory",
        )
        self.action("start", "deep", "theory")
        self.assertIn("phase0", self.action("next", "deep", "theory"))
        contract = self.s / "deep/theory/native/run_contract.json"
        state = json.loads(contract.read_text())
        self.assertEqual(state["depth"], "experiment")
        state["depth"] = "idea"
        contract.write_text(json.dumps(state))
        self.assertIn("incomplete_or_changed", self.action("status", "deep"))
        self.action("next", "deep", "theory", fail=True)
        self.draft("deep", "theory", "unreviewed", fail=True)

    def test_two_private_revisions_and_composition(self):
        self.draft("base", "theory", "signal A")
        self.draft("base", "learning", "signal B")
        self.draft("base", "theory", "try to overwrite", fail=True)
        (self.p / "note.md").write_text("private residual")
        self.action(
            "refine",
            "second",
            "--from",
            "base",
            "--angle",
            "theory",
            "--angle",
            "learning",
            "--feedback",
            "learning=note.md",
        )
        for branch, op, other in [
            ("theory", "signal A", "signal B"),
            ("learning", "signal B", "signal A"),
        ]:
            arm = self.s / "second" / branch
            brief = (arm / "brief.md").read_text()
            self.assertIn(op, brief)
            self.assertNotIn(other, brief)
            self.assertEqual("private residual" in brief, branch == "learning")
            self.assertNotIn(op, (arm / "query.txt").read_text())
            self.draft("second", branch, op + "2", "--change", "Subtract the mean")
        self.action(
            "refine",
            "third",
            "--from",
            "second",
            "--angle",
            "learning",
            "--depth",
            "experiment",
        )
        self.action("start", "third", "learning")
        self.assertIn("signal B2", (self.s / "third/learning/brief.md").read_text())
        self.assertIn("signal B", self.action("synthesize", "second"))
        self.action(
            "combine",
            "joint",
            "--parent",
            "second/theory",
            "--parent",
            "second/learning",
            "--interaction",
            "Only joint centering should cancel drift",
        )
        b = self.s / "joint/joint/brief.md"
        for term in ("signal A2", "signal B2", "Only joint centering", "each alone"):
            self.assertIn(term, b.read_text())
        task, _, _ = shared_task(Sources(self.p), [b])
        self.assertIn("What preserves sign?", task)
        self.assertNotIn("signal", task)
        self.assertNotIn("private residual", task)
        (self.p / "note.md").write_text("new observation")
        self.assertIn("incomplete_or_changed", self.action("status", "joint"))
        self.assertIn("incomplete_or_changed", self.action("status", "third"))
        self.assertEqual(
            json.loads(self.action("status", "second"))[0]["status"], "local_draft"
        )

    def test_preserve_sources_and_reject_artificial_diversity(self):
        self.draft("base", "architecture", "x + y")
        self.draft("base", "learning", "x + y")
        self.action(
            "combine",
            "copy",
            "--parent",
            "base/architecture",
            "--parent",
            "base/learning",
            "--interaction",
            "fake",
            fail=True,
        )
        self.action("prepare", "other", "--problem", "Another task")
        self.draft("other", "theory", "z + y")
        self.action(
            "combine",
            "bad",
            "--parent",
            "base/architecture",
            "--parent",
            "other/theory",
            "--interaction",
            "different",
            fail=True,
        )
        self.action(
            "refine", "other2", "--from", "base", "--angle", "theory", fail=True
        )
        self.assertFalse((self.s / "other2").exists())
        self.action("refine", "again", "--from", "base", "--angle", "learning")
        self.draft("again", "learning", "x - y", fail=True)
        self.draft("again", "learning", "x - y", "--change", "Flip one input")
        (self.s / "base/learning/draft.json").write_text("{}")
        self.assertIn("incomplete_or_changed", self.action("status", "again"))
