# Compare and combine local manuscript versions

Lee has a draft with a methods section. Pat rewrites the introduction and prepares a separate limitations section. They want to compare both introductions, retain Lee's methods and ask Sam to review the combined text. The following offline example creates three temporary projects. Run the blocks in order from the Forge checkout in one shell.

## Keep early drafts private

```bash
work=$(mktemp -d)
mkdir "$work/study" "$work/revision" "$work/reader"
printf 'A pilot study.\n' > "$work/study/main.tex"
printf 'We fitted one model.\n' > "$work/study/methods.tex"
printf 'run_count\n1\n' > "$work/study/counts.csv"
printf 'One run leaves uncertainty.\n' > "$work/revision/main.tex"
printf 'No second seed was tested.\n' > "$work/revision/limits.tex"

python3 forge.py team --root "$work" register lee study --mode independent
python3 forge.py team --root "$work" --as lee snapshot notes --file main.tex
python3 forge.py team --root "$work" register pat revision --mode integration
python3 forge.py team --root "$work" register sam reader --mode integration
python3 forge.py team --root "$work" --as lee update --mode integration
```

**Switch to integration before creating a version intended for cross-branch comparison.** Snapshots made in `independent` or `collaborative` mode stay private to the author. Lee keeps `lee/notes` and explicitly selects files for a new shared version below. Review the contents before sharing. A private parent would also restrict access to its descendants.

For access across members, both parties must currently be in `integration`. Forge checks the whole parent history and visibility of cited events. A later mode change can therefore hide a combined version. A copy already checked out remains in the recipient's directory. Member views are local coordination conventions. Anyone with filesystem access can read the underlying workspace. Use separate permissions or workspaces for actual isolation.

## Freeze the material for comparison

```bash
event=$(python3 forge.py team --root "$work" --as lee publish "One pilot run" \
  --status development --source study/counts.csv | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
python3 forge.py team --root "$work" --as lee snapshot v1 \
  --file main.tex --file methods.tex --model human --effort manual \
  --claim "One run was recorded" --evidence "$event"
python3 forge.py team --root "$work" --as pat snapshot v1 \
  --file main.tex --file limits.tex --model human --effort manual
python3 forge.py team --root "$work" --as sam drafts
python3 forge.py team --root "$work" --as sam compare lee/v1 pat/v1 --diff
```

Versions have names such as `lee/v1` and `pat/v1`. A name is available once per member. Each snapshot records the selected paths, SHA-256 digests, author, project, time, optional model and effort, parent references, claims and evidence IDs. The frozen bytes live under `.forge-local/team/manuscripts/`. Keep the private team directory together with its board. Editing a project file leaves the snapshot intact.

Use project-relative `--file` paths and repeat the option for each file. Include any required bibliography, figures and style files explicitly. Forge neither discovers dependencies nor runs TeX. Use regular files, without links, hidden components or traversal. A member with several registered projects can use `--project` with the workspace-relative project name on both `snapshot` and `checkout`. The default is the first project.

## Select the files for a new version

```bash
python3 forge.py team --root "$work" --as pat snapshot joint \
  --parent lee/v1 --parent pat/v1 \
  --take pat/v1:main.tex --take lee/v1:methods.tex --take pat/v1:limits.tex \
  --claim "One pilot run, with no replication" --evidence "$event" \
  --model human --effort manual
python3 forge.py team --root "$work" --as sam checkout pat/joint --to reading
```

Each `--parent` records provenance. Only files selected by `--take AUTHOR/NAME:PATH` or `--file PATH` enter the new version. Choose one source per path. To combine two edits to the same file, check out each version to its own directory, reconcile the text manually and supply the edited file with `--file`. List both parents. Record the claims and evidence that apply to the new text. Forge keeps the parent records intact and follows their evidence during `team audit`, even when a child drops a claim.

`checkout` writes to a new direct subdirectory of the selected project. It copies all files unless you pass one or more `--file` options. Existing destinations are preserved. Changes to a checked-out copy affect only that copy.

## Attribute the review and inspect the result

After reading the files in `$work/reader/reading`, Sam can record an assessment. These comments illustrate the format.

```bash
python3 forge.py team --root "$work" --as sam review pat/joint \
  --model human --effort manual --participation independent \
  --dimension "support=The run count agrees with the table." \
  --dimension "scope=Keep the one-run caveat in the abstract."
python3 forge.py team --root "$work" --as pat compare pat/joint
python3 forge.py team --root "$work" --as pat compare lee/v1 pat/joint --diff
python3 forge.py team --root "$work" --as pat compare lee/v1 pat/v1 pat/joint
```

- Each review is bound to the selected version and its manifest digest. Specify the actual reviewer model and effort, or describe human review. All reviews are provisional. Forge rejects an `independent` declaration from an author or a contributor of evidence cited by that version or its ancestors, including contributions through `--depends`. Otherwise independence is self-reported. Use `involved` for other participation and `unknown` when uncertain. The `same_model` flag compares reported model names, ignoring case. It cannot establish model-family or context independence.
- One version displays the file manifest, visible reviews, claims, evidence status and recheck information. Two versions add changes in files, claims and direct citations from first to second. Only a pair supports `--diff`, which includes unified text differences for changed UTF-8 files. A null entry indicates binary or undecodable content.
- Compare any number of distinct versions in one call. For two or more, `dimensions` groups visible comments by review dimension and version. An empty list means no visible assessment on that dimension. `overlap` identifies groups sharing exact claim strings, direct evidence IDs, file digests or versions in their history (including themselves). In this example Lee's draft and the joint draft share a methods file and an observation. Their agreement provides no independent replication. Forge assigns no score or winner.
- Treat withdrawn, refuted, superseded or changed evidence as a reason to revisit the linked claims. File hashes do not validate scientific conclusions. Inspect each observation and its controls before adopting it.

To revise the combined draft, Pat can keep the review attached to `pat/joint` and start a separate version. Here only the introduction needs local editing.

```bash
python3 forge.py team --root "$work" --as pat checkout pat/joint --to editing --file main.tex
printf 'A one-run pilot needs replication.\n' > "$work/revision/editing/main.tex"
python3 forge.py team --root "$work" --as pat snapshot revised --parent pat/joint \
  --from-dir editing --file main.tex --take pat/joint:methods.tex --take pat/joint:limits.tex \
  --claim "One pilot run, with no replication" --evidence "$event" \
  --model human --effort manual
python3 forge.py team --root "$work" --as pat compare pat/joint pat/revised --diff
```
