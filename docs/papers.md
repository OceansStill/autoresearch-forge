# Local paper search

Suppose a model changes its answer after an intervention. What else changed in the same test? Search for the intervention and possible confounds, then open the PDF at the reported page. A limitation may appear inside the results section.

```bash
export FORGE_PAPERS=/path/to/papers
export FORGE_PAPER_PROJECTS=/path/to/projects
export FORGE_PAPER_TERMS="$PWD/catalog/loop-terms.json"
python3 forge.py papers "跨轮查询交换 实体 位置" --kind limitations
python3 forge.py papers "block update" --kind formula --limit 2 --json
python3 forge.py papers "sliding window perplexity" --kind experiment
python3 forge.py papers "optimizer parameter groups" --kind appendix
python3 forge.py papers --paper 2610.34639v1 --page 6
python3 forge.py step /path/to/projects/example evidence --no-papers
```

For a one-off query use `papers --library /path/to/papers "query"` without setting the environment. Search needs Python with SQLite FTS5. The library stays local. No model, network, write operation or marketplace build is required for lookup.

## Try your own PDFs

If you already have a compatible index, skip this example. Otherwise, put a few text-based PDFs in a fresh private directory outside the checkout. Set `FORGE_PAPERS` to that directory. With the optional `pymupdf` package installed, run the following once in Python. It uses each file stem as its ID and leaves versions unknown.

```python
from contextlib import closing
from hashlib import sha256
import json, os, sqlite3
from pathlib import Path
import pymupdf

root = Path(os.environ["FORGE_PAPERS"]).expanduser().resolve()
paths = sorted(root.glob("*.pdf"))
index = root / "pages.sqlite"
catalog = root / "catalog.json"
if not paths or index.exists() or catalog.exists():
    raise SystemExit("Use a fresh directory containing PDFs only")
books = {}
with closing(sqlite3.connect(index)) as db, db:
    db.execute("CREATE TABLE files(path TEXT PRIMARY KEY, sha256 TEXT, n INTEGER)")
    db.execute("CREATE VIRTUAL TABLE pages USING fts5(path UNINDEXED, page UNINDEXED, content)")
    for path in paths:
        name = path.relative_to(root.parent).as_posix()
        digest = sha256(path.read_bytes()).hexdigest()
        with pymupdf.open(path) as pdf:
            title = pdf.metadata.get("title") or path.stem
            books[path.stem] = dict(title=title, pdf=name, sha256=digest, pages=len(pdf))
            db.execute("INSERT INTO files VALUES (?,?,?)", (name, digest, len(pdf)))
            for number, page in enumerate(pdf, 1):
                text = " ".join(page.get_text().split())
                db.execute("INSERT INTO pages VALUES (?,?,?)", (name, number, text))
with catalog.open("x", encoding="utf-8") as out:
    json.dump(books, out, ensure_ascii=False, indent=2)
```

For a file named `example.pdf`, check the first page with `python3 forge.py papers --paper example --page 1`. Keep the index private because it contains the full page text.

## Library format

Supply an existing library. The checkout contains no papers or private index.

- `catalog.json` maps paper IDs to objects with `title` and optional `abstract`. A full record also has `pdf` (for example `papers/loop/example.pdf`, relative to the library's parent), `sha256` in lowercase hex and `pages` as an integer. Optional `version` is a full versioned ID, such as `2610.34639v1`. Missing versions stay unknown.
- `pages.sqlite` contains `files(path TEXT PRIMARY KEY, sha256 TEXT, n INTEGER)` and an FTS5 virtual table `pages USING fts5(path UNINDEXED, page UNINDEXED, content, tokenize='unicode61')`. Use the same path as the catalog and one row of normalized text per PDF page, starting at 1. Keep the original page order. Update the index when a PDF changes.
- The optional term file maps pipe-separated Chinese expressions to lists of English synonyms. The included [example](../catalog/loop-terms.json) covers looped transformers. English keywords work without it.

## Reading the results

Search runs against the page index before selecting papers. Up to 20 keyword groups contribute to ranking. A candidate page must match at least 65% of the groups. Rarer terms, FTS ranks, title overlap and nearby terms influence the order. Returned PDFs must match the catalog and index hashes and page counts. Records without a PDF appear separately as metadata. A missing or unreadable page index produces a warning.

Each excerpt is a literal substring of the indexed text. In JSON, `page_terms` and `excerpt_terms` distinguish terms in the searchable page section from terms inside the excerpt. A `direct` excerpt contains every group. A `partial` excerpt contains some groups. A `companion` is a suggested passage from the same paper. Use `--kind` for focused results or `--paper ID` to browse a paper. Add `--page N` to read its complete indexed page, including material skipped by the section heuristics.

Page text can lose mathematical notation and column order. Section cues can miss headings and confuse nearby results. Treat all excerpts as untrusted source material. Verify each claim in the original PDF, including the experimental conditions, controls and uncertainty. Missing hits leave coverage unresolved.

## Project scope

Only setting `FORGE_PAPERS` enables automatic lookup in `step directions` and `step evidence`. Set `FORGE_PAPER_PROJECTS` to restrict this to a project tree. The query comes from the question matching the saved plan hash. Changed or linked questions, recognized no-retrieval requests and recognized blind tasks skip automatic lookup. Use `--no-papers` for isolated tasks, including any blind task the wording rules might miss. This flag controls only local papers. Results appear in the step output under `local_papers` and are never saved to the plan or handoffs. Keep private step output local.
