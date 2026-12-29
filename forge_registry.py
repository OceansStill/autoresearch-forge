"""Build the offline skill index from reviewed metadata and staged Codex skills."""

import csv
from pathlib import Path
import re
from typing import NamedTuple


VERSION = "3.12.0"
CATALOG = Path(__file__).resolve().parent / "catalog/skills.tsv"
CAPABILITIES = (
    "discovery",
    "ideation",
    "theory",
    "novelty",
    "design",
    "execution",
    "validation",
    "memory",
    "writing",
    "engineering",
)
EVO = "evoscientist"
V3 = "agentic-scientist-v3"
LAUNCHERS = {f"{EVO}:{EVO}", f"{V3}:{V3}"}
SOURCES = {
    "forge-atlas": "forge",
    "aris": "aris",
    "orchestra-ai-research": "orchestra",
    "researchstudio-idea": "researchstudio",
    V3: "agsci",
    EVO: EVO,
    "evoskills": "evoskills",
}


class NativeSkills(NamedTuple):
    commit: str
    root: str
    count: int
    kind: str
    entrypoint: str


# Runtime skill documents stay in their upstream repositories. On a pin change,
# compare the catalog against git ls-tree -r --name-only <commit> under each root.
NATIVE = {
    "evoskills": NativeSkills(
        "3b675e74ec224737fbdb7567bcd3f916418cc805",
        "skills",
        16,
        "evo-native",
        f"{EVO}:{EVO}",
    ),
    EVO: NativeSkills(
        "44229a91b1ee090cca0921491b074620050f9607",
        "EvoScientist/skills",
        2,
        "evo-native",
        f"{EVO}:{EVO}",
    ),
    "agsci": NativeSkills(
        "1ea57cf8aa1780ecd21660391e8c3429b308d50c",
        "src/agents/skills",
        13,
        "v3-native",
        f"{V3}:run-campaign",
    ),
}


def _catalog():
    with CATALOG.open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file, delimiter="\t")
        if next(rows, None) != ["id", "kind", "capabilities", "description"]:
            raise ValueError(f"Unexpected catalog header in {CATALOG}")
        for identifier, kind, labels, description in rows:
            if not re.fullmatch(r"[a-z0-9-]+:[a-z0-9-]+", identifier):
                raise ValueError(f"Invalid skill ID: {identifier}")
            tags = labels.split(",")
            if set(tags).difference(CAPABILITIES) or len(set(tags)) != len(tags):
                raise ValueError(f"Invalid capabilities for {identifier}: {labels}")
            if not description.strip():
                raise ValueError(f"Missing description for {identifier}")
            yield identifier, kind, tags, description


def build_registry(market: Path, pins: dict) -> dict:
    """Index Codex documents and route runtime skills through their host plugins."""
    for source, native in NATIVE.items():
        if pins.get(source, {}).get("commit") != native.commit:
            raise ValueError(f"Review native skill catalog for changed pin: {source}")

    direct = {
        f"{doc.parents[2].name}:{doc.parent.name}": doc.relative_to(market).as_posix()
        for doc in market.glob("plugins/*/skills/*/SKILL.md")
        if doc.is_file()
    }
    registry = {}
    native_counts = dict.fromkeys(NATIVE, 0)
    for identifier, kind, tags, description in _catalog():
        if identifier in registry:
            raise ValueError(f"Duplicate skill: {identifier}")
        namespace, slug = identifier.split(":")
        source = SOURCES.get(namespace)
        if source != "forge" and source not in pins:
            raise ValueError(f"Unknown source for {identifier}")
        if identifier in direct:
            expected = "launcher" if identifier in LAUNCHERS else "codex"
            if kind != expected or namespace == "evoskills":
                raise ValueError(f"Unexpected Codex skill kind for {identifier}")
            if kind == "launcher":
                source = "forge"
            entrypoint = identifier
            path = direct.pop(identifier)
        else:
            native = NATIVE.get(source)
            if not native or kind != native.kind:
                raise ValueError(
                    f"Missing Codex skill or invalid native kind: {identifier}"
                )
            entrypoint = native.entrypoint
            path = f"{native.root}/{slug}/SKILL.md"
            native_counts[source] += 1
        registry[identifier] = {
            "id": identifier,
            "kind": kind,
            "capabilities": tags,
            "description": description,
            "provider": entrypoint.split(":")[0],
            "entrypoint": entrypoint,
            "source": source,
            "path": path,
        }
    if direct:
        raise ValueError(f"Uncatalogued Codex skills: {sorted(direct)}")
    for source, total in native_counts.items():
        if total != NATIVE[source].count:
            raise ValueError(f"Unexpected native skill count for {source}: {total}")
    for entry in registry.values():
        if registry.get(entry["entrypoint"], {}).get("kind") not in {
            "codex",
            "launcher",
        }:
            raise ValueError(f"Missing Codex entrypoint for {entry['id']}")
    return registry
