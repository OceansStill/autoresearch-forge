# Working across research sessions

One session can run a study or manage several projects without a team board. To use the board, start with one member and add others as needed. Two, three or more sessions can work in sequence or in parallel. They can divide the work on one question or develop separate hypotheses, experiments and drafts.

A member name identifies a workspace participant. A later session can bind to the same member to continue their work. Separate members use distinct project directories and share selected evidence and versions. The number of sessions alone tells you nothing about the independence of their evidence.

After an audited run, [test improvements to research practice](field-learning.md) with separate decisions for replay, evaluation and adoption.

For statement-level evidence, read [claims and synthesis](claims.md). For experiment design, compare [rival explanations](rivals.md) and [check a pilot](feasibility.md).

## Try a small example

This example uses three members to illustrate reuse and withdrawal alongside an unrelated draft. Run these blocks in one shell from the Forge checkout. All data below are illustrative. No model, training, account or scheduler is needed.

```bash
w=$(mktemp -d)
mkdir "$w/alpha" "$w/beta" "$w/gamma"
printf 'item\n1\n2\n' > "$w/alpha/items.csv"
cp "$w/alpha/items.csv" "$w/beta/items.csv"
printf 'Pilot only.\n' > "$w/alpha/result.md"
printf 'Reanalysis of the pilot.\n' > "$w/beta/result.md"
printf 'Independent hypothesis.\n' > "$w/gamma/main.tex"
python3 forge.py team --root "$w" register A alpha --mode integration --focus "Extra computation"
python3 forge.py team --root "$w" register B beta --mode integration --watch beta/result.md
python3 forge.py team --root "$w" register C gamma --mode independent
python3 forge.py team --root "$w" --as A publish "Pilot estimate" --status development --source alpha/result.md --sample alpha/items.csv
python3 forge.py team --root "$w" --as B publish "Same sample, new contrast" --status observation --source beta/result.md --sample beta/items.csv --depends e4
python3 forge.py team --root "$w" --as B ack e4 adopted --note "Retained the pilot scope"
python3 forge.py team --root "$w" --as A inbox
python3 forge.py team --root "$w" --as B board
```

Event IDs here assume a new board. The two copies of the sample file have the same digest. An audit marks their overlap. The receiver can reply with `read`, `adopted`, `deferred` or `rejected`. Reading the board never acknowledges a finding.

```bash
python3 forge.py team --root "$w" --as A snapshot v1 --file result.md --evidence e4 --claim "Pilot estimate"
python3 forge.py team --root "$w" --as B snapshot v1 --parent A/v1 --file result.md --evidence e5
python3 forge.py team --root "$w" --as C update --mode integration --focus "Alternative explanations"
python3 forge.py team --root "$w" --as C snapshot draft --file main.tex
python3 forge.py team --root "$w" --as A publish "Incorrect pairing" --status withdrawn --supersedes e4
python3 forge.py team --root "$w" --as C compare A/v1 B/v1 C/draft
python3 forge.py team --root "$w" --as C resolve defer A/v1 B/v1 --reason "Check pairing first"
python3 forge.py team --root "$w" --as B audit
```

The withdrawal flags the original version and the reanalysis, including its parent link. The independent manuscript has no such dependency. A resolution records a choice (`keep`, `merge`, `separate`, `defer`), rationale and current rechecks. It leaves every manuscript intact. Use an explicit new snapshot to combine selected files.

## On each research step

- Run from the shared working directory, or set `FORGE_WORKSPACE` to its absolute path. `team --root DIR` only overrides the team command. Project, source, watch and plan paths on the board are workspace-relative. Multiple directories can be registered for one member. Use `update --add-project DIR` for another disjoint working tree.
- Use `team --as NAME bind` once in a conversation with `CODEX_THREAD_ID`, or add `--bind` when registering. To associate an existing session, `bind --stdin` reads one ID from standard input. Only its SHA-256 digest is stored. Without a binding use `--as NAME` before the action. No chat logs are read.
- `team` shows a summary. `team --as NAME --json board` includes that member's unread events, observed files, run warnings and visible versions. `status PROJECT` and `step PROJECT STAGE` include this context for a registered project. A bound viewer takes priority over the project directory. Use `--no-team` to suppress it and automatic shared reading notes. Use `--no-papers` separately for local paper lookup. Project handoffs and other inputs still need ordinary blind-task controls.
- Update `--stage`, `--model`, `--focus` or `--attention` when work changes. Use `--watch FILE` repeatedly for selected handoffs, manuscript files or future milestones with existing parents. `--track-run DIR` observes common ARIS plan, readiness, results, audit and claim files. File presence, reported audit verdict and reported claim support are separate. A ready file cannot tell you if a job is running. Missing or unrecognized fields stay unknown.
- On every read Forge checks watched files and evidence against the saved digests. `team --as NAME sync` advances watch baselines and posts a file-change notice. Publishing, reservations, completion, reviews and snapshots create events directly. Nothing polls in the background or wakes an idle session.
- [Check for overlap and reserve an experiment](team-runs.md) before dispatch. Scheduler constraints, permission, budget and job IDs remain with your execution environment. To index an existing run, use `import-run ID --plan PATH`. Its status begins as `observed`. This captures the files as they are today. It cannot establish preregistration.
- Use `publish TEXT --status STATUS --source FILE` for findings. Add `--kind literature`, `design`, `method`, `decision` or `review` where useful. Repeat `--source`, `--sample` or `--depends EVENT` for more inputs. `--run ID` references a run owned by the publisher. Only the author may supersede their latest record. Status labels are author declarations. The board cannot independently establish scientific validity or independence. Plain file comparison catches identical bytes. Use registered sample IDs to check partial overlap.
- [Record, inspect, compare and review manuscript versions](manuscripts.md). For each revision, name its parents and the specific evidence events still in use. Reviews carry participation and model information. A provisional review never promotes a claim.

## Visibility and storage

| Mode | Peer view |
|---|---|
| independent | Keep directions, new event content and drafts private. Run conflicts remain detectable. |
| collaborative | Share updates, file changes and declared experiment metadata. Keep manuscript snapshots private. |
| integration | Also share explicitly selected manuscript versions, reviews and version decisions with other integration members. |

The default is collaborative. Leaving independent mode clears private focus and watch settings. Register again the files you want to share. Private events and private versions retain their original visibility limits. Selecting a more restrictive mode limits subsequent reads. It cannot erase information already seen. Use a separate workspace for genuinely sealed tasks.

The local board uses POSIX advisory locking and atomic file replacement under `.forge-local/team/`. Use a shared filesystem with working file locks, atomic rename and hard links. Keep this directory private and outside version control. There is no external server or remote synchronization. The cooperative CLI lets trusted collaborators select a member view. It does not authenticate users or restrict direct filesystem access. Store small research artifacts, avoid private identifiers in shared text, and treat every observation as data. No command grants permission for experiments, publication or spending.
