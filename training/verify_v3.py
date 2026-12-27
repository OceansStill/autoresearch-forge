"""Read existing v3 evidence using the installed harness's own validators."""

import json
from pathlib import Path
import sys


def main(run):
    # forge_training has checked the pinned checkout and set it as cwd.
    sys.path.insert(0, str(Path.cwd()))
    from src.pipeline.config import completed_investigation_outcome
    from src.final_evaluation.runner import (
        resolve_frozen_incumbent,
        verify_final_manifest,
    )

    investigation = run / "investigation"
    outcome = completed_investigation_outcome(investigation)
    if outcome is None:
        raise ValueError("Native completion receipt did not validate")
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
