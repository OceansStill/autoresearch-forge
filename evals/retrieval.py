"""Offline retrieval evaluation. Never inject a target ID, answer or note into the query."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import mean

import forge_papers


def validate(library, cases):
    catalog = forge_papers.read_catalog(library)
    queries = set()
    if not isinstance(cases, list) or not cases:
        raise ValueError("Supply at least one labeled request")
    with closing(
        sqlite3.connect((library / "pages.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        files = {k: (h, n) for k, h, n in db.execute("SELECT path,sha256,n FROM files")}
        for case in cases:
            query = case["query"].casefold().strip()
            if not query or query in queries:
                raise ValueError("Empty or repeated query")
            queries.add(query)
            book = catalog[case["paper"]]
            if (
                not book.get("pdf")
                or book["sha256"] != case["sha256"]
                or not forge_papers.verified(library, book, files)
            ):
                raise ValueError("Missing or changed reference document")
            page = db.execute(
                "SELECT content FROM pages WHERE path=? AND page=?",
                (book["pdf"], case["page"]),
            ).fetchone()
            needle = " ".join(case["anchor"].split())
            if not needle or not page or needle not in " ".join(page[0].split()):
                raise ValueError("Missing reference passage")


def scores(cases, ranked):
    if len(cases) != len(ranked) or not cases:
        raise ValueError("Missing retrieval results")
    ranks = []
    pages = []
    for case, candidates in zip(cases, ranked):
        if len(candidates) > 3 or len({r["paper"] for r in candidates}) != len(
            candidates
        ):
            raise ValueError("Supply up to three distinct papers")
        rank = next(
            (i for i, r in enumerate(candidates, 1) if r["paper"] == case["paper"]),
            None,
        )
        ranks.append(rank)
        pages.append(bool(rank and case["page"] in candidates[rank - 1]["pages"]))
    return dict(
        cases=len(cases),
        top1=ranks.count(1),
        top3=sum(map(bool, ranks)),
        page_in_top3=sum(pages),
        mrr_at_3=round(mean(1 / r if r else 0 for r in ranks), 4),
        details=[
            dict(case=i, rank=r, page_hit=p)
            for i, (r, p) in enumerate(zip(ranks, pages), 1)
        ],
    )


def run(cases, library, terms, encoder=None, vectors=None):
    ranked = []
    for row in cases:
        report = forge_papers.search(
            library,
            row["query"],
            terms=terms,
            limit=3,
            encoder=encoder,
            vectors=vectors,
        )
        if report["warnings"]:
            raise ValueError(report["warnings"])
        ranked.append(
            [
                dict(
                    paper=b["arxiv"],
                    pages=[
                        p["page"]
                        for p in b["passages"]
                        if p["match"] not in ("companion", "browse")
                    ],
                )
                for b in report["papers"]
            ]
        )
    return scores(cases, ranked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--terms", type=Path)
    parser.add_argument("--encoder", type=Path)
    parser.add_argument("--vectors", type=Path)
    args = parser.parse_args()
    if bool(args.encoder) != bool(args.vectors):
        parser.error("Provide --vectors and --encoder together")
    library = args.library.resolve()
    raw = args.cases.read_bytes()
    cases = json.loads(raw)
    validate(library, cases)
    output = dict(
        suite_sha256=sha256(raw).hexdigest(),
        catalog_sha256=sha256((library / "catalog.json").read_bytes()).hexdigest(),
        terms_sha256=sha256(args.terms.read_bytes()).hexdigest()
        if args.terms
        else None,
    )
    output["lexical"] = run(cases, library, args.terms)
    if args.encoder:
        output["hybrid"] = run(cases, library, args.terms, args.encoder, args.vectors)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
