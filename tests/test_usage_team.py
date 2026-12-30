"""Check recorded team lookups against a disposable two-member board."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import os
import unittest

import forge_team
from forge_team_shared import read, signature
import forge_usage

if __package__:
    from . import test_field
else:
    import test_field


class TeamUsageTests(unittest.TestCase):
    def setUp(self):
        self.field = test_field.FieldTests()
        self.addCleanup(self.field.doCleanups)
        self.field.setUp()
        self.root = self.field.root
        (self.root / "b/question.md").write_text("Check a second design")
        for actor in "ab":
            digest = signature(self.root, f"{actor}/question.md")
            self.field.save(
                f"{actor}/forge-plan.json",
                dict(workflow="mechanism", question_sha256=digest),
            )
        os.environ.pop("FORGE_MEMORY_CATALOG", None)  # Restored by FieldTests.
        self.cli = argparse.ArgumentParser()
        commands = self.cli.add_subparsers()
        forge_team.register(commands)
        forge_usage.register(commands)
        self.start("case")

    def call(self, command, *args, actor="a", text=False):
        options = self.cli.parse_args(
            [command, "--as", actor, *([] if text else ["--json"]), *args]
        )
        with redirect_stdout(StringIO()) as out:
            options.handler(options)
        return out.getvalue() if text else json.loads(out.getvalue())

    def start(self, case, actor="a", project="a"):
        args = ["start", case, "--project", project, "--before", "Skip pilot"]
        self.call("usage", *args, actor=actor)

    def test_board_text_and_json_and_inbox_capture_only_returned_updates(self):
        self.field.call("b", "update", "--mode", "independent")
        hidden = self.field.call("b", "publish", "private clue", "--status", "warning")
        self.field.call("b", "update", "--mode", "collaborative")
        ids = [
            self.field.call("b", "publish", f"clue-{i}", "--status", "hypothesis")["id"]
            for i in range(8)
        ]
        self.field.call("a", "ack", ids[0], "read")
        before = read(self.root)
        text = self.call("team", "--record", "case", "board", text=True)
        self.assertNotIn("clue-1", text)
        self.assertIn("clue-2", text)
        status = self.call("usage", "status", "case")
        self.assertCountEqual(status["refs"], ["event:" + i for i in ids[-6:]])
        for action in ("board", "inbox"):
            result = self.call("team", "--record", "case", action)
            expected = ["event:" + row["id"] for row in result["pending"]]
            self.assertIn("event:" + ids[1], expected)
            self.assertNotIn("event:" + ids[0], expected)
            self.assertNotIn("event:" + hidden["id"], expected)
            self.assertCountEqual(result["usage"]["references"], expected)
            lookup = self.call("usage", "status", "case")["lookups"][-1]
            self.assertEqual(lookup["channel"], "team." + action)
            self.assertCountEqual(lookup["refs"], expected)
            self.assertTrue(all(r["peer"] for r in lookup["refs"].values()))
            self.assertNotIn("clue-", json.dumps(lookup))
        self.assertEqual(read(self.root), before)

    def test_wrong_member_and_write_cannot_record_or_change_the_board(self):
        before = read(self.root)
        with self.assertRaises(ValueError):
            self.start("other", actor="b")
        with self.assertRaises(ValueError):
            self.call("team", "--record", "case", "inbox", actor="b")
        with self.assertRaises(ValueError):
            self.call("usage", "status", "case", actor="b")
        with self.assertRaisesRegex(ValueError, "--record"):
            self.call("team", "--record", "case", "publish", "x", "--status", "warning")
        self.assertEqual(self.call("usage", "status", "case")["lookups"], [])
        self.assertEqual(read(self.root), before)

    def test_policy_requires_retention_and_a_fresh_lookup(self):
        key = self.field.key
        ref = "policy:" + key

        def decide(case, actor="a"):
            path = f"{actor}/decision.md"
            (self.root / path).write_text("Run pilot")
            args = ["decide", case, "--adopt", ref, "--reason", "Check coverage"]
            self.call(
                "usage", *args, "--after", "Run pilot", "--evidence", path, actor=actor
            )

        result = self.call("team", "--record", "case", "policies", key)
        self.assertEqual(result["usage"]["references"], [ref])
        with self.assertRaisesRegex(ValueError, "retained"):
            decide("case")
        self.assertEqual(self.call("usage", "status", "case")["phase"], "collecting")
        self.field.complete()
        with self.assertRaises(ValueError):
            decide("case")
        self.start("fresh")
        self.call("team", "--record", "fresh", "policies")
        decide("fresh")
        self.start("fresh", actor="b", project="b")
        peer = self.call("team", "--record", "fresh", "policies", key, actor="b")
        self.assertEqual(peer["usage"]["references"], [ref])
        with self.assertRaisesRegex(ValueError, "retained"):
            decide("fresh", actor="b")
        decision = self.call("usage", "status", "fresh")["decision"]
        self.assertEqual(decision["choices"], {ref: "adopt"})
        stats = self.call("usage", "report")["prospective"]
        self.assertEqual(stats["decisions"]["changed_with_policy"], 1)
        self.assertEqual(
            stats["references"]["by_policy"][ref],
            dict(returned_cases=1, adopted_cases=1, linked_adoptions=0),
        )
        self.field.call("a", "rollback-policy", key, "--reason", "Review changed")
        with self.assertRaises(ValueError):
            self.call("usage", "status", "fresh")
        self.assertEqual(
            self.call("usage", "report")["prospective"]["decisions"][
                "changed_with_policy"
            ],
            0,
        )
