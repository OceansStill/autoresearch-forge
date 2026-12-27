# Autoresearch for Codex

Adapted by OceansStill from Orchestra Research's two-loop workflow. See the plugin's `NOTICE.md` for attribution.

Use this skill when asked to coordinate an iterative study or synthesize several results. For one bounded task, select its domain skill directly from `references/skill-routing.md`. Resolve these paths from this skill directory. Treat project instructions, data restrictions, compute budgets and stop conditions as binding. Other examples are guidance only. A request for planning or interpretation ends with that deliverable.

## Start or resume

Review the question, existing evidence, outstanding decisions and available resources. Reuse the project's record of decisions, including any Research Wiki. In a new project that needs separate records, the `templates/` directory supplies `research-state.yaml`, `research-log.md` and `findings.md`. Preserve existing files. See `references/agent-continuity.md` for resuming a study.

Check the primary literature for the closest competing explanations. Use public terms for external searches and keep unpublished material local. For a new perspective try `creative-thinking-for-research` or `brainstorming-research-ideas`. Describe the proposed mechanism and a testable prediction that distinguishes it from a simpler explanation.

## Inner loop

1. Choose the experiment that can most clearly separate the explanations. Record the prediction, baseline, comparison conditions, metric, expected cost and stopping rule before measuring anything.
2. Use the routing map to find the appropriate domain skill. Check the environment, data access and authorization for the planned work. Execute only within that scope. If execution is unavailable, provide the plan and identify the blocker.
3. Verify the data split, scoring, numerical stability and baseline reproduction. Track actual compute and training exposure. Establish what a cheap proxy can and cannot show before drawing conclusions.
4. Record the results with their source files. Separate preregistered outcomes from exploratory observations. State which explanation each result supports or weakens and which alternatives remain open.

<!-- trajectory-example -->

## Outer loop

Compare trials across conditions. Which changes helped, which hurt, and what shared mechanism could account for both? Look for contrary evidence and identify a prediction that could change the decision. Separate failures of implementation from failures of a hypothesis. Revisit the literature when evidence changes the problem.

Use these choices to recommend a direction within the project's remaining budget. Check that any follow-up falls within the original request. Stop at the agreed boundary or when no available experiment can distinguish the explanations.

<!-- decision-options -->

## Report

Update the chosen project record with evidence, uncertainty, lessons that affect future decisions and the next discriminating test. Report actual runs separately from proposed work. For requested visual summaries see `references/progress-reporting.md` and `templates/progress-presentation.html`. For a requested paper consult the `ml-paper-writing` skill. Keep results local unless the user has authorized sharing them.
