---
name: evoscientist
description: "Use the full EvoScientist runtime for an EvoSci workspace, WebUI, persistent research memory, session history, native skills, provider setup, or an explicitly requested EvoScientist run. Supports the separate EvoSkills collection."
---

# EvoScientist

Use the installed project runtime. Set `PLUGIN` to the absolute plugin directory, two levels above the directory containing this SKILL.md. All examples here use a shell. Resolve the path from this skill, independent of the current project directory.

```bash
EVO="$PLUGIN/scripts/runtime.py"
python3 "$EVO" version
python3 "$EVO" skills
python3 "$EVO" webui-check
python3 "$EVO" cli --help
```

The `skills` check queries the framework in a temporary workspace. EvoSkills provides 16 research skills. The core also supplies find-skills and skill-creator. The companion Codex plugin keeps its existing names. The current project's guidance controls what to run. Preserve the user's scientific scope, data boundaries, compute policy and stopping criteria.

- For setup or diagnosis, start with the read-only checks above. See `../../INSTALL.md` if the runtime is missing. For a specific configuration question use the relevant subcommand's help. Never print credentials or pass them as command arguments.
- For a workspace, identify the project or an isolated directory the user requested. Inspect `cli workspace --help` and `cli sessions --help`. Keep each project's memory and evidence separate. Distinguish observed outcomes from suggested next steps.
- When the user requests a real EvoScientist run, verify the provider, resource scope and which inputs may be shared with it. For an interactive session use `python3 "$EVO" cli --workdir "$PROJECT" --ui cli`. For a bounded one-shot request use `python3 "$EVO" cli --workdir "$PROJECT" --no-auto-mode --prompt-file "$REQUEST_FILE"`. A provider sign-in may be needed. Avoid changing the user's approval settings or using dangerous flags. A session may start a persistent backend. Do not run a second agent for routine inspection or questions.
- For the browser UI on request use `python3 "$EVO" cli --ui webui --host 127.0.0.1 --workdir "$PROJECT"`. Check `cli server --help` before changing a shared service. Use `/skills` inside EvoScientist for interactive skill discovery.
- Record the task, evidence, negative results, and which future decision each result changes. Report launched commands, workspace, session ID if provided, and any unfinished work. Keep private project contents local unless specifically authorized.
