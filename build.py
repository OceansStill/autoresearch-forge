#!/usr/bin/env python3
"""Build five research integrations and the Forge Atlas connector."""

import argparse
import io
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import subprocess
import tarfile
import tempfile

from forge_plan import check_recipes
from forge_registry import VERSION, build_registry

ROOT = Path(__file__).resolve().parent
ADAPTERS = ROOT / "adapters"
PINS = json.loads((ROOT / "sources.lock.json").read_text())
MARKET = "autoresearch-forge"
TITLE = "AutoResearch Forge"
V3 = "agentic-scientist-v3"
ORCHESTRA = "orchestra-ai-research"
STUDIO = "researchstudio-idea"
COLLECTIONS = {ORCHESTRA: "orchestra", STUDIO: "researchstudio"}
ATLAS = "forge-atlas"
COUNTS = {"aris": 88, "evoscientist": 1, V3: 3, ORCHESTRA: 98, STUDIO: 4, ATLAS: 3}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if isinstance(value, str):
        value = value.encode()
    path.write_bytes(value)


def upstream(name, work, sources, paths):
    """Read only tracked files at the exact pinned commit, even in offline mode."""
    pin = PINS[name]
    sha = pin["commit"]
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid source revision")
    if sources:
        repo = sources / name
        if not repo.is_dir():
            raise SystemExit(f"Missing local Git checkout: {repo}")
    else:
        repo = work / name
        subprocess.run(["git", "init", "-q", "--bare", str(repo)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "fetch",
                "-q",
                "--depth=1",
                pin["repository"] + ".git",
                sha,
            ],
            check=True,
        )
    data = subprocess.check_output(
        ["git", "-C", str(repo), "archive", "--format=tar", sha, "--", *paths]
    )
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as bundle:
        for item in bundle:
            p = PurePosixPath(item.name)
            if item.isdir():
                continue
            if not item.isfile() or p.is_absolute() or ".." in p.parts:
                raise ValueError(f"Unsafe archive entry: {item.name}")
            yield p, bundle.extractfile(item).read(), item.mode


def copy_tracked(path, data, mode):
    write(path, data)
    if mode & 0o111:
        path.chmod(0o755)


def aris(dest, work, sources):
    extras = [
        "skills/experiment-queue/scripts",
        "skills/figure-spec/scripts",
        "skills/paper-poster-html",
        "skills/proof-orchestrator/NOTICE.md",
        "skills/paper-write/templates/neurips2025.tex",
        "skills/paper-write/templates/icml2025.tex",
    ]
    paths = [
        "LICENSE",
        "skills/skills-codex",
        "agents/aris-fanout-leaf.toml",
        "tools",
        "templates",
        *extras,
    ]
    source = ADAPTERS / "aris"
    note = (source / "paths.md").read_text().strip()
    idea_note = (source / "idea-creator.md").read_text().strip()
    novelty_note = (source / "novelty-check.md").read_text().strip()
    origin = {}
    for p, data, mode in upstream("aris", work, sources, paths):
        target = p
        if p.parts[:2] == ("skills", "skills-codex"):
            target = PurePosixPath("skills") / p.relative_to("skills/skills-codex")
            if p.name == "SKILL.md":
                head, body = data.decode().split("\n---\n", 1)
                body = "\n" + note + "\n\n" + body.lstrip("\n")
                if p.parent.name == "idea-creator":
                    marker = "### Phase 6: Output — Ranked Idea Report\n\n"
                    if body.count(marker) != 1:
                        raise ValueError("Unexpected ARIS idea-creator layout")
                    body = body.replace(marker, marker + idea_note + "\n\n")
                if p.parent.name == "novelty-check":
                    marker = "### Phase B: Multi-Source Literature Search\n"
                    if body.count(marker) != 1:
                        raise ValueError("Unexpected ARIS novelty-check layout")
                    body = body.replace(marker, marker + novelty_note + "\n\n")
                data = (head + "\n---\n" + body).encode()
                origin[p.parent.name] = str(p)
        elif p.name == "SKILL.md":
            continue  # Use the native Codex version of paper-poster-html.
        copy_tracked(dest / target, data, mode)
    if len(origin) != COUNTS["aris"]:
        raise ValueError("Unexpected ARIS skill count")
    write(
        dest / "UPSTREAM.json",
        {**PINS["aris"], "source": PINS["aris"]["repository"], "paths": origin},
    )
    for filename in ("requirements.txt", "INSTALL.md"):
        write(dest / filename, (source / filename).read_bytes())


def v3(dest, work, sources):
    source = ADAPTERS / V3
    locate = (source / "locate.md").read_text().strip()
    for p, data, mode in upstream("agsci", work, sources, ["LICENSE", "skills"]):
        if p.name == "SKILL.md":
            # Keep the upstream task guidance, and locate the installed harness.
            doc = data.decode()
            start = doc.index("This skill lives in the AI-Scientist-v3")
            end = doc.index("\n- ", start)
            notice = (
                "**Modified by OceansStill.** This edition routes scripts through "
                "the local Codex runtime. See NOTICE.md at the plugin root.\n\n"
            )
            doc = doc[:start] + notice + locate + "\n" + doc[end:]
            if p.parent.name == "run-campaign":
                doc = doc.replace("`scripts/", "`$AGSCI/skills/run-campaign/scripts/")
            doc = doc.replace(" (create it with `uv sync` in `$AGSCI` if missing)", "")
            data = doc.encode()
        elif p.suffix == ".py" and p.parent.name == "scripts":
            data = (source / "delegate.py").read_bytes()
        copy_tracked(dest / p, data, mode)


