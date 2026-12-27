"""Six isolated initial answers and one later observation. No model work."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge
from evals import discovery


class PanelTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "comparisons/demo"
        registry = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )
        plan = forge.compose(registry, "Propose a new optimizer")
        self.write("question.md", "Propose a new optimizer")
        plan["question_sha256"] = forge.sha256(
            (self.root / "question.md").read_bytes()
        ).hexdigest()
        self.write("forge-plan.json", plan)
        self.write(
            "conditions.json",
            dict(
                kind="fixture",
                model="example",
                effort="test",
                tools="none",
                budget="same per arm",
                reviewer="hidden reviewer",
                as_of="2025-01-01",
            ),
        )
        self.write("first.md", "Initial common evidence")
        self.run_cli(
            "prepare", "--conditions", "conditions.json", "--source", "first.md"
        )
        self.write("later.md", "New observation")

    def write(self, name, data):
        (self.root / name).write_text(
            data if isinstance(data, str) else json.dumps(data)
        )

    def run_cli(self, action, *args):
        with (
            patch.object(
                sys, "argv", ["discovery", action, str(self.root), "demo", *args]
            ),
            redirect_stdout(StringIO()),
        ):
            discovery.main()

    def test_one_problem_five_comparisons_and_update_rubric(self):
        runs = {}
        for i, arm in enumerate(discovery.ARMS):
            packet = (self.folder / arm / "brief.md").read_text()
            self.assertIn("Initial common evidence", packet)
            self.assertNotIn("New observation", packet)
            self.write(self.folder / arm / "initial.md", f"Original {i}")
            self.write(f"{arm}.log", f"Private trace {i}")
            runs[arm] = dict(
                status="submitted", usage="1", coverage="none", trace=f"{arm}.log"
            )
        self.run_cli("update", "--observation", "later.md")
        for i, arm in enumerate(discovery.ARMS):
            folder = self.folder / "update" / arm
            self.assertIn("New observation", (folder / "brief.md").read_text())
            self.write(folder / "revision.md", f"New proposal {i}")
        self.write("runs.json", runs)
        self.run_cli("pairs", "--runs", "runs.json")
        paths = list((self.root / "arena").glob("*"))
        self.assertEqual(len(paths), 5)
        for path in paths:
            packet = (path / "review.md").read_text()
            self.assertIn("New observation", packet)
            self.assertNotIn("Private trace", packet)
            self.assertNotIn("hidden reviewer", packet)
            self.assertEqual(packet.count("## Revision"), 2)
            form = json.loads((path / "assessment.json").read_text())
            self.assertIn("revision", form["criteria"])
            form.update(mechanisms="unknown", group_reason="Insufficient evidence")
            for item in form["criteria"].values():
                item.update(
                    choice="none",
                    reason="fixture",
                    quotes={"A": "Original", "B": "Original"},
                )
            self.write(path / "assessment.json", form)
            with (
                patch.object(
                    sys,
                    "argv",
                    [
                        "forge",
                        "arena",
                        "reveal",
                        str(self.root),
                        path.name,
                        "--assessment",
                        "assessment.json",
                    ],
                ),
                redirect_stdout(StringIO()),
            ):
                forge.main()
        groups = forge.forge_arena.paired.summarize(
            forge.forge_arena._row(path) for path in paths
        )["groups"]
        self.assertEqual(len(groups), 5)
        for group in groups:
            self.assertEqual(group["criteria"]["revision"]["none"], 1)

    def test_no_rewriting_history_or_dropping_missing_arms(self):
        self.write(self.folder / "plain/initial.md", "First")
        self.run_cli("update", "--observation", "later.md")
        self.write(
            "runs.json",
            {a: dict(status="missing", reason="Unavailable") for a in discovery.ARMS},
        )
        self.write(self.folder / "plain/initial.md", "Changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_cli("pairs", "--runs", "runs.json")
        self.write(self.folder / "plain/initial.md", "First")
        self.run_cli("pairs", "--runs", "runs.json")
        for path in (self.root / "arena").glob("*"):
            self.assertEqual(forge.forge_arena._row(path)["status"], "incomplete")
            self.assertFalse((path / "review.md").exists())
