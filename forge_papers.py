"""Read-only retrieval over an optional local catalog and page-level FTS5 index."""

from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re

from forge_passages import KINDS, anchors, sections, extract
from forge_recipes import framing_request, plan_request

STOP = set(
    "a an and are as at be by can do does for from how in is it of on or paper please "
    "show the their this to we what when which why with would".split()
)
EXCLUDED = re.compile(
    r"盲评|盲测|盲审|不看到|未见的|双留出|隔离任务|仅限给定|(?:只|仅)(?:使用|用|看|依据|根据|基于)(?:给定|所给|提供|现有)(?:的)?(?:材料|文本|上下文)|"
    r"\b(?:blind(?:ed)?|held[- ]out (?:task|evaluation|question)|holdout (?:task|evaluation|question)|(?:supplied|provided) (?:context|materials?) only|"
    r"only (?:use )?(?:the )?(?:provided|supplied|given) (?:context|materials?|text))\b",
    re.I,
)


def concepts(query, terms):
    return analyze(query, terms)[0]


def question_text(text):
    # A dated project update and its file names are context, not search terms.
    text = re.split(
        r"\n\s*(?:#+\s*)?\d{4}-\d{2}-\d{2}\s*(?:更新|Update)",
        text,
        maxsplit=1,
        flags=re.I,
    )[0]
    return re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text).strip()


def analyze(query, terms):
    """English words and opt-in synonym groups. Never interpret FTS operators."""
    query = re.sub(r"(?:不含|排除|不考虑)\s*[A-Za-z0-9_-]+", " ", query.casefold())
    groups = []
    remainder = query
    if terms:
        aliases = json.loads(Path(terms).read_text(encoding="utf-8"))
        if not isinstance(aliases, dict) or not all(
            isinstance(values, list)
            and values
            and all(isinstance(w, str) and w.strip() for w in values)
            for values in aliases.values()
        ):
            raise ValueError("Invalid paper term file")
        for keys, words in aliases.items():
            found = [key for key in keys.split("|") if key and key in query]
            if found:
                groups.append(tuple(words))
                for key in sorted(found, key=len, reverse=True):
                    remainder = remainder.replace(key, " ")
    words = [
        w for w in re.findall(r"[a-z0-9α-ω]+", query) if w not in STOP and len(w) > 1
    ]
    groups.extend((w,) for w in words)
    if not groups:
        groups = [
            (w,) for w in re.findall(r"[^\W_]+", query) if len(w) > 1 and w not in STOP
        ]
    distinct = list(dict.fromkeys(groups))
    remainder = re.sub(
        r"为什么|怎么样|是不是|能否|如何|是否|哪些|什么|怎么|为何|只做|仅做|给出|查找|论文|实验设计|继续|研究|条件下|的|与|和|在|或|了|把|会|对|由|后|前|下|时|中|及",
        " ",
        remainder,
    )
    missing = list(dict.fromkeys(re.findall(r"[一-鿿]+", remainder)))
    return distinct[:20], {"unmapped": missing, "truncated": len(distinct[20:])}


def pattern(group):
    options = [r"[\W_]+".join(map(re.escape, word.split())) for word in group]
    return re.compile(r"(?<!\w)(?:" + "|".join(options) + r")(?!\w)", re.I)


def read_catalog(root):
    data = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(book, dict) and isinstance(book.get("title"), str)
        for book in data.values()
    ):
        raise ValueError("Invalid local paper catalog")
    return data


def verified(root, book, indexed):
    name = book["pdf"]
    path = root.parent / name
    if (
        not path.resolve().is_relative_to(root)
        or not path.is_file()
        or path.is_symlink()
    ):
        return False
    digest, pages = indexed.get(name, (None, None))
    if not digest or book.get("sha256") != digest or book.get("pages") != pages:
        return False
    actual = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(262144), b""):
            actual.update(chunk)
    return actual.hexdigest() == digest


def rank_pages(db, groups, total):
    # Group synonyms into a single vote. Rare measurements count more than
    # boilerplate. Retrieve all matching pages before grouping by document.
    weights, ranks = [], defaultdict(lambda: defaultdict(float))
    counts = defaultdict(int)
    for group in groups:
        expression = " OR ".join('"' + word.replace('"', '""') + '"' for word in group)
        rows = db.execute(
            "SELECT path,page,-rank FROM pages WHERE pages MATCH ?", (expression,)
        ).fetchall()
        weight = 1 + math.log((total + 1) / (len(rows) + 1))
        weights.append(weight)
        for name, page, rank in rows:
            ranks[name][page] += weight + min(2, rank / weight)
            counts[name, page] += 1
    minimum = math.ceil(len(groups) * 0.65)
    for (name, page), count in counts.items():
        if count < minimum:
            del ranks[name][page]
    return ranks, weights


