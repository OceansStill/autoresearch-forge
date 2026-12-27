"""Build the Orchestra skill library and its optional Codex research workflow."""

from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ORCHESTRATOR = "autoresearch"
RECORDER = "ara-research-manager"


def _entry(text, description, body):
    header, _ = text.split("\n---\n", 1)
    header = re.sub(
        r"^description: .+$", "description: " + description, header, flags=re.M
    )
    return header + "\n---\n\n" + body


def _orchestrator(source):
    """Retain the pinned trajectory example and direction criteria."""
    example = (
        source.split("### Track the Experiment Trajectory", 1)[1]
        .split("```json", 1)[1]
        .split("```", 1)[0]
    )
    options = (
        source.split("### Deciding Direction", 1)[1]
        .split("**DEEPEN**", 1)[1]
        .split("Note: coherent", 1)[0]
    )
    body = (HERE / "autoresearch.md").read_text(encoding="utf-8")
    body = body.replace(
        "<!-- trajectory-example -->",
        f"Example trajectory record\n\n```json{example}```",
    )
    body = body.replace("<!-- decision-options -->", "**DEEPEN**" + options.rstrip())
    return _entry(
        source,
        "Use when the user requests coordinated research iterations or synthesis across experiments. Manage the inner experiment loop and outer interpretation loop within the agreed scope.",
        body,
    )


def _recorder(source):
    body = source.split("## What to Extract", 1)[1]
    body = body.replace(
        "Scan the conversation", "Review the authorized project material"
    )
    body = body.replace(
        "Scan the full conversation", "Review the authorized project material"
    )
    body = body.replace(
        "Create the full directory structure and seed files automatically. Do not ask.",
        "Initialize only the requested artifact in the agreed project location.",
    )
    return _entry(
        source,
        "Use only when the user requests a post-task ARA research record with decisions, evidence and provenance.",
        "# Optional research record\n\n"
        "OceansStill adaptation of Orchestra Research's recorder. Use only the material "
        "authorized for this record. Exclude credentials, private conversations and unrelated "
        "work. Preserve existing project files. Do not install a hook or schedule future updates.\n\n"
        "## What to Extract" + body,
    )


def _routing(names):
    lines = [
        "# Orchestra skill directory",
        "",
        "Use only the relevant skills. Each link is relative to this file.",
    ]
    group = None
    for folder, name in sorted(names.items()):
        category = folder.parts[0].split("-", 1)[1]
        if category != group:
            group = category
            lines.extend(["", "## " + group.replace("-", " ").capitalize(), ""])
        lines.append(f"- [`{name}`](../../{name}/SKILL.md)")
    return "\n".join(lines) + "\n"


def _edit(name, relative, path, text, files, names):
    if name == ORCHESTRATOR:
        if relative == "SKILL.md":
            return _orchestrator(text)
        if relative == "references/skill-routing.md":
            return _routing(names)
        if relative == "references/agent-continuity.md":
            return (
                "# Resuming a study in Codex\n\n"
                "At the end of an authorized iteration, record the question, run IDs, "
                "current status, outcomes, remaining budget and stop conditions in the "
                "project's chosen record. On resumption, compare the last entry with actual "
                "outputs and any jobs already in progress. Respect the existing decisions. "
                "Operate within the user's current request. Do not create timers, recurring "
                "jobs or outbound notifications as part of this skill.\n"
            )
        if relative == "references/progress-reporting.md":
            text = re.sub(
                r"^Maximum frequency: .+$",
                "Report at the agreed milestones.",
                text,
                flags=re.M,
            )
            return (
                text.split("### Claude Code", 1)[0]
                + "## Presentation Quality Tips"
                + text.split("## Presentation Quality Tips", 1)[1]
            )

    if name == RECORDER:
        if relative == "SKILL.md":
            return _recorder(text)
        if relative == "references/session-protocol.md":
            return (
                "# Optional ARA session record\n\n"
                "Only record a completed task when requested. Read the relevant project "
                "records and the material selected for this purpose. Assign provenance "
                "using the event taxonomy and provenance tags. Append deduplicated entries "
                "with evidence links, validate YAML and report the files changed. "
                "Do not scan unrelated sessions, persist transcripts or enable background capture.\n"
            )

    if name == "unsloth" and relative == "references/llms.md":
        # The upstream text index uses paths relative to its documentation host.
        return text.replace("](/", "](https://docs.unsloth.ai/")

    # The pinned miles skill links to a sibling called slime in the source tree.
    text = text.replace("../slime/references/", "../slime-rl-training/references/")

    def check_reference(match):
        label, link = match.groups()
        if path.parent / link in files:
            return match[0]
        return f"{label} (`{link}` unavailable in this upstream revision)"

    return re.sub(
        r"\[([^\]\n]+)\]\(((?:references/)?[\w-]+\.md)\)", check_reference, text
    )


def assemble(dest, work, sources, upstream, write):
    files = {
        p: (data, mode)
        for p, data, mode in upstream("orchestra", work, sources, ["LICENSE", "[0-9]*"])
    }
    names = {}
    for path, (data, _) in files.items():
        if path.name == "SKILL.md":
            match = re.search(rb"^name: ([a-z0-9-]+)\r?$", data, re.M)
            if not match:
                raise ValueError(f"Invalid Orchestra skill name in {path}")
            names[path.parent] = match[1].decode()
    if len(names) != 98 or len(set(names.values())) != 98:
        raise ValueError("Expected 98 unique Orchestra skills")

    for path, (data, mode) in files.items():
        if str(path) == "LICENSE":
            write(dest / "LICENSE", data)
            continue
        if path.name == ".gitkeep":
            continue
        folder = next((parent for parent in path.parents if parent in names), None)
        if folder is None:
            raise ValueError(f"Unrecognized Orchestra file: {path}")
        name = names[folder]
        relative = path.relative_to(folder)
        target = dest / "skills" / name / relative
        if path.suffix == ".md":
            text = data.decode().replace("\r\n", "\n")
            data = _edit(name, str(relative), path, text, files, names).encode()
        write(target, data)
        if mode & 0o111:
            target.chmod(0o755)
    write(dest / "INSTALL.md", (HERE / "INSTALL.md").read_bytes())
