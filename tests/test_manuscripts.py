"""Local manuscript fixtures using the same JSON transactions as the team CLI."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import forge_manuscripts as manuscripts
from forge_team_shared import read, transaction


class ManuscriptTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.parser = argparse.ArgumentParser()
        manuscripts.add_commands(self.parser.add_subparsers(required=True))
        with transaction(self.root) as state:
            for name in ("lee", "pat", "sam", "dev"):
                path = self.root / name
                (path / "fig").mkdir(parents=True)
                (path / "fig/data.bin").write_bytes(b"\0\xfe" + name.encode())
                (path / "main.tex").write_bytes(f"{name}\r\n".encode())
                state["members"][name] = dict(
                    mode="integration", project=name, projects=[name]
                )
            (self.root / "revision").mkdir()
            state["members"]["pat"]["projects"].append("revision")
            state["events"] = [
                dict(id="E1", actor="sam", status="withdrawn"),
                dict(id="E2", actor="lee", status="development", scope="independent"),
            ]

    def invoke(self, actor, *argv):
        args = self.parser.parse_args(argv)
        self.assertTrue(args.manuscript)
        if args.write:
            with transaction(self.root) as state:
                result = manuscripts.run(args, self.root, state, actor)
        else:
            result = manuscripts.run(args, self.root, read(self.root), actor)
        return json.loads(json.dumps(result))

    def mode(self, actor, mode):
        with transaction(self.root) as state:
            state["members"][actor]["mode"] = mode

    def first(self):
        return self.invoke(
            "lee",
            "snapshot",
            "v1",
            "--file",
            "main.tex",
            "--file",
            "fig/data.bin",
            "--claim",
            "Initial finding",
            "--evidence",
            "E1",
            "--model",
            "fixture",
        )

    def review(self, actor, key, role, *extra):
        return self.invoke(
            actor,
            "review",
            key,
            "--model",
            "Fixture",
            "--effort",
            "test",
            "--participation",
            role,
            "--dimension",
            "support=Check E1",
            *extra,
        )

    def test_snapshot_checkout_and_revision_keep_exact_bytes(self):
        initial = self.first()
        self.assertEqual(initial["evidence_status"], {"E1": "withdrawn"})
        (self.root / "lee/main.tex").write_text("later")
        self.invoke(
            "pat",
            "checkout",
            "lee/v1",
            "--to",
            "work",
            "--project",
            "revision",
            "--file",
            "main.tex",
        )
        copy = self.root / "revision/work/main.tex"
        self.assertEqual(copy.read_bytes(), b"lee\r\n")
        self.assertFalse((copy.parent / "fig").exists())
        copy.write_text("revised\n")
        revised = self.invoke(
            "pat",
            "snapshot",
            "v1",
            "--parent",
            "lee/v1",
            "--project",
            "revision",
            "--from-dir",
            "work",
            "--file",
            "main.tex",
            "--claim",
            "Needs replication",
        )
        self.assertEqual(revised["files"]["main.tex"]["path"], "revision/work/main.tex")
        self.assertEqual(revised["evidence"], [])
        previous = read(self.root)
        report = self.invoke("lee", "compare", "lee/v1", "pat/v1", "--diff")
        self.assertEqual(previous, read(self.root))
        changes = report["changes"]
        self.assertEqual(changes["files"]["modified"], ["main.tex"])
        self.assertEqual(changes["files"]["removed"], ["fig/data.bin"])
        self.assertIsNone(changes["diff"]["fig/data.bin"])
        self.assertIn("-lee\r\n", changes["diff"]["main.tex"])
        self.assertIn("+revised\n", changes["diff"]["main.tex"])
        self.assertEqual(changes["claims"]["added"], ["Needs replication"])
        self.assertEqual(changes["evidence"]["removed"], ["E1"])
        self.assertNotIn("winner", report)
        self.assertEqual(previous["papers"]["lee/v1"]["sha256"], initial["sha256"])

    def test_merge_keeps_only_explicit_files_and_all_origins(self):
        initial = self.first()
        second = self.invoke("pat", "snapshot", "v1", "--file", "main.tex")
        before = read(self.root)["papers"]
        merge = self.invoke(
            "dev",
            "snapshot",
            "joint",
            "--parent",
            "lee/v1",
            "--parent",
            "pat/v1",
            "--take",
            "lee/v1:fig/data.bin",
            "--take",
            "pat/v1:main.tex",
        )
        self.assertEqual(merge["parents"], ["lee/v1", "pat/v1"])
        self.assertEqual(merge["files"]["main.tex"]["parent"], "pat/v1")
        self.assertEqual(
            merge["files"]["main.tex"]["sha256"], second["files"]["main.tex"]["sha256"]
        )
        self.assertEqual(
            merge["files"]["fig/data.bin"]["sha256"],
            initial["files"]["fig/data.bin"]["sha256"],
        )
        self.assertEqual(merge["claims"], [])
        self.invoke("dev", "checkout", "dev/joint", "--to", "inspect")
        self.assertEqual((self.root / "dev/inspect/main.tex").read_bytes(), b"pat\r\n")
        self.assertEqual(
            (self.root / "dev/inspect/fig/data.bin").read_bytes(), b"\0\xfelee"
        )
        for key, record in before.items():
            self.assertEqual(read(self.root)["papers"][key], record)

    def test_reject_conflicts_and_unknown_sources_without_mutating_history(self):
        self.first()
        before = read(self.root)
        for flags in (
            (),
            ("--take", "lee/v1:main.tex"),
            ("--parent", "lee/v1", "--take", "lee/v1:other"),
            ("--file", "main.tex", "--parent", "lee/v1", "--take", "lee/v1:main.tex"),
            ("--file", "fig", "--parent", "lee/v1", "--take", "lee/v1:fig/data.bin"),
            ("--file", "main.tex", "--evidence", "unknown"),
            ("--file", "main.tex", "--evidence", "E2"),
            ("--file", "main.tex", "--claim", " "),
            ("--file", "main.tex", "--parent", "lee/v1", "--parent", "lee/v1"),
        ):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.invoke("pat", "snapshot", "bad", *flags)
        with self.assertRaisesRegex(ValueError, "Preserving"):
            self.first()
        self.assertEqual(read(self.root), before)

    def test_cross_branch_requires_current_integration_and_visible_ancestors(self):
        self.first()
        self.invoke(
            "pat", "snapshot", "next", "--parent", "lee/v1", "--take", "lee/v1:main.tex"
        )
        for mode in "collaborative", "independent":
            self.mode("lee", mode)
            self.assertEqual(self.invoke("dev", "drafts")["drafts"], [])
            self.assertFalse(manuscripts.accessible(read(self.root), "dev", "pat/next"))
            for action in (
                ("compare", "pat/next"),
                ("checkout", "lee/v1", "--to", "work"),
                ("snapshot", "v2", "--parent", "pat/next", "--file", "main.tex"),
            ):
                with self.assertRaisesRegex(ValueError, "unavailable"):
                    self.invoke("dev", *action)
            with self.assertRaisesRegex(ValueError, "unavailable"):
                self.review("dev", "lee/v1", "independent")
        self.assertFalse((self.root / "dev/work").exists())
        self.mode("lee", "integration")
        self.assertEqual(len(self.invoke("dev", "drafts")["drafts"]), 2)
        self.mode("dev", "collaborative")
        self.assertEqual(self.invoke("dev", "drafts")["drafts"], [])

    def test_private_versions_and_hidden_evidence_stay_private_after_mode_switch(self):
        self.mode("lee", "independent")
        self.invoke("lee", "snapshot", "private", "--file", "main.tex")
        self.mode("lee", "integration")
        self.invoke(
            "lee", "snapshot", "hidden", "--file", "main.tex", "--evidence", "E2"
        )
        self.assertEqual(self.invoke("pat", "drafts")["drafts"], [])
        self.assertEqual(len(self.invoke("lee", "drafts")["drafts"]), 2)

    def test_reviews_are_bound_to_one_version_and_disclose_contributors(self):
        self.first()
        self.invoke(
            "pat", "snapshot", "next", "--parent", "lee/v1", "--file", "main.tex"
        )
        for member in "lee", "pat", "sam":
            with self.assertRaisesRegex(ValueError, "contributor"):
                self.review(member, "pat/next", "independent")
        one = self.review(
            "dev", "pat/next", "independent", "--dimension", "scope=Limit the claim"
        )
        two = self.review("sam", "pat/next", "involved")
        self.assertEqual(one["independence"], "self_reported")
        self.assertTrue(one["same_model"])
        self.assertTrue(one["provisional"])
        self.assertEqual(two["contributed_evidence"], ["E1"])
        self.assertEqual(two["independence"], "involved")
        for extra in ("support=again", "missing", "field=  "):
            with self.assertRaises(ValueError):
                self.review("dev", "pat/next", "unknown", "--dimension", extra)
        versions = self.invoke("lee", "compare", "lee/v1", "pat/next")["versions"]
        self.assertEqual(versions["lee/v1"]["reviews"], [])
        self.assertEqual(versions["pat/next"]["reviews"], [one, two])
        self.assertEqual(one["manuscript_sha256"], versions["pat/next"]["sha256"])
        self.mode("dev", "independent")
        self.assertEqual(
            self.invoke("lee", "compare", "pat/next")["versions"]["pat/next"][
                "reviews"
            ],
            [two],
        )

    def test_review_checks_upstream_contributions_without_exposing_uncited_ids(self):
        with transaction(self.root) as state:
            state["events"].extend(
                [
                    dict(id="upstream", actor="sam", status="observation"),
                    dict(
                        id="derived",
                        actor="lee",
                        status="development",
                        depends=["upstream"],
                    ),
                ]
            )
        self.invoke(
            "lee", "snapshot", "result", "--file", "main.tex", "--evidence", "derived"
        )
        with self.assertRaisesRegex(ValueError, "contributor"):
            self.review("sam", "lee/result", "independent")
        role = self.review("sam", "lee/result", "involved")
        self.assertEqual(role["contributed_evidence"], ["derived"])

    def test_multi_version_matrix_retains_partial_overlap_and_missing_reviews(self):
        first = self.first()
        self.invoke(
            "pat",
            "snapshot",
            "v2",
            "--parent",
            "lee/v1",
            "--take",
            "lee/v1:main.tex",
            "--claim",
            "Initial finding",
            "--evidence",
            "E1",
        )
        self.invoke(
            "dev", "snapshot", "v3", "--file", "main.tex", "--claim", "Initial finding"
        )
        self.invoke("sam", "snapshot", "v4", "--parent", "lee/v1", "--file", "main.tex")
        self.review("dev", "lee/v1", "independent", "--dimension", "scope=Recheck")
        self.review("lee", "pat/v2", "involved")
        keys = ["lee/v1", "pat/v2", "dev/v3", "sam/v4"]
        result = self.invoke("pat", "compare", *keys)
        self.assertEqual(list(result["versions"]), keys)
        overlap = result["overlap"]
        self.assertEqual(overlap["evidence"], {"E1": keys[:2]})
        self.assertEqual(overlap["claims"], {"Initial finding": keys[:3]})
        self.assertEqual(
            overlap["files"], {first["files"]["main.tex"]["sha256"]: keys[:2]}
        )
        self.assertEqual(overlap["lineage"], {"lee/v1": keys[:2] + keys[3:]})
        self.assertNotIn("winner", result)
        self.assertNotIn("changes", result)
        dimensions = result["dimensions"]
        self.assertEqual(dimensions["scope"]["lee/v1"][0]["comment"], "Recheck")
        self.assertEqual(dimensions["support"]["pat/v2"][0]["independence"], "involved")
        self.assertEqual(dimensions["scope"]["pat/v2"], [])
        self.assertEqual(dimensions["support"]["dev/v3"], [])
        for selection in (keys + ["--diff"], keys[:1] + ["--diff"], keys + keys[:1]):
            with self.assertRaises(ValueError):
                self.invoke("pat", "compare", *selection)
        self.mode("sam", "independent")
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.invoke("pat", "compare", *keys)

    def test_reject_path_escape_links_and_overwrite(self):
        own = self.root / "lee"
        (own / "link").symlink_to(self.root / "pat")
        os.link(self.root / "sam/main.tex", own / "hard")
        for path in (
            "../pat/main.tex",
            "/etc/passwd",
            "link/main.tex",
            "./main.tex",
            "hard",
            ".secret",
            "fig",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.invoke("lee", "snapshot", "bad", "--file", path)
        with self.assertRaises(ValueError):
            self.invoke(
                "lee", "snapshot", "bad", "--project", "pat", "--file", "main.tex"
            )
        self.first()
        for value in ("fig", "link", "../pat", "/tmp", "main.tex", ".hidden"):
            with (
                self.subTest(value=value),
                self.assertRaises((ValueError, FileExistsError)),
            ):
                self.invoke("lee", "checkout", "lee/v1", "--to", value)
        self.assertEqual((own / "main.tex").read_bytes(), b"lee\r\n")
        self.assertEqual((self.root / "pat/main.tex").read_bytes(), b"pat\r\n")

    def test_corrupt_blob_blocks_reuse_review_and_checkout(self):
        record = self.first()
        blob = self.root / manuscripts.STORE / record["files"]["main.tex"]["sha256"]
        blob.write_text("corrupt")
        for action in (
            ("compare", "lee/v1"),
            ("checkout", "lee/v1", "--to", "check"),
            ("snapshot", "new", "--parent", "lee/v1", "--take", "lee/v1:main.tex"),
            ("snapshot", "copy", "--file", "main.tex"),
        ):
            with self.assertRaisesRegex(ValueError, "changed"):
                self.invoke("lee", *action)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.review("pat", "lee/v1", "unknown")
        self.assertFalse((self.root / "lee/check").exists())
        self.assertEqual(blob.read_text(), "corrupt")
        self.assertEqual(read(self.root)["reviews"], [])

    def test_metadata_tampering_and_linked_storage_fail_closed(self):
        store = self.root / manuscripts.STORE
        store.symlink_to(self.root / "pat")
        with self.assertRaisesRegex(ValueError, "Linked"):
            self.first()
        store.unlink()
        self.first()
        with transaction(self.root) as state:
            state["papers"]["lee/v1"]["claims"] = ["changed"]
        with self.assertRaisesRegex(ValueError, "changed"):
            self.invoke("lee", "compare", "lee/v1")


if __name__ == "__main__":
    unittest.main()
