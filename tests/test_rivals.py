"""Offline rival predictions, exact designs and numerical counterexamples."""

import argparse
from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge_rivals as rivals


class MatrixTests(unittest.TestCase):
    def test_counterexamples_are_shared_admissible_outcomes(self):
        spec = dict(
            predictions={
                "a": {"old": ["x", "y"], "new": "x"},
                "b": {"old": ["y", "z"], "new": "z"},
            },
            observations={"old": ["x", "z"]},
        )
        self.assertEqual(rivals.analyze(spec)["counterexamples"], [])
        spec["observations"]["old"] = ["x", "y"]
        (example,) = rivals.analyze(spec)["counterexamples"]
        self.assertEqual(example["shared_outcome"], "y")
        self.assertEqual(example["contrasting_outcomes"], {"a": "x", "b": "z"})
        self.assertEqual(example["role"], "logical_example_only")

    def test_distinguish_unknown_overlap_and_ambiguous_observations(self):
        spec = {
            "predictions": {
                "candidate": {"a": "up", "b": ["up", "flat"], "c": "down", "d": "up"},
                "simple": {"a": "up", "b": "flat", "d": "down"},
                "other": {"a": "flat", "d": "flat"},
            },
            "observations": {"a": "up", "c": "down", "d": ["up", "down"]},
        }
        before = json.dumps(spec)
        result = rivals.analyze(spec)
        self.assertEqual(before, json.dumps(spec))
        self.assertEqual(result["status"], "insufficient")
        self.assertIsNone(result["minimum_controls"])
        self.assertEqual(result["compatible"], ["candidate", "simple"])
        self.assertEqual(result["contradictions"], {"other": ["a", "d"]})
        self.assertEqual(result["missing_predictions"]["simple"], ["c"])
        self.assertEqual(result["unresolved_pairs"], [["candidate", "simple"]])
        pair = result["pairs"][0]
        self.assertEqual(pair["same"], ["a"])
        self.assertEqual(pair["overlap"], ["b"])
        self.assertEqual(pair["unknown"], ["c"])
        self.assertEqual(pair["inconclusive"], ["d"])

    def test_missing_cell_does_not_rule_out_a_rival(self):
        spec = {"predictions": {"a": {"x": "up"}, "b": {"x": None}, "c": {}}}
        self.assertEqual(rivals.analyze(spec)["status"], "insufficient")
        spec["observations"] = {"x": "down"}
        result = rivals.analyze(spec)
        self.assertEqual(result["compatible"], ["b", "c"])
        self.assertEqual(result["missing_predictions"], {"b": ["x"], "c": ["x"]})
        self.assertEqual(result["unresolved_pairs"], [["b", "c"]])

    def test_contradictions_are_scoped_to_supplied_predictions(self):
        rows = {"a": {"x": "up"}, "b": {"x": ["down", "flat"]}}
        spec = {"predictions": rows, "observations": {"x": "flat"}}
        single = rivals.analyze(spec)
        self.assertEqual(single["status"], "single_compatible")
        self.assertEqual(single["minimum_controls"], [])
        self.assertEqual(single["compatible"], ["b"])
        focal = rivals.analyze(dict(spec, focal="a"))
        self.assertEqual(focal["status"], "focal_contradicted")
        self.assertIsNone(focal["minimum_controls"])
        spec["observations"]["x"] = "oscillation"
        inconsistent = rivals.analyze(spec)
        self.assertEqual(inconsistent["status"], "inconsistent")
        self.assertEqual(inconsistent["compatible"], [])
        self.assertIsNone(inconsistent["minimum_controls"])

    def test_exact_focal_design_can_beat_largest_first(self):
        # Choosing A first would require both B and C afterwards.
        effects = {"A": {0, 1, 2, 3}, "B": {0, 1, 4}, "C": {2, 3, 5}}
        rows = {"focal": {name: "flat" for name in effects}}
        for index in range(6):
            rows[str(index)] = {
                name: "up" if index in group else "flat"
                for name, group in effects.items()
            }
        spec = {"predictions": rows, "observations": {"A": None}}
        result = rivals.analyze(dict(spec, focal="focal"))
        self.assertEqual(result["status"], "needs_control")
        self.assertEqual(result["minimum_controls"], ["B", "C"])
        self.assertEqual(result["selected_predictions"]["B"]["4"], ["up"])
        self.assertEqual(len(result["pairs"]), 6)
        all_pairs = rivals.analyze(spec)
        self.assertEqual(all_pairs["status"], "insufficient")
        self.assertIsNone(all_pairs["minimum_controls"])
        self.assertEqual(all_pairs["unresolved_pairs"], [["0", "1"], ["2", "3"]])

    def test_minimum_matches_exhaustive_projection_with_ties(self):
        controls = "abc"
        # Enumerate every 3-by-3 binary prediction matrix, including tied rows.
        for bits in product("01", repeat=9):
            rows = [bits[i : i + 3] for i in range(0, 9, 3)]
            expected = None
            for size in range(1, 4):
                for columns in combinations(range(3), size):
                    if len({tuple(row[c] for c in columns) for row in rows}) == 3:
                        expected = [controls[c] for c in columns]
                        break
                if expected:
                    break
            spec = {
                "predictions": {
                    str(i): dict(zip(controls, row)) for i, row in enumerate(rows)
                }
            }
            self.assertEqual(rivals.analyze(spec)["minimum_controls"], expected, rows)

    def test_search_cutoff_does_not_issue_an_unverified_minimum(self):
        spec = {"predictions": {"a": {"x": "up"}, "b": {"x": "down"}}}
        with patch.object(rivals, "MAX_BRANCHES", 0):
            result = rivals.analyze(spec)
        self.assertEqual(result["status"], "search_limit")
        self.assertIsNone(result["minimum_controls"])
        self.assertEqual(result["unresolved_pairs"], [])
        self.assertEqual(result["pairs"][0]["controls"], ["x"])

    def test_invalid_matrices_are_rejected(self):
        good = {"a": {"x": "up"}, "b": {"x": "down"}}
        invalid = [
            None,
            [],
            {"predictions": {"a": {}}},
            {"predictions": {str(i): {} for i in range(33)}},
            {"predictions": {"a": {str(i): "x" for i in range(129)}, "b": {}}},
            {"predictions": good, "observed": {}},
            {"predictions": good, "observations": {"typo": "up"}},
            {"predictions": good, "focal": "missing"},
            {"predictions": good, "synthetic": 1},
            {"predictions": {"a": {}, "b": []}},
            {"predictions": {"a": {}, " b": {}}},
            {"predictions": {"a": {"x" * 257: "up"}, "b": {}}},
        ]
        for value in ("", "up\nnow", "up ", 0, True, [], ["up", "up"], [None], {}):
            invalid.append({"predictions": {"a": {"x": value}, "b": {}}})
            invalid.append({"predictions": good, "observations": {"x": value}})
        for spec in invalid:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                rivals.analyze(spec)


