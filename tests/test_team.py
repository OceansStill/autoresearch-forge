"""Exercise the public CLI with disposable peers, papers and file events."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from forge_team_shared import FILE, read, transaction

FORGE = Path(__file__).resolve().parents[1] / "forge.py"


class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(
            os.environ, CODEX_THREAD_ID="private-conversation", FORGE_WORKSPACE=tmp.name
        )
        for actor in "abc":
            folder = self.root / actor
            folder.mkdir()
            (folder / "main.tex").write_text("report " + actor)
            (folder / "panel.csv").write_text("sample")
        self.file = self.root / FILE

    def command(self, *args, ok=True):
        cmd = [sys.executable, "-B", str(FORGE), *args]
        proc = subprocess.run(
            cmd, cwd=self.root, env=self.env, capture_output=True, text=True
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout[:500])
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout if ok else proc.stderr

    def team(self, name, *args, ok=True):
        output = self.command(
            "team", "--json", *(["--as", name] if name else []), *args, ok=ok
        )
        return json.loads(output) if ok else output

    def join(self, names, mode="collaborative"):
        for name in names:
            self.team(None, "register", name, name, "--mode", mode)

    def test_start_solo_add_sessions_and_resume_an_existing_member(self):
        members = ("author", "analyst", "reader", "editor")
        for count, member in enumerate(members, 1):
            with self.subTest(sessions=count):
                (self.root / member).mkdir()
                self.env["CODEX_THREAD_ID"] = f"session-{count}"
                self.team(None, "register", member, member, "--bind")
                if count == 1:
                    self.team(None, "update", "--add-project", "a")
                    self.team(None, "publish", "First idea", "--status", "hypothesis")
                board = self.team(None, "board")
                self.assertEqual(board["actor"], member)
                self.assertEqual(set(board["members"]), set(members[:count]))
                self.assertEqual(
                    board["members"]["author"]["projects"], ["author", "a"]
                )
                if count > 1:
                    self.assertIn("First idea", str(self.team(None, "inbox")))
        self.env["CODEX_THREAD_ID"] = "later-session"
        self.team("author", "bind")
        resumed = self.team(None, "board")
        self.assertEqual(resumed["actor"], "author")
        self.assertEqual(set(resumed["members"]), set(members))

    def test_concurrent_publications_and_rollback(self):
        self.assertEqual(self.team(None, "board")["revision"], 0)
        self.assertFalse(self.file.parent.exists())
        self.join("abc")
        with ThreadPoolExecutor(max_workers=5) as pool:
            ids = list(
                pool.map(
                    lambda n: self.team(
                        "abc"[n % 3], "publish", str(n), "--status", "hypothesis"
                    )["id"],
                    range(10),
                )
            )
        self.assertEqual(len(set(ids)), 10)
        self.assertEqual(len(read(self.root)["events"]), 13)
        before = self.file.read_bytes()
        with self.assertRaises(ValueError):
            with transaction(self.root) as state:
                state["members"].clear()
                raise ValueError("crash")
        self.team("a", "publish", "wrong", "--status", "audited", ok=False)
        self.team("b", "update", "--add-project", "a", ok=False)
        self.assertEqual(self.file.read_bytes(), before)

    def test_evidence_chain_and_shared_sample(self):
        self.join("abc", "integration")
        one = self.team(
            "a",
            "publish",
            "first",
            "--source",
            "a/main.tex",
            "--sample",
            "a/panel.csv",
            "--status",
            "development",
        )["id"]
        two = self.team(
            "b",
            "publish",
            "replay",
            "--source",
            "b/main.tex",
            "--sample",
            "b/panel.csv",
            "--depends",
            one,
            "--status",
            "observation",
        )["id"]
        self.team("b", "snapshot", "v1", "--file", "main.tex", "--evidence", two)
        self.team("c", "snapshot", "v2", "--file", "main.tex", "--parent", "b/v1")
        report = self.team("c", "audit")
        self.assertEqual(report["versions"], {})
        self.assertCountEqual(report["shared_samples"][0]["events"], [one, two])
        notice = next(
            e["id"] for e in read(self.root)["events"] if e.get("version") == "b/v1"
        )
        self.team(
            "c", "snapshot", "bad", "--file", "main.tex", "--evidence", notice, ok=False
        )
        self.team(
            "c",
            "publish",
            "bad",
            "--status",
            "hypothesis",
            "--depends",
            notice,
            ok=False,
        )
        (self.root / "a/main.tex").write_text("changed")
        self.assertIn("source changed", self.team("c", "audit")["events"][one][0])
        self.team(
            "b",
            "publish",
            "not mine",
            "--status",
            "withdrawn",
            "--supersedes",
            one,
            ok=False,
        )
        self.team(
            "a", "publish", "withdraw", "--status", "withdrawn", "--supersedes", one
        )
        record = self.team("c", "compare", "c/v2")["recheck"]
        self.assertIn("withdrawn", str(record["events"][one]))
        self.assertCountEqual(record["versions"], ["b/v1", "c/v2"])
        decision = self.team(
            "a",
            "resolve",
            "defer",
            "b/v1",
            "c/v2",
            "--reason",
            "Recheck the shared sample",
        )
        self.assertCountEqual(decision["recheck"], ["b/v1", "c/v2"])
        self.assertIn("Recheck the shared sample", str(self.team("b", "inbox")))
        self.team("a", "resolve", "merge", "b/v1", "b/v1", "--reason", "same", ok=False)
        self.team(
            "a",
            "publish",
            "fork",
            "--status",
            "withdrawn",
            "--supersedes",
            one,
            ok=False,
        )

    def test_mode_changes_and_receipts(self):
        self.join("ab")
        self.team("b", "update", "--mode", "independent", "--stage", "hidden")
        key = self.team("b", "publish", "secret", "--status", "hypothesis")["id"]
        self.team("b", "snapshot", "sealed", "--file", "main.tex")
        self.assertNotIn("hidden", str(self.team("a", "board")))
        self.team("b", "update", "--mode", "integration")
        self.team("a", "update", "--mode", "integration")
        self.assertNotIn("secret", str(self.team("a", "inbox")))
        self.team(
            "b",
            "publish",
            "hidden dependency",
            "--status",
            "hypothesis",
            "--depends",
            key,
        )
        public = self.team("a", "inbox")
        self.assertNotIn("hidden dependency", str(public))
        self.assertNotIn("sealed", str(self.team("a", "inbox")))
        self.team("a", "ack", key, "read", ok=False)
        another = self.team("b", "publish", "public finding", "--status", "hypothesis")[
            "id"
        ]
        self.team("a", "ack", another, "adopted", "--note", "follow up")
        self.assertNotIn("public finding", str(self.team("a", "board")))
        self.assertEqual(
            self.team("b", "inbox")["receipts"]["a"][another]["decision"], "adopted"
        )
        self.team("b", "snapshot", "own", "--file", "main.tex", "--evidence", key)
        self.assertNotIn("b/own", str(self.team("a", "inbox")))

    def test_independent_run_does_not_escape_via_finding(self):
        self.join("ab")
        self.team("b", "update", "--mode", "independent")
        (self.root / "b/items.json").write_text('[{"task":"task","doc":5}]')
        plan = {
            "usage": [{"source": "items.json", "role": "exploration", "arms": ["base"]}]
        }
        (self.root / "b/run.json").write_text(json.dumps(plan))
        self.team("b", "reserve", "hidden-run", "--plan", "b/run.json")
        self.team("b", "update", "--mode", "collaborative")
        self.team(
            "b",
            "publish",
            "private connection",
            "--status",
            "hypothesis",
            "--run",
            "hidden-run",
        )
        self.team("b", "finish-run", "hidden-run", "--status", "completed")
        self.assertNotIn("hidden-run", str(self.team("a", "inbox")))
        self.assertNotIn("private connection", str(self.team("a", "board")))

    def test_files_are_watched_without_inventing_a_claim(self):
        self.team(
            None,
            "register",
            "a",
            "a",
            "--bind",
            "--watch",
            "a/future.md",
            "--track-run",
            "b",
        )
        self.assertNotIn(b"private-conversation", self.file.read_bytes())
        self.join("c")
        (self.root / "a/future.md").write_text("new")
        (self.root / "b/EXPERIMENT_AUDIT.json").write_text('{"verdict":"PASS"}')
        (self.root / "b/CLAIMS_FROM_RESULTS.md").write_text("原主张支持度 `no`。")
        before = self.file.read_bytes()
        member = self.team("c", "board")["members"]["a"]
        self.assertEqual(member["changes"]["a/future.md"], "created")
        self.assertEqual(member["tracked"][0]["audit"], "PASS")
        self.assertEqual(member["tracked"][0]["support"], "no")
        self.assertEqual(self.file.read_bytes(), before)
        self.team(None, "sync")
        self.assertFalse(self.team("c", "board")["members"]["a"]["changes"])
        self.assertIn("a/future.md", str(self.team("c", "inbox")["pending"]))

    def test_step_reads_scoped_context_and_respects_blind_work(self):
        self.command(
            "init",
            "study",
            "--workflow",
            "mechanism",
            "--through",
            "design",
            "--question",
            "Measure activation drift",
        )
        self.team(None, "register", "a", "study")
        self.join("b")
        self.team("b", "publish", "new clue", "--status", "hypothesis")
        before = self.file.read_bytes()
        self.assertIn("new clue", self.command("status", "study"))
        args = ["step", "study", "design", "--json"]
        self.assertIn("team", json.loads(self.command(*args)))
        self.assertNotIn("team", json.loads(self.command(*args, "--no-team")))
        (self.root / "study/question.md").write_text("仅使用给定材料")
        self.assertNotIn("team", json.loads(self.command(*args)))
        self.assertNotIn("new clue", self.command("status", "study"))
        self.assertEqual(self.file.read_bytes(), before)

    def test_safe_paths(self):
        self.join("a")
        (self.root / "a/link").symlink_to(self.root / "b")
        for value in (
            "a/link/main.tex",
            "a/../b/main.tex",
            "/etc/hosts",
            ".forge-local/team/board.json",
        ):
            self.team(
                "a",
                "publish",
                "link",
                "--source",
                value,
                "--status",
                "observation",
                ok=False,
            )
        self.assertEqual(read(self.root)["revision"], 1)
