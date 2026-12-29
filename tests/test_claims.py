"""Exercise statement-level evidence and synthesis with disposable, synthetic runs."""

import argparse
import json
from pathlib import Path
import tempfile
import unittest

import forge_team
from forge_claims import findings
from forge_team_shared import read, signature


class ClaimTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = read(self.root)
        (self.root / ".forge-local/team").mkdir(parents=True)
        self.cli = argparse.ArgumentParser()
        forge_team.register(self.cli.add_subparsers())
        for actor in "abc":
            folder = self.root / actor
            folder.mkdir()
            (folder / "note").write_text("text")
            self.cmd(None, "register", actor, actor, "--mode", "integration")
        self.prepare("a", "no")
        self.prepare(
            "b",
            "partial",
            ("response", "supported"),
            ("direction", "unsupported"),
            ("context", "unsupported"),
        )
        self.cmd(
            "b",
            "snapshot",
            "first",
            "--file",
            "note",
            "--claim",
            "response, direction, context",
        )

    def prepare(self, actor, support, *parts):
        folder = self.root / actor
        (folder / "aris-plan.json").write_text("{}")
        (folder / "aris-results.json").write_text('{"metric":0}')
        (folder / "EXPERIMENT_AUDIT.json").write_text(
            json.dumps(
                {
                    "verdict": "WARN" if parts else "PASS",
                    "acceptance_status": "provisional",
                    "claims": [dict(id=k, impact=v) for k, v in parts],
                }
            )
        )
        (folder / "CLAIMS_FROM_RESULTS.md").write_text(
            f"Claim support `{support}`\n## Restart\nOther panel."
        )
        path = f"{actor}/aris-plan.json"
        self.state["runs"][actor] = dict(
            actor=actor,
            plan=path,
            plan_sha256=signature(self.root, path),
            scope="collaborative",
            status="completed",
            files={},
            model_sha256="m",
            code_sha256="s",
            replicate_of=None,
            overlap=[],
        )

    def cmd(self, actor, *args):
        params = self.cli.parse_args(
            ["team", *(["--as", actor] if actor else []), *args]
        )
        return forge_team._dispatch(params, self.root, self.state)

    def link(self):
        return self.cmd(
            "b",
            "link-claim",
            "b/first",
            "--claim",
            "1",
            "--run",
            "b",
            "--part",
            "response",
            "--part",
            "direction",
            "--part",
            "context",
        )

    def test_claims_are_individual_and_links_do_not_modify_papers(self):
        original = json.dumps(self.state["papers"])
        self.link()
        self.assertEqual(original, json.dumps(self.state["papers"]))
        report = self.cmd("a", "claims")
        self.assertEqual(report["runs"]["a"]["assessments"], {"overall": "unsupported"})
        self.assertEqual(report["runs"]["b"]["restart"], "Other panel.")
        self.assertEqual(
            report["papers"]["b/first"][0]["links"][0]["parts"],
            dict(
                response="provisional", direction="unsupported", context="unsupported"
            ),
        )
        self.assertIn("direction", str(self.cmd("c", "audit")["versions"]["b/first"]))
        with self.assertRaises(ValueError):
            self.cmd(
                "b",
                "publish",
                "proof",
                "--status",
                "confirmed",
                "--run",
                "b",
                "--source",
                "b/note",
            )

    def test_hash_drift_never_promotes_a_finding(self):
        self.link()
        self.cmd("c", "snapshot", "fork", "--parent", "b/first", "--file", "note")
        original = self.root / "b" / "aris-results.json"
        original.write_text('{"new":true}')
        report = self.cmd("a", "audit")
        link = report["claims"]["papers"]["b/first"][0]["links"][0]
        self.assertTrue(link["stale"])
        self.assertEqual(set(link["parts"].values()), {"recheck"})
        self.assertIn("recheck parent b/first", report["versions"]["c/fork"])
        self.link()
        self.assertEqual(len(self.state["claim_links"]), 2)
        self.assertFalse(
            self.cmd("a", "claims")["papers"]["b/first"][0]["links"][0]["stale"]
        )
        self.state["runs"]["b"]["status"] = "withdrawn"
        self.assertIn("recheck", str(self.cmd("a", "claims")["papers"]["b/first"]))

    def test_working_copy_is_distinct_from_snapshot(self):
        self.link()
        (self.root / "b" / "note").write_text("draft")
        report = self.cmd("c", "claims")
        self.assertEqual(report["working_files_changed"], {"b/first": ["b/note"]})
        self.assertFalse(report["papers"]["b/first"][0]["links"][0]["stale"])

    def test_scoped_author_and_id_validation(self):
        for actor, index, part in [
            ("a", "1", "response"),
            ("b", "2", "direction"),
            ("b", "1", "wrong"),
            ("b", "1", "overall"),
        ]:
            with self.assertRaises(ValueError):
                self.cmd(
                    actor,
                    "link-claim",
                    "b/first",
                    "--claim",
                    index,
                    "--run",
                    "b",
                    "--part",
                    part,
                )
        self.cmd(
            "b",
            "link-claim",
            "b/first",
            "--claim",
            "1",
            "--run",
            "a",
            "--part",
            "overall",
        )
        with self.assertRaisesRegex(ValueError, "contributor"):
            self.cmd(
                "a",
                "review",
                "b/first",
                "--model",
                "x",
                "--effort",
                "x",
                "--participation",
                "independent",
                "--dimension",
                "scope=ok",
            )
        self.cmd("a", "update", "--mode", "independent")
        result = self.cmd("c", "claims")
        self.assertNotIn("a", result["runs"])
        self.assertEqual(result["papers"]["b/first"][0]["links"], [])
        self.assertEqual(self.cmd("a", "synthesize")["questions"], [])

    def test_malformed_and_conflicting_reports_fail_closed(self):
        path = self.root / "b" / "EXPERIMENT_AUDIT.json"
        for claims in [
            None,
            [1],
            [dict(id="x", impact="supported")] * 2,
            [dict(id="overall", impact="supported")],
        ]:
            path.write_text(json.dumps(dict(verdict="PASS", claims=claims)))
            self.assertTrue(findings(self.root, "b")["issues"])
            with self.assertRaises(ValueError):
                self.link()
        path.write_text(
            json.dumps(
                dict(
                    verdict="PASS",
                    audited_input_hashes={"b/aris-results.json": "wrong"},
                )
            )
        )
        self.assertIn("digest mismatch", str(self.cmd("b", "claims")))
        self.prepare("b", "no", ("response", "supported"))
        self.assertEqual(
            self.cmd("b", "claims")["runs"]["b"]["assessments"]["response"], "recheck"
        )

    def test_unavailable_and_symlinked_review(self):
        path = self.root / "b" / "EXPERIMENT_AUDIT.json"
        path.unlink()
        self.assertEqual(
            self.cmd("c", "claims")["runs"]["b"]["assessments"],
            dict(overall="unassessed"),
        )
        path.symlink_to(self.root / "a" / path.name)
        self.assertTrue(findings(self.root, "b")["issues"])

    def test_design_is_read_only_and_does_not_impute_observations(self):
        notice = forge_team._event(self.state, "b", "run", "done")
        proposal = self.cmd(
            "c", "publish", "test", "--kind", "design", "--status", "hypothesis"
        )
        self.cmd(
            "a",
            "publish",
            "paired test",
            "--kind",
            "design",
            "--status",
            "hypothesis",
            "--depends",
            notice["id"],
            "--depends",
            proposal["id"],
        )
        path = self.root / "design.json"
        spec = dict(
            runs=["a", "b"],
            events=[proposal["id"]],
            question="One or both?",
            predictions={
                "direct": {"single": "up", "pair": "up"},
                "rival": {"single": "up", "pair": "flat"},
            },
        )
        path.write_text(json.dumps(spec))
        saved = json.dumps(self.state)
        result = self.cmd("a", "synthesize", "--spec", "design.json")
        self.assertEqual(json.dumps(self.state), saved)
        self.assertEqual(result["design"]["tests"]["minimum_controls"], ["pair"])
        self.assertEqual(result["questions"][0]["observations"][0]["part"], "response")
        self.assertEqual(
            [c["kind"] for c in result["connections"][0]["links"]],
            ["notice", "proposal"],
        )
        self.assertIn("process notice", str(result["connections"][0]["recheck"]))
        path.write_text(json.dumps(dict(spec, observations={"single": "up"})))
        with self.assertRaises(ValueError):
            self.cmd("b", "synthesize", "--spec", "design.json")
        path.write_text(json.dumps(spec))
        self.cmd("c", "update", "--mode", "independent")
        with self.assertRaises(ValueError):
            self.cmd("b", "synthesize", "--spec", "design.json")
        self.assertEqual(self.cmd("b", "synthesize")["connections"], [])

    def test_audit_binding_and_review_limits(self):
        self.prepare("b", "yes", ("response", "supported"))
        path = self.root / "b" / "EXPERIMENT_AUDIT.json"
        data = dict(
            json.loads(path.read_text()),
            acceptance_status="accepted",
            verdict="PASS",
            review_scope_complete=True,
            review_independence="cross-family",
        )

        def check(expected):
            path.write_text(json.dumps(data))
            self.assertEqual(
                self.cmd("b", "claims")["runs"]["b"]["assessments"]["response"],
                expected,
            )

        check("provisional")
        hashes = {
            k: signature(self.root, "b/" + k)
            for k in ("aris-plan.json", "aris-results.json")
        }
        data["audited_input_hashes"] = hashes
        check("supported")
        data["review_independence"] = "same-family"
        check("provisional")
        hashes["aris-results.json"] = "outdated"
        check("recheck")
        path.write_text('{"verdict":"FAIL","verdict":"PASS"}')
        self.assertTrue(findings(self.root, "b")["issues"])
        (self.root / "b" / "aris-results.json").write_text("{}")
        self.assertIn("aris-results.json", str(findings(self.root, "b")["issues"]))
