"""Read a pinned LLM Phenomena Atlas snapshot. Only the explicit fetch command uses a network."""

import argparse
import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import unicodedata

REPOSITORY = "https://github.com/OceansStill/llm-phenomena-atlas"
PIN = "082dfd947e4a6d970684adcde3083bd5eb058208"
GUIDES = ("open-questions.md", "differential-diagnosis.md", "phenomena-relations.md")
FILES = ("phenomena.csv", "README.zh-CN.md", "diagnostics.md", "papers.md", *GUIDES)
ANCHOR = re.compile(r'<a id="([a-z0-9-]+)"></a>')
PAPER = re.compile(r"\*\*\[(.*?)\]\((https://[^\s]+?)\)\*\*")
FIELDS = (
    "topic",
    "name",
    "summary",
    "object_of_study",
    "observation",
    "how_to_measure",
    "evidence_scope",
    "primary_sources",
    "entry",
    "related_entries",
    "diagnostics",
)


def revision(value=None):
    value = value or os.environ.get("FORGE_ATLAS_REVISION") or PIN
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Atlas needs a full lowercase 40-character commit ID")
    return value


def cache_path(sha):
    home = Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache").expanduser()
    return home / "autoresearch-forge" / "atlas" / sha


def _read_snapshot(repo, sha):
    """No checkout, working-tree edits, project input or implicit partial-clone fetch."""
    if not repo.is_dir():
        raise ValueError(
            "Atlas snapshot unavailable. Use 'atlas fetch' or set FORGE_ATLAS_REPO."
        )
    result = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(repo),
            "archive",
            "--format=tar",
            sha,
            "--",
            *FILES,
            "phenomena/",
        ],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"),
        capture_output=True,
    )
    if result.returncode:
        raise ValueError(
            f"Cannot read Atlas commit {sha}. Check the local repository and revision."
        )
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as tar:
        docs = {
            item.name: tar.extractfile(item).read().decode("utf-8-sig")
            for item in tar
            if item.isfile()
            and (item.name in FILES or re.fullmatch(r"phenomena/[\w-]+\.md", item.name))
        }
    if not set(FILES).issubset(docs):
        raise ValueError("Incomplete Atlas snapshot")
    return docs


def load(repo=None, rev=None):
    sha = revision(rev)
    path = Path(
        repo or os.environ.get("FORGE_ATLAS_REPO") or cache_path(sha)
    ).expanduser()
    return Atlas(_read_snapshot(path.resolve(), sha), sha)


def fetch(rev=None):
    """Download only the named public revision into a new local bare repository."""
    sha = revision(rev)
    target = cache_path(sha)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            root = Path(tmp) / "snapshot"
            subprocess.run(["git", "init", "-q", "--bare", str(root)], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "fetch",
                    "-q",
                    "--no-tags",
                    "--depth=1",
                    REPOSITORY + ".git",
                    sha,
                ],
                check=True,
                env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
            )
            subprocess.run(
                ["git", "-C", str(root), "update-ref", "refs/atlas/snapshot", sha],
                check=True,
            )
            load(root, sha)
            root.rename(target)
    return load(target, sha)


def _sections(file, text):
    blocks = ANCHOR.split(text)
    for key, content in zip(blocks[1::2], blocks[2::2]):
        yield f"{file}#{key}", content.strip()


