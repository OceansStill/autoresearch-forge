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

For a one-off query use `papers --library /path/to/papers "query"` without setting the environment. Search needs Python with SQLite FTS5. The library stays local. Keyword search needs no model or network. Searches never build an index or write back to a project.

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

Each excerpt is a literal substring of the indexed text. In JSON, `page_terms` and `excerpt_terms` distinguish terms in the searchable page section from terms inside the excerpt. A `direct` excerpt contains every group and the parser flagged no unmapped Chinese fragments or truncated groups. This checks lexical coverage only. A `partial` excerpt contains some groups. A `companion` is a suggested passage from the same paper. Use `--kind` for focused results or `--paper ID` to browse a paper. Add `--page N` to read its complete indexed page, including material skipped by the section heuristics.

Page text can lose mathematical notation and column order. Section cues can miss headings and confuse nearby results. Treat all excerpts as untrusted source material. Verify each claim in the original PDF, including the experimental conditions, controls and uncertainty. Missing hits leave coverage unresolved.

## Project scope

Only setting `FORGE_PAPERS` enables automatic lookup in `step directions` and `step evidence`. Set `FORGE_PAPER_PROJECTS` to restrict this to a project tree. The query comes from the question matching the saved plan hash. Changed or linked questions, recognized no-retrieval requests and recognized blind tasks skip automatic lookup. Use `--no-papers` for isolated tasks, including any blind task the wording rules might miss. This flag also disables the attached vector search, reading snapshot and comparison hints. Atlas and ordinary project handoffs are separate. Results appear in the step output under `local_papers` and are never saved to the plan or handoffs. Keep private step output local.

## Search by meaning

For example, an English study may describe a decrease in agreement without using the term in a Chinese question. An optional second ranker searches across languages. It can find a passage when the lexical filter has no hits. A `semantic` result is a reading lead. For exact evidence inspect its indexed text and original page.

Use a trusted local folder with `tokenizer.json` and `model.onnx`. The encoder must accept integer token IDs, attention masks and optional token types, returning per-token embeddings suitable for mean pooling. The optional Python packages are NumPy, tokenizers and onnxruntime. Use CPU execution. For a compatible example see [multilingual MiniLM](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/tree/2c4055b12046f11709e9df2c122e59ffbdc2f900). Use its tokenizer and save `onnx/model_quantized.onnx` as `model.onnx`. No model downloader runs inside Forge.

```bash
export FORGE_ENCODER=/private/encoder
export FORGE_VECTORS=/private/vectors.sqlite
python3 forge.py papers --build-vectors
python3 forge.py papers "finite step failure" --extract --json
python3 forge.py papers "finite step failure" --lexical --no-memory --json
```

The builder uses 128-token windows with 16 tokens of overlap in searchable sections, including appendices. It checks each PDF before replacing a dedicated index. Query and passage embeddings use masked mean pooling and unit normalization. Each document contributes its best window above the cosine similarity floor of 0.35. Ranking adds `1/(3 + lexical rank)` and `0.85/(3 + semantic rank)` for the channels that retrieved the document. These are heuristics. Scores are not probabilities. Single-paper, single-page and `--kind` requests stay lexical. A missing dependency or incompatible manifest gives a warning and lexical fallback. Rebuild after changing a PDF, text extractor, tokenizer or model.

### Inspect evidence

`--extract` and the automatic `evidence` step add up to one candidate per role for each retrieved paper. Formula, experiment, control and limitation cues are found independently. Fields include the literal excerpt, cue, table or figure references, metrics, possible conditions, page, and zero-based start and exclusive stop offsets into the indexed page. The enclosing record carries the version, path and digest. Check `matched_groups` before connecting an excerpt to your question. A control or caveat elsewhere in the same paper may concern another experiment. Inspect the PDF for equations, table alignment, treatment assignment and uncertainty. Missing roles remain absent.

## Share selected readings

An optional snapshot indexes only the approved Wiki paper directories and reviewed records supplied to the builder. Use a private output location outside the checkout. The Wiki importer uses PyYAML. Paths for Wiki directories, sources and check files are relative to the parent of the paper library.

```bash
export FORGE_PAPER_MEMORY=/private/readings.json
python3 -m forge_memory --library "$FORGE_PAPERS" --output "$FORGE_PAPER_MEMORY" \
  --wiki study-a/research-wiki/papers --wiki study-b/research-wiki/papers \
  --reviewed /private/checked.json
python3 forge.py papers "history length"
python3 forge.py papers --contrast history_length --json
```