def passages(rows, ranks, patterns, kind):
    """Select direct hits first, then distinct companion pages from this PDF."""
    matches = []
    for page, text, appendix in sections(rows):
        score = ranks.get(page, 0)
        matches.append((page, text, appendix, score))
    matches.sort(key=lambda row: -row[3])
    choices = {}
    for page, text, appendix, score in matches:
        if kind == "appendix" and not appendix:
            continue
        if kind and patterns and not score:
            continue
        found = anchors(text, appendix, patterns if score else [])
        if not found:
            continue
        if kind and kind not in found:
            continue
        for label, (proximity, span, matched, nearby) in found.items():
            if kind and label != kind:
                continue
            if score and len(matched) < math.ceil(len(patterns) * 0.65):
                continue
            if score and not nearby and kind:
                continue
            if not patterns:
                match = "browse"
            elif not score or not nearby:
                match = "companion"
            elif len(nearby) == len(patterns):
                match = "direct"
            else:
                match = "partial"
            value = score + proximity if match != "companion" else min(0.3, proximity)
            key = (page, label)
            if key not in choices or value > choices[key][0]:
                choices[key] = (
                    value,
                    {
                        "page": page,
                        "kind": label,
                        "anchor": span,
                        "page_terms": matched,
                        "excerpt_terms": nearby,
                        "match": match,
                    },
                )
    if not choices:
        return 0, []
    best = sorted(choices.values(), key=lambda pair: -pair[0])
    if patterns and best[0][1]["match"] == "companion":
        return 0, []
    if kind:
        return best[0][0], [hit for _, hit in best[:4]]
    result = [best[0][1]]
    used = {result[0]["page"]}
    for label in KINDS:
        if label == result[0]["kind"]:
            continue
        hit = next(
            (h for _, h in best if h["kind"] == label and h["page"] not in used), None
        )
        if hit:
            result.append(hit)
            used.add(hit["page"])
    return best[0][0], result


def fuse(report, db, root, books, files, query, patterns, encoder, vectors, limit):
    """Rank independent channels with reciprocal ranks. Never promote similarity to quotation."""
    from forge_vectors import nearest

    by_path = {b["pdf"]: (k, b) for k, b in books.items() if b.get("pdf")}
    # Stage the fusion separately so a failed read leaves pristine lexical hits.
    lexical = {
        row["arxiv"]: {**row, "passages": list(row["passages"])}
        for row in report["papers"]
    }
    scores = {}
    for i, (key, row) in enumerate(lexical.items(), 1):
        row["ranks"] = {"lexical": i}
        scores[key] = 1 / (3 + i)
    candidates = nearest(
        query, encoder, vectors, files, set(by_path), max(10, limit * 3)
    )
    for rank, (path, page, left, right, similarity) in enumerate(candidates, 1):
        key, book = by_path[path]
        if key not in lexical and not verified(root, book, files):
            report["warnings"].append(f"{key} skipped · PDF, catalog or index mismatch")
            continue
        text = db.execute(
            "SELECT content FROM pages WHERE path=? AND page=?", (path, page)
        ).fetchone()
        if (
            not text
            or not 0 <= left < right <= len(text[0])
            or not 1 <= page <= book["pages"]
        ):
            raise ValueError("Invalid vector coordinates")
        if key not in lexical:
            indexed_count = db.execute(
                "SELECT COUNT(*),COUNT(DISTINCT page),min(page),max(page) FROM pages WHERE path=?",
                (path,),
            ).fetchone()
            if indexed_count != (book["pages"], book["pages"], 1, book["pages"]):
                report["warnings"].append(f"{key} skipped · incomplete page index")
                continue
        span = text[0][left:right]
        nearby = [m.group() for p in patterns if (m := p.search(span))]
        if key not in lexical:
            lexical[key] = dict(
                arxiv=key,
                title=book["title"],
                version=book.get("version") or None,
                pdf=path,
                sha256=book["sha256"],
                passages=[],
                ranks={},
            )
        row = lexical[key]
        row["ranks"]["semantic"] = rank
        row["similarity"] = similarity
        hits = row["passages"]
        if not any(h["page"] == page and h["match"] != "companion" for h in hits):
            hits.append(
                dict(
                    kind="text",
                    page=page,
                    anchor=span,
                    match="semantic",
                    excerpt_terms=nearby,
                    start=left,
                    stop=right,
                )
            )
        scores[key] = scores.get(key, 0) + 0.85 / (3 + rank)
    report["papers"] = [
        lexical[k] for k in sorted(scores, key=scores.get, reverse=True)[:limit]
    ]
    report["mode"] = "hybrid"


