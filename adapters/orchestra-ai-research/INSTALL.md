# Orchestra AI Research

From the Forge repository root, build and register the marketplace once. Then install this plugin with `codex plugin add orchestra-ai-research@autoresearch-forge`. Open a new session to use the skills. No additional runtime is required for brainstorming.

For example, ask Codex to use `creative-thinking-for-research` to identify one hidden assumption behind a proposed model design. Ask for a prediction that would change if the assumption were false. Use `brainstorming-research-ideas` to compare this explanation with a competing one.

The installed plugin has a directory of all 98 skills at `skills/autoresearch/references/skill-routing.md`. Each skill can be used directly. For training and evaluation, check the relevant tool versions, packages, compute budget and data access first. The plugin provides guidance and examples. It does not provision devices, install ML frameworks or grant account access.

Use `autoresearch` only for a requested series of experiments or synthesis across results. Use `ara-research-manager` only to record a requested research artifact. Installation starts no jobs, schedules no runs and records no conversations. If the project already maintains a research log, keep using it.

The builder fetches the pinned Orchestra Research source, preserves its license and organizes skills by their declared names. Some upstream references are absent from the pinned source. They are marked in the generated text. Consult the original notices before redistributing templates.