def _terms(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    words = set(re.findall(r"[a-z0-9]{2,}", text))
    words -= set(
        "an and are at by can could did do does for from how in is it of on or the this to was what when which why with more after before despite".split()
    )
    for span in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(span[i : i + 2] for i in range(len(span) - 1))
    for group in (
        {"looped", "loop", "recurrent", "recurrence", "iterations", "迭代", "循环"},
        {"correct", "accuracy", "正确", "准确"},
        {"orbit", "orbits", "轨道", "绕行"},
        {"activation", "activations", "激活"},
        {"sinks", "sink", "汇聚", "黑洞"},
        {"gradient", "gradients", "梯度"},
    ):
        if group & words:
            words.update(group)
    return words


class Atlas:
    def __init__(self, docs, sha):
        self.sha = revision(sha)
        self.base = f"{REPOSITORY}/blob/{self.sha}/"
        self.sections = {}
        self.papers = {}
        self.guides = {}
        self.rows = {}
        for file in ("diagnostics.md", "papers.md", *GUIDES):
            for ref, body in _sections(file, docs[file]):
                if ref in self.sections or not body:
                    raise ValueError(f"Invalid Atlas section {ref}")
                title = body.splitlines()[0].lstrip("# ")
                if file == "papers.md":
                    match = PAPER.search(body)
                    if not match or match[2] in self.papers:
                        raise ValueError(f"Invalid Atlas paper {ref}")
                    title = match[1]
                    self.papers[match[2]] = ref
                if file in GUIDES:
                    self.guides[ref] = set(
                        re.findall(r"\]\(([\w/-]+\.md#[\w-]+)\)", body)
                    )
                self.sections[ref] = dict(title=title, text=body, url=self.base + ref)

        labels = dict(
            re.findall(
                r"^\| \[.*?\]\((phenomena/[^)]+)\) \| (.*?) \|",
                docs["README.zh-CN.md"],
                re.M,
            )
        )
        anchors = {
            ref: body
            for file, text in docs.items()
            if file.startswith("phenomena/")
            for ref, body in _sections(file, text)
        }
        rows = csv.DictReader(io.StringIO(docs["phenomena.csv"]))
        if not set(FIELDS).issubset(rows.fieldnames or ()):
            raise ValueError("Atlas CSV fields missing")
        for row in rows:
            if any(not (row.get(field) or "").strip() for field in FIELDS):
                raise ValueError("Missing field in Atlas row")
            ref = row["entry"]
            key = ref.split("#")[-1]
            if key in self.rows or ref not in anchors:
                raise ValueError(f"Duplicate or unresolved Atlas entry {ref}")
            data = {field: row[field] for field in FIELDS}
            for field in ("primary_sources", "related_entries", "diagnostics"):
                data[field] = row[field].split()
            self.rows[key] = dict(
                data, id=key, zh=labels.get(ref, ""), url=self.base + ref
            )
            self.sections[ref] = dict(
                title=row["name"], text=anchors[ref], url=self.base + ref
            )
        if not self.rows:
            raise ValueError("Empty Atlas snapshot")
        refs = {r["entry"] for r in self.rows.values()}
        self.edges = []
        for key, row in self.rows.items():
            if (
                set(row["related_entries"]) - refs
                or set(row["primary_sources"]) - self.papers.keys()
                or any(
                    not ref.startswith("diagnostics.md#") or ref not in self.sections
                    for ref in row["diagnostics"]
                )
            ):
                raise ValueError(f"Unresolved link for Atlas entry {key}")
            self.edges.extend(
                (key, ref.split("#")[-1]) for ref in row["related_entries"]
            )
        for ref, links in self.guides.items():
            if links - refs - self.sections.keys():
                raise ValueError(f"Unresolved Atlas guide link in {ref}")

    def stats(self):
        return dict(
            repository=REPOSITORY,
            revision=self.sha,
            phenomena=len(self.rows),
            diagnostics=sum(k.startswith("diagnostics.md#") for k in self.sections),
            papers=len(self.papers),
            direct_papers=len(
                {p for r in self.rows.values() for p in r["primary_sources"]}
            ),
            directed_links=len(self.edges),
            diagnostic_links=sum(len(r["diagnostics"]) for r in self.rows.values()),
            open_questions=sum(k.startswith("open-questions.md#") for k in self.guides),
        )

    def search(self, query, limit=6):
        if limit < 1 or not query.strip():
            raise ValueError("Use a nonempty query and a positive limit")
        words = _terms(query)
        hits = []
        for key, row in self.rows.items():
            label = f"{key} {row['name']} {row['zh']}"
            score = 8 * len(words & _terms(label))
            score += 3 * len(
                words
                & _terms(
                    " ".join(
                        row[f] for f in ("object_of_study", "observation", "summary")
                    )
                )
            )
            score += len(
                words
                & _terms(
                    " ".join(
                        row[f] for f in ("topic", "how_to_measure", "evidence_scope")
                    )
                )
            )
            score += len(
                words
                & _terms(
                    " ".join(
                        self.sections[self.papers[url]]["title"]
                        for url in row["primary_sources"]
                    )
                )
            )
            if query.casefold().strip() in (
                key,
                row["name"].casefold(),
                row["entry"],
                row["zh"],
            ):
                score += 1000
            if score:
                hits.append((score, key))
        return [
            {f: self.rows[key][f] for f in ("id", "name", "zh", "summary", "url")}
            for _, key in sorted(hits, key=lambda pair: (-pair[0], pair[1]))[:limit]
        ]

    def connect(self, keys):
        keys = list(dict.fromkeys(keys))
        if not keys or set(keys) - self.rows.keys():
            raise ValueError("Select Atlas IDs from 'atlas search' or 'atlas list'")
        rows = [self.rows[key] for key in keys]
        # A single anchor shows both neighborhoods. A comparison keeps edges among selected nodes.
        edges = [
            (a, b)
            for a, b in self.edges
            if (a in keys and b in keys) or (len(keys) == 1 and keys[0] in (a, b))
        ]
        sources = {}
        for row in rows:
            for ref in (
                row["entry"],
                *row["diagnostics"],
                *(self.papers[url] for url in row["primary_sources"]),
            ):
                sources.setdefault(ref, []).append(row["id"])

        def link(ref):
            return dict(ref=ref, title=self.sections[ref]["title"], url=self.base + ref)

        guides = [
            dict(link(ref), via=sorted(links & sources.keys()))
            for ref, links in self.guides.items()
            if links & sources.keys()
        ]
        return dict(
            repository=REPOSITORY,
            revision=self.sha,
            entries=rows,
            edges=edges,
            diagnostics=[
                dict(link(k), entries=ids)
                for k, ids in sources.items()
                if k.startswith("diagnostics.md#")
            ],
            papers=[
                dict(link(k), primary_url=url, entries=sources[k])
                for url, k in self.papers.items()
                if k in sources
            ],
            guides=guides,
        )


def markdown(data):
    lines = [
        "# Atlas reading notes",
        "",
        f"[LLM Phenomena Atlas]({data['repository']}/tree/{data['revision']}) · `{data['revision']}`",
        "Reported observations and reading leads only. Check primary sources before making a claim. Cross-links carry no causal direction.",
    ]
    for row in data["entries"]:
        lines.extend(
            [
                "",
                f"## [{row['name']}]({row['url']})",
                row["summary"],
                "",
                f"- **Object** · {row['object_of_study']}",
                f"- **Observation** · {row['observation']}",
                f"- **Measurement** · {row['how_to_measure']}",
                f"- **Evidence scope** · {row['evidence_scope']}",
            ]
        )
    lines.extend(["", "## Directed Atlas references"])
    lines.extend(
        [f"- {a} → {b}" for a, b in data["edges"]]
        or ["No direct edge among these entries."]
    )
    for key, title in (
        ("diagnostics", "Measurements and interventions"),
        ("papers", "Primary sources"),
        ("guides", "Related controls, comparisons and open questions"),
    ):
        items = data[key]
        if not items:
            continue
        lines.extend(["", f"## {title}"])
        for item in items:
            reason = ", ".join(item.get("via") or item["entries"])
            lines.append(
                f"- [{item['title']}]({item.get('primary_url', item['url'])}) · {item['ref']} · {reason}"
            )
    return "\n".join(lines) + "\n"


def browse(atlas, output):
    """Render a self-contained public index without reading project files."""
    root = Path(__file__).resolve().parent
    template = root / "atlas_view.html"
    if not template.is_file():
        template = root / "adapters/forge-atlas/atlas_view.html"
    data = dict(stats=atlas.stats(), cards={})
    for key in atlas.rows:
        record = atlas.connect([key])
        data["cards"][key] = dict(record, note=markdown(record))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    html = template.read_text(encoding="utf-8").replace("__ATLAS_DATA__", payload)
    with output.expanduser().open("x", encoding="utf-8") as file:
        file.write(html)
    print(f"Saved local Atlas browser · {output}")


def run(args):
    atlas = (
        fetch(args.revision)
        if args.action == "fetch"
        else load(args.repo, args.revision)
    )
    action = args.action
    if action == "browse":
        return browse(atlas, args.output)
    if action in ("check", "fetch"):
        data = atlas.stats()
    elif action == "search":
        data = atlas.search(args.query, args.limit)
    elif action == "list":
        data = [
            {k: r[k] for k in ("id", "name", "zh", "summary", "url")}
            for r in atlas.rows.values()
        ]
    elif action == "show" and args.id in atlas.sections:
        data = atlas.sections[args.id]
        if not args.json:
            print(data["url"], data["text"], sep="\n\n")
            return
    else:
        data = atlas.connect(args.ids if action == "connect" else [args.id])
        if getattr(args, "save_to", None):
            args.save(args.save_to, data, markdown(data))
            return
        if not args.json:
            print(markdown(data), end="")
            return
    if args.json or isinstance(data, dict):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for item in data:
            print(f"{item['id']} · {item['name']} · {item['zh'] or item['summary']}")
        if not data:
            print("No lexical match. Try an Atlas name or 'atlas list'.")


def register(commands, save=None):
    atlas = commands.add_parser(
        "atlas", help="Read a pinned LLM Phenomena Atlas snapshot"
    )
    actions = atlas.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("fetch", "Cache one public revision"),
        ("check", "Validate local data and count links"),
        ("browse", "Write a new, standalone HTML browser for the pinned entries"),
        ("list", "List entry IDs"),
        ("search", "Search local English and Chinese terms"),
        ("show", "Read an entry or a file.md#anchor section"),
        ("connect", "Compare entries, diagnostics and sources"),
    ):
        cmd = actions.add_parser(action, help=help_text)
        cmd.set_defaults(handler=run)
        cmd.add_argument("--revision", help="Full Atlas commit SHA")
        if action != "fetch":
            cmd.add_argument("--repo", type=Path, help="Local Atlas Git repository")
        if action == "browse":
            cmd.add_argument("output", type=Path, metavar="NEW_FILE.html")
            continue
        output = cmd.add_mutually_exclusive_group()
        output.add_argument("--json", action="store_true")
        if action == "search":
            cmd.add_argument("query")
            cmd.add_argument("--limit", type=int, default=6)
        if action == "show":
            cmd.add_argument("id")
        if action == "connect":
            cmd.add_argument("ids", nargs="+")
            if save:
                cmd.set_defaults(save=save)
                output.add_argument(
                    "--save-to",
                    type=Path,
                    metavar="PROJECT",
                    help="Save local, question-bound Wiki references",
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    register(parser.add_subparsers(required=True))
    options = parser.parse_args()
    try:
        options.handler(options)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Atlas error · {exc}\n")
