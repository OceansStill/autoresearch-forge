"""Local, blind comparison of two strategy versions on a single task."""

from hashlib import sha256
from pathlib import Path
import re
from secrets import SystemRandom

import forge_comparison as paired
from forge_arena import _put
from forge_evidence import Sources, _digest, _inside, _read


def _trial(folder, common, briefs):
    if not isinstance(common, str) or not common.strip():
        raise ValueError("Supply a nonempty shared assignment")
    if not isinstance(briefs, dict) or len(briefs) != 2:
        raise ValueError("Compare exactly two versions")
    for version, brief in briefs.items():
        if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{64}", version):
            raise ValueError("Expected a SHA-256 version ID")
        if not isinstance(brief, str) or common not in brief:
            raise ValueError("Include the shared assignment verbatim in both briefs")
        if version in common.lower():
            raise ValueError("Keep version IDs out of the shared assignment")
    return Sources(_inside(folder.absolute(), "."))


def prepare(folder: Path, common: str, briefs: dict[str, str]) -> None:
    """Give each author only the contents of their own brief."""
    root = _trial(folder, common, briefs).root
    if root.exists():
        raise ValueError("Preserving the earlier trial")
    root.mkdir(mode=0o700, parents=True)
    for version, text in briefs.items():
        target = root / version
        target.mkdir()
        _put(target / "brief.md", text)


def _file(src, name, expected=None):
    path = src.root / src.add(name, expected)
    if path.stat().st_nlink != 1:
        raise ValueError(f"Keep a separate copy of {name}")
    return path


def _submissions(folder, common, briefs, max_words):
    src = _trial(folder, common, briefs)
    if type(max_words) is not int or max_words < 1:
        raise ValueError("Expected a positive integer word limit")
    answers = {}
    for version, brief in briefs.items():
        digest = sha256(brief.encode()).hexdigest()
        _file(src, f"{version}/brief.md", digest)
        _file(src, f"{version}/sent.md", digest)
        path = _file(src, f"{version}/answer.md")
        text = path.read_bytes().decode("utf-8")
        if not 0 < len(text.split()) <= max_words:
            raise ValueError(f"Supply an answer of 1 to {max_words} words")
        if any(v in text.lower() or b.strip() in text for v, b in briefs.items()):
            raise ValueError("Keep version IDs and author briefs out of the answers")
        answers[version] = text
    return src, answers


def _packet(common, answers, mapping):
    if (
        not isinstance(mapping, dict)
        or set(mapping) != {"A", "B"}
        or any(version not in mapping.values() for version in answers)
    ):
        raise ValueError("Invalid blind label mapping")
    text = f"{paired.RUBRIC}\n\n## Shared assignment\n\n{common}\n"
    for label in "AB":
        text += f"\n## Answer {label}\n\n{answers[mapping[label]]}\n"
    return text


def preflight(folder, common, briefs, max_words):
    """Validate all submissions and destinations before revealing any answers."""
    src, answers = _submissions(folder, common, briefs, max_words)
    for name in ("review.md", "assessment.json", "key.json"):
        if _inside(src.root, name).exists():
            raise ValueError("Preserving the earlier review packet")
    return src, answers


def blind(folder: Path, common: str, briefs: dict[str, str], max_words: int) -> None:
    """Release only review.md and the blank assessment.json to the reviewer."""
    src, answers = preflight(folder, common, briefs, max_words)
    order = list(answers)
    SystemRandom().shuffle(order)
    mapping = dict(zip("AB", order))
    _put(src.root / "review.md", _packet(common, answers, mapping))
    src.add("review.md")
    key = dict(files=src.files, mapping=mapping, max_words=max_words)
    _put(src.root / "key.json", key)
    _put(src.root / "assessment.json", paired.template(src.files["review.md"]))


def result(folder: Path, common: str, briefs: dict[str, str], max_words: int) -> dict:
    """Rebuild the unsigned packet and bind the returned verdict to all proof bytes."""
    src, answers = _submissions(folder, common, briefs, max_words)
    _file(src, "review.md")
    expected = src.files.copy()
    key = _read(_file(src, "key.json"))
    if key.get("files") != expected or key.get("max_words") != max_words:
        raise ValueError("Trial materials or word limit changed after blinding")
    mapping = key.get("mapping")
    packet = _packet(common, answers, mapping)
    src.add("review.md", sha256(packet.encode()).hexdigest())
    _file(src, "assessment.json")
    form = paired.assess(src.root, key, "assessment.json")["review"]
    return dict(
        outcomes={
            axis: mapping.get(item["choice"], item["choice"])
            for axis, item in form["criteria"].items()
        },
        distinct_mechanisms={"A+B": 1, "A,B": 2, "unknown": None}[form["mechanisms"]],
        fingerprint=_digest(src.files),
    )
