"""Synthetic design controls for the fixed pilot evaluator."""

from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from forge_field_eval import freeze_cases, score_cases
from forge_team_identity import digest


class FieldEvalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.batch = []
        for name in "ab":
            (self.root / name).mkdir()
            self.batch.append(
                dict(id=name, project=name, plan=f"{name}/run.json", baseline="pass")
            )
            usage = dict(source="target.json", role="evaluation", arms=["arm"])
            self.save(f"{name}/run.json", dict(feasibility="check.json", usage=[usage]))
            self.save(
                f"{name}/check.json",
                dict(
                    source="pilot.json",
                    role="pilot",
                    timing="prospective",
                    independent=True,
                    checks=[dict(kind="coverage", field="ok", stat="rate", ge=1)],
                ),
            )
            for kind in ("pilot", "target"):
                self.save(
                    f"{name}/{kind}.json",
                    [
                        dict(
                            dataset="toy",
                            sample_id=f"{name}-{kind}-{i}",
                            ok=int(name == "b"),
                        )
                        for i in range(10)
                    ],
                )
        self.save("cases.json", dict(cases=self.batch))

    def save(self, path, data):
        (self.root / path).write_text(json.dumps(data))

    def load(self, path):
        return json.loads((self.root / path).read_text())

    def freeze(self, kind="coverage", **kwargs):
        return freeze_cases(self.root, Path("cases.json"), kind, **kwargs)

    def test_reproducible_frozen_bytes_and_paired_diagnostic_gain(self):
        frozen = self.freeze()
        self.assertTrue(frozen["prospective"])
        self.assertEqual(json.loads(json.dumps(frozen)), self.freeze())
        self.assertEqual(len(frozen["sample_keys"]), 40)
        self.assertNotIn("a-pilot-1", json.dumps(frozen))
        self.assertEqual(
            frozen["digests"],
            {
                p.relative_to(self.root).as_posix(): sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*.json")
            },
        )
        score = score_cases(frozen, {"a": "defect", "b": "viable"})
        self.assertTrue(score["passed"])
        self.assertEqual(score["baseline"]["misses"], 1)
        self.assertEqual(score["candidate"]["misses"], 0)
        self.assertEqual(score["candidate"]["tn"], 1)
        self.assertEqual(score["candidate"]["fp"], 0)
        self.save("a/pilot.json", [dict(r, ok=1) for r in self.load("a/pilot.json")])
        changed = self.freeze()
        self.assertNotEqual(changed["digests"], frozen["digests"])
        self.assertFalse(score_cases(changed, {"a": "defect", "b": "viable"})["passed"])

    def test_rule_is_additive_and_unrelated_failures_are_ignored(self):
        for kind in ("control", "balance", "positive_control"):
            for name in "ab":
                spec = self.load(f"{name}/check.json")
                spec["checks"] = [
                    spec["checks"][0],
                    dict(kind=kind, field="ok", stat="rate", le=0.5),
                ]
                self.save(f"{name}/check.json", spec)
            a, b = self.freeze(kind)["cases"]
            self.assertEqual((a["candidate"], b["candidate"]), ("pass", "flag"))
        self.batch[0]["baseline"] = "uncertain"
        self.batch[1]["baseline"] = "flag"
        self.save("cases.json", dict(cases=self.batch))
        self.assertEqual(
            [c["candidate"] for c in self.freeze()["cases"]], ["flag", "flag"]
        )
        self.assertEqual(self.freeze(kind)["cases"][0]["candidate"], "uncertain")

    def test_missing_uncertain_and_undeclared_are_distinct(self):
        absent = self.freeze("balance")
        self.assertFalse(absent["prospective"])
        self.assertEqual(absent["cases"][0]["candidate"], "uncertain")
        spec = self.load("b/check.json")
        spec["checks"][0]["ge"] = 10
        spec["checks"].append(dict(spec["checks"][0], field="absent"))
        self.save("b/check.json", spec)
        frozen = self.freeze()
        b = frozen["cases"][1]
        self.assertEqual(b["checks"], ["uncertain", "missing"])
        self.assertEqual(b["candidate"], "uncertain")
        self.assertFalse(score_cases(frozen, {"a": "defect", "b": "viable"})["passed"])
        spec["checks"].append(dict(spec["checks"][0], field="never"))
        self.save("b/check.json", spec)
        self.save("b/pilot.json", [dict(r, never=0) for r in self.load("b/pilot.json")])
        self.assertEqual(self.freeze()["cases"][1]["candidate"], "flag")

    def test_interval_variant_cannot_clear_a_missing_sibling(self):
        self.assertEqual(
            self.freeze(variant="interval")["cases"][0]["candidate"], "pass"
        )
        spec = self.load("a/check.json")
        spec["checks"].append(dict(spec["checks"][0], field="absent"))
        self.save("a/check.json", spec)
        first = self.freeze(variant="interval")["cases"][0]
        self.assertEqual(first["checks"], ["fail", "missing"])
        self.assertEqual(first["candidate"], "uncertain")

    def test_replay_allows_historical_development_overlap_only(self):
        self.save("a/pilot.json", self.load("a/target.json"))
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.freeze()
        spec = self.load("a/check.json")
        spec.update(timing="retrospective", independent=False)
        self.save("a/check.json", spec)
        frozen = self.freeze()
        self.assertFalse(frozen["prospective"])
        self.assertEqual(frozen["cases"][0]["overlap_n"], 10)
        self.assertEqual(frozen["cases"][0]["candidate"], "flag")
        plan = self.load("a/run.json")
        plan["usage"][0]["role"] = "confirmation"
        self.save("a/run.json", plan)
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.freeze()

    def test_prospective_needs_independence_usage_and_valid_provenance(self):
        spec = self.load("a/check.json")
        self.save("a/check.json", dict(spec, independent=False))
        self.assertFalse(self.freeze()["prospective"])
        self.save("a/check.json", spec)
        self.save("a/run.json", dict(feasibility="check.json"))
        self.assertFalse(self.freeze()["prospective"])
        self.save(
            "a/pilot.json", dict(role="confirmation", samples=self.load("a/pilot.json"))
        )
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.freeze()

    def test_aliases_revision_and_overlap_across_roles(self):
        rules = dict(sample_rules={"toy": ("train", "v1")})
        target = self.load("a/target.json")
        other = dict(target[0], dataset_split="train", revision="v1")
        self.save("b/pilot.json", [other])
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.freeze(**rules)
        self.save("b/pilot.json", [dict(other, revision="v2")])
        frozen = self.freeze(**rules)
        for split in ("", "train"):
            short = ["toy", split, "a-target-0"]
            for suffix in ([], ["v1"], ["v2"]):
                self.assertIn(digest(short + suffix), frozen["sample_keys"])
            self.assertIn(digest(short), frozen["legacy_keys"])
        self.assertEqual(frozen["sample_keys"], sorted(set(frozen["sample_keys"])))

    def test_usage_slices_only_with_all_selected_roles(self):
        self.save("b/target.json", self.load("a/target.json"))
        for name, span in (("a", [0, 5]), ("b", [5, 10])):
            plan = self.load(f"{name}/run.json")
            plan["usage"][0]["slice"] = span
            self.save(f"{name}/run.json", plan)
        self.assertEqual(len(self.freeze()["sample_keys"]), 30)
        plan["usage"].append(dict(plan["usage"][0], role="training", slice=[4, 5]))
        self.save("b/run.json", plan)
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.freeze()

    def test_no_labels_duplicate_ids_unsafe_paths_or_ambiguous_json(self):
        with self.assertRaises(ValueError):
            self.freeze("custom")
        (self.root / "linked").symlink_to(self.root / "a")
        a, b = self.batch
        for bad in (
            dict(cases=[]),
            dict(cases=[a], outcomes={}),
            dict(cases=[dict(a, outcome="viable")]),
            dict(cases=[dict(a, candidate="flag")]),
            dict(cases=[a, dict(b, id="a")]),
            dict(cases=[dict(a, baseline="unknown")]),
            dict(cases=[dict(a, project="../escape")]),
            dict(cases=[dict(a, plan="linked/run.json")]),
            dict(cases=[dict(a, plan=str(self.root / "a/run.json"))]),
        ):
            self.save("cases.json", bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.freeze()
        self.save("cases.json", dict(cases=self.batch))
        (self.root / "a/target.json").write_text(
            '[{"dataset":"toy","sample_id":0,"sample_id":1}]'
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.freeze()

    def test_require_exact_labels_both_controls_and_no_unresolved_outcomes(self):
        frozen = self.freeze()
        for labels in (
            None,
            {},
            dict(a="defect"),
            dict(a="defect", b=True),
            dict(a="defect", b="viable", c="uncertain"),
        ):
            with self.assertRaises(ValueError):
                score_cases(frozen, labels)
        for label in ("defect", "viable"):
            self.assertFalse(score_cases(frozen, dict(a=label, b=label))["passed"])
        frozen["cases"].append(dict(id="c", baseline="pass", candidate="pass"))
        self.assertFalse(
            score_cases(frozen, dict(a="defect", b="viable", c="uncertain"))["passed"]
        )

    def test_gain_cannot_hide_false_alarms_or_abstentions(self):
        frozen = self.freeze()
        labels = dict(a="defect", b="viable", c="viable", d="viable")
        frozen["cases"].extend(
            dict(id=k, baseline="pass", candidate="pass") for k in "cd"
        )
        c, d = frozen["cases"][2:]
        for decision in ("flag", "uncertain"):
            c.update(candidate=decision)
            self.assertFalse(score_cases(frozen, labels)["passed"])
        c.update(baseline="uncertain")
        self.assertTrue(score_cases(frozen, labels)["passed"])
        d.update(baseline="uncertain", candidate="uncertain")
        self.assertFalse(score_cases(frozen, labels)["passed"])
        labels["d"] = "defect"
        score = score_cases(frozen, labels)
        self.assertEqual(score["candidate"]["misses"], 1)
        self.assertEqual(score["candidate"]["abstentions"], 2)
        self.assertFalse(score["passed"])
