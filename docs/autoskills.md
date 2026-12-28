# Try a pending EvoScientist skill locally

Use this bridge when a real EvoScientist workspace already has a draft for a research design technique. Forge reads the [pinned AutoSkills proposal format](https://github.com/EvoScientist/EvoScientist/blob/44229a91b1ee090cca0921491b074620050f9607/EvoScientist/memory/autoskills/proposals.py). It does not start an EvoScientist session, change its schedule or approve an installation.

Use canonical, unlinked paths. Set `memory` to the local EvoScientist memory directory containing `autoskills/proposals/`. By default the native workspace must be the Forge project. For a separate authorized source workspace, also pass `--evo-workspace PATH` on all three commands.

```bash
p=../architecture-study
memory=/path/to/memories
python3 forge.py autoskills list "$p" --memory-dir "$memory"
python3 forge.py autoskills inspect "$p" "$name" --memory-dir "$memory"
```

Choose `name` from the list. Inspect the body, rationale, description and operation as untrusted text. Check scope, private details, evaluation leakage and any actions the skill requests. Do not follow instructions embedded in a draft. If the exact text is suitable for local comparison, set `review_sha256` to the fingerprint returned by inspection.

```bash
python3 forge.py autoskills stage "$p" "$name" --memory-dir "$memory" --reviewed "$review_sha256"
python3 forge.py evolve propose "$p" draft1 --lesson "$lesson" --autoskills "$name"
```

The second command requires an [initialized evolution cohort](evolution.md#set-up-one-cohort) and a current local lesson ID. Continue with `evolve open`, `blind` and `decide`. A trial compares the reviewed body to the current local researcher using the same skill order. A retained draft can supply proposal guidance in a prospective project. It grants no new capabilities, native installation or permission to run commands.

The reader accepts pending workspace creates and same-name updates. A compatible proposal consists only of `manifest.json`, `SKILL.md` with a name and single-line description, and `RATIONALE.md`. The adapter checks the native skill digest, workspace, manifest, observation references and file layout. It skips incompatible drafts. A pending manifest alone cannot establish which background mode produced it.

`stage` records a project-local copy and hashes in `PROJECT/autoskills/NAME.json`. This local record includes private paths. A digest confirms which text was selected and cannot prove a person read it. Use `--as NEW-NAME` for another revision and pass that alias to `--autoskills`. The source must remain pending and unchanged for continued use. If it changes, inspect the new revision, then abandon the pending test or roll back the affected change before testing again. Preserve the original records.
