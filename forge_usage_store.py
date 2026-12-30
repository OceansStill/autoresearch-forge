"""Local, actor-scoped usage logs. Checksums detect damage, not authorship."""

from __future__ import annotations

import fcntl
import json
import os
import stat
from contextlib import contextmanager, suppress
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_hex

from forge_team_shared import label, now

FOLDER = Path(".forge-local/usage")
_FIELDS = {"seq", "time", "prev", "digest"}


def _name(actor):
    return "solo.json" if actor is None else f"member-{label(actor)}.json"


@contextmanager
def _folder(root, write=False):
    """Pin each path component and lock the directory across file replacement."""
    root = Path(root).absolute()
    if ".." in root.parts:
        raise ValueError("Expected a workspace without parent traversal")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root.anchor, flags)
    try:
        for i, part in enumerate((root / FOLDER).parts[1:], 1):
            if write and i >= len(root.parts):
                with suppress(FileExistsError):
                    os.mkdir(part, 0o700, dir_fd=fd)
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield fd
    finally:
        os.close(fd)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate usage key")
    return obj


def _decode(raw):
    try:
        return json.loads(raw.decode(), object_pairs_hook=_unique)
    except RecursionError as error:
        raise ValueError("Invalid nested usage data") from error


def _encode(value):
    try:
        return json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    except (RecursionError, TypeError) as error:
        raise ValueError("Invalid usage data") from error


def _digest(actor, case_id, event):
    body = {k: v for k, v in event.items() if k != "digest"}
    return sha256(_encode([actor, case_id, body])).hexdigest()


def _snapshot(actor, cases):
    # Include the complete set of cases and their tails to catch accidental deletion.
    data = {"format": "forge-usage-v1", "actor": actor, "cases": cases}
    return dict(data, checksum=sha256(_encode(data)).hexdigest())


def _has_kind(event):
    kind = event.get("kind") if isinstance(event, dict) else None
    return isinstance(kind, str) and bool(kind.strip())


def _check_time(stamp, last):
    # Shared UTC second precision makes lexicographic comparison unambiguous.
    if (
        not isinstance(stamp, str)
        or not stamp.endswith("+00:00")
        or datetime.fromisoformat(stamp).isoformat(timespec="seconds") != stamp
        or stamp < last
    ):
        raise ValueError("Invalid or decreasing usage time")


def _validate(actor, case_id, events):
    label(case_id)
    if not isinstance(events, list) or not events:
        raise ValueError("Invalid usage history")
    last, prev = "", None
    for seq, event in enumerate(events, 1):
        if not _has_kind(event) or not _FIELDS <= event.keys():
            raise ValueError("Incomplete usage event")
        _check_time(event["time"], last)
        if (
            type(event["seq"]) is not int
            or event["seq"] != seq
            or event["prev"] != prev
            or event["digest"] != _digest(actor, case_id, event)
        ):
            raise ValueError("Invalid usage event chain")
        last, prev = event["time"], event["digest"]


def _load(folder, name, actor):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("Expected a private, unlinked usage file")
        data = _decode(source.read())
    cases = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(cases, dict) or not cases or data != _snapshot(actor, cases):
        raise ValueError("Invalid usage snapshot")
    for case_id, events in cases.items():
        _validate(actor, case_id, events)
    return cases


def _save(folder, name, data):
    tmp = f".{token_hex(16)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(tmp, flags, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(_encode(data) + b"\n")
            stream.flush()
            os.fsync(fd)
        os.replace(tmp, name, src_dir_fd=folder, dst_dir_fd=folder)
        os.fsync(folder)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(tmp, dir_fd=folder)


def read(root: Path, actor: str | None) -> dict[str, list[dict]]:
    """Return one verified snapshot without creating a file or directory."""
    name = _name(actor)
    try:
        with _folder(root) as folder:
            return _load(folder, name, actor)
    except FileNotFoundError:
        return {}


def append(
    root: Path, actor: str | None, case_id: str, event: dict, *, expected: int
) -> dict:
    """Append if the caller's view of this case is still current."""
    name = _name(actor)
    label(case_id)
    if type(expected) is not int or expected < 0:
        raise ValueError("Expected a nonnegative usage event count")
    if not _has_kind(event) or _FIELDS.intersection(event):
        raise ValueError("Expected a usage event without storage fields")
    # Reject implicit JSON conversions, including non-string keys at any depth.
    row = _decode(_encode(event))
    if row != event:
        raise ValueError("Expected a JSON usage event")
    with _folder(root, write=True) as folder:
        cases = _load(folder, name, actor)
        events = cases.setdefault(case_id, [])
        if len(events) != expected:
            raise ValueError("Usage case changed. Read it again before appending.")
        previous = events[-1] if events else {}
        row.update(seq=expected + 1, time=now(), prev=previous.get("digest"))
        _check_time(row["time"], previous.get("time", ""))
        row["digest"] = _digest(actor, case_id, row)
        events.append(row)
        _save(folder, name, _snapshot(actor, cases))
        return row
