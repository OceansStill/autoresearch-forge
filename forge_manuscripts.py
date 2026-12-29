"""Local manuscript snapshots, explicit file selection and attributed review."""

from contextlib import nullcontext
from difflib import unified_diff
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from forge_evidence import _digest
from forge_team_shared import label, now, relative, visible

STORE = ".forge-local/team/manuscripts"


def add_commands(subparsers):
    def command(name, help_text, write=False):
        parser = subparsers.add_parser(name, help=help_text)
        parser.set_defaults(manuscript=True, manuscript_action=name, write=write)
        return parser

    command("drafts", "List visible manuscript versions")
    snapshot = command("snapshot", "Freeze selected files as a new version", True)
    snapshot.add_argument("version", metavar="NAME")
    snapshot.add_argument(
        "--from-dir", help="Read local files under this project subdirectory"
    )
    snapshot.add_argument(
        "--parent", action="append", default=[], metavar="AUTHOR/NAME"
    )
    snapshot.add_argument(
        "--take", action="append", default=[], metavar="AUTHOR/NAME:PATH"
    )
    snapshot.add_argument("--claim", action="append", default=[])
    snapshot.add_argument("--evidence", action="append", default=[], metavar="EVENT")
    checkout = command(
        "checkout", "Copy frozen files into a new project directory", True
    )
    checkout.add_argument("--to", required=True, metavar="NEW-DIR")
    for parser in snapshot, checkout:
        parser.add_argument(
            "--project", help="Registered project relative to the team root"
        )
        parser.add_argument("--file", action="append", default=[], metavar="PATH")
    review = command("review", "Record an attributed review of a frozen version", True)
    for parser in snapshot, review:
        parser.add_argument("--model", required=parser is review, default="unknown")
        parser.add_argument("--effort", required=parser is review, default="unknown")
    review.add_argument(
        "--participation", required=True, choices=("independent", "involved", "unknown")
    )
    review.add_argument(
        "--dimension", action="append", required=True, metavar="NAME=COMMENT"
    )
    compare = command(
        "compare", "Inspect or compare manuscript versions without ranking"
    )
    for parser in checkout, review, compare:
        parser.add_argument("version", metavar="AUTHOR/NAME")
    compare.add_argument("others", nargs="*", metavar="AUTHOR/NAME")
    compare.add_argument(
        "--diff",
        action="store_true",
        help="Include UTF-8 text differences for two versions",
    )


def _scope(state, actor):
    return (
        "integration"
        if state["members"][actor]["mode"] == "integration"
        else "independent"
    )


def _lineage(state, version):
    lineage, pending = {}, [version]
    while pending:
        key = pending.pop()
        if key in lineage:
            continue
        paper = state["papers"].get(key)
        if not paper:
            return {}
        lineage[key] = paper
        pending.extend(paper["parents"])
    return lineage


def _statuses(state, actor, ids):
    return {
        e["id"]: e["status"]
        for e in state["events"]
        if e["id"] in ids and visible(state, actor, e)
    }


def accessible(state, actor, version):
    """Check every ancestor to avoid exposing a private draft via a third member."""
    lineage = _lineage(state, version)
    if not lineage or any(not visible(state, actor, p) for p in lineage.values()):
        return False
    ids = {i for p in lineage.values() for i in p["evidence"]}
    return ids == _statuses(state, actor, ids).keys()


def _paper(state, actor, version):
    if not accessible(state, actor, version):
        raise ValueError("Unknown or unavailable manuscript version")
    for paper in _lineage(state, version).values():
        if paper["sha256"] != _digest(
            {k: v for k, v in paper.items() if k != "sha256"}
        ):
            raise ValueError("Manuscript record changed")
    return state["papers"][version]


def _project(root, member, choice):
    project = member["project"] if choice is None else choice
    if project not in member.get("projects", [member["project"]]):
        raise ValueError("Choose one of your own registered projects")
    return relative(root, project)


def _name(value):
    path = Path(value)
    if (
        not path.parts
        or path.is_absolute()
        or path.as_posix() != value
        or any(part.startswith(".") for part in path.parts)
        or not value.isprintable()
        or "\\" in value
        or ":" in value
    ):
        raise ValueError("Expected a visible project-relative path without traversal")
    return value


def _selection(names):
    unique = set(names)
    if not names or len(unique) != len(names):
        raise ValueError("Select files explicitly with distinct paths")
    for name in names:
        if any(p.as_posix() in unique for p in Path(_name(name)).parents):
            raise ValueError("A selected file conflicts with a directory")


