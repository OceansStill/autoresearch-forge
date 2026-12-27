"""Offline coverage and routing checks for the Forge skill registry."""

from collections import Counter
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import forge_registry

ROOT = Path(__file__).resolve().parents[1]
MARKET = Path(os.environ.get("FORGE_MARKETPLACE", ROOT / "build/marketplace")).resolve()
PINS = json.loads((ROOT / "sources.lock.json").read_text())
EVO = "evoscientist:evoscientist"
V3 = "agentic-scientist-v3"


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = forge_registry.build_registry(MARKET, PINS)

    def test_complete_index(self):
        self.assertEqual(len(self.skills), 228)
        self.assertEqual(
            Counter(row["kind"] for row in self.skills.values()),
            {"codex": 195, "launcher": 2, "evo-native": 18, "v3-native": 13},
        )
        self.assertEqual(
            {key for key, row in self.skills.items() if row["kind"] == "launcher"},
            {EVO, f"{V3}:{V3}"},
        )
        tags = set()
        for key, row in self.skills.items():
            self.assertEqual(row["id"], key)
            self.assertTrue(row["description"].strip())
            self.assertTrue(row["capabilities"])
            tags.update(row["capabilities"])
            target = self.skills[row["entrypoint"]]
            self.assertIn(target["kind"], ("codex", "launcher"))
            self.assertEqual(row["provider"], target["id"].split(":")[0])
        self.assertEqual(tags, set(forge_registry.CAPABILITIES))

    def test_exact_codex_coverage(self):
        sources = {
            "forge-atlas": "forge",
            "aris": "aris",
            "orchestra-ai-research": "orchestra",
            "researchstudio-idea": "researchstudio",
            V3: "agsci",
        }
        docs = {
            p.relative_to(MARKET).as_posix()
            for p in MARKET.glob("plugins/*/skills/*/SKILL.md")
        }
        for key, row in self.skills.items():
            if row["kind"] not in {"codex", "launcher"}:
                continue
            plugin, name = key.split(":")
            expected_source = "forge" if row["kind"] == "launcher" else sources[plugin]
            self.assertEqual(row["source"], expected_source)
            self.assertEqual(row["path"], f"plugins/{plugin}/skills/{name}/SKILL.md")
            self.assertEqual(row["entrypoint"], key)
            docs.remove(row["path"])
        self.assertFalse(docs)

    def test_native_inventory_and_runtime_boundaries(self):
        # Snapshot of SKILL.md paths at the commits in sources.lock.json.
        catalog = {
            "evoscientist": ("EvoScientist/skills", "find-skills skill-creator"),
            "evoskills": (
                "skills",
                "academic-slides evo-memory evomath-tao experiment-craft "
                "experiment-iterative-coder experiment-pipeline nano-banana "
                "paper-figures paper-graph paper-navigator paper-planning paper-rebuttal "
                "paper-review paper-writing research-ideation research-survey",
            ),
            "agsci": (
                "src/agents/skills",
                "create-idea draft-task edit-program evaluate-program generate-concept-figure "
                "memory-log retrieve-references review-paper scientific-evidence validate-paper "
                "verify-rubrics write-paper write-paper-standalone",
            ),
        }
        for source, (root, slugs) in catalog.items():
            is_v3 = source == "agsci"
            for name in slugs.split():
                key = f"{V3 if is_v3 else source}:{name}"
                row = self.skills[key]
                self.assertEqual(row["path"], f"{root}/{name}/SKILL.md")
                self.assertEqual(row["source"], source)
                self.assertEqual(row["kind"], "v3-native" if is_v3 else "evo-native")
                self.assertEqual(
                    row["entrypoint"], f"{V3}:run-campaign" if is_v3 else EVO
                )

    def test_cross_provider_tags_and_name_collisions(self):
        for key in ("aris:novelty-check", "researchstudio-idea:scoop-check"):
            self.assertIn("novelty", self.skills[key]["capabilities"])
        for key in ("aris:proof-checker", "evoskills:evomath-tao"):
            self.assertIn("theory", self.skills[key]["capabilities"])
            self.assertIn("validation", self.skills[key]["capabilities"])
        self.assertEqual(self.skills["aris:paper-writing"]["kind"], "codex")
        self.assertEqual(self.skills["evoskills:paper-writing"]["kind"], "evo-native")

    def test_pin_drift_rejected(self):
        pins = {**PINS, "evoskills": {**PINS["evoskills"], "commit": "0" * 40}}
        with self.assertRaisesRegex(ValueError, "changed pin: evoskills"):
            forge_registry.build_registry(MARKET, pins)

    def test_invalid_metadata_rejected(self):
        original = forge_registry.CATALOG.read_text(encoding="utf-8")
        invalid = {
            "Duplicate skill": original + original.splitlines()[1] + "\n",
            "Invalid skill ID": original.replace(
                "aris:proof-writer", "aris:../proof-writer"
            ),
            "Invalid capabilities": original.replace("theory", "unrecognized", 1),
            "Uncatalogued Codex": "".join(
                line
                for line in original.splitlines(keepends=True)
                if not line.startswith("aris:research-wiki\t")
            ),
        }
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "bad.tsv"
            with patch.object(forge_registry, "CATALOG", catalog):
                for error, content in invalid.items():
                    catalog.write_text(content, encoding="utf-8")
                    with (
                        self.subTest(error=error),
                        self.assertRaisesRegex(ValueError, error),
                    ):
                        forge_registry.build_registry(MARKET, PINS)
