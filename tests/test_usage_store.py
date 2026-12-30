"""Private usage history against disposable workspaces only."""

import json
import os
import stat
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

import forge_usage_store as store

START = "2026-01-02T03:04:05+00:00"


class UsageStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "workspace"
        self.root.mkdir()
        self.folder = self.root / store.FOLDER
        self.file = self.folder / "solo.json"
        self.event = {"kind": "begin", "before": "先检查", "sources": [{"score": 2}]}

    def add(self, case="trial", expected=0, actor=None):
        return store.append(self.root, actor, case, self.event, expected=expected)

    def test_read_is_passive_and_actor_files_are_private(self):
        self.assertEqual(store.read(self.root, None), {})
        self.assertFalse(any(self.root.iterdir()))
        board = self.root / ".forge-local/team/board.json"
        board.parent.mkdir(parents=True)
        board.write_bytes(b"unrelated board")
        before = board.stat()
        self.assertEqual(store.read(self.root, "solo"), {})
        self.assertFalse(self.folder.exists())
        with patch.object(store, "now", return_value=START):
            first = self.add()
            self.assertEqual(store.read(self.root, "solo"), {})
            peer = self.add(actor="solo")
            other = self.add("other")
            second = self.add(expected=1)
        self.assertEqual(len({first["digest"], peer["digest"], other["digest"]}), 3)
        self.assertEqual([first["seq"], second["seq"]], [1, 2])
        self.assertIsNone(first["prev"])
        self.assertEqual(second["prev"], first["digest"])
        self.assertEqual(
            store.read(self.root, None), {"trial": [first, second], "other": [other]}
        )
        self.assertEqual(store.read(self.root, "solo"), {"trial": [peer]})
        self.assertFalse(store._FIELDS.intersection(self.event))
        self.event["sources"][0]["score"] = 99
        self.assertEqual(first["sources"][0]["score"], 2)
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        for path in self.folder.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.file.write_bytes(b"broken")
        self.assertEqual(store.read(self.root, "solo"), {"trial": [peer]})
        self.assertEqual(board.stat(), before)
        self.assertEqual(board.read_bytes(), b"unrelated board")

    def test_parallel_writers_have_one_winner_per_case(self):
        barrier = Barrier(8)

        def writer(case):
            barrier.wait(timeout=10)
            try:
                self.add(case)
            except ValueError as error:
                self.assertIn("changed", str(error))
                return False
            return True

        names = ["shared"] * 4 + [f"case-{i}" for i in range(4)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(writer, names)), len(set(names)))
        cases = store.read(self.root, None)
        self.assertEqual(set(cases), set(names))
        self.assertTrue(all(len(events) == 1 for events in cases.values()))

    def test_invalid_inputs_leave_no_log(self):
        for key in ("", ".", "..", "../other", "/other", "a/b", True, "a" * 81):
            with self.subTest(key=key):
                self.assertRaises(ValueError, store.read, self.root, key)
                self.assertRaises(ValueError, self.add, actor=key)
                self.assertRaises(ValueError, self.add, key)
        for count in (False, 0.0, "0", -1):
            self.assertRaises(ValueError, self.add, expected=count)
        for event in (
            None,
            [],
            {},
            {"kind": " "},
            {"kind": 3},
            *[dict(self.event, **{key: None}) for key in store._FIELDS],
            *[
                dict(self.event, sources=[value])
                for value in (
                    float("nan"),
                    float("inf"),
                    float("-inf"),
                    {1: 2},
                    {1: 2, "1": 3},
                    (1,),
                )
            ],
        ):
            with self.subTest(event=event):
                self.assertRaises(
                    ValueError, store.append, self.root, None, "case", event, expected=0
                )
        self.assertFalse(any(self.root.iterdir()))

    def test_stale_count_clock_reversal_and_failed_replace_preserve_last_commit(self):
        with patch.object(store, "now", return_value=START):
            first = self.add()
        saved = self.file.read_bytes()
        self.assertRaises(ValueError, self.add)
        self.assertRaises(ValueError, self.add, "other", 1)
        for stamp in ("2026-01-01T00:00:00+00:00", "2026-01-03T00:00:00", "bad"):
            with patch.object(store, "now", return_value=stamp):
                self.assertRaises(ValueError, self.add, expected=1)
        with patch.object(os, "replace", side_effect=OSError("replace failed")):
            self.assertRaises(OSError, self.add, "other")
        self.assertEqual(list(self.folder.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), saved)
        self.assertEqual(store.read(self.root, None), {"trial": [first]})

    def assert_rejected(self, raw):
        self.file.write_bytes(raw)
        self.assertRaises(ValueError, store.read, self.root, None)
        self.assertRaises(ValueError, self.add, "fresh")
        self.assertEqual(self.file.read_bytes(), raw)

    def test_damaged_snapshot_duplicate_keys_and_nonfinite_values(self):
        self.add()
        self.add(expected=1)
        saved = self.file.read_bytes()
        data = json.loads(saved)
        data["cases"]["trial"].pop()
        self.assert_rejected(json.dumps(data).encode())
        for raw in (b"", b"[]", b"{}", saved[:-3], saved.replace(b"begin", b"other")):
            self.assert_rejected(raw)
        for field in (b'"cases"', b'"score"'):
            self.assert_rejected(saved.replace(field, field + b":null," + field, 1))
        for number in (b"NaN", b"Infinity", b"-Infinity", b"1e999"):
            self.assert_rejected(saved.replace(b'"score":2', b'"score":' + number))

    def test_chain_is_checked_even_if_snapshot_checksum_is_recomputed(self):
        with patch.object(store, "now", return_value=START):
            first = self.add()
            second = self.add(expected=1)
            peer = self.add(actor="B")
            other = self.add("other")

        def reject(*events):
            self.assert_rejected(
                json.dumps(store._snapshot(None, {"trial": events})).encode()
            )

        for row in (
            peer,
            other,
            dict(first, before="changed"),
            dict(first, digest=None),
        ):
            reject(row)
        for field, value in (
            ("seq", 3),
            ("seq", 2.0),
            ("prev", None),
            ("kind", 1),
            ("time", "bad"),
            ("time", "2026-01-01T00:00:00+00:00"),
        ):
            with self.subTest(field=field, value=value):
                row = dict(second, **{field: value})
                row["digest"] = store._digest(None, "trial", row)
                reject(first, row)
        missing = dict(first)
        del missing["prev"]
        reject(missing)

    def test_linked_ancestors_and_unsafe_files_are_never_used(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root.parent, target_is_directory=True)
        self.assertRaises(OSError, store.read, alias / "workspace", None)
        self.assertRaises(
            OSError,
            store.append,
            alias / "workspace",
            None,
            "x",
            self.event,
            expected=0,
        )
        for path in (self.folder.parent, self.folder):
            path.symlink_to(outside, target_is_directory=True)
            self.assertRaises(OSError, store.read, self.root, None)
            self.assertRaises(OSError, self.add)
            path.unlink()
            path.mkdir(mode=0o700)
        self.assertFalse(any(outside.iterdir()))
        self.add()
        target = outside / "existing"
        self.file.rename(target)
        saved = target.read_bytes()
        for create in (
            lambda: self.file.symlink_to(target),
            lambda: os.link(target, self.file),
            lambda: os.mkfifo(self.file, mode=0o600),
        ):
            create()
            self.assertRaises((ValueError, OSError), store.read, self.root, None)
            self.assertRaises((ValueError, OSError), self.add, "other")
            self.file.unlink()
            self.assertEqual(target.read_bytes(), saved)
        target.rename(self.file)
        self.file.chmod(0o644)
        self.assertRaises(ValueError, store.read, self.root, None)
        self.assertRaises(ValueError, self.add, "other")
