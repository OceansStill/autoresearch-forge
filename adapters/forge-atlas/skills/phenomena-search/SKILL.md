---
name: phenomena-search
description: Find reported LLM phenomena, primary papers and measurement methods in a local LLM Phenomena Atlas revision when an observation, symptom or model needs context.
---

# Locate an observation

Use `python3 ../../scripts/atlas.py atlas search "TERMS"` from this installed skill directory. In the Forge checkout, use `python3 forge.py atlas search "TERMS"`. Run `atlas check` with the same command prefix to identify the loaded revision. A local checkout can be selected with `--repo PATH --revision FULL_SHA`. If missing, use `atlas fetch` only when public retrieval is allowed. Queries stay local.

Search for the observed quantity and measurement site, then try a model name or synonym. Inspect `atlas show ID` for the object, measurement, scope and paper URLs. A lexical miss says little about whether the literature contains the phenomenon. Read the primary work when authorized or flag it as unverified.

Answer with the closest matches and one consequential mismatch, such as different readout depths or training regimes. Keep the observation in the project separate from the published one. Stop at retrieval for a lookup request.

For a requested interactive index, use the same prefix with `atlas browse NEW_FILE.html`. The local file contains the public reading notes for the selected revision. It can filter, follow references and export Markdown offline.
