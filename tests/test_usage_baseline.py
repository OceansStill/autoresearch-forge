"""Synthetic team records for the read-only usage report."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from forge_claims import attach
from forge_evidence import _digest
from forge_lineage import build
from forge_team import _event
from forge_team_shared import FILE, read
from forge_usage_baseline import baseline


class BaselineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = read(self.root)
        for actor in ("a", "b", "private"):
            self.state["members"][actor] = dict(
                mode="independent" if actor == "private" else "integration",
                project=actor,
                projects=[actor],
            )

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return sha256(file.read_bytes()).hexdigest()

    def view(self, actor="a"):
        self.write(FILE, json.dumps(self.state))
        return build(self.root, actor)

    def event(self, actor, kind, **kwargs):
        return _event(self.state, actor, kind, "secret content", **kwargs)["id"]

    def register(self, name, verdict="PASS", **changes):
        plan = name + "/aris-plan.json"
        digest = self.write(plan, "{}")
        results = self.write(name + "/aris-results.json", '{"n": 1}')
        audit = dict(
            verdict=verdict,
            acceptance_status="accepted",
            review_scope_complete=True,
            review_independence="independent",
            audited_input_hashes={
                "aris-plan.json": digest,
                "aris-results.json": results,
            },
        )
        self.write(name + "/EXPERIMENT_AUDIT.json", json.dumps(audit))
        self.write(name + "/CLAIMS_FROM_RESULTS.md", "Claim support `yes`")
        record = dict(
            actor="b",
            status="completed",
            scope="collaborative",
            plan=plan,
            plan_sha256=digest,
            files={},
            samples={"secret sample": "evaluation"},
            overlap=[],
            replicate_of=None,
            model_sha256="m",
            code_sha256="c",
            fingerprint="e" * 64,
        )
        record.update(changes)
        self.state["runs"][name] = record

    def version(self, actor, event):
        version = actor + "/v1"
        row = dict(
            actor=actor,
            project=actor,
            scope="integration",
            claims=["secret statement", "no link"],
            files={},
            evidence=[event],
            parents=[],
        )
        self.state["papers"][version] = dict(**row, sha256=_digest(row))
        self.event(actor, "snapshot", version=version)
        return version

    def test_unbound_and_single_member(self):
        self.assertFalse(baseline(build(self.root))["available"])
        self.assertEqual(list(self.root.iterdir()), [])
        self.event("a", "finding")
        self.state["members"] = {"a": self.state["members"]["a"]}
        self.assertNotIn("receipts", baseline(self.view(None)))
        result = baseline(self.view())
        self.assertTrue(result["available"])
        self.assertEqual(result["receipts"]["all"]["visible"], 0)
        self.assertIsNone(result["receipts"]["all"]["response_rate"])
        self.assertIsNone(result["receipts"]["all"]["adoption_rate"])
        self.assertIsNone(result["runs"]["feasibility"]["rate"])
        self.assertEqual(result["gaps"], [])

    def test_only_my_visible_receipts_and_distinct_direct_pairs(self):
        events = [
            self.event("b", kind)
            for kind in ("finding", "method", "design", "hypothesis", "literature")
        ]
        for kind in ("progress", "files", "run"):
            self.event("b", kind)
        other = self.event("b", "review")
        private = self.event("private", "finding")
        hidden = self.event(
            "b", "finding", sources={"closed/a": self.write("closed/a", "hidden")}
        )
        self.write("closed/.no-share", "")
        first = self.event("a", "design", depends=[events[0], events[0], events[4]])
        self.event("a", "decision", depends=[first])
        self.event("b", "decision", depends=[first])
        self.state["receipts"]["a"] = {
            event: dict(decision=decision, note="secret note")
            for event, decision in zip(
                [*events[:4], hidden, private, first, other],
                (
                    "adopted",
                    "read",
                    "rejected",
                    "deferred",
                    "adopted",
                    "adopted",
                    "read",
                    "secret invalid",
                ),
            )
        }
        self.state["receipts"]["b"] = {
            first: dict(decision="adopted", note="secret reply")
        }
        view = self.view()
        before = json.dumps(view.state)
        with (
            patch("builtins.open", side_effect=AssertionError),
            patch("io.open", side_effect=AssertionError),
        ):
            result = baseline(view)
        self.assertEqual(json.dumps(view.state), before)
        self.assertNotIn("secret", json.dumps(result, allow_nan=False))
        groups = result["receipts"]
        self.assertEqual(groups["all"]["visible"], 10)
        self.assertEqual(groups["progress"]["visible"], 3)
        self.assertIsNone(groups["progress"]["adoption_rate"])
        self.assertEqual(groups["other"]["invalid"], 1)
        row = groups["research"]
        self.assertEqual(row["visible"], 5)
        self.assertEqual(row["acknowledged"], 4)
        self.assertEqual(row["unacknowledged"], 1)
        self.assertEqual(row["response_rate"], 4 / 5)
        self.assertEqual(row["adoption_rate"], 1 / 4)
        links = result["links"]
        self.assertEqual(links["dependencies"]["total"], 4)
        self.assertEqual(links["dependencies"]["cross_member"], 3)
        self.assertEqual(links["dependencies"]["by_actor_from_peer"], 2)
        self.assertEqual(links["adopted_with_reference"], 1)
        self.assertEqual(links["referenced_without_receipt"], 1)
        self.assertEqual(links["peer_events_referenced"], 2)

    def test_progress_references_do_not_close_a_research_gap(self):
        progress = self.event("b", "files")
        research = self.event("b", "finding")
        self.event("a", "design", depends=[progress])
        self.state["receipts"]["a"] = {research: dict(decision="adopted")}
        view = self.view()
        # The current actor's classification is sufficient. Other inboxes and
        # private comments need not even be readable.
        view.state["receipts"]["b"] = object()
        view.state["receipts"]["a"][research]["note"] = object()
        result = baseline(view)
        links = result["links"]
        self.assertEqual(links["peer_events_referenced"], 1)
        self.assertEqual(links["peer_research_events_referenced"], 0)
        self.assertEqual(links["adopted_research_without_reference"], 1)
        self.assertTrue(result["gaps"])
        json.dumps(result, allow_nan=False)

    def test_manuscript_links_and_withdrawal_keep_their_limits(self):
        self.register("source")
        event = self.event("b", "finding", run="source")
        self.state["receipts"]["a"] = {event: dict(decision="adopted")}
        version = self.version("a", event)
        self.version("b", event)
        self.version("private", event)
        attach(self.root, self.state, "a", version, 1, "source", ["overall"])
        result = baseline(self.view())
        self.assertEqual(result["receipts"]["manuscript"]["visible"], 1)
        links = result["links"]
        self.assertEqual(links["citations"]["cross_member"], 1)
        self.assertEqual(links["statement_runs"]["by_actor_from_peer"], 1)
        self.assertEqual(links["statements"]["linked"], 1)
        self.assertEqual(links["statements"]["unlinked"], 3)
        self.assertEqual(links["adopted_without_reference"], 0)
        self.state["runs"]["source"]["status"] = "withdrawn"
        result = baseline(self.view())
        self.assertEqual(result["receipts"]["research"]["adopted_needs_review"], 1)
        self.assertEqual(
            result["links"]["statement_runs"]["cross_member_needs_review"], 1
        )
        self.assertEqual(result["links"]["statements"]["recheck"], 1)
        self.assertNotIn("secret", json.dumps(result))
        self.write("b/.no-share", "")
        self.assertEqual(baseline(self.view())["receipts"]["manuscript"]["visible"], 0)

    def test_registration_audit_and_feasibility_have_separate_denominators(self):
        self.register("one", imported=True, feasibility_sha256="a" * 64)
        self.register("two", verdict="FAIL")
        self.register("three", verdict="WARN")
        self.register("four", status="reserved", feasibility_sha256="bad")
        self.register("five", status="observed")
        self.register("six", actor="private", feasibility_sha256="b" * 64)
        self.register("drift")
        self.write("drift/aris-plan.json", '{"changed":true}')
        runs = baseline(self.view())["runs"]
        self.assertEqual(runs["registered"], 6)
        self.assertEqual(runs["completed"], 4)
        self.assertEqual(runs["current_completed"], 2)
        self.assertEqual(
            runs["completed_audits"],
            dict(PASS=1, WARN=1, FAIL=1, unknown=0, excluded=1),
        )
        self.assertEqual(runs["passed_with_reports"], 1)
        self.assertEqual(runs["overlap_pairs"], 15)
        self.assertEqual(
            runs["feasibility"],
            dict(structured=1, unrecorded=5, rate=1 / 6, imported_structured=1),
        )

    def test_distinct_policy_stages_and_sources_without_opening_scores(self):
        self.register("first")
        self.register("copy", replicate_of="first")
        self.register("different", fingerprint="f" * 64)
        self.register("legacy", fingerprint=None)
        rows = self.state["field_policies"] = {}

        def policy(run, stage, *scored, sharing="collaborative"):
            key = f"p{len(rows)}"
            rows[key] = dict(
                id=key,
                actor="b",
                run=run,
                project="b",
                sharing=sharing,
                rule="coverage",
                digests={},
                after="secret policy",
                stage=stage,
                trials={phase: dict(score="secret result") for phase in scored},
            )

        policy("first", "proposed", "replay")
        policy("first", "holdout_pending")
        policy("copy", "shadow_pending", "holdout")
        policy("copy", "rejected", "holdout")
        policy("different", "rolled_back", "holdout", "shadow")
        policy("different", "retained", "holdout", "shadow")
        policy("legacy", "recheck", "holdout", "shadow")
        policy("different", "retained", "holdout", "shadow", sharing="independent")
        # Stub the upstream review result. The baseline consumes only the resulting view.
        with patch(
            "forge_lineage_team.field._review",
            side_effect=lambda *args: args[-1]["stage"],
        ):
            view = self.view()
        view.node("lesson:test", status="export_record")
        view.edge("policy:p0", "exported_as", "lesson:test")
        result = baseline(view)
        self.assertNotIn("secret", json.dumps(result))
        evo = result["evolution"]
        self.assertEqual(evo["candidates"], 7)
        self.assertEqual(evo["source_runs"], 4)
        self.assertEqual(evo["source_experiments"], 2)
        self.assertEqual(evo["sources_without_fingerprint"], 1)
        self.assertEqual(evo["stages"]["retained"], 1)
        self.assertEqual(evo["stages"]["recheck"], 1)
        self.assertEqual(evo["replay"]["scored"], 1)
        self.assertEqual(
            evo["holdout"],
            dict(scored=4, pending=1, terminal_scores=2, source_experiments=2),
        )
        self.assertEqual(
            evo["shadow"],
            dict(scored=2, pending=1, terminal_scores=1, source_experiments=1),
        )
        self.assertEqual(result["receipts"]["all"]["adopted"], 0)
