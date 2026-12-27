"""Local fixtures only. No generated proposals, literature searches or model calls."""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import forge
import forge_arena
import forge_spark


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.parser = argparse.ArgumentParser()
        commands = self.parser.add_subparsers()
        forge_arena.register(commands)
        forge_spark.register(commands)
        self.registry = forge.registry_at(
            Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
        )
        self.project("first")

    def project(self, question):
        self.root = self.home / question
        self.root.mkdir()
        self.folder = self.root / "arena/pair"
        (self.root / "question.md").write_text(question)
        plan = forge.compose(self.registry, question, workflow="architecture")
        plan["question_sha256"] = sha256(question.encode()).hexdigest()
        (self.root / "forge-plan.json").write_text(json.dumps(plan))
        (self.root / "shared.md").write_text("Common evidence")
        self.study = dict(
            kind="fixture",
            as_of="2025-01-01",
            model="private-model",
            effort="high",
            tools="none",
            budget="equal",
            reviewer="private-reviewer",
            arms={},
        )
        arms = self.study["arms"]
        for name, text in (("ordinary", "x+x"), ("native", "x+X")):
            (self.root / f"{name}.md").write_text(text)
            (self.root / f"{name}.log").write_text(f"private {name} record")
            arms[name] = dict(
                status="submitted",
                usage="fixture",
                coverage="none",
                trace=f"{name}.log",
            )

    def invoke(self, *args):
        options = self.parser.parse_args(list(map(str, args)))
        out = io.StringIO()
        with redirect_stdout(out):
            options.handler(options)
        return out.getvalue()

    def cli(self, action, *args):
        return self.invoke("arena", action, self.root, "pair", *args)

    def prepare(self, source="shared.md"):
        (self.root / "runs.json").write_text(json.dumps(self.study))
        options = [
            "--mode",
            "paired",
            "--stage",
            "proposal",
            "--source",
            source,
            "--conditions",
            "runs.json",
        ]
        for name, entry in self.study["arms"].items():
            if entry["status"] == "submitted":
                options.extend(["--answer", f"{name}={name}.md"])
        self.cli("prepare", *options)
        return self.folder

    def compare(self):
        self.prepare()
        self.cli("compare")
        packet = (self.folder / "review.md").read_text()
        form = json.loads((self.folder / "assessment.json").read_text())
        form.update(
            mechanisms="A,B", group_reason="For x=1 and X=3 the answers differ."
        )
        quotes = {
            label: packet.split(f"## Answer {label}\n\n")[1].splitlines()[0]
            for label in "AB"
        }
        for axis, item in form["criteria"].items():
            choice = dict(
                importance="tie", originality="B", prediction="A", feasibility="none"
            )
            item.update(
                choice=choice[axis], reason=f"Fixture {axis}", quotes=quotes.copy()
            )
        return form

    def reveal(self, form):
        (self.folder / "assessment.json").write_text(json.dumps(form))
        return json.loads(self.cli("reveal", "--assessment", "assessment.json"))

    def report(self, *folders):
        return json.loads(self.invoke("arena", "report", *folders))["groups"]

    def test_exact_text_for_legacy_modes(self):
        for number, texts in enumerate(
            (
                ("f(x,X)=x+x", "f(x,X)=x+X", "f(x,X)=X+X"),
                ("x + x", "x  + x", "x  + x\r\n"),
            )
        ):
            with self.subTest(texts=texts):
                self.project(f"expressions{number}")
                self.cli("prepare")
                for n, text in enumerate(texts, 1):
                    (self.folder / str(n) / "answer.md").write_bytes(text.encode())
                self.cli("compare")
                packet = (self.folder / "review.md").read_bytes()
                for text in texts:
                    self.assertIn(text.encode(), packet)
                verdict = json.loads(
                    self.cli("reveal", "--choice", "A", "--reason", "Clear")
                )
                self.assertEqual(verdict["distinct_answers"], 3)

    def test_pair_keeps_origins_private_and_maps_axes_separately(self):
        form = self.compare()
        packet = (self.folder / "review.md").read_text()
        self.assertIn("Common evidence", packet)
        self.assertIn("2025-01-01", packet)
        self.assertNotIn("Answer C", packet)
        for token in ("ordinary", "native", "private", "runs.json", ".log"):
            self.assertNotIn(token, packet + json.dumps(form))
        with self.assertRaisesRegex(ValueError, "assessment"):
            self.cli("reveal", "--choice", "A", "--reason", "Guess")
        verdict = self.reveal(form)
        self.assertEqual(verdict["distinct_mechanisms"], 2)
        outcomes = verdict["outcomes"]
        self.assertEqual(outcomes["originality"], verdict["mapping"]["B"])
        self.assertEqual(outcomes["prediction"], verdict["mapping"]["A"])
        self.assertEqual(outcomes["importance"], "tie")
        self.assertEqual(outcomes["feasibility"], "none")
        self.assertNotIn("choice", verdict)
        self.assertEqual(form, verdict["review"])

    def test_grounding_and_grouping(self):
        form = self.compare()
        for change in (
            lambda d: d.update(packet_sha256="different"),
            lambda d: d.update(mechanisms="A+B"),
            lambda d: d.update(group_reason=" "),
            lambda d: d["criteria"].pop("importance"),
            lambda d: d["criteria"]["originality"].update(reason=""),
            lambda d: d["criteria"]["prediction"]["quotes"].update(A="missing"),
            lambda d: d["criteria"]["prediction"]["quotes"].pop("B"),
            lambda d: d["criteria"]["feasibility"].update(choice="C"),
        ):
            invalid = json.loads(json.dumps(form))
            change(invalid)
            with self.assertRaises(ValueError):
                self.reveal(invalid)
            self.assertFalse((self.folder / "verdict.json").exists())
        form["mechanisms"] = "unknown"
        self.assertIsNone(self.reveal(form)["distinct_mechanisms"])

    def test_identical_pair_cannot_win_or_split(self):
        (self.root / "native.md").write_text("x+x")
        form = self.compare()
        with self.assertRaisesRegex(ValueError, "Identical"):
            self.reveal(form)
        form.update(mechanisms="A+B", group_reason="Same operation")
        with self.assertRaisesRegex(ValueError, "tie or none"):
            self.reveal(form)
        for item in form["criteria"].values():
            item["choice"] = "tie"
        self.assertEqual(self.reveal(form)["distinct_mechanisms"], 1)

    def test_summary_keeps_misses_deviations_and_different_designs_separate(self):
        reviewed = self.folder
        self.reveal(self.compare())
        self.project("second")
        another = self.folder
        self.reveal(self.compare())
        self.project("third")
        self.study["arms"]["ordinary"] = {"status": "failed", "reason": "no response"}
        failed = self.prepare()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.cli("compare")
        self.project("fourth")
        unscored = self.prepare()
        self.project("fifth")
        deviated = self.folder
        self.study["arms"]["native"]["deviation"] = "extra budget"
        self.reveal(self.compare())
        self.project("sixth")
        self.study["budget"] = "other budget"
        other = self.prepare()
        first, second = self.report(
            reviewed, another, failed, unscored, deviated, other
        )
        self.assertEqual(first["counted_pairs"], 2)
        self.assertEqual(first["criteria"]["importance"]["tie"], 2)
        self.assertEqual(first["criteria"]["feasibility"]["none"], 2)
        self.assertEqual(first["mechanisms"]["two"], 2)
        rows = first["problems"]
        self.assertEqual(rows[2]["arms"]["ordinary"]["reason"], "no response")
        self.assertEqual(rows[3]["status"], "awaiting_review")
        self.assertFalse(rows[4]["counted"])
        self.assertEqual(second["counted_pairs"], 0)
        with self.assertRaisesRegex(ValueError, "each question once"):
            self.report(reviewed, reviewed)

    def test_traces_and_evidence_must_remain_local_and_unchanged(self):
        run = self.study["arms"]["native"]
        for value in ("../trace", "ordinary.log", "shared.md", "native.md"):
            run["trace"] = value
            with self.assertRaises(ValueError):
                self.prepare()
        run["trace"] = "native.log"
        with self.assertRaisesRegex(ValueError, "private"):
            self.prepare("runs.json")
        self.reveal(self.compare())
        for path in (
            self.root / "native.log",
            self.root / "runs.json",
            self.folder / "assessment.json",
            self.folder / "review.md",
        ):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "changed"):
                self.report(self.folder)
            path.write_bytes(original)

    def test_reuse_spark_brief_checks_cutoff_and_original_evidence(self):
        self.invoke(
            "spark",
            "prepare",
            self.root,
            "replay",
            "--problem",
            "Question",
            "--source",
            "shared.md",
            "--angle",
            "theory",
            "--as-of",
            "2024-09-01",
        )
        source = "spark/replay/theory/brief.md"
        with self.assertRaisesRegex(ValueError, "cutoff"):
            self.prepare(source)
        self.study["as_of"] = "2024-09-01"
        self.prepare(source)
        (self.root / "shared.md").write_text("Later evidence")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.cli("compare")

    def test_spark_reviews_hide_author_instructions_and_project_question(self):
        for label, filename in (
            ("shared", "shared.md"),
            ("brief", "theory/brief.md"),
            ("legacy", "theory/brief.md"),
        ):
            with self.subTest(label=label):
                self.project(f"private-project-{label}")
                self.invoke(
                    "spark",
                    "prepare",
                    self.root,
                    "replay",
                    "--problem",
                    "Fixed problem",
                    "--source",
                    "shared.md",
                    "--angle",
                    "theory",
                    "--as-of",
                    "2025-01-01",
                )
                if label == "legacy":
                    path = self.root / "spark/replay/round.json"
                    meta = json.loads(path.read_text())
                    meta["packets"].pop("shared.md")
                    path.write_text(json.dumps(meta))
                    (path.parent / "shared.md").unlink()
                self.prepare(f"spark/replay/{filename}")
                self.cli("compare")
                packet = (self.folder / "review.md").read_text()
                self.assertIn("Fixed problem", packet)
                self.assertIn("Common evidence", packet)
                self.assertNotIn("private-project", packet)
                self.assertNotIn("Develop one original", packet)
                self.assertNotIn(forge_spark.DEFAULTS["theory"], packet)

    def test_fixture_and_condition_declarations(self):
        self.study["kind"] = "replay"
        (self.root / "native.md").write_text("synthetic: true\nUnsigned answer")
        with self.assertRaisesRegex(ValueError, "fixture"):
            self.prepare()
        self.study["kind"] = "fixture"
        self.study["arms"]["native"]["budget"] = "double"
        with self.assertRaisesRegex(ValueError, "deviation"):
            self.prepare()
        self.study["arms"]["native"]["deviation"] = "double budget"
        self.prepare()

    def test_three_way_spark_review_omits_author_prompt(self):
        self.invoke(
            "spark",
            "prepare",
            self.root,
            "replay",
            "--problem",
            "Frozen question",
            "--angle",
            "theory",
            "--as-of",
            "2025-01-01",
        )
        (self.root / "third.md").write_text("X+X")
        self.cli(
            "prepare",
            "--mode",
            "external",
            "--source",
            "spark/replay/theory/brief.md",
            "--answer",
            "x=ordinary.md",
            "--answer",
            "y=native.md",
            "--answer",
            "z=third.md",
        )
        self.cli("compare")
        packet = (self.folder / "review.md").read_text()
        self.assertIn("Frozen question", packet)
        self.assertNotIn("Develop one original", packet)
        self.assertNotIn(forge_spark.DEFAULTS["theory"], packet)
