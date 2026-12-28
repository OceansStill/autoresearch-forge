"""Offline policy selection checks with known synthetic outcomes."""

import json
import unittest

from evals.amlb import convert
from forge_comparison import AXES
from forge_evolution import BASE_POLICY
from forge_mutation import synthesize
from forge_policy import adapt, next_edit, replicated
from forge_replay import _ranks, replay


def observations(n=25):
    return [
        dict(
            family=str(i),
            task=f"{i}-{label}",
            context=label,
            scores={name: int(name == label) for name in "ABC"},
        )
        for i in range(n)
        for label in "ABC"
    ]


def result(rows):
    return replay(json.dumps(rows).encode())


class ReplayTests(unittest.TestCase):
    def test_targeted_edits_follow_lost_criteria_without_copying_answers(self):
        diagnosis = dict(signal="narrow-search")
        trial = dict(
            name="one",
            kind="researcher",
            diagnosis=diagnosis,
            candidate=dict(operator="transfer-structure"),
        )
        skills = set()
        for axis in AXES:
            score = dict(
                unresolved=[],
                retain=False,
                reverse=False,
                creative_votes=[0, 0],
                balance={a: -int(a == axis) for a in AXES},
            )
            policy = adapt(BASE_POLICY, [(trial, score)], "narrow-search")
            repair = policy["repair"]["narrow-search"]
            self.assertEqual(repair["axis"], axis)
            for style in ("derive", "invert"):
                obj = synthesize(
                    "recode-state",
                    diagnosis,
                    "Private content",
                    2,
                    dict(axis=axis, style=style),
                )
                self.assertNotIn("Private", obj["skill"])
                self.assertLess(len(obj["skill"].split()), 200)
                skills.add(obj["skill"])
        self.assertEqual(len(skills), 8)

    def test_select_only_on_disjoint_episodes(self):
        rows = observations()
        report = result(rows)
        self.assertEqual(report["recipe"], ["context"])
        self.assertEqual(report["rounds"][1]["incumbent"], ["context"])
        self.assertEqual(report["final"]["wins"], 5)
        self.assertEqual(
            report["final"]["new"]["by_context"], dict(A="A", B="B", C="C")
        )
        partitions = [list(report["final"]["paired_ranks"])]
        for generation in report["rounds"]:
            for panel in generation["panels"]:
                partitions.extend((panel["fit"], list(panel["paired_ranks"])))
        self.assertCountEqual(
            [k for part in partitions for k in part], [str(i) for i in range(25)]
        )
        for row in rows:
            if row["family"] in partitions[0]:
                row["scores"] = dict(A=1, B=0, C=0)
        modified = result(rows)
        self.assertEqual(modified["rounds"], report["rounds"])
        self.assertEqual(modified["final"]["new"], report["final"]["new"])
        self.assertEqual(modified["final"]["losses"], 5)
        self.assertFalse(modified["final"]["retain"])

    def test_shared_acceptance_and_edits_are_outcome_sensitive(self):
        win = dict(retain=True, reverse=False, unresolved=[])
        self.assertTrue(replicated(win, win)["retain"])
        self.assertFalse(replicated(win, dict(win, unresolved=["unsure"]))["retain"])
        self.assertFalse(replicated(win, dict(win, retain=False))["retain"])
        opts = ["floor", "firsts"]
        for winner in opts:
            self.assertEqual(next_edit(opts, [(winner, 0.4)]), winner)
        self.assertEqual(next_edit(opts, [("floor", -1)]), "firsts")

    def test_worse_first_choice_changes_the_second_challenger(self):
        # A wins by mean rank. B finishes first more often on the fit tasks
        # and is the only winner on the spent test groups.
        rows = observations(50)
        panels = result(rows)["rounds"][0]["panels"]
        for p in panels:
            for row in rows:
                if row["family"] in p["fit"]:
                    n = p["fit"].index(row["family"])
                    row["scores"] = (
                        dict(A=2, B=3, C=0) if n < 3 else dict(A=2, B=0, C=1)
                    )
                elif row["family"] in p["paired_ranks"]:
                    row["scores"] = dict(A=1, B=3, C=0)
        report = result(rows)
        self.assertEqual(report["rounds"][1]["challenger"], ["firsts"])
        self.assertFalse(report["rounds"][0]["retain"])

    def test_ties_and_failures_have_no_unearned_credit(self):
        self.assertEqual(_ranks(dict(A=3, B=3, C=None)), dict(A=0.75, B=0.75, C=0))
        rows = observations()
        for row in rows:
            row["scores"] = dict(A=1, B=1, C=1)
        self.assertEqual(result(rows)["recipe"], [])
        self.assertEqual(result(rows)["final"]["ties"], 5)

    def test_repeats_do_not_multiply_support(self):
        rows = observations()
        report = result(rows)
        self.assertEqual(result(rows + [rows[0]] * 100)["rounds"], report["rounds"])
        self.assertEqual(result(rows[::-1])["final"], report["final"])
        with self.assertRaisesRegex(ValueError, "20 task families"):
            result(observations(1) * 100)

    def test_invalid_inputs_fail_closed(self):
        rows = observations()
        for scores in (
            {"A": True, "B": 1},
            {"A": float("nan"), "B": 2},
            {"A": None, "B": None},
            {"A": 1, "X": 2},
            {"A": 1},
        ):
            with self.assertRaises(ValueError):
                result(rows + [dict(rows[0], scores=scores)])
        for change in (dict(family="new"), dict(context="new"), dict(posthoc=1)):
            with self.assertRaises(ValueError):
                result(rows + [dict(rows[0], **change)])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            replay(b'[{"A": 0, "A": 1}]')
        with self.assertRaisesRegex(ValueError, "pinned"):
            convert(b"different archive")
