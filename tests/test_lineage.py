"""Synthetic workspaces for the read-only memory command."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import forge_claims
from forge_evidence import _digest
import forge_lineage as memory
from forge_memory import save, stamp
from forge_team_shared import FILE, actor_key, read


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.snapshot = self.root / memory.SNAPSHOT
        self.board = self.root / FILE
        self.state = read(self.root)
        self.board.parent.mkdir(parents=True)
        self.state["members"] = {
            member: dict(mode="integration", projects=[member], project=member)
            for member in ("one", "two")
        }
        self.state["bindings"][actor_key("test-thread")] = "one"
        self.item = self.report("alpha", "yes")
        self.publish()

    def file(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return stamp(self.root, target)

    def report(self, name, support, audit="PASS"):
        directory = "research_runs/" + name + "/"
        plan = self.file(
            directory + "aris-plan.json",
            json.dumps(
                dict(
                    study_id="checks",
                    idea="controls",
                    experiment=name,
                    claim="Check the response",
                )
            ),
        )
        self.file(directory + "aris-results.json", '{"metric":1}')
        self.file(directory + "EXPERIMENT_AUDIT.json", json.dumps(dict(verdict=audit)))
        source = self.file(
            directory + "CLAIMS_FROM_RESULTS.md",
            f"Claim support {chr(96)}{support}{chr(96)}\n",
        )
        return dict(
            **source,
            run=name,
            study="checks",
            experiment=name,
            idea="controls",
            plan=plan["source"],
            plan_sha256=plan["sha256"],
            title="采样对照 " + name,
            summary="unique observation " + name,
            claim="Check the response",
            audit=audit.lower(),
            verdict=support,
            scope="local",
            action="stop",
        )

    def register(self, key, item, **updates):
        row = dict(
            actor="one",
            scope="collaborative",
            files={},
            samples={"sample-secret": "dev"},
            model_sha256="m",
            code_sha256="c",
            replicate_of=None,
            overlap=[],
            plan=item["plan"],
            plan_sha256=item["plan_sha256"],
            status="completed",
        )
        row.update(updates)
        self.state["runs"][key] = row
        return row

    def publish(self):
        self.board.write_text(json.dumps(self.state))

    def view(self, actor="one"):
        return memory.build(self.root, actor)

    def cli(self, *args):
        parser = argparse.ArgumentParser()
        memory.register(parser.add_subparsers())
        options = parser.parse_args(
            ["memory", "--root", str(self.root), "--json", *args]
        )
        output = StringIO()
        with redirect_stdout(output):
            code = options.handler(options)
        return code, json.loads(output.getvalue())

    def test_empty_workspace_is_read_only_and_unbound(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(memory.build(root).nodes, {})
            self.assertEqual(list(root.iterdir()), [])
        with self.assertRaises(ValueError):
            self.view("other")

    def test_cli_search_depth_binding_and_immutability(self):
        self.register("first", self.item)
        self.publish()
        save(self.snapshot, [], [self.item])
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "test-thread"}):
            code, result = self.cli("trace", "study:checks", "--depth", "1")
            self.assertEqual(code, 0)
            self.assertEqual(result["actor"], "one")
            self.assertEqual(set(result["nodes"]), {"study:checks", "run:first"})
            self.assertEqual(
                self.cli("search", "采样")[1]["matches"][0]["id"], "run:first"
            )
            self.assertNotIn("sample-secret", json.dumps(result))
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_archive_merge_uses_plan_path_and_preserves_scope(self):
        other = self.report("beta", "no")
        self.register("alternate", self.item)
        self.register("beta", other)
        self.publish()
        save(self.snapshot, [], [self.item, other])
        view = self.view()
        result = view.trace(self.item["plan"], 2)
        self.assertEqual(result["focus"], "run:alternate")
        self.assertEqual(result["nodes"]["run:beta"]["audit"], "PASS")
        self.assertEqual(result["nodes"]["run:beta"]["support"], "no")
        self.assertEqual(result["nodes"]["run:alternate"]["action"], "stop")
        self.assertEqual(view.overview()["archived"], 2)
        self.assertEqual(
            [e["count"] for e in result["edges"] if e["relation"] == "overlaps"], [1]
        )
        self.assertNotIn("sample-secret", json.dumps(result))

    def test_pilot_and_legacy_overlap(self):
        self.register("alpha", self.item)
        other = self.register(
            "second",
            self.report("beta", "no"),
            samples={"other-secret": "confirm"},
            pilot_samples=["sample-secret"],
        )
        self.publish()
        self.assertEqual(self.view().edges[0]["main"], 0)
        other.update(pilot_samples=[], overlap=["alpha"])
        self.publish()
        self.assertTrue(self.view().edges[0]["historical"])

    def test_legacy_v1_and_ambiguous_names(self):
        row = {
            k: v
            for k, v in self.item.items()
            if k not in ("plan", "plan_sha256", "study", "run")
        }
        save(self.snapshot, [], [row])
        view = self.view()
        self.assertEqual(view.coverage["legacy_archives"], 1)
        self.assertEqual(view.search("observation", 5)["total"], 1)
        save(self.snapshot, [], [dict(self.item, study="alpha")])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.view().trace("alpha", 1)

    def test_reading_links_and_explicit_catalog(self):
        card = self.file("wiki/article.md", "text")
        idea = self.file("wiki/idea.md", "note")
        self.file("catalog.json", '{"1":{"title":"Book"}}')
        save(
            self.snapshot,
            [dict(**card, title="Title", paper="1")],
            [self.item],
            anchors=[dict(**card, page=3, paper="1")],
            cards=[
                dict(**card, id="paper:article", title="Article"),
                dict(
                    **idea,
                    id="idea:controls",
                    title="Controls",
                    based_on=["paper:article"],
                ),
            ],
        )
        view = memory.build(self.root, None, "catalog.json")
        result = view.trace("paper:article", 2)
        self.assertEqual(result["focus"], "reading:wiki/article.md")
        self.assertEqual(result["nodes"]["paper:1"]["anchors"][0]["page"], 3)
        self.assertIn("run:alpha", result["nodes"])
        self.assertEqual(view.nodes["reading:wiki/article.md"]["scope"], "reading_only")
        self.file("wiki/.no-share", "")
        self.assertNotIn("reading:wiki/article.md", self.view().nodes)
        with self.assertRaises(ValueError):
            memory.build(self.root, None, "../catalog.json")

    def test_append_only_decisions_retain_navigation_but_changes_do_not(self):
        src = self.file("history.md", "header\nlink\n")
        note = dict(**src, line=2, title="Decision", prefix_sha256=src["sha256"])
        save(self.snapshot, [], [dict(self.item, decisions=[note])])
        self.file("history.md", "header\nlink\nnew\n")
        self.assertIn("decision:history.md#L2", self.view().nodes)
        self.file("history.md", "header\nchanged\nnew\n")
        code, result = self.cli("check")
        self.assertEqual(code, 1)
        self.assertEqual(result["recheck"], {"decision_links": 1})
        self.assertNotIn("decision:history.md#L2", self.view().nodes)
        self.assertEqual(self.view().nodes["run:alpha"]["support"], "yes")

    def test_stale_derived_files_cannot_reintroduce_a_positive_verdict(self):
        self.register("alpha", self.item)
        self.publish()
        extra = self.file("inputs/checked", "original")
        save(
            self.snapshot,
            [],
            [dict(self.item, checks={extra["source"]: extra["sha256"]})],
        )
        self.file("inputs/checked", "changed")
        view = self.view()
        self.assertEqual(view.nodes["run:alpha"], {"status": "recheck"})
        self.assertEqual(view.search("unique observation", 5)["total"], 0)
        self.assertEqual(self.cli("check")[0], 1)

    def test_private_registration_cannot_join_a_public_namesake(self):
        other = self.report("beta", "no")
        self.register("alpha", other, actor="two", scope="independent")
        self.register("gamma", self.report("gamma", "yes"))
        self.publish()
        save(self.snapshot, [], [self.item, other])
        view = self.view()
        self.assertIn("archive:" + self.item["source"], view.nodes)
        self.assertNotIn("run:alpha", view.nodes)
        self.assertEqual(view.overview()["overlap_pairs"], 0)
        self.assertNotIn("beta", json.dumps(view.nodes))

    def test_no_share_filters_source_before_ledger(self):
        self.register("private", self.item)
        self.publish()
        save(self.snapshot, [], [self.item])
        self.file("research_runs/alpha/.no-share", "")
        with patch.object(
            forge_claims, "inspect_run", side_effect=AssertionError("visited")
        ):
            self.assertEqual(self.view().nodes, {})

    def version(self, key, parent=None):
        paper = dict(
            version=key,
            actor="one",
            project="one",
            scope="integration",
            files={},
            claims=["Interpretation"],
            evidence=["e2"],
            parents=[parent] if parent else [],
        )
        self.state["papers"][key] = dict(**paper, sha256=_digest(paper))

    def test_failed_audit_and_withdrawal_propagate_without_exposing_text(self):
        other = self.report("beta", "no", "FAIL")
        record = self.register("beta", other)
        self.state["events"] = [
            dict(actor="one", id="e1", kind="finding", run="beta", status="confirmed"),
            dict(
                actor="one", id="e2", kind="finding", depends=["e1"], status="confirmed"
            ),
        ]
        self.version("one/a")
        self.version("one/b", "one/a")
        self.state["claim_links"] = [
            dict(
                actor="one",
                run="beta",
                version="one/a",
                claim=1,
                parts=["overall"],
                digests={},
                plan_sha256="x",
                manuscript_sha256="x",
                origin="member",
            )
        ]
        for status, expected in (
            ("completed", "quarantined"),
            ("withdrawn", "withdrawn"),
        ):
            record["status"] = status
            self.publish()
            view = self.view()
            self.assertEqual(view.nodes["run:beta"]["status"], expected)
            self.assertEqual(view.nodes["event:e2"]["status"], "recheck")
            self.assertEqual(view.nodes["version:one/b"]["status"], "recheck")
            self.assertNotIn("title", view.nodes["statement:one/a#1"])
            self.assertNotIn("support", view.nodes["run:beta"])

    def test_stale_data_cannot_cross_a_team_revision(self):
        with patch.object(
            memory, "read", side_effect=[self.state, dict(self.state, revision=99)]
        ):
            with self.assertRaisesRegex(ValueError, "Retry"):
                self.view()

    def test_unmatched_notes_are_searchable_and_do_not_fail_check(self):
        note = self.file("wiki/unmatched.md", "reading lead")
        save(self.snapshot, [dict(**note, title="Unmatched", paper=None)])
        code, summary = self.cli("check")
        self.assertEqual(code, 0)
        self.assertEqual(
            summary["review"]["unmatched_readings"], ["reading:wiki/unmatched.md"]
        )
        self.assertEqual(
            self.cli("search", "unmatched")[1]["matches"][0]["scope"], "reading_only"
        )

    def test_snapshot_change_during_query_requires_retry(self):
        with patch.object(memory, "_load", side_effect=[({}, "first"), ({}, "last")]):
            with self.assertRaisesRegex(ValueError, "Retry"):
                self.view()

    def test_snapshot_links_and_duplicate_keys_fail_closed(self):
        self.snapshot.symlink_to(self.board)
        with self.assertRaises(ValueError):
            self.view()
        self.snapshot.unlink()
        self.snapshot.write_text(
            '{"format":"forge-readings-v1","lessons":[],"lessons":[]}'
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.view()
