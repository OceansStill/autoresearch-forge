"""Explicit project-local handoff from team checks to proposal experiments."""

from contextvars import ContextVar
import json
from pathlib import Path
from types import SimpleNamespace

import forge_evidence as wiki
from forge_feasibility import KINDS
from forge_team_shared import current, read, relative


# Only an explicit team export can override the conversation's normal view.
_export_view = ContextVar("forge_lesson_export_view", default=None)
_FIELDS = (
    "id",
    "actor",
    "project",
    "run",
    "rule",
    "before",
    "after",
    "scope",
    "fingerprint",
)


def _receipt(candidate):
    """Bind the frozen decision inputs. Stage changes are checked separately."""
    if not all(
        isinstance(candidate.get(k), str) and candidate[k].strip() for k in _FIELDS
    ):
        raise ValueError("Expected a complete team candidate")
    if candidate["rule"] not in KINDS:
        raise ValueError("Unknown process check")
    return dict(
        kind="process_candidate",
        actor=candidate["actor"],
        project=candidate["project"],
        id=candidate["id"],
        fingerprint=candidate["fingerprint"],
        snapshot_sha256=wiki._digest({k: candidate[k] for k in _FIELDS}),
    )


def _source(receipt):
    return (wiki.LEDGER / "process" / (wiki._digest(receipt) + ".json")).as_posix()


def _owned(root, state, actor, receipt):
    name = receipt["project"]
    member = state["members"].get(actor, {})
    if actor != receipt["actor"] or name not in member.get("projects", ()):
        raise ValueError("Choose a candidate for your own registered project")
    project = relative(root, name)
    if (
        not project.is_dir()
        or project.is_relative_to(root / ".forge-local")
        or project.relative_to(root).as_posix() != name
    ):
        raise ValueError("Expected a registered research directory")
    return project


def _check(root, state, actor, receipt):
    from forge_field import current_candidate

    candidate = current_candidate(root, state, actor, receipt["id"])
    if _receipt(candidate) != receipt:
        raise ValueError("The team candidate changed. Recheck its source.")
    return candidate


def is_current(project, event, *, prospective=False):
    """Recheck against the committed board without taking another writer lock."""
    try:
        (source,) = event["sources"]
        receipt = wiki._read(wiki._inside(project, source))
        path = Path(receipt["project"])
        if (
            source != _source(receipt)
            or event["source_types"] != {source: "process_candidate"}
            or event["kind"] != "learn"
            or event["status"] != "strategy"
            or "process_only" not in event["limits"]
            or event["runs"]
            or event.get("parents")
            or "claim_id" in event
            or path.is_absolute()
            or not path.parts
            or ".." in path.parts
            or project.parts[-len(path.parts) :] != path.parts
        ):
            return False
        root = project.parents[len(path.parts) - 1]
        state = read(root)
        actor = _export_view.get() or current(state) or receipt["actor"]
        if _owned(root, state, actor, receipt) != project:
            return False
        candidate = _check(root, state, actor, receipt)
        return (
            (not prospective or candidate.get("status") == "retained")
            and event["process_rule"] == candidate["rule"]
            and all(
                event[k] == " ".join(candidate[k].split())
                for k in ("scope", "before", "after")
            )
        )
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError):
        # Changed or inaccessible private evidence must not disrupt unrelated lessons.
        return False


def export_lesson(root, state, actor, candidate):
    """Return one reusable learn ID, without dispatching or activating anything."""
    from forge_evolution import _locked

    root = Path(root).resolve(strict=True)
    receipt = _receipt(candidate)
    project = _owned(root, state, actor, receipt)
    folder = wiki._inside(project, "research-wiki")
    if not folder.is_dir():
        raise ValueError("Expected a Forge project with Research Wiki")
    # A caller can already hold the team lock. Serialise exports on the Wiki
    # directory alone, independently of the evolution journal's project lock.
    with _locked(folder, True):
        token = _export_view.set(actor)
        try:
            committed = read(root)
            _owned(root, committed, actor, receipt)
            verified = _check(root, committed, actor, receipt)
            return _record(project, verified, receipt)
        finally:
            _export_view.reset(token)


def _record(project, candidate, receipt):
    from forge_mutation import diagnose

    source = _source(receipt)
    records = wiki._events(project)
    for event in records:
        if "process_rule" in event and source in event["sources"]:
            diagnose(project, [event["id"]])
            return {"lesson": event["id"]}

    src = wiki.Sources(project)
    src.add("question.md")
    workflow = src.read("forge-plan.json")["workflow"]
    log = wiki._inside(project, "research-wiki/log.md")
    if log.exists() and (not log.is_file() or log.stat().st_nlink != 1):
        raise ValueError("Expected a separate Wiki log")
    path = wiki._inside(project, source)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if (
            not path.is_file()
            or path.stat().st_nlink != 1
            or wiki._read(path) != receipt
        ):
            raise ValueError("Preserving a changed process receipt")
    else:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    args = SimpleNamespace(
        source=[source],
        reason="strategy",
        premise=None,
        fix=None,
        scope=candidate["scope"],
        before=candidate["before"],
        after=candidate["after"],
    )
    data = wiki._learn(args, src)
    data.update(process_rule=candidate["rule"], workflow=workflow)
    data["limits"].append("process_only")
    wiki._lineage(src, data, records)
    if data["limits"] != ["process_only"]:
        raise ValueError("Resolve source or audit restrictions before exporting")
    return {"lesson": wiki._save(project, "learn", data, src, announce=False)}