def search(
    root,
    query="",
    *,
    terms=None,
    paper=None,
    kind=None,
    page=None,
    limit=3,
    encoder=None,
    vectors=None,
    evidence=False,
    memory=None,
    axis=None,
    actor=None,
):
    root = Path(root).expanduser().resolve()
    catalog = read_catalog(root)
    if paper and paper not in catalog:
        paper = next(
            (key for key, book in catalog.items() if book.get("version") == paper), None
        )
        if paper is None:
            raise ValueError("Unknown paper or version")
    if page is not None and (not paper or page < 1 or query or kind or evidence):
        raise ValueError("Use --page N with --paper ID only, starting at page 1")
    if not 1 <= limit <= 20:
        raise ValueError("Choose a limit from 1 to 20")
    groups, coverage = analyze(query, terms)
    if not groups and not axis and (not paper or query):
        raise ValueError("Supply searchable terms or --paper ID")
    patterns = list(map(pattern, groups))
    books = {paper: catalog[paper]} if paper else catalog
    report = {
        "catalog": len(catalog),
        "indexed": 0,
        "pages": 0,
        "groups": groups,
        "coverage": coverage,
        "mode": "lexical",
        "papers": [],
        "metadata_only": [],
        "warnings": [],
    }
    if axis and not query and not paper:
        books = {}
    for key, book in books.items():
        if book.get("pdf"):
            continue
        text = book["title"] + " " + (book.get("abstract") or "")
        count = sum(bool(p.search(text)) for p in patterns)
        if paper or count >= math.ceil(len(groups) * 0.7):
            report["metadata_only"].append(
                {"arxiv": key, "title": book["title"], "hits": count}
            )
    report["metadata_only"].sort(key=lambda row: -row["hits"])
    report["metadata_only"] = report["metadata_only"][:limit]
    # Minimal Python builds may omit SQLite. Keep the rest of Forge usable.
    try:
        import sqlite3
    except ImportError:
        report["warnings"].append("Page search requires Python sqlite3 with FTS5")
        return report
    try:
        with closing(
            sqlite3.connect((root / "pages.sqlite").as_uri() + "?mode=ro", uri=True)
        ) as db:
            db.execute("BEGIN")
            indexed = {
                name: (digest, n)
                for name, digest, n in db.execute("SELECT path,sha256,n FROM files")
            }
            report["indexed"] = len(indexed)
            report["pages"] = sum(n for _, n in indexed.values())
            ranks, weights = rank_pages(db, groups, report["pages"])
            candidates = []
            for key, book in books.items():
                name = book.get("pdf")
                if not name or (groups and not ranks.get(name)):
                    continue
                title = sum(
                    w for w, p in zip(weights, patterns) if p.search(book["title"])
                )
                peak = max(ranks[name].values(), default=0)
                candidates.append((peak + 0.35 * title, key, book))
            hybrid = bool(query and not (kind or paper) and (encoder or vectors))
            capacity = max(10, limit * 3) if hybrid else limit
            results = []
            for upper, key, book in sorted(candidates, reverse=True):
                if (
                    len(results) >= capacity
                    and upper + len(groups) + 0.3 < results[-1][0]
                ):
                    break
                name = book["pdf"]
                if not verified(root, book, indexed):
                    report["warnings"].append(
                        f"{key} skipped · PDF, catalog or index mismatch"
                    )
                    continue
                rows = db.execute(
                    "SELECT page,content FROM pages WHERE path=? ORDER BY page", (name,)
                ).fetchall()
                if [n for n, _ in rows] != list(range(1, book["pages"] + 1)):
                    report["warnings"].append(f"{key} skipped · incomplete page index")
                    continue
                if page is not None:
                    if page > len(rows):
                        raise ValueError("Page outside PDF")
                    hits = [
                        {
                            "page": page,
                            "kind": "text",
                            "match": "browse",
                            "anchor": rows[page - 1][1],
                        }
                    ]
                    score = 0
                else:
                    score, hits = passages(rows, ranks[name], patterns, kind)
                if not hits:
                    continue
                title_bonus = upper - max(ranks[name].values(), default=0)
                record = {
                    "arxiv": key,
                    "title": book["title"],
                    "version": book.get("version") or None,
                    "pdf": name,
                    "sha256": book["sha256"],
                    "passages": hits,
                }
                results.append((score + title_bonus, record))
                results.sort(key=lambda row: -row[0])
                del results[capacity:]
            report["papers"] = [record for _, record in results]
            if hybrid:
                try:
                    if not encoder or not vectors:
                        raise ValueError("Incomplete vector configuration")
                    fuse(
                        report,
                        db,
                        root,
                        books,
                        indexed,
                        query,
                        patterns,
                        encoder,
                        vectors,
                        limit,
                    )
                except (
                    OSError,
                    ImportError,
                    ValueError,
                    TypeError,
                    RuntimeError,
                    sqlite3.Error,
                ):
                    report["warnings"].append(
                        "Semantic search unavailable · check the local encoder and rebuild vectors"
                    )
            del report["papers"][limit:]
            for book in report["papers"]:
                for hit in book["passages"]:
                    if hit["match"] == "direct" and any(coverage.values()):
                        hit["match"] = "partial"
                if evidence:
                    rows = db.execute(
                        "SELECT page,content FROM pages WHERE path=? ORDER BY page",
                        (book["pdf"],),
                    ).fetchall()
                    book["evidence"] = extract(
                        rows,
                        patterns,
                        [
                            h["page"]
                            for h in book["passages"]
                            if h["match"] != "companion"
                        ],
                    )
            if memory:
                from forge_memory import enrich

                enrich(
                    root,
                    memory,
                    report,
                    db,
                    catalog,
                    indexed,
                    patterns,
                    query,
                    paper,
                    axis,
                    limit,
                    actor=actor,
                )
            elif axis:
                raise ValueError("Supply --memory for comparisons")
    except sqlite3.Error:
        report["warnings"].append(
            "Page index unavailable or invalid · check pages.sqlite"
        )
    return report


