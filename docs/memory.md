# Trace research memory

Suppose two reports pass audit. One supports a narrow prediction and the other
rejects a broader one. Before combining them, check which samples they share,
what each report tested and why the researchers stopped. A later design rule
may still be a proposal even if it appears in a project Wiki.

## Look up a result

Run from the Forge checkout. Set `root` to the workspace that owns the data.
Replace the example IDs with results from `search` or `check`.

```bash
root=../workspace
python3 forge.py memory --root "$root" status
python3 forge.py memory --root "$root" search "early advantage"
python3 forge.py memory --root "$root" trace study:optimizer-pilot
python3 forge.py memory --root "$root" --as alice trace run:pilot --depth 3
python3 forge.py memory --root "$root" --as alice check --json
```

A solo researcher can search shared archives with no team registration.
The current conversation binding selects a [team](team.md) view when available.
An unbound view omits team, manuscript and policy details. `--as` selects a
registered local member, as in `team`. This is a cooperation convention.
Use filesystem permissions to protect data from other system users.

- `status` reports the board revision, snapshot digest, visible counts, coverage
  gaps, excluded records and sources to recheck. A missing snapshot is allowed.
- `search` matches IDs, titles and selected metadata or summaries, including
  Chinese text. Use `--limit` to adjust the default of 15 matches.
- `trace` follows explicit references in both directions. The default depth is
  two edges. Select one to four with `--depth`. Supply a typed ID, a unique
  short name or a unique source path. Use `--json` for findings and edge details.
- `check` includes visible IDs for follow-up. A stale or conflicting input
  returns a nonzero exit status. Unmatched notes, unmapped manuscript statements,
  known withdrawals and quarantined failures are reported separately. A clean
  check only describes the sources examined.

| Reference | What to inspect |
| --- | --- |
| `paper:ID`, `reading:PATH` | Catalog entry, reading leads and recorded page locations. Verify the PDF and exact wording with [papers](papers.md). |
| `idea:ID`, `exp:ID`, `claim:ID` | Wiki titles and explicit references. A card alone provides navigation. |
| `study:ID`, `run:ID`, `archive:PATH` | Original prediction, audit, support, limitations, stop or restart action and source when available. |
| `decision:PATH#L42`, `event:ID` | Location of a decision or a visible team update. Check the original context. |
| `version:alice/v2`, `statement:alice/v2#1` | Version parents, evidence notices and [numbered findings](claims.md). Working-copy changes are separate from snapshot integrity. |
| `policy:ID`, `lesson:PROJECT#ID` | Current [policy stage](field-learning.md) and owner-visible export receipt. An export records a transfer. Only the existing evaluation and retention process can activate guidance. |

An audit marked `PASS` can coexist with `support=no` and `action=stop`.
`current` tracks source checks. It makes no scientific judgment.
Overlap edges count matching registered identities, including known pilot
exposures. The `main` field counts matches between the two main samples.
Historical overlap notices can lack a count. Missing matches do not establish
independence. IDs and hashes for individual samples stay out of the output.

## Local inputs and trust boundaries

To [document a decision](usage.md), explicitly add `--record CASE` to a search
or trace. This saves returned references to a separate local case. All other
memory queries stay read-only.

The command assembles a view for one query. It does not refresh files, update
receipts, change a project, launch a trial or access a personal assistant
memory store. Keep the local board, reading snapshot and JSON output private.

- The optional `--catalog papers/catalog.json` or `FORGE_MEMORY_CATALOG`
  specifies a workspace-relative map from paper IDs to objects with titles.
  Bibliography counts can include entries without PDFs.
- The optional `.forge-local/readings.json` uses the existing
  `forge-readings-v1` [reading snapshot](papers.md). The workspace controls
  its trusted exporter. Older notes remain searchable with fewer links.
  Each entry pins a workspace-relative `source` and its `sha256`. Additional
  `checks` map input paths to digests.
- A workspace exporter can pass `cards=` to `forge_memory.save`. Include the
  card's typed `id`, `title`, source and digest. Ideas can list Wiki paper IDs
  in `based_on`. An experiment can name an `idea` and `provenance`. Paper
  cards match readings by exact path and digest.
- A reviewed lesson can include `run`, `study`, `idea`, `experiment`,
  `claim`, `plan`, `plan_sha256` and a `wiki` path pinned in `checks`.
  Use bare IDs in those fields. A matching full plan path connects a team
  registration to the archive. Titles and folder names cannot establish this
  relationship. Each optional `decisions` entry records a source, digest,
  one-based line, title and optionally the digest of the raw bytes through
  that line as `prefix_sha256`. Later appends can preserve that reference.
- The current board supplies registrations, visibility, versions, dependencies
  and policies. A concurrent board or snapshot change aborts the query.
  The view excludes linked paths, restricted projects and records hidden by
  the team's sharing mode. Withdrawal and recheck signals follow explicit
  dependencies and known report paths. Use `--depends` for other derived
  evidence. Reusing a script or sample file cannot establish that dependency.

Rebuild the reading snapshot through the workspace exporter after adding
materials. Hashes detect changes to pinned inputs. The exporter and local
board must be trustworthy. An unrecorded decision or an unregistered sample
relationship can still be missing from the view.
