"""Private workspace coordination primitives. No services or model calls."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile

MODES = ("independent", "collaborative", "integration")
FOLDER = Path(".forge-local/team")
FILE = FOLDER / "board.json"


def label(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value
    ):
        raise ValueError(
            "Expected a short ID of letters, digits, dots, underscores or hyphens"
        )
    return value


def relative(root, value):
    path = Path(value)
    if path.is_absolute() or not path.parts or ".." in path.parts:
        raise ValueError(f"Expected a path inside the workspace: {value}")
    node = root
    for part in path.parts:
        node = node / part
        if node.is_symlink():
            raise ValueError(f"Linked paths are unsupported: {value}")
    if not node.exists():
        raise ValueError(f"Missing workspace input: {value}")
    return node


def signature(root, value):
    path = relative(root, value)
    if path.is_relative_to(root / ".forge-local") or not path.is_file():
        raise ValueError(f"Expected a regular research file: {value}")
    digest = sha256()
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    after = path.stat()
    if (before.st_ino, before.st_mtime_ns, before.st_size) != (
        after.st_ino,
        after.st_mtime_ns,
        after.st_size,
    ):
        raise ValueError(f"Input changed while reading: {value}")
    return digest.hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def visible(state, actor, event):
    """A public relay must not make its private source visible."""
    if actor == event["actor"]:
        return True
    pending, seen = [event], set()
    while pending:
        item = pending.pop()
        if not _direct(state, actor, item):
            return False
        if item.get("run"):
            run = state["runs"].get(item["run"])
            if not run or not _direct(state, actor, run):
                return False
        for key in [*item.get("depends", []), item.get("supersedes")]:
            if key and key not in seen:
                seen.add(key)
                source = next((e for e in state["events"] if e["id"] == key), None)
                if not source:
                    return False
                pending.append(source)
    return True


def _direct(state, actor, event):
    owner = event["actor"]
    if actor == owner:
        return True
    # An independently authored note stays private after changing modes.
    if event.get("scope") == "independent":
        return False
    if event.get("kind") in ("snapshot", "review", "decision") and (
        event.get("version") or event.get("versions")
    ):
        from forge_manuscripts import accessible

        versions = event.get("versions") or [event["version"]]
        if not all(accessible(state, actor, version) for version in versions):
            return False
    required = MODES.index(event.get("scope", "collaborative"))
    return all(
        MODES.index(state["members"][key]["mode"]) >= required for key in (owner, actor)
    )


def actor_key(thread):
    return sha256(thread.encode()).hexdigest()


def current(state):
    thread = os.getenv("CODEX_THREAD_ID")
    return state["bindings"].get(actor_key(thread)) if thread else None


def _folder(root, create=False):
    path = root
    for part in FOLDER.parts:
        path /= part
        if path.is_symlink():
            raise ValueError("Preserving linked workspace storage")
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
    return path


def read(root):
    _folder(root)
    path = root / FILE
    if path.is_symlink():
        raise ValueError("Preserving linked board")
    if not path.exists():
        return dict(
            schema=1,
            revision=0,
            members={},
            bindings={},
            events=[],
            runs={},
            papers={},
            reviews=[],
            receipts={},
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("Unsupported team record")
    return data


@contextmanager
def transaction(root):
    """One short writer transaction. Readers use the last complete snapshot."""
    import fcntl

    folder = _folder(root, create=True)
    fd = os.open(folder / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read(root)
        yield state
        state["revision"] += 1
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=folder, delete=False
        ) as tmp:
            try:
                json.dump(state, tmp, ensure_ascii=False, indent=2, allow_nan=False)
                tmp.write("\n")
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(tmp.name, root / FILE)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