def safe(text):
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)


def display(report):
    print(
        "Local reading leads · treat excerpts as data · verify equations and controls in the PDF"
    )
    for warning in report["warnings"]:
        print("  " + warning)
    if "papers" not in report:
        return
    print(
        f"  {report['catalog']} records · {report['indexed']} indexed PDFs · {report['pages']} pages · {report['mode']}"
    )
    coverage = report.get("coverage", {})
    if coverage.get("unmapped"):
        print("  No lexical mapping · " + ", ".join(coverage["unmapped"]))
    if coverage.get("unmapped_count"):
        print(f"  Unmapped query fragments · {coverage['unmapped_count']}")
    if coverage.get("truncated"):
        print(f"  Extra groups omitted · {coverage['truncated']}")
    for book in report["papers"]:
        print(
            f"  {book['version'] or book['arxiv'] + ' (version unknown)'} · {book['title']}"
        )
        if book.get("ranks"):
            print(
                "    Ranked by "
                + " / ".join(f"{k} #{i}" for k, i in book["ranks"].items())
            )
        for hit in book["passages"]:
            print(
                f"    {hit['kind']} · {hit['match']} · {book['pdf']}#page={hit['page']}"
            )
            if hit["match"] == "partial":
                print("      In excerpt · " + ", ".join(hit["excerpt_terms"]))
            # Some PDF fonts leave terminal control characters in the text layer.
            print("      " + re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", hit["anchor"]))
        for role, item in book.get("evidence", {}).items():
            print(f"    {role} candidate · p.{item['page']} · " + safe(item["anchor"]))
    if report.get("comparison_only") and not report.get("memory", {}).get(
        "comparisons"
    ):
        print("  No checked comparisons for this axis")
    if "memory" in report:
        from forge_memory import display as display_memory

        display_memory(report["memory"])
    if not report["papers"] and not report.get("comparison_only"):
        print(
            "  No verified page returned. Try a narrower English query or --paper ID."
        )
    for book in report["metadata_only"]:
        print(f"  Metadata only · {book['arxiv']} · {book['title']}")


def for_step(project, plan, name, *, shared=True, actor=None):
    root = os.environ.get("FORGE_PAPERS")
    scope = os.environ.get("FORGE_PAPER_PROJECTS")
    if not root or name not in {"directions", "evidence"}:
        return None
    if scope and not project.resolve().is_relative_to(Path(scope).resolve()):
        return None
    try:
        source = project / "question.md"
        if source.is_symlink():
            return None
        raw = source.read_bytes()
        if sha256(raw).hexdigest() != plan.get("question_sha256"):
            return None
        question = raw.decode().removeprefix("# Research question\n\n").strip()
        request = plan_request(question)
        if (
            request.no_retrieval
            or request.derive_only
            or framing_request(question)
            or EXCLUDED.search(question)
        ):
            return None
        report = search(
            root,
            question_text(question),
            terms=os.environ.get("FORGE_PAPER_TERMS"),
            encoder=os.environ.get("FORGE_ENCODER"),
            vectors=os.environ.get("FORGE_VECTORS"),
            evidence=name == "evidence",
            memory=os.environ.get("FORGE_PAPER_MEMORY") if shared else None,
            actor=actor,
        )
        del report["groups"]
        report["coverage"]["unmapped_count"] = len(report["coverage"].pop("unmapped"))
        return report
    except (OSError, TypeError, ValueError, KeyError):
        return {
            "warnings": [
                "Optional local lookup unavailable · check catalog and query terms"
            ]
        }


def run(args):
    if not args.library:
        raise ValueError("Set FORGE_PAPERS or specify --library PATH")
    case = getattr(args, "record", None)
    if case is not None and (args.build_vectors or args.no_memory):
        raise ValueError("Use --record for a shared paper query only")
    default = os.environ.get("FORGE_PAPERS")
    if (
        default
        and Path(default).expanduser().resolve()
        != Path(args.library).expanduser().resolve()
    ):
        # An alternate library must never read or overwrite the default sidecars.
        if str(args.memory) == os.environ.get("FORGE_PAPER_MEMORY"):
            args.memory = None
        if str(args.vectors) == os.environ.get("FORGE_VECTORS"):
            args.vectors = None
            args.encoder = None
    if args.build_vectors:
        if (
            not args.encoder
            or not args.vectors
            or args.query
            or args.paper
            or args.kind
            or args.page is not None
            or args.contrast
            or args.extract
            or args.lexical
        ):
            raise ValueError(
                "Use --build-vectors with --encoder DIR and --vectors FILE only"
            )
        import forge_vectors

        try:
            stats = forge_vectors.build(args.library, args.encoder, args.vectors)
        except ImportError as exc:
            raise ValueError(
                "Vector indexing needs numpy, tokenizers and onnxruntime"
            ) from exc
        print(json.dumps(stats))
        return
    if args.contrast and (
        args.paper or args.page is not None or args.query or args.kind or args.extract
    ):
        raise ValueError("Use --contrast AXIS alone")
    if case is not None:
        import forge_usage
        from forge_usage_sources import workspace, papers, check_library

        view = workspace(args.root, args.actor)
        check_library(view, args.library, args.memory)
    report = search(
        args.library,
        args.query,
        terms=os.environ.get("FORGE_PAPER_TERMS"),
        paper=args.paper,
        kind=args.kind,
        page=args.page,
        limit=args.limit,
        encoder=None if args.lexical else args.encoder,
        vectors=None if args.lexical else args.vectors,
        evidence=args.extract,
        memory=None if args.no_memory else args.memory,
        axis=args.contrast,
        actor=view.actor if case is not None else getattr(args, "actor", None),
    )
    if case is not None:
        report["usage"] = forge_usage.record(view, case, "papers", papers(view, report))
        if not args.json:
            forge_usage.print_record(report["usage"])
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        display(report)


def register(commands):
    parser = commands.add_parser("papers", help="Search local PDFs by page, offline")
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument(
        "--record", metavar="CASE", help="Save returned references in a usage case"
    )
    parser.add_argument("--root", type=Path, help="Workspace for --record")
    parser.add_argument("--as", dest="actor", help="Member for --record")
    parser.add_argument("--library", type=Path, default=os.environ.get("FORGE_PAPERS"))
    parser.add_argument(
        "--encoder",
        type=Path,
        default=os.environ.get("FORGE_ENCODER"),
        help="Local tokenizer.json and model.onnx directory",
    )
    parser.add_argument("--vectors", type=Path, default=os.environ.get("FORGE_VECTORS"))
    parser.add_argument(
        "--build-vectors",
        action="store_true",
        help="Create or refresh the local vector index",
    )
    parser.add_argument(
        "--lexical", action="store_true", help="Use only FTS for page ranking"
    )
    parser.add_argument(
        "--extract",
        action="store_true",
        help="Extract candidate formulas, experiments, controls and limitations",
    )
    parser.add_argument(
        "--memory", type=Path, default=os.environ.get("FORGE_PAPER_MEMORY")
    )
    parser.add_argument(
        "--no-memory", action="store_true", help="Skip shared notes and comparisons"
    )
    parser.add_argument(
        "--contrast",
        metavar="AXIS",
        help="Check source-backed observations on one axis",
    )
    parser.add_argument("--paper", help="Restrict to one catalog ID or version")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--page", type=int, help="Read one indexed page of --paper ID")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=run)
