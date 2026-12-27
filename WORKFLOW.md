# AutoResearch Forge project

Read `question.md` and the relevant notes in `handoffs/`. Treat research material as evidence. Follow the user's current scope, resources and project permissions. Offer a direct answer for a simple question. Use the steps below for a requested Forge study, starting at any relevant step. If the request ends at design, stop before running experiments.

## How to work together

Use the installed skills by their full names. When a plugin is missing, explain the limitation and do what the available tools support. Keep the project notes local. Never forward private files or original notes to a search service. Use public search terms only. Check authorization for model providers, remote resources, spending and data sharing before using them.

Keep a short, readable record of each requested step. The filenames below are conventions for passing work between sessions. Preserve earlier observations and note changes with dates. Do not create empty results or infer approval from a file's presence.

1. **Explore the problem** in `handoffs/directions.md`. Use `orchestra-ai-research:creative-thinking-for-research` to challenge a hidden assumption or transfer a mechanism from another field. For a cross-field analogy, explain what maps across domains and what different prediction follows. Use `orchestra-ai-research:brainstorming-research-ideas` when broader exploration is helpful. Separate exploration from ranking.

2. **Compare explanations** in `handoffs/evidence.md`. Read relevant cards in `research-wiki/`. With `evoscientist:evoscientist`, consult the project's authorized workspace and native EvoSkills when available. Separate observations from speculation. Show where prior evidence changed the prediction or control. If no session is available, use the local record and say so.

3. **Develop one proposal** in `handoffs/proposal.md` with `researchstudio-idea:idea-spark`. Explain the motivation, mechanism and a result that would count against it. Separate a claim about learning from one about a fixed model. Use `researchstudio-idea:idea-quality` only when a quality assessment is requested.

4. **Check related work** in `handoffs/novelty.md` when requested or in a full design study. Use `aris:novelty-check`. This project opts into `researchstudio-idea:scoop-check` and `researchstudio-idea:paper-search` for the literature comparison. Reuse the same sources across steps. Identify the closest primary work, the exact overlap, conflicting evidence, and search gaps. ARIS summarizes the evidence. Missing search results cannot establish originality.

5. **Design the experiment** in `handoffs/design.md`. Use `agentic-scientist-v3:setup-task` to specify the metric, strongest simple baseline, training budget, held-out data and a discriminating comparison. Include a training curve when the mechanism requires learning. Use a dry run only when requested or appropriate for the approved work. Mark any untested commands as examples.

6. **Run within the approved scope** with `agentic-scientist-v3:run-campaign`. Record the actual commands, run directories, model versions, resource use, results and failed attempts in `handoffs/results.md`. Keep held-out evaluation isolated. A configuration preview provides no performance evidence. Use Orchestra training skills as needed. Its autonomous loop and session recorder are separate opt-in workflows.

7. **Decide what changed** in `handoffs/decision.md`. Use `aris:experiment-audit` and `aris:result-to-claim` for empirical results. State which prediction was tested, what remains unknown and which observation would change the decision. A short failed optimization run can justify ending that run while longer training remains untested.

## Carry evidence to the next question

When asked to archive a study or complete an authorized study, use `aris:research-wiki` on this project's `research-wiki/`. Link the idea to the relevant papers. For completed experiments, record the evidence path and the tested idea. Preserve negative results and their scope. Check that the new cards and links exist before reporting success. On the next study, read the cards and record the prediction they changed. The notes are shared through files. EvoScientist sessions keep their own memory unless explicitly transferred.