def _copy(source, target=None, expected=None):
    if not source.is_file() or source.stat().st_nlink != 1:
        raise ValueError("Select regular, unlinked files")
    digest = sha256()
    with (
        source.open("rb") as stream,
        target.open("xb") if target else nullcontext() as out,
    ):
        before = os.fstat(stream.fileno())
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            if out:
                out.write(chunk)
    after = source.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ):
        raise ValueError("Manuscript file changed while reading")
    if expected is not None and digest.hexdigest() != expected:
        raise ValueError("Frozen manuscript file changed")
    return digest.hexdigest()


def _blob(root, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid manuscript digest")
    return relative(root, f"{STORE}/{digest}")


def _store(root, path):
    store = relative(root, ".forge-local/team") / "manuscripts"
    store.mkdir(mode=0o700, exist_ok=True)
    with TemporaryDirectory(dir=relative(root, STORE)) as tmp:
        staged = Path(tmp) / "file"
        digest = _copy(path, staged)
        try:
            os.link(staged, store / digest)
        except FileExistsError:
            _copy(_blob(root, digest), expected=digest)
    return digest


def _text(value):
    if not value.strip():
        raise ValueError("Supply nonempty manuscript and review fields")
    return value.strip()


def _snapshot(args, root, state, actor):
    version = f"{actor}/{label(args.version)}"
    if version in state["papers"]:
        raise ValueError("Preserving the existing version. Choose a new name")
    project = _project(root, state["members"][actor], args.project)
    folder = relative(project, _name(args.from_dir)) if args.from_dir else project
    parents = {key: _paper(state, actor, key) for key in args.parent}
    if len(parents) != len(args.parent):
        raise ValueError("List each parent only once")
    statuses = _statuses(state, actor, set(args.evidence))
    if len(statuses) != len(args.evidence):
        raise ValueError("Choose distinct visible evidence events")
    if any(
        ("version" in e or "versions" in e) and e["id"] in statuses
        for e in state["events"]
    ):
        raise ValueError(
            "Use --parent for a draft and link its original evidence, not a version notice"
        )
    claims = [_text(c) for c in args.claim]
    model, effort = _text(args.model), _text(args.effort)
    takes = [item.partition(":") for item in args.take]
    _selection(args.file + [name for _, _, name in takes])
    files = {}
    for key, _, name in takes:
        if key not in parents or name not in parents[key]["files"]:
            raise ValueError("Take a named file from an explicit parent")
        digest = parents[key]["files"][name]["sha256"]
        _copy(_blob(root, digest), expected=digest)
        files[name] = dict(sha256=digest, parent=key)
    sources = {name: relative(folder, name) for name in args.file}
    for name, path in sources.items():
        files[name] = dict(
            sha256=_store(root, path), path=path.relative_to(root).as_posix()
        )
    paper = dict(
        version=version,
        actor=actor,
        project=project.relative_to(root).as_posix(),
        created=now(),
        scope=_scope(state, actor),
        model=model,
        effort=effort,
        parents=args.parent,
        evidence=args.evidence,
        claims=claims,
        files=files,
    )
    paper["sha256"] = _digest(paper)
    state["papers"][version] = paper
    return dict(paper, evidence_status=statuses)


def _checkout(args, root, state, actor, paper):
    project = _project(root, state["members"][actor], args.project)
    names = args.file or sorted(paper["files"])
    _selection(names)
    if not set(names) <= paper["files"].keys():
        raise ValueError("Unknown manuscript file")
    target = project / label(args.to)
    target.mkdir(mode=0o700)
    try:
        for name in names:
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            digest = paper["files"][name]["sha256"]
            _copy(_blob(root, digest), dest, digest)
    except BaseException:
        shutil.rmtree(target)
        raise
    return dict(
        version=args.version,
        project=project.relative_to(root).as_posix(),
        to=args.to,
        files=names,
    )


def _review(args, state, actor, paper):
    dimensions = {}
    for field in args.dimension:
        name, _, comment = field.partition("=")
        if label(name) in dimensions:
            raise ValueError("Give one assessment per dimension")
        dimensions[name] = _text(comment)
    lineage = _lineage(state, args.version)
    authored = [key for key, p in lineage.items() if p["actor"] == actor]
    ids = {i for p in lineage.values() for i in p["evidence"]}
    # Dependencies refer to earlier events. Only disclose IDs actually cited here.
    influence = set()
    for event in state["events"]:
        if event["actor"] == actor or influence.intersection(event.get("depends", [])):
            influence.add(event["id"])
    contributed = sorted(ids & influence)
    linked = any(
        item["version"] in lineage
        and state["runs"].get(item["run"], {}).get("actor") == actor
        for item in state.get("claim_links", [])
    )
    if args.participation == "independent" and (authored or contributed or linked):
        raise ValueError("A contributor cannot declare independent review")
    model = _text(args.model)
    known = {p["model"].casefold() for p in lineage.values()} - {"unknown", "human"}
    review = dict(
        version=args.version,
        manuscript_sha256=paper["sha256"],
        actor=actor,
        created=now(),
        scope=_scope(state, actor),
        model=model,
        effort=_text(args.effort),
        participation=args.participation,
        authored=authored,
        contributed_evidence=contributed,
        independence="involved"
        if authored or contributed or linked or args.participation == "involved"
        else "self_reported"
        if args.participation == "independent"
        else "unknown",
        same_model=model.casefold() in known
        if known and model.casefold() not in {"human", "unknown"}
        else None,
        dimensions=dimensions,
        provisional=True,
    )
    state["reviews"].append(review)
    return review


def _verify(root, paper):
    for item in paper["files"].values():
        _copy(_blob(root, item["sha256"]), expected=item["sha256"])


def _inspect(root, state, actor, paper):
    _verify(root, paper)
    reviews = [
        r
        for r in state["reviews"]
        if r["version"] == paper["version"]
        and r["manuscript_sha256"] == paper["sha256"]
        and visible(state, actor, r)
    ]
    return dict(
        paper,
        reviews=reviews,
        evidence_status=_statuses(state, actor, paper["evidence"]),
    )


def _diff(root, left, right, name):
    texts = []
    for paper in left, right:
        item = paper["files"].get(name)
        data = _blob(root, item["sha256"]).read_bytes() if item else b""
        if item and sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("Frozen manuscript file changed")
        try:
            if b"\0" in data:
                return None
            texts.append(data.decode("utf-8").splitlines(keepends=True))
        except UnicodeDecodeError:
            return None
    return list(
        unified_diff(
            *texts,
            fromfile=f"{left['version']}/{name}",
            tofile=f"{right['version']}/{name}",
        )
    )


def _matrix(state, versions):
    groups = {field: {} for field in ("claims", "evidence", "files", "lineage")}
    dimensions = {}
    for key, paper in versions.items():
        values = dict(
            claims=paper["claims"],
            evidence=paper["evidence"],
            files=[item["sha256"] for item in paper["files"].values()],
            lineage=_lineage(state, key),
        )
        for field, items in values.items():
            for value in sorted(set(items)):
                groups[field].setdefault(value, []).append(key)
        for review in paper["reviews"]:
            for axis, comment in review["dimensions"].items():
                row = dimensions.setdefault(axis, {name: [] for name in versions})
                row[key].append(
                    dict(
                        actor=review["actor"],
                        independence=review["independence"],
                        model=review["model"],
                        comment=comment,
                    )
                )
    overlap = {
        field: {value: keys for value, keys in group.items() if len(keys) > 1}
        for field, group in groups.items()
    }
    return dict(versions=versions, overlap=overlap, dimensions=dimensions)


def _compare(args, root, state, actor):
    keys = [args.version, *args.others]
    if len(keys) != len(set(keys)):
        raise ValueError("Choose distinct manuscript versions")
    if args.diff and len(keys) != 2:
        raise ValueError("Choose exactly two versions for --diff")
    papers = {key: _paper(state, actor, key) for key in keys}
    versions = {key: _inspect(root, state, actor, p) for key, p in papers.items()}
    if len(keys) == 1:
        return dict(versions=versions)
    result = _matrix(state, versions)
    if len(keys) > 2:
        return result
    paper, other = papers.values()
    changes = {}
    for field in "files", "claims", "evidence":
        a, b = set(paper[field]), set(other[field])
        changes[field] = dict(added=sorted(b - a), removed=sorted(a - b))
    left, right = paper["files"], other["files"]
    files = changes["files"]
    files["modified"] = sorted(
        name
        for name in left.keys() & right.keys()
        if left[name]["sha256"] != right[name]["sha256"]
    )
    if args.diff:
        changes["diff"] = {
            name: _diff(root, paper, other, name)
            for group in files.values()
            for name in group
        }
    return dict(result, changes=changes)


def run(args, root, state, actor):
    action = args.manuscript_action
    if action == "drafts":
        return dict(
            drafts=[
                dict(
                    version=key,
                    actor=p["actor"],
                    parents=p["parents"],
                    files=sorted(p["files"]),
                )
                for key, p in sorted(state["papers"].items())
                if accessible(state, actor, key)
            ]
        )
    if action == "snapshot":
        return _snapshot(args, root, state, actor)
    if action == "compare":
        return _compare(args, root, state, actor)
    paper = _paper(state, actor, args.version)
    if action == "checkout":
        return _checkout(args, root, state, actor, paper)
    _verify(root, paper)
    return _review(args, state, actor, paper)
