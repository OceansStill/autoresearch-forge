"""One read-only view of a workspace's shared reading sources per query."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from forge_claims import AUDIT, REPORT, RESULTS
from forge_papers import EXCLUDED
from forge_recipes import framing_request, plan_request
from forge_team_shared import signature, visible
from forge_team_view import MILESTONES

_PRIVATE = {
    ".forge-local",
    ".codex",
    ".codex-home",
    ".claude",
    ".agents",
    ".aws",
    ".ssh",
    ".git",
}


def _path(value):
    path = Path(value)
    if (
        path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or "\x00" in str(path)
    ):
        raise PermissionError("Expected a workspace research path")
    return path


def _references(path):
    """Older exports identify a run by its report or frozen checks alone."""
    yield path
    if path.parts[0] == "research_runs" and len(path.parts) >= 2:
        yield Path(*path.parts[:2]) / "aris-plan.json"
    elif path.name in MILESTONES:
        yield path.parent / "aris-plan.json"


class Access:
    """Pass a fresh board for each query. Never persist these caches or views."""

    def __init__(self, root, state, actor=None):
        self.root = Path(root).resolve()
        members = state.get("members", {})
        if actor is not None and actor not in members:
            raise ValueError("Unknown team member")
        # An unbound reader has the permissions of a collaborative peer, never
        # those of the author. Keep the original board untouched.
        self.runs = state.get("runs", {})
        events = state.get("events", [])
        view = dict(
            state,
            members={**members, None: {"mode": "collaborative"}},
            runs=self.runs,
            events=events,
        )
        self._folders = {}
        self._allowed = {}
        self._hashes = {}
        self.private = set()
        self.plans = defaultdict(set)
        self.events = {e["id"]: e for e in events}
        self.replaced = {}
        self.by_source = defaultdict(set)
        self.by_run = defaultdict(set)
        self.hidden = set()
        for owner, member in members.items():
            if not visible(view, actor, {"actor": owner}):
                for field in ("projects", "tracked", "watch"):
                    self.private.update(Path(p) for p in member.get(field, ()))
                if member.get("project"):
                    self.private.add(Path(member["project"]))
        for key, row in self.runs.items():
            plan = _path(row["plan"])
            self.plans[plan].add(key)
            # The claims reader locates standard reports beside the supplied
            # plan, including plans with a custom filename.
            self.plans[plan.parent / "aris-plan.json"].add(key)
            if not visible(view, actor, row):
                self.private.add(plan.parent if plan.parent.parts else plan)
                self.private.update(Path(p) for p in row.get("files", {}))
        if state.get("papers"):
            from forge_manuscripts import accessible

            for key, paper in state["papers"].items():
                if not accessible(view, actor, key):
                    # Restrict the selected files, not all research in this project.
                    self.private.update(
                        Path(f["path"]) for f in paper["files"].values() if "path" in f
                    )
        for key, event in self.events.items():
            sources = set(event.get("sources", {}))
            if not visible(view, actor, event):
                self.hidden.add(key)
                self.private.update(Path(p) for p in sources)
            # Sharing a sample does not propagate another finding's withdrawal.
            for value in sources.difference(event.get("samples", [])):
                for path in _references(_path(value)):
                    self.by_source[path].add(key)
            if event.get("run"):
                self.by_run[event["run"]].add(key)
            if event.get("supersedes"):
                self.replaced[event["supersedes"]] = key

    def _shared(self, folder):
        marker = folder / ".no-share"
        if marker.is_symlink() or marker.exists():
            return False
        question, plan = folder / "question.md", folder / "forge-plan.json"
        if any(
            p.is_symlink() or p.relative_to(self.root) in self.private
            for p in (question, plan)
        ):
            return False
        if not question.exists():
            return not plan.exists()
        if not question.is_file():
            return False
        raw = question.read_bytes()
        text = raw.decode().removeprefix("# Research question\n\n").strip()
        request = plan_request(text)
        if (
            EXCLUDED.search(text)
            or request.no_retrieval
            or request.derive_only
            or framing_request(text)
        ):
            return False
        return not plan.exists() or (
            plan.is_file()
            and json.loads(plan.read_bytes()).get("question_sha256")
            == sha256(raw).hexdigest()
        )

    def _permitted(self, path):
        if (
            _PRIVATE.intersection(path.parts)
            or path in self.private
            or self.private.intersection(path.parents)
        ):
            return False
        node = self.root
        for part in path.parts:
            node /= part
            if node.is_symlink():
                return False
        for folder in [*reversed(path.parents), path]:
            directory = self.root / folder
            if directory not in self._folders:
                self._folders[directory] = not directory.is_dir() or self._shared(
                    directory
                )
            if not self._folders[directory]:
                return False
        return True

    def path_allowed(self, path):
        """Check a directory, file or proposed path without opening evidence."""
        try:
            path = _path(path)
            if path not in self._allowed:
                self._allowed[path] = self._permitted(path)
            return self._allowed[path]
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            return False

    def _matches(self, path, expected):
        if not isinstance(expected, str) or len(expected) != 64:
            return False
        if path not in self._hashes:
            try:
                self._hashes[path] = signature(self.root, path)
            except (OSError, ValueError):
                self._hashes[path] = None
        return self._hashes[path] == expected

    def _status(self, item, verify):
        source = _path(item["source"])
        checks = item.get("checks", {})
        files = [(source, item.get("sha256"))]
        files.extend((_path(p), h) for p, h in checks.items())
        recheck = False
        if item.get("plan") or "plan_sha256" in item:
            plan = _path(item.get("plan", source.parent / "aris-plan.json"))
            files.append((plan, item.get("plan_sha256", checks.get(str(plan)))))
            if source.name == REPORT:
                recheck = source.parent != plan.parent
        if item.get("wiki"):
            wiki = _path(item["wiki"])
            if str(wiki) not in checks:
                files.append((wiki, None))

        # Resolve declarations first. A shared card cannot relay a private check,
        # a private run, or a publication derived from inaccessible evidence.
        refs = {p for path, _ in files for p in _references(path)}
        runs = {k for p in refs for k in self.plans.get(p, ())}
        events = {k for p in refs for k in self.by_source.get(p, ())}
        seen_runs, seen_events = set(), set()
        withdrawn = False
        while runs or events:
            if runs:
                key = runs.pop()
                if key in seen_runs:
                    continue
                seen_runs.add(key)
                row = self.runs[key]
                withdrawn |= row["status"] == "withdrawn"
                # An imported historical plan can still point to a checked
                # reading. Its registration alone never certifies completion.
                recheck |= row["status"] not in ("completed", "observed")
                plan = _path(row["plan"])
                canonical = plan.parent / "aris-plan.json"
                siblings = self.plans[canonical]
                if len(siblings) > 1:
                    recheck = True
                    runs.update(siblings - seen_runs)
                files.append((plan, row.get("plan_sha256")))
                for name, frozen in row.get("files", {}).items():
                    files.append((_path(name), frozen[3]))
                events.update(self.by_run.get(key, ()))
                events.update(self.by_source.get(plan, ()))
                events.update(self.by_source.get(canonical, ()))
                if row.get("replicate_of"):
                    runs.add(row["replicate_of"])
            else:
                key = events.pop()
                if key in seen_events:
                    continue
                if key in self.hidden:
                    return "private"
                seen_events.add(key)
                event = self.events[key]
                withdrawn |= event["status"] == "withdrawn"
                recheck |= event["status"] == "refuted" or key in self.replaced
                if key in self.replaced:
                    events.add(self.replaced[key])
                for name, digest in event.get("sources", {}).items():
                    path = _path(name)
                    files.append((path, digest))
                    if name in event.get("samples", ()):
                        continue
                    # An explicit shared report can relay a withdrawal. Other
                    # common files require a declared event dependency.
                    if path.name in (REPORT, AUDIT, RESULTS):
                        events.update(self.by_source.get(path, ()))
                    for ref in _references(path):
                        runs.update(self.plans.get(ref, ()))
                if event.get("run"):
                    runs.add(event["run"])
                events.update(event.get("depends", ()))

        if not all(self.path_allowed(path) for path, _ in files):
            return "private"
        if withdrawn:
            return "withdrawn"
        if recheck or (verify and not all(self._matches(*pair) for pair in files)):
            return "recheck"
        return "current"

    def status_before_read(self, item):
        """Preflight a source before export. No file digests are checked here."""
        return self.status(item, verify=False)

    def status(self, item, *, verify=True):
        """Return current, private, withdrawn or recheck without exposing a path."""
        try:
            return self._status(item, verify)
        except PermissionError:
            return "private"
        except (KeyError, TypeError, AttributeError, IndexError, OSError, ValueError):
            return "recheck"
