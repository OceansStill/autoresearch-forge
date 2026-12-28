"""Offline trial fixtures. These check the review protocol, not research quality."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge_evo_review as review


class TrialReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / "trial"
        self.common = "Does the sign survive?"
        self.one, self.two = "1" * 64, "a" * 64
        self.briefs = {
            self.one: f"Private premise 1\r\n{self.common}\r\n",
            self.two: f"Private premise 2\n{self.common}\n",
        }
        self.args = self.folder, self.common, self.briefs
        self.arm = self.folder / self.one
        self.key = self.folder / "key.json"
        self.form = self.folder / "assessment.json"
        self.packet = self.folder / "review.md"

    def submit(self, identical=False):
        review.prepare(*self.args)
        for version, brief in self.briefs.items():
            arm = self.folder / version
            self.assertEqual((arm / "brief.md").read_bytes(), brief.encode())
            (arm / "sent.md").write_bytes(brief.encode())
            text = "retain\r\n−x" if identical or version == self.one else "drop\tx"
            (arm / "answer.md").write_bytes(text.encode())

    def assess(self, identical=False):
        self.submit(identical)
        with patch.object(review, "SystemRandom") as random:
            random.return_value.shuffle.side_effect = list.reverse
            review.blind(*self.args, 2)
        form = json.loads(self.form.read_text())
        packet = self.packet.read_bytes().decode()
        quotes = {
            label: packet.split(f"## Answer {label}\n\n")[1].split("\n##")[0].strip()
            for label in "AB"
        }
        form.update(mechanisms="A,B", group_reason="Opposite sign predictions")
        votes = dict(
            importance="none", originality="A", prediction="B", feasibility="tie"
        )
        for axis, item in form["criteria"].items():
            item.update(choice=votes[axis], reason="Fixture reason", quotes=quotes)
        self.form.write_text(json.dumps(form))
        return form

    def test_private_order_and_stable_proof(self):
        self.assess()
        packet = self.packet.read_bytes().decode()
        self.assertIn(self.common, packet)
        self.assertIn("## Answer A\n\ndrop\tx", packet)
        self.assertIn("## Answer B\n\nretain\r\n−x", packet)
        for private in ("Private premise", self.one, self.two, str(self.home)):
            self.assertNotIn(private, packet + self.form.read_text())
        first = review.result(*self.args, 2)
        self.assertEqual(
            first["outcomes"],
            dict(
                importance="none",
                originality=self.two,
                prediction=self.one,
                feasibility="tie",
            ),
        )
        self.assertEqual(first["distinct_mechanisms"], 2)
        self.assertRegex(first["fingerprint"], "^[0-9a-f]{64}$")
        self.assertEqual(first, review.result(*self.args, 2))
        for path in (self.key, self.form):
            body = path.read_bytes()
            path.write_bytes(body + b" ")
            self.assertNotEqual(
                first["fingerprint"], review.result(*self.args, 2)["fingerprint"]
            )
            path.write_bytes(body)

    def test_preserve_trials_and_reject_bad_inputs(self):
        for briefs in (
            {self.one: self.common},
            {**self.briefs, "b" * 64: self.common},
            {self.one: self.common, "../escape": self.common},
            {**self.briefs, self.one: "Different assignment"},
        ):
            with self.assertRaises(ValueError):
                review.prepare(self.folder, self.common, briefs)
            self.assertFalse(self.folder.exists())
        self.submit()
        with self.assertRaises(ValueError):
            review.prepare(*self.args)
        for path in (self.key, self.packet, self.form):
            path.write_bytes(b"preserve")
            with self.assertRaises(ValueError):
                review.blind(*self.args, 2)
            self.assertEqual(path.read_bytes(), b"preserve")
            self.assertEqual(list(self.folder.glob("*.*")), [path])
            path.unlink()

    def test_dispatch_and_length_checked_before_blinding(self):
        self.submit()
        brief, sent, answer = (
            self.arm / name for name in ("brief.md", "sent.md", "answer.md")
        )
        for paths, body in (
            ([sent], None),
            ([sent], self.briefs[self.one].replace("\r\n", "\n")),
            ([brief, sent], "changed together"),
            ([answer], " \n\t"),
            ([answer], "one\ttwo\nthree"),
            ([answer], self.two.upper()),
        ):
            original = paths[0].read_bytes()
            for path in paths:
                if body is None:
                    path.unlink()
                else:
                    path.write_bytes(body.encode())
            with self.assertRaises(ValueError):
                review.blind(*self.args, 2)
            self.assertFalse(self.packet.exists())
            for path in paths:
                path.write_bytes(original)
        for cap in (0, True, 2.5):
            with self.assertRaises(ValueError):
                review.blind(*self.args, cap)

    def test_no_linked_private_material_or_outputs(self):
        alias = self.home / "alias"
        alias.symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(ValueError):
            review.prepare(alias / "trial", self.common, self.briefs)
        self.submit()
        secret = self.home / "private"
        secret.write_text("Private")
        for path in (self.arm / "answer.md", self.arm / "sent.md", self.key, self.form):
            path.unlink(missing_ok=True)
            path.symlink_to(secret)
            with self.assertRaises(ValueError):
                review.blind(*self.args, 2)
            self.assertFalse(self.packet.exists())
            path.unlink()
            if path.parent == self.arm:
                path.write_bytes(
                    self.briefs[self.one].encode()
                    if path.name == "sent.md"
                    else b"sign"
                )
        sent = self.arm / "sent.md"
        sent.unlink()
        os.link(self.arm / "brief.md", sent)
        with self.assertRaises(ValueError):
            review.blind(*self.args, 2)
        self.assertEqual(secret.read_text(), "Private")

    def test_rebuild_packet_before_using_quotes(self):
        self.assess()
        for path in [
            self.packet,
            *(self.arm / name for name in ("brief.md", "sent.md", "answer.md")),
        ]:
            body = path.read_bytes()
            path.write_bytes(body + b" ")
            with self.assertRaises(ValueError):
                review.result(*self.args, 2)
            path.write_bytes(body)
        with self.assertRaises(ValueError):
            review.result(*self.args, 3)
        key = json.loads(self.key.read_text())
        original = self.key.read_bytes()
        for mapping in (
            {"A": self.one, "B": self.two},
            {"A": self.one, "B": self.one},
            {"A": "../escape", "B": self.two},
        ):
            self.key.write_text(json.dumps(dict(key, mapping=mapping)))
            with self.assertRaises(ValueError):
                review.result(*self.args, 2)
        self.key.write_bytes(original)
        self.packet.write_text("Different review")
        digest = sha256(self.packet.read_bytes()).hexdigest()
        key["files"]["review.md"] = digest
        self.key.write_text(json.dumps(key))
        self.form.write_text(
            json.dumps(dict(json.loads(self.form.read_text()), packet_sha256=digest))
        )
        with self.assertRaises(ValueError):
            review.result(*self.args, 2)

    def test_exact_quotes_and_equivalence(self):
        form = self.assess()
        for group in ("A+B", "unknown"):
            form["mechanisms"] = group
            self.form.write_text(json.dumps(form))
            if group == "A+B":
                with self.assertRaisesRegex(ValueError, "originality"):
                    review.result(*self.args, 2)
            else:
                self.assertIsNone(review.result(*self.args, 2)["distinct_mechanisms"])
        form["criteria"]["prediction"]["quotes"]["B"] = "retain\n−x"
        self.form.write_text(json.dumps(form))
        with self.assertRaisesRegex(ValueError, "exact quote"):
            review.result(*self.args, 2)

    def test_identical_answers_cannot_differ(self):
        form = self.assess(identical=True)
        with self.assertRaisesRegex(ValueError, "Identical"):
            review.result(*self.args, 2)
        form["mechanisms"] = "A+B"
        for item in form["criteria"].values():
            item["choice"] = "tie"
        self.form.write_text(json.dumps(form))
        self.assertEqual(review.result(*self.args, 2)["distinct_mechanisms"], 1)
