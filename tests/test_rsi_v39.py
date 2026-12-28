"""End-to-end protocol fixtures. Invented ballots are not research results."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge
from forge_evolution import History, _arm_id
from forge_policy import judge


class RecursiveTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name).resolve()
        self.project = root / "project"
        self.e = self.project / "evolution"
        self.vault = root / "vault"
        for i in range(6):
            batch = self.vault / str(i)
            batch.mkdir(parents=True)
            for task in ("a", "b"):
                (batch / (task + ".md")).write_text(f"Withheld {i} {task}")
        self.cli(
            "init",
            self.project,
            "--workflow",
            "architecture",
            "--question",
            "Design a recurrent block",
        )
        self.lesson = self.note("note")
        self.base = self.step()
        self.plan = (self.project / "forge-plan.json").read_bytes()

    def cli(self, *args):
        output = StringIO()
        with (
            patch.object(sys, "argv", ["forge.py", *map(str, args)]),
            redirect_stdout(output),
        ):
            forge.main()
        return output.getvalue()

    def note(self, name):
        (self.project / name).write_text("Private development evidence " + name)
        return self.cli(
            "evidence",
            "learn",
            self.project,
            "--scope",
            "development",
            "--before",
            "strict advantage",
            "--after",
            "conditions matter",
            "--source",
            name,
        ).split()[0]

    def step(self):
        return json.loads(self.cli("step", self.project, "proposal", "--json"))

    def run_action(self, action, *args):
        return json.loads(self.cli("evolve", action, self.project, *args))

    def init(self, live=True):
        self.run_action(
            "init",
            "--holdouts",
            self.vault,
            "--model",
            "manual fixture",
            "--max-words",
            "12",
            *(["--prospective"] if live else []),
        )

    def propose(self, name, *args):
        return self.run_action("propose", name, "--lesson", self.lesson, *args)

    def submit(self, name, win=True, transfer=None):
        self.run_action("open", name, "--holdouts", self.vault)
        t = History(self.e).trials[name]

        def ids_for(p):
            pair = (
                t["transfer"]
                if "transfer" in t and p.name.startswith("transfer-")
                else t
            )
            return {k: _arm_id(pair[k]) for k in ("candidate", "control")}

        tasks = self.e / "trials" / name
        for p in tasks.iterdir():
            for role, vid in ids_for(p).items():
                arm = p / vid
                shutil.copyfile(arm / "brief.md", arm / "sent.md")
                (arm / "answer.md").write_text(
                    "Alternative operation."
                    if role == "candidate"
                    else "Familiar rule."
                )
        self.run_action("blind", name)
        for p in tasks.iterdir():
            form = p / "assessment.json"
            record = json.loads(form.read_text())
            mapping = json.loads((p / "key.json").read_text())["mapping"]
            vote = (
                transfer
                if transfer is not None and p.name.startswith("transfer-")
                else win
            )
            winner = ids_for(p)["candidate" if vote else "control"]
            preferred = next(k for k, v in mapping.items() if v == winner)
            quotes = {k: (p / v / "answer.md").read_text() for k, v in mapping.items()}
            record.update(mechanisms="A,B", group_reason="Different operations.")
            for item in record["criteria"].values():
                item.update(choice=preferred, reason="Fixture judgment", quotes=quotes)
            form.write_text(json.dumps(record))
        return tasks

    def matchup(self, name, *args, win=True):
        info = self.propose(name, *args)
        self.submit(name, win)
        decision = self.run_action("decide", name)
        self.assertEqual(decision["score"]["retain"], win)
        return info

    def test_rejection_changes_generator_only_after_fresh_offspring_win(self):
        self.init()
        first = self.matchup("initial", win=False)
        self.assertEqual(self.base, self.step())
        meta = self.matchup("learn", "--meta")
        self.assertEqual(meta["control"], first["candidate"])
        self.assertNotEqual(meta["candidate"], first["candidate"])
        self.assertEqual(self.step(), self.base)
        result = self.matchup("retry")
        self.assertEqual(result["candidate"], meta["candidate"])
        evolved = self.step()
        self.assertEqual(evolved["evolution"]["generation"], 1)
        self.assertNotEqual(evolved["skills"], self.base["skills"])
        self.assertEqual(self.plan, (self.project / "forge-plan.json").read_bytes())
        self.assertEqual(self.run_action("status")["policy"]["generation"], 1)
        self.matchup("next")
        self.assertEqual(self.step()["evolution"]["generation"], 2)
        downstream = self.note("measured")
        status = self.run_action(
            "followup",
            "retry",
            "--lesson",
            downstream,
            "--outcome",
            "regression",
            "--reason",
            "The new method failed externally",
        )
        self.assertEqual(status["withdrawn"], ["retry", "next"])
        self.assertEqual(self.step()["skills"], self.base["skills"])
        self.assertNotIn("evolution", self.step())
        self.run_action("rollback", "--reason", "undo selector")
        status = self.run_action("status")
        self.assertEqual(status["policy"]["generation"], 0)
        self.assertEqual(status["remaining"], 1)

    def test_failed_meta_proposal_changes_the_next_update_rule(self):
        self.init()
        self.matchup("before", "--auto", win=False)
        a = self.matchup("meta1", "--auto", win=False)
        self.assertEqual(a["kind"], "meta")
        self.assertEqual(self.run_action("status")["policy"]["generation"], 0)
        self.assertEqual(self.step(), self.base)
        b = self.matchup("meta2", "--auto")
        self.assertNotIn(b["candidate"], (a["candidate"], a["control"]))
        self.assertIn("meta1", b["policy"]["used"])
        self.assertEqual(a["repair"], {"axis": "originality", "style": "derive"})
        self.assertEqual(b["repair"], {"axis": "originality", "style": "invert"})
        self.assertTrue(b["policy"]["explore"][b["signal"]])
        proof = self.propose("proof", "--auto")
        self.assertEqual(proof["kind"], "researcher")
        self.assertEqual(proof["candidate"], b["candidate"])
        self.assertEqual(proof["repair"], b["repair"])

    def test_a_single_parent_win_is_insufficient(self):
        self.init()
        self.matchup("weak", win=False)
        info = self.propose("meta", "--auto")
        self.assertNotIn(
            info["transfer"]["scaffold"], [info["control"], info["candidate"]]
        )
        self.submit("meta", transfer=False)
        score = self.run_action("decide", "meta")["score"]
        self.assertTrue(score["panels"]["primary"]["retain"])
        self.assertTrue(score["panels"]["transfer"]["reverse"])
        self.assertFalse(score["retain"] or score["reverse"])
        self.assertEqual(self.run_action("status")["policy"]["generation"], 0)
        self.assertEqual(self.step(), self.base)
        self.assertEqual(self.propose("retry", "--auto")["repair"]["style"], "invert")
        self.run_action("abandon", "retry", "--reason", "test")
        with self.assertRaisesRegex(ValueError, "two unused batches"):
            self.propose("short", "--meta")
        self.assertEqual(self.run_action("status")["remaining"], 1)

    def switch_project(self, label, overlap=None, live=False):
        root = self.project.parent
        self.project = root / label
        self.e = self.project / "evolution"
        self.vault = root / ("vault-" + label)
        for i in range(4):
            folder = self.vault / str(i)
            folder.mkdir(parents=True)
            for task in ("a", "b"):
                (folder / f"{task}.md").write_text(f"{label} problem {i} {task}")
        if overlap:
            (self.vault / "3/a.md").write_text(overlap)
        self.cli(
            "init",
            self.project,
            "--workflow",
            "architecture",
            "--question",
            "Different research problem " + label,
        )
        self.lesson = self.note(label + "-note")
        self.init(live)

    def test_transfer_tests_a_hypothesis_and_rechecks_source_withdrawal(self):
        self.init()
        self.matchup("weak", win=False)
        original = self.matchup("policy", "--auto")
        donor = self.project
        self.switch_project("target", live=True)
        base = self.step()
        offer = self.matchup("challenge", "--from-project", donor)
        self.assertEqual(offer["repair"], original["repair"])
        self.assertTrue(offer["source_decision"])
        self.assertEqual(offer["policy"]["used"], [])
        self.assertEqual(self.step(), base)
        self.matchup("own")
        self.assertNotIn("Private development", self.step()["evolution"]["skill"])
        self.cli("evolve", "rollback", donor, "--reason", "new evidence")
        with self.assertRaisesRegex(ValueError, "active source"):
            self.step()
        self.run_action("rollback", "--reason", "withdraw child")
        self.run_action("rollback", "--reason", "withdraw transferred rule")
        self.assertEqual(self.step(), base)

    def test_transfer_rejects_overlap_rehearsal_and_indirect_reuse(self):
        (self.vault / "3/b.md").write_text("Private development evidence conflict-note")
        self.init(False)
        self.matchup("weak", win=False)
        self.matchup("rule", "--auto")
        original = self.project
        self.switch_project("live", live=True)
        with self.assertRaisesRegex(ValueError, "activation mode"):
            self.propose("challenge", "--from-project", original)
        self.switch_project("conflict")
        with self.assertRaisesRegex(ValueError, "repeats a source question"):
            self.propose("challenge", "--from-project", original)
        self.switch_project("copy", "Private development evidence note")
        with self.assertRaisesRegex(ValueError, "share a question"):
            self.propose("challenge", "--from-project", original)
        self.switch_project("bridge")
        self.matchup("challenge", "--from-project", original)
        bridge = self.project
        self.switch_project("last", "Withheld  4 a")
        with self.assertRaisesRegex(ValueError, "share a question"):
            self.propose("challenge", "--from-project", bridge)
        self.assertEqual(self.run_action("status")["remaining"], 4)

    def test_secondary_skills_and_votes_are_dependencies(self):
        self.init()
        self.matchup("weak", win=False)
        self.matchup("learn", "--meta")
        self.matchup("use")
        path = self.e / "versions/learn/transfer/candidate/SKILL.md"
        body = path.read_bytes()
        path.write_text("Replacement")
        with self.assertRaisesRegex(ValueError, "skill changed"):
            self.step()
        path.write_bytes(body)
        ballot = self.e / "trials/learn/transfer-a/assessment.json"
        ballot.write_text(ballot.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "Evaluation changed"):
            self.step()

    def test_both_offspring_batches_checked_before_reveal(self):
        self.init()
        self.matchup("weak", win=False)
        self.propose("meta", "--auto")
        (self.vault / "2/a.md").write_text("Substituted question")
        with self.assertRaisesRegex(ValueError, "commitment"):
            self.run_action("open", "meta", "--holdouts", self.vault)
        self.assertFalse((self.e / "trials/meta").exists())
        self.run_action("abandon", "meta", "--reason", "mismatch")
        self.assertEqual(self.run_action("status")["remaining"], 3)

    def test_new_spark_authors_receive_the_skill_privately(self):
        self.init()
        self.matchup("revision")
        skill = self.step()["evolution"]["skill"].strip()

        def prepare(name, *options):
            self.cli(
                "spark",
                "prepare",
                self.project,
                name,
                "--problem",
                "Predict a reversal",
                *options,
            )
            return self.project / "spark" / name

        live = prepare("live")
        replay = prepare("past", "--as-of", "2026-01-01")
        self.assertIn(skill, (live / "theory/brief.md").read_text())
        for rel in ("shared.md", "theory/query.txt"):
            self.assertNotIn(skill, (live / rel).read_text())
        self.assertNotIn(skill, (replay / "theory/brief.md").read_text())
        self.run_action("rollback", "--reason", "Undo the revision")
        self.assertFalse((prepare("again") / "theory/strategy.md").exists())
        with self.assertRaisesRegex(ValueError, "researcher has changed"):
            self.cli("spark", "start", self.project, "live", "theory")

    def test_followup_requires_new_evidence_and_can_train_a_replacement(self):
        self.init()
        old = self.note("old")
        self.matchup("prior")

        def regress(lesson):
            self.run_action(
                "followup",
                "prior",
                "--outcome",
                "regression",
                "--lesson",
                lesson,
                "--reason",
                "measured drop",
            )

        with self.assertRaisesRegex(ValueError, "after the decision"):
            regress(old)
        (self.project / "tiny").write_text("Only first ten examples were observable")
        tiny = self.cli(
            "evidence",
            "learn",
            self.project,
            "--source",
            "tiny",
            "--scope",
            "fixed study",
            "--before",
            "long-term gain",
            "--after",
            "await a longer study",
            "--reason",
            "undertrained",
        ).split()[0]
        with self.assertRaisesRegex(ValueError, "unresolved"):
            regress(tiny)
        regress(self.note("long"))
        self.assertNotIn("evolution", self.step())
        trial = self.propose("meta", "--auto")
        self.assertEqual(trial["kind"], "meta")
        self.assertEqual(
            trial["policy"]["credit"][trial["signal"]][trial["control"]], -1
        )
        (self.project / "long").write_text("Superseded")
        status = self.run_action("status")
        self.assertTrue(status["followups"][0]["recheck"])
        self.assertTrue(status["recheck"])
        with self.assertRaises(ValueError):
            self.run_action("open", "meta", "--holdouts", self.vault)

    def test_rehearsal_never_changes_real_step(self):
        self.init(False)
        self.matchup("sample")
        self.assertEqual(self.run_action("status")["researcher_generation"], 1)
        self.assertEqual(self.base, self.step())
        self.assertEqual(self.run_action("status")["source_type"], "fixture")

    def test_preflight_checks_the_entire_batch_before_reveal(self):
        self.init()
        self.propose("first")
        self.run_action("open", "first", "--holdouts", self.vault)
        tasks = self.e / "trials/first"
        for brief in tasks.glob("*/*/brief.md"):
            shutil.copyfile(brief, brief.with_name("sent.md"))
            brief.with_name("answer.md").write_text("A proposed operation")
        (tasks / "b/review.md").write_text("Keep this file")
        with self.assertRaisesRegex(ValueError, "Preserving"):
            self.run_action("blind", "first")
        self.assertFalse((tasks / "a/key.json").exists())
        self.assertFalse((tasks / "a/review.md").exists())

    def test_heldout_reuse_and_mutation(self):
        repeat = self.vault / "1/a.md"
        prev = repeat.read_text()
        for text in (
            "   Withheld   0 a    ",
            "# Research question\r\n\r\nWithheld 0 a",
        ):
            repeat.write_text(text)
            with self.assertRaisesRegex(ValueError, "repeats"):
                self.init()
        repeat.write_text(prev)
        self.init()
        with self.assertRaisesRegex(ValueError, "resolved trials"):
            self.propose("cold", "--meta")
        self.propose("first")
        for f in self.e.rglob("*"):
            if f.is_file():
                self.assertNotIn("Withheld", f.read_text())
        (self.vault / "0/a.md").write_text("An easier problem")
        with self.assertRaisesRegex(ValueError, "commitment"):
            self.run_action("open", "first", "--holdouts", self.vault)
        self.run_action("abandon", "first", "--reason", "Source changed")
        self.assertEqual(self.run_action("status")["remaining"], 5)
        self.matchup("second")
        with self.assertRaisesRegex(ValueError, "pending"):
            self.run_action("decide", "second")

    def test_holdout_cannot_be_a_wiki_source(self):
        (self.vault / "3/a.md").write_text("Private development evidence   note\n")
        self.init()
        with self.assertRaisesRegex(ValueError, "holdout"):
            self.propose("leak")
        self.assertEqual(self.run_action("status")["remaining"], 6)

    def test_proof_and_skill_changes_block_reuse_but_allow_rollback(self):
        self.init()
        self.matchup("base")
        card = self.e / "versions/base/candidate/SKILL.md"
        body = card.read_bytes()
        card.write_text("Turn a tie into a win")
        with self.assertRaisesRegex(ValueError, "skill changed"):
            self.step()
        card.write_bytes(body)
        ballot = self.e / "trials/base/a/assessment.json"
        ballot.write_text(ballot.read_text() + " ")
        self.assertIsNotNone(self.run_action("status")["recheck"])
        with self.assertRaisesRegex(ValueError, "Evaluation changed"):
            self.step()
        self.run_action("rollback", "--reason", "Invalid review")
        self.assertEqual(self.step(), self.base)

    def test_recheck_losing_trials_before_meta_and_in_descendants(self):
        self.init()
        self.matchup("weak", win=False)
        self.matchup("update", "--meta")
        (self.e / "trials/weak/a/key.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.propose("unverified")
        self.run_action("rollback", "--reason", "stale evidence")
        with self.assertRaises(ValueError):
            self.propose("retry", "--meta")
        self.matchup("fresh", win=False)
        self.assertEqual(self.propose("meta", "--meta")["policy"]["used"], ["fresh"])

    def test_changed_lesson_and_tampered_journal(self):
        self.init()
        self.propose("branch")
        (self.project / "note").write_text("Correction")
        with self.assertRaises(ValueError):
            self.run_action("open", "branch", "--holdouts", self.vault)
        log = self.e / "events/000000.json"
        log.write_text(log.read_text().replace("manual fixture", "changed"))
        with self.assertRaisesRegex(ValueError, "journal"):
            self.run_action("status")

    def test_no_win_by_style_or_weak_prediction(self):
        row = dict(
            distinct_mechanisms=2,
            outcomes=dict(
                importance="b", originality="tie", prediction="tie", feasibility="b"
            ),
        )

        def passes():
            return judge({"a": row, "b": row}, "b", "a")["retain"]

        self.assertFalse(passes())
        row["outcomes"].update(originality="b", feasibility="a")
        self.assertFalse(passes())
        row["outcomes"]["feasibility"] = "none"
        self.assertFalse(passes())
        row["outcomes"]["feasibility"] = "tie"
        self.assertTrue(passes())
        row["distinct_mechanisms"] = None
        self.assertFalse(passes())
