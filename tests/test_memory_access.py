"""Synthetic, disposable workspaces for both reading and team views."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import forge_memory as memory
from forge_memory_access import Access
from forge_team_shared import FILE, actor_key, read, signature


class MemoryAccessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.state = read(self.root)
        self.state["members"] = {
            name: dict(mode="collaborative", projects=["projects/" + name])
            for name in ("A", "B")
        }

    def put(self, name, content="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return memory.stamp(self.root, path)

    def register(self, key="team-id", directory="research_runs/archive", **changes):
        plan = self.put(directory + "/aris-plan.json", "{}")
        data = self.put(directory + "/inputs.json")
        record = dict(
            actor="A",
            plan=plan["source"],
            plan_sha256=plan["sha256"],
            files={data["source"]: [7, 0, 0, data["sha256"]]},
            scope="collaborative",
            status="completed",
        )
        record.update(changes)
        self.state["runs"][key] = record
        return self.put(directory + "/CLAIMS_FROM_RESULTS.md")

    def event(self, key, **changes):
        event = dict(id=key, actor="A", status="observation", kind="finding")
        event.update(changes)
        self.state["events"].append(event)

    def view(self, actor=None):
        return Access(self.root, self.state, actor)

    def test_legacy_export_and_optional_cards(self):
        path = self.root / "snapshot.json"
        note = self.put("note.md")
        for cards in (None, [], [dict(title="An estimate")]):
            counts = memory.save(path, [note], cards=cards)
            saved = json.loads(path.read_bytes())
            self.assertEqual(saved["format"], "forge-readings-v1")
            self.assertEqual("cards" in saved, cards is not None)
            self.assertEqual(counts.get("cards"), None if cards is None else len(cards))
            self.assertEqual(saved.get("cards"), cards)
            self.assertEqual(Access(self.root, read(self.root)).status(note), "current")
        self.assertFalse((self.root / ".forge-local").exists())

    def test_all_paths_checked_before_hashing_including_auxiliary_sources(self):
        note = self.put("reading.md")
        (self.root / "linked").symlink_to(self.root / "reading.md")
        (self.root / "alias").symlink_to(self.root)
        denied = (
            "/reading.md",
            "../reading.md",
            "a/../reading.md",
            "linked",
            "alias/reading.md",
            ".forge-local/team/board.json",
            ".codex-home/memories_v2/note.md",
            "p/.codex/artifact",
        )
        access = self.view()
        self.assertTrue(access.path_allowed("p/not-yet-created.md"))
        with patch("forge_memory_access.signature", side_effect=AssertionError):
            for path in denied:
                with self.subTest(path=path):
                    self.assertFalse(access.path_allowed(path))
                    self.assertEqual(
                        access.status(dict(note, checks={path: "x"})), "private"
                    )
                    self.assertEqual(access.status(dict(note, source=path)), "private")
            self.assertEqual(access.status_before_read(note), "current")
            self.assertEqual(access.status(dict(note, wiki=denied[-1])), "private")

    def test_marker_blind_text_and_changed_question_apply_even_to_author(self):
        note = self.put("projects/A/research-wiki/papers/a.md")
        question = self.put("projects/A/question.md", "A research question")
        plan = self.put(
            "projects/A/forge-plan.json",
            json.dumps(dict(question_sha256=question["sha256"])),
        )
        self.assertEqual(self.view().status(note), "current")
        self.put(question["source"], "A revised question")
        self.assertEqual(self.view("A").status(note), "private")
        (self.root / plan["source"]).unlink()
        for text in ("盲评", "仅使用提供的材料", "No retrieval", "held-out task"):
            self.put(question["source"], text)
            self.assertEqual(self.view("A").status(note), "private")
        self.put(question["source"], "A research question")
        self.put("projects/A/.no-share")
        with patch.object(Path, "read_bytes", side_effect=AssertionError):
            for actor in (None, "A", "B"):
                self.assertEqual(self.view(actor).status(note), "private")

    def test_independent_projects_runs_events_and_checks(self):
        source = self.register(scope="independent")
        self.event("e1", scope="independent", sources={"notes/outside.md": "x"})
        outside = self.put("public.md")
        self.state["members"]["A"].update(
            mode="independent", tracked=["auxiliary"], watch={"watch.md": "x"}
        )
        for path in (
            "projects/A/note",
            "auxiliary/report",
            "watch.md",
            "notes/outside.md",
            source["source"],
        ):
            for actor in (None, "B"):
                self.assertFalse(self.view(actor).path_allowed(path))
                self.assertEqual(
                    self.view(actor).status(dict(outside, checks={path: "x"})),
                    "private",
                )
        self.assertTrue(self.view().path_allowed("projects/AB/paper.md"))
        self.assertEqual(self.view("A").status(source), "current")
        self.state["members"]["A"]["mode"] = "collaborative"
        self.assertEqual(self.view().status(source), "private")
        self.assertFalse(self.view().path_allowed("notes/outside.md"))

    def test_manuscript_files_and_ancestry_without_hiding_the_project(self):
        for member in self.state["members"].values():
            member["mode"] = "integration"
        self.event("e1", scope="independent")

        def draft(name, **changes):
            item = self.put("projects/A/" + name + ".tex")
            row = dict(
                actor="A",
                scope="integration",
                evidence=[],
                parents=[],
                files={"draft": {"path": item["source"]}},
            )
            row.update(changes)
            self.state["papers"]["A/" + name] = row
            return item

        private = draft("early", scope="independent")
        child = draft("later", parents=["A/early"])
        restricted = draft("restricted", evidence=["e1"])
        grandchild = draft("later2", parents=["A/restricted"])
        integration = draft("joint")
        result = self.register(directory="projects/A/trial")
        for item in (private, child, restricted, grandchild):
            self.assertEqual(self.view("A").status(item), "current")
            self.assertEqual(self.view("B").status(item), "private")
            self.assertEqual(self.view().status(item), "private")
        self.assertEqual(self.view().status(integration), "private")
        self.assertEqual(self.view("B").status(integration), "current")
        self.assertEqual(self.view().status(result), "current")

    def test_private_sample_path_and_public_sample_reuse(self):
        sample = self.put("external/panel.json")
        result = self.put("external/result.md")
        sources = {i["source"]: i["sha256"] for i in (sample, result)}
        self.event(
            "e1", scope="independent", sources=sources, samples=[sample["source"]]
        )
        self.assertEqual(self.view().status(sample), "private")
        self.assertEqual(self.view("B").status(sample), "private")
        self.state["events"][0]["scope"] = "collaborative"
        self.event("e2", status="withdrawn", supersedes="e1")
        other = self.put("external/reanalysis.md")
        other["checks"] = {sample["source"]: sample["sha256"]}
        self.assertEqual(self.view().status(result), "withdrawn")
        self.assertEqual(self.view().status(other), "current")

    def test_use_full_plan_path_and_recheck_original_frozen_inputs(self):
        note = self.register()
        other = self.register("archive", "archive-copy/archive", status="withdrawn")
        row = self.state["runs"]["team-id"]
        new = dict(
            note, plan=row["plan"], plan_sha256=row["plan_sha256"], run="archive"
        )
        legacy = dict(note, checks={row["plan"]: row["plan_sha256"]})
        with patch("forge_memory_access.signature", wraps=signature) as digest:
            access = self.view()
            for item in (note, legacy, new):
                self.assertEqual(access.status(item), "current")
            self.assertEqual(access.status(other), "withdrawn")
            self.assertEqual(digest.call_count, 3)
        self.assertEqual(self.view().status(dict(new, plan_sha256="stale")), "recheck")
        original = self.root / next(iter(row["files"]))
        st = original.stat()
        original.write_text("changed")
        os.utime(original, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual(self.view().status(legacy), "recheck")
        original.write_text("fixture")
        self.assertEqual(self.view().status(legacy), "current")
        self.put(row["plan"], "[]")
        self.assertEqual(self.view().status(note), "recheck")

    def test_run_status_and_replication_before_read(self):
        note = self.register()
        copy = self.register("replica", "research_runs/second", replicate_of="team-id")
        nested = dict(source="research_runs/archive/analysis/input.json")
        for status, expected in (
            ("observed", "current"),
            ("failed", "recheck"),
            ("reserved", "recheck"),
            ("withdrawn", "withdrawn"),
        ):
            self.state["runs"]["team-id"]["status"] = status
            access = self.view()
            self.assertEqual(access.status_before_read(nested), expected)
            self.assertEqual(access.status(note), expected)
            self.assertEqual(access.status(copy), expected)

    def test_mismatched_report_and_plan_paths_even_with_identical_content(self):
        source = self.register()
        plan = self.put("research_runs/other/aris-plan.json", "{}")
        other = dict(plan=plan["source"], plan_sha256=plan["sha256"])
        self.assertEqual(self.view().status(dict(source, **other)), "recheck")
        manual = self.put("review/summary.md")
        self.assertEqual(self.view().status(dict(manual, **other)), "current")

    def test_custom_plan_shares_standard_reports_in_its_directory(self):
        item = self.register(directory="lab/trial")
        row = self.state["runs"]["team-id"]
        row["plan"] = self.put("lab/trial/custom.json", "{}")["source"]
        row["status"] = "withdrawn"
        self.assertEqual(self.view().status(item), "withdrawn")
        self.assertEqual(
            self.view().status(self.put("lab/next/CLAIMS_FROM_RESULTS.md")), "current"
        )
        other = self.put("lab/trial/another.json", "{}")
        self.state["runs"]["second"] = dict(
            row, plan=other["source"], status="completed"
        )
        self.assertEqual(self.view().status(other), "withdrawn")
        row["status"] = "completed"
        self.assertEqual(self.view().status(item), "recheck")

    def test_report_relay_requires_a_report_or_explicit_dependency(self):
        result = self.put("analysis/result.md")
        for name, expected in (
            ("trial/CLAIMS_FROM_RESULTS.md", "withdrawn"),
            ("trial/common.py", "current"),
        ):
            self.state["events"].clear()
            source = self.put(name)
            self.event("e1", sources={name: source["sha256"]})
            self.event(
                "e2",
                sources={name: source["sha256"], result["source"]: result["sha256"]},
            )
            self.event("e3", supersedes="e1", status="withdrawn")
            self.assertEqual(self.view().status(result), expected)
            self.state["events"][1]["depends"] = ["e1"]
            self.assertEqual(self.view().status(result), "withdrawn")

    def test_related_withdrawal_reaches_reports_and_dependent_publications(self):
        original = self.register()
        derived = self.put("review/analysis.md")
        self.event("e1", run="team-id")
        self.event(
            "e2",
            actor="B",
            depends=["e1"],
            sources={derived["source"]: derived["sha256"]},
        )
        self.event("e3", supersedes="e1")
        self.assertEqual(self.view().status(original), "recheck")
        self.assertEqual(self.view().status(derived), "recheck")
        self.event("e4", supersedes="e3", status="withdrawn")
        with patch("forge_memory_access.signature", side_effect=AssertionError):
            for item in (original, derived):
                self.assertEqual(self.view().status(item), "withdrawn")
            self.state["events"][-1]["scope"] = "independent"
            self.assertEqual(self.view().status(derived), "private")

    def test_source_only_event_and_private_upstream(self):
        item = self.put("research_runs/x/CLAIMS_FROM_RESULTS.md")
        extra = self.put("projects/B/input.json")
        self.event(
            "e1",
            sources={record["source"]: record["sha256"] for record in (item, extra)},
        )
        self.assertEqual(self.view().status(item), "current")
        self.put(extra["source"], "changed")
        self.assertEqual(self.view().status(item), "recheck")
        self.put(extra["source"])
        self.state["events"][0]["status"] = "refuted"
        self.assertEqual(self.view().status(item), "recheck")
        self.event("e2", supersedes="e1", status="withdrawn")
        aux = dict(source="research_runs/x/details.json")
        self.assertEqual(self.view().status_before_read(aux), "withdrawn")
        self.put("projects/B/.no-share")
        self.assertEqual(self.view("A").status(item), "private")

    def test_old_snapshot_filters_all_result_channels_without_rebuild(self):
        source = self.register()
        other = self.put("public.md")
        nav = self.put("decisions.md")
        self.put(nav["source"], "new decision")
        data = dict(
            paper="p",
            title="Lead",
            scope="pilot",
            summary="internal text",
            verdict="no",
            audit="warn",
            action="stop",
            decisions=[nav],
        )
        page = dict(source, paper="p", anchor="quote", page=1, pdf_sha256="pdf")
        obs = dict(page, metric="loss", axis="size", setting="left", direction="higher")
        path = self.root / "snapshot.json"
        memory.save(
            path,
            [dict(source, **data)],
            [dict(source, **data)],
            [obs, dict(obs, **other, setting="right", direction="lower")],
            [page],
        )
        original = path.read_bytes()

        def fetch():
            self.put(FILE, json.dumps(self.state))
            report = dict(warnings=[], papers=[dict(arxiv="p", evidence=[])])
            db = Mock()
            db.execute.return_value = [(1, "a quote")]
            catalog = {"p": dict(sha256="pdf", pdf="papers/p.pdf")}
            with patch("forge_papers.verified", return_value=True):
                memory.enrich(
                    self.root / "papers",
                    path,
                    report,
                    db,
                    catalog,
                    {},
                    [],
                    "",
                    "p",
                    None,
                    2,
                )
            return report.get("memory")

        self.assertEqual(self.view().status(nav), "recheck")
        report = fetch()
        self.assertTrue(all(report.values()))
        self.assertNotIn("decisions", json.dumps(report))
        changed = dict(self.state, revision=1)
        with patch("forge_team_shared.read", side_effect=[self.state, changed]):
            self.assertIsNone(fetch())
        self.state["bindings"][actor_key("session")] = "A"
        self.state["members"]["A"]["mode"] = "independent"
        with patch.dict(os.environ, CODEX_THREAD_ID="session"):
            self.assertFalse(any(fetch().values()))
        self.state["members"]["A"]["mode"] = "collaborative"
        self.state["runs"]["team-id"]["status"] = "withdrawn"
        self.assertFalse(any(fetch().values()))
        self.assertEqual(path.read_bytes(), original)
