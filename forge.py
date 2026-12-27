#!/usr/bin/env python3
"""Create or inspect a local research project for AutoResearch Forge."""

import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile

from build import ROOT, VERSION

HANDOFFS = (
    ("directions", "Orchestra", "Reframe the question"),
    ("evidence", "EvoScientist", "Compare explanations and earlier results"),
    ("proposal", "ResearchStudio Idea", "Develop a mechanism and a test"),
    ("novelty", "ARIS + ResearchStudio Idea", "Check overlap with published work"),
    ("design", "Agentic Scientist v3", "Specify the experiment and controls"),
    ("results", "Agentic Scientist v3", "Report authorized runs"),
    ("decision", "ARIS", "Evaluate the evidence and update the Wiki"),
)


def init(project, question, marketplace):
    """Stage a fresh project and its ARIS Wiki before exposing the directory."""
    question = question.strip()
    if not question:
        raise SystemExit("Please provide a non-empty research question.")
    if project.is_symlink() or project.exists():
        raise SystemExit(f"Choose a new project directory. Preserving {project}")
    helper = marketplace / "plugins/aris/tools/research_wiki.py"
    if not helper.is_file():
        raise SystemExit("Run python3 build.py first or specify --marketplace PATH.")
    project.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=project.parent, prefix=".forge-") as tmp:
        work = Path(tmp)
        (work / "handoffs").mkdir()
        (work / "question.md").write_text(
            "# Research question\n\n" + question + "\n", encoding="utf-8"
        )
        (work / "AGENTS.md").write_bytes((ROOT / "WORKFLOW.md").read_bytes())
        # Keep private notes out of a surrounding Git checkout by default.
        (work / ".gitignore").write_text("*\n", encoding="utf-8")
        subprocess.run(
            [sys.executable, str(helper.resolve()), "init", "research-wiki"],
            cwd=work,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        if project.exists() or project.is_symlink():
            raise SystemExit(f"The destination already exists. Preserving {project}")
        work.rename(project)
    print(f"Created {project} with a local ARIS Wiki. Open Codex in this directory.")
    print("Try asking Codex to explore the question through experiment design only.")


def status(project):
    """Show file presence only. Evidence quality requires a separate review."""
    if not (project / "question.md").is_file() or not (project / "handoffs").is_dir():
        raise SystemExit(f"No Forge project found at {project}")
    print("Local notes • file presence only")
    for name, owner, purpose in HANDOFFS:
        path = project / "handoffs" / f"{name}.md"
        found = path.is_file() and path.stat().st_size > 0
        print(f"{'found' if found else '  -  '}  {path.name:15} {owner} · {purpose}")
    wiki = project / "research-wiki"
    for kind in ("papers", "ideas", "experiments", "claims"):
        folder = wiki / kind
        count = len(list(folder.glob("*.md"))) if folder.is_dir() else "missing"
        print(f"Wiki {kind} · {count}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("init", help="Create a fresh project and Wiki")
    create.add_argument("project", type=Path)
    create.add_argument(
        "--question", help="Research question (omit to read it from the terminal)"
    )
    create.add_argument("--marketplace", type=Path, default=ROOT / "build/marketplace")
    inspect = commands.add_parser(
        "status", help="List local notes and Wiki card counts"
    )
    inspect.add_argument("project", type=Path)
    args = parser.parse_args()
    project = args.project.expanduser().absolute()
    if args.command == "init":
        question = args.question if args.question is not None else input("Question > ")
        os.umask(0o077)
        init(project, question, args.marketplace.expanduser())
    else:
        status(project)


if __name__ == "__main__":
    main()
