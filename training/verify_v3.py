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


def main(run):
    # forge_training has checked the pinned checkout and set it as cwd.
    sys.path.insert(0, str(Path.cwd()))
    if sys.argv[2:] == ["--check-search"]:
        print(json.dumps(check_search(run), allow_nan=False))
        return
    from src.pipeline.config import completed_investigation_outcome
    from src.final_evaluation.runner import (
        resolve_frozen_incumbent,
        verify_final_manifest,
    )

    investigation = run / "investigation"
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
        run / "final_evaluation", task_dir=run / "task", program_dir=program
    )
    print(
        json.dumps(
            {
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
    main(Path(sys.argv[1]))
