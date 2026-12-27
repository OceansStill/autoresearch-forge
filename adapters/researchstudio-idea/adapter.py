"""Package the Idea suite from the locked Microsoft ResearchStudio checkout."""

from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ROOT = PurePosixPath("ResearchStudio-Idea")
SKILLS = {
    ROOT / "skills/idea_spark": "idea-spark",
    ROOT / "skills/paper_search": "paper-search",
    ROOT / "skills/scoop_check": "scoop-check",
    ROOT / "evaluation/idea_quality": "idea-quality",
}


def skill_doc(data):
    header, body = data.decode().split("\n---\n", 1)
    body = body.replace("${CLAUDE_PROJECT_DIR}/skills/paper_search/", "${SKILL_DIR}/")
    body = body.replace(
        "located in `.claude/skills/`",
        "see [researchstudio-idea:paper-search](../paper-search/SKILL.md)",
    )
    body = body.replace(
        'scripts/fetch_paper.sh "<PDF_URL>"',
        'bash "$SKILL_DIR/scripts/fetch_paper.sh" "<PDF_URL>"',
    )
    return (
        header + "\n---\n\n"
        "**AutoResearch Forge.** Read [Codex setup and scope](references/host-compatibility.md) "
        "first. Apply only the requested workflow. Keep private inputs local.\n\n"
        + body.lstrip()
    ).encode()


def adapt(path, data):
    if path.name == "SKILL.md":
        return skill_doc(data)
    if str(path) in {
        "idea-spark/scripts/run.py",
        "paper-search/scripts/search_papers.py",
    }:
        marker = b"\nimport argparse\n"
        if marker not in data:
            raise ValueError(f"ResearchStudio entrypoint layout changed in {path}")
        data = data.replace(
            marker, b"\n" + (HERE / "bootstrap.py").read_bytes() + marker, 1
        )
    # Avoid scraping .env files above a plugin installation. The connectors
    # already accept credentials and other options via the process environment.
    if str(path) == "idea-spark/scripts/run.py":
        start = data.index(b"def _load_env_file()")
        end = data.index(b"\n_load_env_file()\n", start) + len(b"\n_load_env_file()\n")
        return (
            data[:start] + b"# Forge uses the process environment only.\n" + data[end:]
        )
    if str(path) == "paper-search/scripts/_env.py":
        return (
            b'"""Forge uses the process environment only."""\n\n\n'
            b"def load_env_once():\n    return None\n"
        )
    if str(path) == "idea-spark/references/setup.md":
        return (
            b"# Idea Spark in AutoResearch Forge\n\n"
            b"Use the [plugin installation instructions](../../../INSTALL.md) "
            b"for script paths, Python dependencies and connector settings.\n"
        )
    if path.name in {"source-routing.md", "host-runbook.md"}:
        return data.replace(
            b" (the orchestrator at `idea_spark/scripts/run.py` auto-loads `.env`)", b""
        ).replace(
            b"Put it in `.env` (auto-loaded)", b"Set it in the process environment"
        )
    return data


def assemble(dest, work, sources, upstream, write):
    paths = ["LICENSE", *map(str, SKILLS)]
    for path, data, mode in upstream("researchstudio", work, sources, paths):
        if path == PurePosixPath("LICENSE"):
            write(dest / "LICENSE", data)
            continue
        base = PurePosixPath(*path.parts[:3])
        relative = PurePosixPath(SKILLS[base]) / path.relative_to(base)
        target = dest / "skills" / relative
        write(target, adapt(relative, data))
        if mode & 0o111:
            target.chmod(0o755)

    write(dest / "INSTALL.md", (HERE / "INSTALL.md").read_bytes())
    guide = (HERE / "host-compatibility.md").read_bytes()
    for name in SKILLS.values():
        write(dest / "skills" / name / "references/host-compatibility.md", guide)
    for name in ("paper-search", "idea-spark"):
        write(
            dest / "skills" / name / "requirements.txt",
            (HERE / f"{name}.txt").read_bytes(),
        )
