# AutoResearch Forge runs these CLIs in their dedicated environment when installed.
if __name__ == "__main__":
    import os as _os
    import sys as _sys
    from pathlib import Path as _Path

    _home = _Path(
        _os.environ.get("RESEARCH_PLUGIN_HOME", "~/.local/share/research-plugins")
    ).expanduser()
    _venv = _home / "envs/researchstudio-idea"
    _python = _venv / "bin/python"
    if _python.is_file() and _Path(_sys.prefix).resolve() != _venv.resolve():
        if not (_venv / "pyvenv.cfg").is_file() or _os.environ.get(
            "FORGE_STUDIO_REEXEC"
        ):
            raise SystemExit(
                "Invalid Forge ResearchStudio environment. Check INSTALL.md."
            )
        _os.environ["FORGE_STUDIO_REEXEC"] = "1"
        _os.execv(
            str(_python), [str(_python), str(_Path(__file__).resolve()), *_sys.argv[1:]]
        )
