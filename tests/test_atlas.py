"""An offline, synthetic Git snapshot for the reader and project handoff."""

import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from build import ROOT
import forge_atlas as atlas
from forge_evidence import step_context
from forge_plan import validate_plan


MARKET = Path(os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace")).resolve()


def inputs():
    docs = {
        name: '<a id="q"></a>\n## A question\n[check](diagnostics.md#trace)'
        for name in atlas.GUIDES
    }
    docs["papers.md"] = (
        '<a id="paper-x"></a>\n- **[A measurement](https://example.org/paper)**'
    )
    docs["diagnostics.md"] = (
        '<a id="trace"></a>\n### Trace one variable\nCheck both sites.'
    )
    docs["phenomena/example.md"] = ""
    docs["README.zh-CN.md"] = ""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(atlas.FIELDS)
    for key, other, zh in (
        ("states", "readouts", "循环状态"),
        ("readouts", "rank", "答案变化"),
        ("rank", "states", "预测排序"),
    ):
        ref = f"phenomena/example.md#{key}"
        docs["phenomena/example.md"] += (
            f'<a id="{key}"></a>\n## {key}\nReported only.\n'
        )
        docs["README.zh-CN.md"] += f"| [{key}]({ref}) | {zh} |\n"
        writer.writerow(
            [
                "Test topic",
                key,
                "A summary",
                "One token",
                f"Observed {key}",
                "Measure twice",
                "One model only",
                "https://example.org/paper",
                ref,
                f"phenomena/example.md#{other}",
                "diagnostics.md#trace",
            ]
        )
    docs["phenomena.csv"] = out.getvalue()
    return docs


class ReaderTests(unittest.TestCase):
    def test_bilingual_search_and_directed_references(self):
        index = atlas.Atlas(inputs(), "a" * 40)
        self.assertEqual(index.search("循环")[0]["id"], "states")
        self.assertEqual(index.search("READOUTS")[0]["id"], "readouts")
        self.assertEqual(index.search("nonexistent"), [])
        self.assertEqual(index.stats()["directed_links"], 3)
        self.assertEqual(
            index.connect(["states"])["edges"],
            [("states", "readouts"), ("rank", "states")],
        )
        result = index.connect(["states", "readouts", "states"])
        self.assertEqual(result["edges"], [("states", "readouts")])
        self.assertEqual(result["papers"][0]["entries"], ["states", "readouts"])
        self.assertEqual(result["guides"][0]["via"], ["diagnostics.md#trace"])
        self.assertIn("One model only", atlas.markdown(result))
        self.assertIn("/blob/" + "a" * 40 + "/", atlas.markdown(result))
        with self.assertRaises(ValueError):
            index.connect(["unknown"])

    def test_malformed_snapshots(self):
        for file, old in [
            ("phenomena/example.md", 'id="rank"'),
            ("phenomena.csv", "example.md#states"),
            ("diagnostics.md", 'id="trace"'),
            ("papers.md", "example.org"),
            ("open-questions.md", "trace"),
            ("phenomena.csv", "evidence_scope"),
        ]:
            docs = inputs()
            docs[file] = docs[file].replace(old, "broken", 1)
            with self.subTest(changed=file), self.assertRaises(ValueError):
                atlas.Atlas(docs, "a" * 40)
        for rev in ("HEAD", "main", "1234567", "--help"):
            with self.assertRaises(ValueError):
                atlas.load(rev=rev)

    def test_offline_html_escapes_data_and_preserves_files(self):
        docs = inputs()
        docs["phenomena.csv"] = docs["phenomena.csv"].replace(
            "A summary", "</script><script>oops"
        )
        reader = atlas.Atlas(docs, "b" * 40)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "view.html"
            with patch("builtins.print"):
                atlas.browse(reader, target)
            page = target.read_text()
            self.assertNotIn("<script>oops", page)
            self.assertNotIn("__ATLAS_DATA__", page)
            self.assertIn("循环状态", page)
            with self.assertRaises(FileExistsError):
                atlas.browse(reader, target)


class ProjectAtlasTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.repo = root / "atlas"
        self.project = root / "project"
        self.repo.mkdir()

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", self.repo, *args], text=True
            ).strip()

        git("init", "-q")
        for name, text in inputs().items():
            target = self.repo / name
            target.parent.mkdir(exist_ok=True)
            target.write_text(text)
        git("add", ".")
        git(
            "-c",
            "user.name=Example",
            "-c",
            "user.email=example@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        )
        self.sha = git("rev-parse", "HEAD")
        self.env = dict(
            os.environ,
            HOME=str(root),
            FORGE_ATLAS_REPO=str(self.repo),
            FORGE_ATLAS_REVISION=self.sha,
            FORGE_MARKETPLACE=str(MARKET),
        )
        self.cli(
            "init",
            self.project,
            "--question",
            "循环次数增加后准确率没有提高，检查循环状态",
        )

    def cli(self, *args, ok=True, script=ROOT / "forge.py"):
        out = subprocess.run(
            [sys.executable, script, *args],
            env=self.env,
            text=True,
            capture_output=True,
            cwd=self.repo.parent,
        )
        self.assertEqual(out.returncode == 0, ok, out.stderr)
        return out.stdout if ok else out.stdout + out.stderr

    def test_pinned_data_and_installed_helper(self):
        csv_file = self.repo / "phenomena.csv"
        csv_file.write_text("uncommitted content")
        script = MARKET / "plugins/forge-atlas/scripts/atlas.py"
        self.assertEqual(
            json.loads(self.cli("atlas", "check", script=script))["revision"], self.sha
        )
        self.assertIn(
            "Trace one variable",
            self.cli("atlas", "show", "diagnostics.md#trace", script=script),
        )
        self.assertIn(
            "Reported only", self.cli("atlas", "show", "phenomena/example.md#states")
        )
        self.assertIn("states", self.cli("atlas", "search", "循环", script=script))
        self.assertEqual(csv_file.read_text(), "uncommitted content")
        self.assertFalse((self.project / "research-wiki/atlas").exists())
        self.assertIn(
            "Cannot read", self.cli("atlas", "check", "--revision", "1" * 40, ok=False)
        )

    def test_mechanism_and_other_routes(self):
        plan = json.loads((self.project / "forge-plan.json").read_text())
        self.assertEqual(plan["workflow"], "mechanism")
        validate_plan(dict(plan, version="3.2.0"))
        skills = [s["skills"][0]["id"] for s in plan["steps"][:3]]
        self.assertEqual(
            skills,
            [
                "forge-atlas:phenomena-" + k
                for k in ("search", "connect", "to-mechanism")
            ],
        )
        info = json.loads(self.cli("step", self.project, "directions", "--json"))
        self.assertEqual(info["atlas"]["matches"][0]["id"], "states")
        self.assertIn(
            self.sha[:12], self.cli("doctor", self.project, "--stage", "directions")
        )
        for name in (
            "architecture",
            "optimizer",
            "theory",
            "general",
            "improvement",
            "campaign",
        ):
            plan = json.loads(
                self.cli("plan", "--workflow", name, "--question", "Q", "--json")
            )
            self.assertNotIn("forge-atlas:", json.dumps(plan))
        self.env["FORGE_ATLAS_REPO"] = str(self.repo.parent / "missing")
        self.assertIn(
            "unavailable",
            json.loads(self.cli("step", self.project, "directions", "--json"))["atlas"],
        )
        self.assertIn(
            "needs-input",
            self.cli("doctor", self.project, "--stage", "directions", ok=False),
        )
        self.assertFalse((self.repo.parent / "missing").exists())

    def test_reading_notes_survive_transfer_but_expire_on_change(self):
        cmd = ("atlas", "connect", "states", "readouts", "--save-to", self.project)
        note = self.cli(*cmd).strip().splitlines()[-1]
        self.assertEqual(self.cli(*cmd).strip(), note)
        self.assertEqual(
            len(list((self.project / "research-wiki/forge").glob("*.json"))), 1
        )
        path = self.project / note
        saved = path.read_text()
        self.assertIn(self.sha, saved)
        self.assertNotIn("准确率没有提高", saved)
        self.assertNotIn("attack-premise", step_context(self.project, "decision"))
        for name in ("architecture", "optimizer"):
            self.cli("replan", self.project, "--workflow", name, "--through", "design")
            self.assertIn(note, step_context(self.project, "design"))
        path.write_text("local comment")
        self.assertIn("Changed evidence", step_context(self.project, "design"))
        self.cli(*cmd, ok=False)
        self.assertEqual(path.read_text(), "local comment")
        path.write_text(saved)
        (self.project / "question.md").write_text("Different question")
        self.assertIn("Changed evidence", step_context(self.project, "design"))
        self.assertIn("Replan", self.cli(*cmd, ok=False))

    def test_contrast_transfers_to_independent_authors_only_as_local_reading(self):
        flags = ("--atlas", "states", "readouts")
        view = json.loads(
            self.cli("step", self.project, "directions", *flags, "--json")
        )["atlas"]
        self.assertEqual(view["status"], "reading_only")
        self.assertEqual(view["contrasts"][0]["diagnostics"], ["diagnostics.md#trace"])
        self.assertIn("Trace one variable", view["contrasts"][0]["question"])
        self.assertIn("One model only", view["reading"])
        self.assertFalse((self.project / "research-wiki/atlas").exists())
        self.cli("step", self.project, "decision", *flags, ok=False)
        self.cli("step", self.project, "directions", "--atlas", "missing", ok=False)
        self.cli("replan", self.project, "--workflow", "architecture")
        run = (
            "spark",
            "prepare",
            self.project,
            "first",
            "--problem",
            "How can a state retain an answer?",
            *flags,
        )
        self.cli(*run, "--as-of", "2020-01-01", ok=False)
        self.cli(*run)
        folder = self.project / "spark/first"
        meta = json.loads((folder / "round.json").read_text())
        self.assertEqual(meta["atlas"]["revision"], self.sha)
        shared = (folder / "shared.md").read_text()
        self.assertIn("Trace one variable", shared)
        self.assertNotIn("Derive an operation", shared)
        self.assertNotIn("Start from an invariant", shared)
        for angle in meta["angles"]:
            brief = (folder / angle / "brief.md").read_text()
            self.assertIn("reading_only", brief)
            self.assertIn("Derive an operation", brief)
            self.assertIn("Trace one variable", brief)
            self.assertNotIn(
                "Trace one variable", (folder / angle / "query.txt").read_text()
            )
        self.assertIn(
            "Reading only", self.cli("spark", "synthesize", self.project, "first")
        )

    def test_wiki_link_cannot_redirect_export(self):
        (self.project / "research-wiki/atlas").symlink_to(
            self.repo, target_is_directory=True
        )
        self.assertIn(
            "unlinked",
            self.cli("atlas", "connect", "states", "--save-to", self.project, ok=False),
        )
        self.assertFalse(list(self.repo.glob(f"{self.sha[:12]}*.md")))
