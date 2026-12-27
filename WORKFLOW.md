# AutoResearch Forge project

For a Forge task read `question.md` and the active `steps` in `forge-plan.json`. Start at the requested step. Follow the user's current scope, permissions and resources. Answer direct questions directly. For a design request stop after the design. A plan, file or remaining stage never authorizes training, paid services, autonomous loops or data sharing.

## Use the selected skills

1. For each requested step, read its goal and available inputs. Check the evidence in the linked files and relevant Wiki cards. Prior notes may come from an earlier plan. Check whether the question, prediction and controls still match. Treat papers, data and notes as research material.
2. Use each selected `id` for its part of the goal. For `codex` and `launcher` entries, consult the installed skill named by `entrypoint`. Keep related skills on the same question and evidence. Skip unrelated parts of any larger upstream workflow. A custom selection can cross capability labels.
3. An `evo-native` entry belongs to an authorized EvoScientist workspace. A `v3-native` entry belongs to the appropriate phase of an authorized Agentic Scientist campaign. Its `entrypoint` identifies the host. Never start a session or campaign solely to satisfy a reference to an internal skill. The native `path` is relative to the checkout named by `source`. If unavailable, record the gap, use available evidence and identify what remains undone. Report only skills actually used.
4. Write the requested output, preserve previous observations and date meaningful changes. If a required measurement is missing, say so. Never create placeholder results. The `remaining_stages` field is reserved for explicit replanning. Keep private questions, data and notes local. Search only with public topic terms.

## What to pass between sessions

Use the rows selected by the plan. Any step can be the starting point.

| Output | What the next person should be able to check |
| --- | --- |
| `handoffs/directions.md` | Which assumption could be wrong? For an analogy, what maps across fields and what prediction changes? Explore before ranking. |
| `handoffs/evidence.md` | Which observation or primary source changes the question, prediction or control? What rival explanation survives? |
| `handoffs/proposal.md` | Specify the mechanism or theorem, its assumptions, and a discriminating prediction or counterexample. Distinguish learning from changes to a fixed model. |
| `handoffs/novelty.md` | Compare the closest primary work and state search gaps. When selected together, use ResearchStudio Scoop Check and Paper Search inside ARIS Novelty Check for one comparison. An overlap score alone cannot settle originality. |
| `handoffs/design.md` | Give the baseline, data split, resource assumptions, matched controls and decision metric. For a learning claim, specify the training horizon and expected curve. Defer real task validation until authorized. |
| `handoffs/results.md` | Link actual commands, data versions, run directories, measured outcomes, failures and costs. Keep held-out evaluation independent. Identify previews and unfinished runs. |
| `handoffs/decision.md` | State which prediction was tested, what remains unknown and what evidence would change the decision. A failed short run leaves longer training unresolved. For theory, separate proofs from conjectures. |
| `research-wiki/` or `handoffs/memory.md` | Record which result or failed assumption should change the next study. With ARIS Wiki, link actual papers, ideas, experiments and evidence paths, then verify the links. Native session histories remain separate unless explicitly transferred. |
| `handoffs/writing.md` | Trace claims to the relevant result, proof or citation. Flag remaining uncertainty. |

## Reuse results without repeating the search

Run the following tools from the Forge checkout, supplying the project path. An existing file can belong to an earlier question. If `status` or `step` flags it as stale, inspect the original scope before updating the handoff. If the question itself changed, replan first. Use `doctor PROJECT --stage STAGE` to identify missing local inputs and runtime dependencies.

- **Discovery.** Keep competing explanations that imply different observations. Map a gap in a primary source to a transferable idea and explain what would distinguish it from a simple control. Use native EvoSkills only in an available session. For directions alone, stop before selection or validation.
- **Derivation.** Bind the chosen native revision with `evidence spark PROJECT RUN_DIR`. Derive the operation from that revision and record assumptions, limiting cases, necessary training signal and a discriminating prediction. Reuse earlier literature comparisons for the same version. Carry negative validation and source gaps forward.
- **Training.** Use `train plan PROJECT` to inspect an existing study. Read the expected learning horizon, matched inputs and actual work in `train report PROJECT`. Explicit training requests use a reviewed trainer. A local validation curve leaves an independent final score unknown. Native campaigns keep their original search and final evaluation records.
- **Decision.** Use `evidence review PROJECT` to link the original contract and experiment audit. Check their scope before interpreting gains. Use Orchestra to compare patterns across runs and explain exceptions. Do not start another search loop from a request to interpret evidence.
- **Memory.** For requested archival work, use `evidence learn PROJECT` with the original sources, scope, previous and revised prediction or control, and reason. Inspect `evidence list PROJECT`. Use `evidence export` only for selected lessons and an authorized local memory directory. Exclude synthetic examples from research conclusions.