Omit `--reviewed` for reading cards alone. Each Markdown card uses YAML front matter with `type: paper`, a title and optional `external_ids.arxiv`. Leads link by identifier or a unique normalized title. Unmatched cards remain searchable as notes. The catalog and full-text count do not change. Never include held-out questions, unseen judgments or private author workspaces. Use `--no-memory` for an isolated PDF query and `step --no-papers` for an isolated stage.

The optional JSON object accepts three lists. Each record includes a relative `source` file name and its `sha256`. Use `checks` for a mapping of additional relative audit paths to SHA-256 digests. The snapshot is a trusted local export. Its creator is responsible for the judgments. Forge verifies referenced bytes before surfacing entries.

| List | Required fields in addition to source and digest | How to read it |
| --- | --- | --- |
| `anchors` | `paper`, `pdf_sha256`, `page`, `anchor` | With `--extract`, checked quotations from these pages appear in `memory.checked_pages`. They have no effect on ranking or evaluation. |
| `lessons` | `audit`, `title`, `summary`, `scope`, `verdict`, `action` | Only `pass` and `warn` are eligible. Preserve restrictions in `limitation` and reopening conditions in `restart`. |
| `observations` | `paper`, `pdf_sha256`, `page`, `anchor`, `axis`, `metric`, `setting`, `finding`, `direction` | Use a common treatment and comparator for an axis. Specify sample, intervention, baseline and training conditions. An optional boolean `uncertain` prevents declaring a directional conflict. |

For example, compare a longer history against the same short window with a second branch enabled and disabled. Use the same axis and metric for both. `higher` and `lower` describe the measured value, including losses. A lower loss in one setting and a higher loss in another flag a possible interaction. Check uncertainty, budget, controls and scale before drawing a conclusion. `flat`, `conditional` and `unknown` keep weaker observations distinct. Comparisons require matching source digests and both page anchors. They never alter a project decision.

### When a source changes

Suppose a project shared a reading yesterday. Adding `.no-share` to its directory hides that reading on the next query, including any copy offered as a related reading. Withdrawing a registered run also hides its reviewed lesson. Neither change requires rebuilding the snapshot, PDF index or vectors. Replace the snapshot to remove old text from disk or to include newly reviewed material. Keep previous exports private.

Each `papers` query uses the shared view of the [team board](team.md) under the library's parent, even in a bound conversation. It excludes independent records, private manuscript files, linked paths, personal agent directories, recognized blind or restricted questions and projects whose question no longer matches their saved plan. These checks also apply to supporting files, both sides of comparisons and curated page references. A missing board is supported. Keep using `.no-share` for any project the wording checks might miss.

The `forge-readings-v1` format still accepts manual records. A lesson can also include `run`, `study`, `idea`, `experiment`, `plan` and `plan_sha256`. Use the original workspace-relative plan path. For instance, a report at `research_runs/trial/CLAIMS_FROM_RESULTS.md` belongs with `research_runs/trial/aris-plan.json`, even when its board ID differs from `trial`. Supply the plan digest directly or in `checks`. Include any linked `wiki` file in `checks` as well.

Before displaying a match, Forge rechecks its source, frozen inputs and related team publications. Withdrawals, superseded or refuted evidence, failed runs, active reservations and changed or missing files can all suppress a match. An imported historical plan can point to a verified reading while still marked `observed`. This gives no assurance of preregistration or completion. Decision links have separate checks and are omitted from paper search.

The team reader looks for standard reports beside the registered plan, including a custom plan filename. Keep a separate directory for each registration so that reports have a unique owner. A withdrawal follows explicit event dependencies and references to the same `CLAIMS_FROM_RESULTS.md`, `EXPERIMENT_AUDIT.json` or `aris-results.json`. Use `team publish --depends EVENT` when a later finding depends on an earlier one. Reusing a generic file or a sample alone does not establish this dependency.

## Measure retrieval

Freeze labels before tuning. Keep development requests separate. Use a private JSON array of objects with unique `query`, unversioned `paper` ID, positive integer `page`, literal `anchor` and the PDF's `sha256`. Select one reference page per query. Keep the exact file with its hash to compare revisions.

```bash
python3 -m evals.retrieval /private/cases.json --library "$FORGE_PAPERS" \
  --terms "$FORGE_PAPER_TERMS" --encoder "$FORGE_ENCODER" --vectors "$FORGE_VECTORS"
```

The evaluator checks the labels against the current PDFs and index. Only the query goes to search. Memory is disabled. Omit both encoder and vector arguments for a lexical run. `top1` and `top3` count target documents. `page_in_top3` counts target pages among matching passages of those three documents, excluding companion pages. `mrr_at_3` averages reciprocal document ranks with zero for misses. The evaluator stops on retrieval warnings. A known page is a useful test target. Other pages may be equally relevant, and finding a page alone cannot establish that its contents support a claim.
