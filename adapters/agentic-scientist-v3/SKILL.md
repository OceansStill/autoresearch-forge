---
name: agentic-scientist-v3
description: "Use Sakana AI's AI-Scientist-v3 (Agentic Scientist v3, agsci) for runtime checks, dry runs, task configuration, experiment phases, or the run inspector. Route building tasks to setup-task and approved campaigns to run-campaign."
---

# Agentic Scientist v3

Set `PLUGIN` to the absolute plugin root, two levels above the directory containing this SKILL.md. Use the local executable through the launcher. Its `root` action prints the pinned full harness checkout, including internal agent skills, examples, templates and Dockerfile.

```bash
V3="$PLUGIN/scripts/runtime.py"
AGSCI="$(python3 "$V3" root)"
python3 "$V3" version
python3 "$V3" preview
python3 "$V3" doctor
```

The built-in preview composes the upstream circpack configuration for Codex with `--dry-run`. Doctor checks the default container requirements. `python3 "$V3" native-check` performs a separate preflight for the first three phases on a CPU host, without launching an agent. A successful preview alone does not establish execution readiness. See `../../INSTALL.md` for prerequisites.

- For a new benchmark, use `../setup-task/SKILL.md` and the full harness scripts. Treat untrusted code and evaluators as executable content. Validate the metric, data boundaries, compute and independent evaluation before executing.
- For a supplied task, inspect with `python3 "$V3" cli doctor "$TASK" agent.name=codex` and `python3 "$V3" cli run "$TASK" --dry-run agent.name=codex`. Apply the actual requested backend and overrides to both commands. Check the model choice, available hardware, dependencies, permissions, phases and task paths.
- For an authorized campaign or status check, use `../run-campaign/SKILL.md`. Respect the project's scheduler, job limits, data policy and existing authorization. Avoid launching unrelated stages, agents or jobs. Native execution can give agents extensive host access. Keep the upstream container defaults for live work unless explicitly authorized to use another supported mode.
- For an existing output, use `python3 "$V3" cli inspect --help` and the requested results directory. Keep local reports and UI access private. Do not send a paper to the external reviewer without authorization.
- Report executed phases separately from plans. Include the output path, evaluation basis and blockers. Keep final held-out results isolated from iterative search.
