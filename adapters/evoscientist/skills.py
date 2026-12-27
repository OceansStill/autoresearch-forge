"""Install any missing EvoSkills through EvoScientist and verify its native inventory."""

from pathlib import Path
import sys
import tempfile
from EvoScientist.paths import Workspace, GLOBAL_SKILLS_DIR
from EvoScientist.tools.skills_manager import install_skill, list_skills

source = Path(sys.argv[1]) / "src/evoskills/skills"
wanted = sorted(f.parent.name for f in source.glob("*/SKILL.md"))
if len(wanted) != 16:
    raise SystemExit("Pinned EvoSkills checkout missing or incomplete.")
with tempfile.TemporaryDirectory(prefix="evo-native-check-") as folder:
    ws = Workspace(Path(folder))
    if "--install" in sys.argv[2:]:
        for name in wanted:
            target = GLOBAL_SKILLS_DIR / name
            if not target.exists() and not target.is_symlink():
                result = install_skill(str(source / name), workspace=ws)
                if not result.get("success"):
                    raise SystemExit(f"{name}: {result.get('error')}")
    seen = {s.name for s in list_skills(workspace=ws, include_system=True)}
    missing = set(wanted) - seen
    print(
        "EvoSkills",
        len(wanted) - len(missing),
        "/",
        len(wanted),
        "in",
        GLOBAL_SKILLS_DIR,
    )
    print("Available:", ", ".join(sorted(seen)))
    if missing:
        raise SystemExit(f"Missing: {sorted(missing)}")