def runtime(dest, name):
    src = ADAPTERS / name
    spec = "agsci" if name == V3 else "evoscientist"
    lock = {"runtime": spec, **PINS[spec]}
    if name == "evoscientist":
        lock["companion"] = {"runtime": "evoskills", **PINS["evoskills"]}
        write(
            dest / "LICENSE",
            (ROOT / "LICENSES/EvoScientist-Apache-2.0.txt").read_bytes(),
        )
        write(dest / "scripts/skills.py", (src / "skills.py").read_bytes())
    else:
        write(
            dest / "scripts/container_host.py",
            (ADAPTERS / "container_host.py").read_bytes(),
        )
    write(dest / "UPSTREAM.json", lock)
    write(dest / "skills" / name / "SKILL.md", (src / "SKILL.md").read_bytes())
    write(dest / "INSTALL.md", (src / "INSTALL.md").read_bytes())
    write(dest / "scripts/runtime.py", (ADAPTERS / "runtime.py").read_bytes())


def manifests(dest, name):
    src = ADAPTERS / name
    config = json.loads((src / "plugin.json").read_text())
    if config["name"] != name or config["version"] != VERSION:
        raise ValueError(f"Check the adapter name and version in {src / 'plugin.json'}")
    write(dest / "plugin.json", config)
    interface = config.pop("extensions")["com.openai"]["interface"]
    config.pop("$schema")
    write(
        dest / ".codex-plugin/plugin.json",
        {**config, "interface": interface, "skills": "./skills"},
    )
    write(dest / "assets/icon.svg", (src / "icon.svg").read_bytes())
    write(dest / "NOTICE.md", (ROOT / "NOTICE.md").read_bytes())
    write(dest / "CITATION.cff", (ROOT / "CITATION.cff").read_bytes())
    write(dest / "references.bib", (ROOT / "references.bib").read_bytes())


def build(output, sources=None):
    output = output.expanduser().resolve()
    if output.exists():
        raise SystemExit(f"Destination already exists. Choose a new --output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".assemble-") as tmp:
        work = Path(tmp)
        market = work / "marketplace"
        entries = []
        for name, expected in COUNTS.items():
            dest = market / "plugins" / name
            manifests(dest, name)
            if name == "aris":
                aris(dest, work, sources)
            elif name == ATLAS:
                for doc in (ADAPTERS / name / "skills").glob("*/SKILL.md"):
                    write(
                        dest / "skills" / doc.parent.name / doc.name, doc.read_bytes()
                    )
                write(dest / "scripts/atlas.py", (ROOT / "forge_atlas.py").read_bytes())
                write(
                    dest / "scripts/atlas_view.html",
                    (ADAPTERS / name / "atlas_view.html").read_bytes(),
                )
                write(dest / "LICENSE", (ROOT / "LICENSE.md").read_bytes())
            elif name in COLLECTIONS:
                # Run the local Forge adapter. Only read data from the upstream archive.
                assemble = runpy.run_path(str(ADAPTERS / name / "adapter.py"))[
                    "assemble"
                ]
                assemble(dest, work, sources, upstream, write)
                write(dest / "UPSTREAM.json", PINS[COLLECTIONS[name]])
            else:
                runtime(dest, name)
                if name == V3:
                    v3(dest, work, sources)
            found = sorted((dest / "skills").glob("*/SKILL.md"))
            if len(found) != expected:
                raise ValueError(f"{name} expected {expected} skills, got {len(found)}")
            for skill in found:
                header = skill.read_text(encoding="utf-8").split("---", 2)[1]
                m = re.search(r"^name:[ \t]*(.+)$", header, re.M)
                if not m or m[1].strip().strip("\"'") != skill.parent.name:
                    raise ValueError(f"Unexpected skill name in {skill}")
            entries.append(
                {
                    "name": name,
                    "source": {"source": "local", "path": "./plugins/" + name},
                    "policy": {
                        "installation": "AVAILABLE",
                        "authentication": "ON_INSTALL",
                    },
                    "category": "Scientific Research",
                }
            )
            print(f"{name} · {len(found)} {'skill' if expected == 1 else 'skills'}")
        write(
            market / ".agents/plugins/marketplace.json",
            {"name": MARKET, "interface": {"displayName": TITLE}, "plugins": entries},
        )
        skills = build_registry(market, PINS)
        check_recipes(skills)
        write(market / "registry.json", {"version": VERSION, "skills": skills})
        print(f"Skill registry · {len(skills)} entries including two Forge launchers")
        market.rename(output)
    print(f"Built {TITLE} {VERSION} at {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"{TITLE} {VERSION}")
    parser.add_argument("--output", type=Path, default=ROOT / "build/marketplace")
    parser.add_argument(
        "--sources",
        type=Path,
        help="Directory containing aris, agsci, orchestra and researchstudio Git repositories",
    )
    args = parser.parse_args()
    build(args.output, args.sources)
