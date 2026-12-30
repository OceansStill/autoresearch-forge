"""Build a disposable, permission-scoped index. No write or promotion path."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path

from forge_memory import FORMAT
from forge_memory_access import Access
from forge_team_shared import current, read, relative

SNAPSHOT = ".forge-local/readings.json"
GROUPS = ("readings", "lessons", "cards", "anchors", "observations")


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key in local memory")
    return obj


def _load(root):
    path = root / SNAPSHOT
    if not path.exists() and not path.is_symlink():
        return {}, None
    path = relative(root, SNAPSHOT)
    if not path.is_file():
        raise ValueError("Expected a local reading snapshot")
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("Unsupported reading snapshot")
    for group in GROUPS:
        entries = data.get(group, [])
        if not isinstance(entries, list) or any(
            not isinstance(x, dict) for x in entries
        ):
            raise ValueError("Invalid memory collection")
    return data, sha256(raw).hexdigest()


class View:
    def __init__(self, root, state, actor):
        self.root, self.state, self.actor = root, state, actor
        self.access = Access(root, state, actor)
        self.nodes = {}
        self.books = {}
        self.catalog = None
        self.annotations = defaultdict(set)
        self.edges = []
        self.aliases = defaultdict(set)
        self.problems, self.coverage, self.excluded = Counter(), Counter(), Counter()
        self.reports = {}
        self.decisions = {}
        self.plans = defaultdict(list)
        self.registered = set()
        self.digest = None

    def node(self, key, **data):
        if key in self.nodes:
            raise ValueError("Duplicate memory ID")
        self.nodes[key] = data
        self.aliases[key.split(":", 1)[1]].add(key)
        for field in ("source", "plan"):
            if data.get(field):
                self.aliases[data[field]].add(key)
        return data

    def edge(self, source, relation, target, **details):
        if source in self.nodes and target in self.nodes:
            self.edges.append(
                dict(source=source, relation=relation, target=target, **details)
            )

    def checked(self, item, group):
        status = self.access.status(item)
        if status == "recheck":
            self.problems[group] += 1
        if status == "withdrawn":
            self.excluded[group] += 1
        return status == "current"

    def library(self, catalog, data):
        from forge_evidence import _digest
        from forge_memory import public

        if catalog:
            if self.access.status_before_read({"source": catalog}) != "current":
                raise ValueError("Unavailable memory catalog")
            file = relative(self.root, catalog)
            books = json.loads(file.read_bytes(), object_pairs_hook=_unique)
            if not isinstance(books, dict):
                raise ValueError("Invalid paper catalog")
            self.books = books
            self.catalog = file
            for key, book in books.items():
                if not isinstance(book, dict) or not isinstance(book.get("title"), str):
                    raise ValueError("Invalid catalog entry")
                self.node("paper:" + key, title=book["title"], scope="bibliography")
        for item in data.get("readings", []):
            if not self.checked(item, "readings"):
                continue
            src, paper = item["source"], item.get("paper")
            key = "reading:" + src
            self.node(
                key,
                source=src,
                title=item["title"],
                sha256=item["sha256"],
                scope="reading_only",
                summary=item.get("summary", ""),
            )
            if not paper or (catalog and "paper:" + paper not in self.nodes):
                self.coverage["unmatched_readings"] += 1
                continue
            if "paper:" + paper not in self.nodes:
                self.node("paper:" + paper, scope="reference")
            self.edge(key, "reads", "paper:" + paper)
        for group in ("anchors", "observations"):
            for item in data.get(group, []):
                if not self.checked(item, group):
                    continue
                ref = "paper:" + item["paper"]
                if ref not in self.nodes and not catalog:
                    self.node(ref, scope="reference")
                if ref in self.nodes:
                    # These are pointers only. The papers command verifies PDF bytes.
                    self.annotations[ref].add(_digest(public(item)))
                    self.nodes[ref].setdefault(group, []).append(
                        dict(source=item["source"], page=item["page"])
                    )
                else:
                    self.coverage["unmatched_" + group] += 1

    def wiki(self, cards):
        links = []
        for item in cards:
            key = item["id"]
            kind = key.partition(":")[0]
            if kind not in ("paper", "exp", "idea", "claim"):
                raise ValueError("Unknown Wiki card type")
            provenance = item.get("provenance")
            if provenance:
                pre = self.access.status_before_read({"source": provenance})
                if pre != "current" or not (self.root / provenance).exists():
                    continue
            if not self.checked(item, "cards"):
                continue
            src = item["source"]
            if kind == "paper":
                ref = "reading:" + src
                if self.nodes.get(ref, {}).get("sha256") == item["sha256"]:
                    self.aliases[key].add(ref)
                    self.nodes[ref]["wiki_id"] = key
                continue
            self.node(key, source=src, title=item["title"], scope="navigation")
            if kind == "idea":
                links.extend((key, "based_on", v) for v in item.get("based_on", []))
            if kind == "exp" and item.get("idea"):
                links.append((key, "tests", item["idea"]))
        for source, relation, target in links:
            if target.startswith("paper:"):
                refs = self.aliases.get(target, set())
                if len(refs) == 1:
                    target = next(iter(refs))
                else:
                    continue
            self.edge(source, relation, target)

    def decision(self, link, key):
        src, line = link["source"], link["line"]
        if type(line) is not int or line < 1:
            raise ValueError("Invalid decision location")
        if self.access.status_before_read({"source": src}) != "current":
            return
        if src not in self.decisions:
            try:
                path = relative(self.root, src)
                raw = path.read_bytes()
                self.decisions[src] = (
                    sha256(raw).hexdigest(),
                    raw.splitlines(keepends=True),
                )
            except (ValueError, OSError):
                self.decisions[src] = (None, [])
        digest, lines = self.decisions[src]
        # An append-only log can grow without changing a previously cited prefix.
        if (
            line > len(lines)
            or self.access.status(dict(source=src, sha256=digest)) != "current"
            or (
                digest != link["sha256"]
                and sha256(b"".join(lines[:line])).hexdigest()
                != link.get("prefix_sha256")
            )
        ):
            self.problems["decision_links"] += 1
            return
        ref = f"decision:{src}#L{line}"
        if ref not in self.nodes:
            self.node(
                ref,
                title=link.get("title", ""),
                source=src,
                line=line,
                scope="navigation",
            )
        self.edge(key, "mentioned_in", ref)

    def archive(self, items):
        for item in items:
            plan = item.get("plan")
            src = item["source"]
            ids = self.plans.get(Path(plan), []) if plan else []
            status = self.access.status(item)
            if status != "current":
                if status == "recheck":
                    self.problems["lessons"] += 1
                    for name in ids:
                        row = self.nodes["run:" + name]
                        if row["status"] == "current":
                            row.clear()
                            row["status"] = "recheck"
                elif status == "withdrawn":
                    self.excluded["lessons"] += 1
                continue
            if str(item.get("audit", "")).upper() not in (
                "PASS",
                "WARN",
                "FAIL",
            ) or item.get("verdict") not in ("yes", "no", "partial", "unclear"):
                self.problems["invalid_archives"] += 1
                continue
            if len(ids) > 1:
                self.problems["ambiguous_plan"] += 1
                continue
            if ids:
                key = "run:" + ids[0]
                row = self.nodes[key]
                if row["status"] != "current":
                    continue
                if row.get("audit", "unknown") not in (
                    "unknown",
                    item["audit"].upper(),
                ) or row.get("support", "unknown") not in ("unknown", item["verdict"]):
                    row.clear()
                    row["status"] = "recheck"
                    self.problems["conflicting_reports"] += 1
                    continue
            else:
                name = item.get("run")
                key = "run:" + name if name and plan else "archive:" + src
                if key in self.nodes or (self.actor and name in self.state["runs"]):
                    key = "archive:" + src
                row = self.node(key, status="current", source=src, plan=plan)
            if src in self.reports or row.get("archived"):
                raise ValueError("Duplicate archive reference")
            self.reports[src] = key
            self.aliases[src].add(key)
            if item["audit"].upper() == "FAIL":
                row["status"] = "quarantined"
                self.excluded["failed_audits"] += 1
                continue
            row.update(
                archived=True,
                source=src,
                sha256=item["sha256"],
                audit=item["audit"].upper(),
                support=item["verdict"],
            )
            for field in (
                "action",
                "scope",
                "title",
                "claim",
                "summary",
                "limitation",
                "restart",
                "confidence",
            ):
                if item.get(field):
                    row[field] = item[field]
            if not plan or not item.get("study"):
                self.coverage["legacy_archives"] += 1
                continue
            self.aliases[item["run"]].add(key)
            for field, kind, relation in (
                ("study", "study", "part_of"),
                ("idea", "idea", "tests"),
                ("experiment", "exp", "documented_by"),
            ):
                if not item.get(field):
                    continue
                ref = kind + ":" + item[field]
                if ref not in self.nodes:
                    self.node(ref, scope="reference")
                if kind == "exp" and self.nodes[ref].get("source") not in (
                    None,
                    item.get("wiki"),
                ):
                    self.problems["wiki_conflict"] += 1
                    continue
                self.edge(key, relation, ref)
            for link in item.get("decisions", []):
                self.decision(link, key)

    def overview(self):
        return dict(
            actor=self.actor,
            board_revision=self.state["revision"],
            snapshot_sha256=self.digest,
            counts=dict(Counter(k.split(":", 1)[0] for k in self.nodes)),
            wiki_cards=sum(
                1
                for k, r in self.nodes.items()
                if r.get("wiki_id")
                or (k.startswith(("claim:", "idea:", "exp:")) and r.get("source"))
            ),
            registered_runs=len(self.registered),
            archived=sum(bool(r.get("archived")) for r in self.nodes.values()),
            overlap_pairs=sum(e["relation"] == "overlaps" for e in self.edges),
            policy_stages=dict(
                Counter(
                    r["status"]
                    for k, r in self.nodes.items()
                    if k.startswith("policy:")
                )
            ),
            gaps=dict(self.coverage),
            excluded=dict(self.excluded),
            recheck=dict(self.problems),
        )

    def review_list(self):
        """Only IDs already visible in this view. Withheld text stays out of diagnostics."""
        matched = {edge["source"] for edge in self.edges if edge["relation"] == "reads"}
        return dict(
            unmatched_readings=[
                k for k in self.nodes if k.startswith("reading:") and k not in matched
            ],
            unlinked_statements=[
                k for k, row in self.nodes.items() if row.get("status") == "unlinked"
            ],
            needs_review=[
                k
                for k, row in self.nodes.items()
                if row.get("status") in ("recheck", "review")
            ],
            quarantined_runs=[
                k
                for k, row in self.nodes.items()
                if k.startswith("run:")
                and row.get("status") in ("withdrawn", "quarantined")
            ],
        )

    def trace(self, query, depth):
        choices = {query} if query in self.nodes else self.aliases.get(query, set())
        if len(choices) != 1:
            raise ValueError(
                "Unknown, ambiguous or unavailable reference. Use memory search."
            )
        key = next(iter(choices))
        selected, frontier = set(), {key}
        for _ in range(depth):
            selected.update(frontier)
            neighbours = set()
            for e in self.edges:
                if e["source"] in frontier or e["target"] in frontier:
                    neighbours.update([e["source"], e["target"]])
            frontier = neighbours - selected
        selected.update(frontier)
        return dict(
            focus=key,
            nodes={k: self.nodes[k] for k in sorted(selected)},
            edges=[
                e
                for e in self.edges
                if e["source"] in selected and e["target"] in selected
            ],
        )

    def search(self, query, limit):
        text = query.casefold()
        hits = []
        for key, row in self.nodes.items():
            title = row.get("title", "")
            fields = [
                str(row.get(k, ""))
                for k in (
                    "claim",
                    "summary",
                    "limitation",
                    "restart",
                    "wiki_id",
                    "source",
                    "rule",
                    "action",
                    "after",
                )
            ]
            if text in key.casefold():
                score = 0
            elif text in title.casefold():
                score = 1
            elif any(text in s.casefold() for s in fields):
                score = 2
            else:
                continue
            hits.append((score, key))
        return dict(
            total=len(hits),
            matches=[
                dict(
                    id=k,
                    **{
                        f: self.nodes[k][f]
                        for f in (
                            "title",
                            "status",
                            "scope",
                            "audit",
                            "support",
                            "action",
                        )
                        if f in self.nodes[k]
                    },
                )
                for _, k in sorted(hits)[:limit]
            ],
        )


def build(root, actor=None, catalog=None):
    from forge_lineage_team import register_runs, connect_team

    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a workspace directory")
    state = read(root)
    view = View(root, state, actor or current(state))
    data, view.digest = _load(root)
    view.library(catalog, data)
    view.wiki(data.get("cards", []))
    if view.actor:
        register_runs(view)
    view.archive(data.get("lessons", []))
    if view.actor:
        connect_team(view)
    if read(root) != state:
        raise ValueError("Team records changed during memory query. Retry.")
    if _load(root)[1] != view.digest:
        raise ValueError("Reading snapshot changed during memory query. Retry.")
    return view


def register(commands):
    cmd = commands.add_parser(
        "memory", help="Inspect a read-only workspace evidence index"
    )
    cmd.add_argument(
        "action",
        nargs="?",
        choices=["status", "trace", "search", "check"],
        default="status",
    )
    cmd.add_argument("reference", nargs="?")
    cmd.add_argument("--root", type=Path, default=os.getenv("FORGE_WORKSPACE", "."))
    cmd.add_argument(
        "--catalog",
        default=os.getenv("FORGE_MEMORY_CATALOG"),
        help="Workspace-relative catalog JSON",
    )
    cmd.add_argument(
        "--as",
        dest="actor",
        help="Registered member. Defaults to the conversation binding.",
    )
    cmd.add_argument("--depth", type=int, choices=range(1, 5), default=2)
    cmd.add_argument("--limit", type=int, default=15)
    cmd.add_argument(
        "--record", metavar="CASE", help="Save returned IDs in an open usage case"
    )
    cmd.add_argument("--json", action="store_true")
    cmd.set_defaults(handler=run)


def _line(key, row):
    parts = [key]
    for field in ("status", "audit", "support", "action", "rule", "title", "scope"):
        if row.get(field):
            parts.append(f"{field} {row[field]}")
    return " · ".join(parts)


def run(args):
    if bool(args.reference and args.reference.strip()) != (
        args.action in ("trace", "search")
    ):
        raise ValueError("Provide one reference for trace or search only")
    if args.limit < 1:
        raise ValueError("Expected a positive limit")
    if getattr(args, "record", None) is not None:
        from forge_usage_sources import workspace

        view = workspace(args.root, args.actor, args.catalog)
    else:
        view = build(args.root, args.actor, args.catalog)
    result = view.overview()
    if args.action == "trace":
        result.update(view.trace(args.reference, args.depth))
    if args.action == "search":
        result.update(view.search(args.reference, args.limit))
    if args.action == "check":
        result["review"] = view.review_list()
    if getattr(args, "record", None) is not None:
        import forge_usage
        from forge_usage_sources import collect

        if args.action not in ("search", "trace"):
            raise ValueError("Use --record with memory search or trace")
        keys = (
            result["nodes"]
            if args.action == "trace"
            else [r["id"] for r in result["matches"]]
        )
        result["usage"] = forge_usage.record(
            view, args.record, "memory." + args.action, collect(view, keys)
        )
        if not args.json:
            forge_usage.print_record(result["usage"])
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "trace":
        print("Trace · " + result["focus"])
        for key, row in result["nodes"].items():
            print(_line(key, row))
            if row.get("source"):
                print("  " + row["source"])
            if key == result["focus"]:
                for field in ("claim", "summary", "limitation", "restart", "after"):
                    if row.get(field):
                        print(f"  {field} · {row[field]}")
        for e in result["edges"]:
            detail = f" · {e['count']} matched samples" if "count" in e else ""
            print(f"  {e['source']} → {e['relation']} → {e['target']}{detail}")
    elif args.action == "search":
        print(f"{result['total']} matches")
        for row in result["matches"]:
            print(_line(row["id"], row))
    else:
        print(
            "Read-only memory · "
            + (view.actor or "shared")
            + f" · board {view.state['revision']}"
        )
        print("Local snapshot · " + (view.digest or "absent"))
        for name in ("counts", "policy_stages", "gaps", "excluded", "recheck"):
            print(
                name
                + " · "
                + (", ".join(f"{k} {v}" for k, v in result[name].items()) or "none")
            )
        print(
            f"Wiki cards {result['wiki_cards']} · archived reports {result['archived']} · "
            f"registered runs {result['registered_runs']} · registered overlaps {result['overlap_pairs']}"
        )
        for kind, refs in result.get("review", {}).items():
            if refs:
                print(
                    kind
                    + " · "
                    + ", ".join(refs[: args.limit])
                    + (" …" if len(refs) > args.limit else "")
                )
    return int(args.action == "check" and bool(view.problems))