class CounterexampleTests(unittest.TestCase):
    def test_numeric_witnesses(self):
        values = {row["id"]: row["values"] for row in rivals.counterexamples()}
        linear = values["shared_linear_response"]
        self.assertEqual(linear["scores"], [[16, 5], [15, 4]])
        self.assertEqual(linear["donor_gaps"], [11, 11])
        self.assertEqual(linear["paired_difference"], 0)
        shortcut = values["majority_shortcut"]
        self.assertEqual(shortcut["stable_pairs"], shortcut["entities"])
        self.assertEqual(shortcut["color_hits"] / shortcut["trials"], 2 / 3)
        self.assertEqual(
            shortcut["best_entity_hits"] / shortcut["trials"], 1 / shortcut["entities"]
        )
        readout = values["equal_readout"]
        self.assertEqual(readout["outputs"], [4, 4])
        self.assertEqual(readout["slopes"], [-4, 4])

    def test_naive_observation_keeps_both_rows_then_control_conflicts_with_claim(self):
        examples = rivals.counterexamples()
        for item in examples:
            self.assertIs(item["synthetic"], True)
            spec = item["spec"]
            before = rivals.analyze(spec)
            self.assertIs(before["synthetic"], True)
            self.assertEqual(before["compatible"], ["claim", "simple"])
            self.assertEqual(before["minimum_controls"], list(item["measured_control"]))
            spec["observations"].update(item["measured_control"])
            after = rivals.analyze(spec)
            self.assertEqual(after["status"], "focal_contradicted")
            self.assertEqual(after["compatible"], ["simple"])
        self.assertNotEqual(examples, rivals.counterexamples())


class CommandTests(unittest.TestCase):
    @staticmethod
    def run_command(*argv, data=""):
        parser = argparse.ArgumentParser()
        rivals.register(parser.add_subparsers(required=True))
        args = parser.parse_args(["rivals", *argv])
        with patch("sys.stdin", StringIO(data)), redirect_stdout(StringIO()) as output:
            args.handler(args)
        return output.getvalue()

    def test_text_and_json_from_standard_input(self):
        spec = {"predictions": {"机制": {"配对": "增"}, "simple": {"配对": "平"}}}
        data = json.dumps(spec, ensure_ascii=False)
        self.assertIn(
            "Minimum controls · 配对", self.run_command("check", "-", data=data)
        )
        report = json.loads(self.run_command("check", "-", "--json", data=data))
        self.assertEqual(report, rivals.analyze(spec))
        self.assertIn("Synthetic counterexamples", self.run_command("examples"))
        self.assertEqual(
            json.loads(self.run_command("examples", "--json")), rivals.counterexamples()
        )

    def test_fail_closed_on_duplicate_keys_or_size_limit(self):
        duplicate = '{"predictions":{"a":{"k":"up","k":"down"},"b":{}}}'
        with self.assertRaisesRegex(ValueError, "Duplicate key"):
            self.run_command("check", "-", data=duplicate)
        with (
            patch.object(rivals, "MAX_INPUT", 3),
            self.assertRaisesRegex(ValueError, "MiB"),
        ):
            self.run_command("check", "-", data="{}  ")

    def test_forge_entrypoint_reads_only_the_named_matrix(self):
        script = Path(__file__).resolve().parents[1] / "forge.py"
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "matrix.json"
            spec = rivals.counterexamples()[0]["spec"]
            original = json.dumps(spec)
            source.write_text(original, encoding="utf-8")
            self.assertEqual(rivals.load_spec(source), spec)
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(script),
                    "rivals",
                    "check",
                    source.name,
                    "--json",
                ],
                check=True,
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(json.loads(result.stdout), rivals.analyze(spec))
            self.assertEqual(source.read_text(encoding="utf-8"), original)
            self.assertEqual(list(Path(root).iterdir()), [source])
