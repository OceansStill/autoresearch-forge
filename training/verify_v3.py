"""Read existing v3 evidence using the installed harness's own validators."""

import json
from pathlib import Path
import sys


def check_search(run):
    """Use only read-only upstream operations. Never prepare a fallback here."""
    from src.pipeline.config import (
        completed_investigation_outcome,
        validate_investigation_resume_state,
    )
    from src.final_evaluation.runner import _tree_digest, resolve_frozen_incumbent
    from src.investigation.task_contract import task_scaffold_fingerprint
    from src.pipeline.downstream_selection import preview_downstream_selection

    investigation = run / "investigation"
    if not (run / ".investigation_completion.json").is_file():
        return {"checkpoint_errors": validate_investigation_resume_state(investigation)}
    outcome = completed_investigation_outcome(investigation)
    if outcome is None:
        raise ValueError("Native completion receipt did not validate")
    result = {"reported_search_outcome": outcome}
    if (run / "task/task_contract.json").is_file():
        result["task_tree_sha256"] = task_scaffold_fingerprint(run / "task")
    if outcome == "completed_no_winner":
        selection = preview_downstream_selection(investigation)
        if selection is None:
            return dict(result, selection="none")
        if not (run / ".downstream_selection.json").is_file():
            return dict(
                result, selection="preview", fallback=selection["selection_kind"]
            )
        result["fallback"] = selection["selection_kind"]
    program, _ = resolve_frozen_incumbent(investigation)
    return dict(result, selection="frozen", program_tree_sha256=_tree_digest(program))


def main(run, final_dir=None):
    # forge_training has checked the pinned checkout and set it as cwd.
    sys.path.insert(0, str(Path.cwd()))
    if final_dir is None:
        print(json.dumps(check_search(run), allow_nan=False))
        return
    from src.pipeline.config import PipelineConfig, completed_investigation_outcome
    from src.pipeline.paths import derive_paths
    from src.final_evaluation.runner import (
        resolve_frozen_incumbent,
        verify_final_manifest,
    )

    if (
        not final_dir.is_relative_to(run)
        or final_dir == run
        or final_dir.resolve(strict=True) != final_dir
    ):
        raise ValueError("Expected a run-local final directory without links")
    cfg = PipelineConfig()
    cfg.paths.run_dir = str(run)
    cfg.paths.final_evaluation_dir = str(final_dir)
    paths = derive_paths(cfg)
    investigation = paths.investigation_workspace_dir
    outcome = completed_investigation_outcome(investigation)
    if outcome is None:
        raise ValueError("Native completion receipt did not validate")
    if (
        outcome == "completed_no_winner"
        and not (run / ".downstream_selection.json").is_file()
    ):
        raise ValueError("No frozen fallback for a search without a winner")
    program, _ = resolve_frozen_incumbent(investigation)
    result = verify_final_manifest(
        paths.final_dir, task_dir=paths.task_dir, program_dir=program
    )
    # Schema 3 binds the episode metadata to the results tree and checks the
    # host usage against the task budget. Older schemas make neither claim.
    summary = {}
    if result["schema_version"] == 3:
        summary = {k: result[k] for k in ("evaluation_evidence", "compute_usage")}
    print(
        json.dumps(
            {
                **summary,
                "reported_search_outcome": outcome,
                "final_evaluation": "qualified"
                if result["correct"]
                else "not_qualified",
                "sealed_metrics": result["metrics"],
                "task_tree_sha256": result["task_tree_sha256"],
                "program_tree_sha256": result["program_tree_sha256"],
            },
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    checks = parser.add_mutually_exclusive_group(required=True)
    checks.add_argument("--check-search", action="store_true")
    checks.add_argument("--final-dir", type=Path)
    args = parser.parse_args()
    main(args.run, args.final_dir)
