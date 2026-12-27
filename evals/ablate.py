"""Paired offline checks of scope selection and premise alerts. Use python3 -m evals.ablate."""

import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import forge
import forge_evidence
from forge_plan import compose

# Gold labels describe the requested endpoint. All questions are synthetic.
REQUESTS = (
    ("只许愿，模型如何摆脱固定深度？", "directions"),
    ("只设定研究目标，考虑新优化器", "directions"),
    ("仅澄清科学问题，先不要训练", "directions"),
    ("我只想重构研究问题，考虑新架构", "directions"),
    ("Goal setting only for an optimizer", "directions"),
    ("Only define the research objective for a model", "directions"),
    ("Just reframe the question about a theorem", "directions"),
    ("Sharpen only. When does this change the mechanism?", "directions"),
    ("只要几个科学问题，涉及参数扫描", "directions"),
    ("Only derive the update rule", "proposal"),
    ("只推导新优化器，不做超参搜索", "proposal"),
    ("仅做训练设计，用 AdamW 训练新架构", "design"),
    ("Plan only. Compare two optimizers.", "design"),
    ("不只是重构问题，需要研究新架构", "memory"),
    ("Not only reframe the problem, evaluate a new optimizer.", "memory"),
    ("Compare optimizers for the same model", "memory"),
)
# Each row varies one property of the second record unless stated.
PAIRS = (
    ("matched", True, {}),
    ("matched reports", True, {"reports": True}),
    ("punctuation", True, {"before": "lower loss."}),
    ("single miss", False, {"single": True}),
    ("duplicate contents", False, {"copy": True}),
    ("repeated intervention", False, {"fix": "one"}),
    ("changed question", False, {"stale": "question.md"}),
    ("edited evidence", False, {"stale": "two.json"}),
    ("other endpoint", False, {"scope": "latency"}),
    ("other assumption", False, {"premise": "capacity"}),
    ("other prediction", False, {"before": "stable loss"}),
    ("same study", False, {"reports": True, "study_id": "one"}),
    ("short training", False, {"reports": True, "status": "undertrained"}),
    ("late prediction", False, {"reports": True, "coverage": "uncovered"}),
    ("single seed", False, {"reports": True, "coverage": "limited"}),
    ("different window", False, {"reports": True, "window": [16, 64]}),
    ("test receipt", False, {"reports": True, "synthetic": True}),
    ("implementation bug", False, {"reason": "implementation"}),
)


def routing(skills):
    def run():
        outcomes = [compose(skills, q)["steps"][-1]["stage"] for q, _ in REQUESTS]
        missed = [
            q for (q, target), value in zip(REQUESTS, outcomes) if value != target
        ]
        return dict(correct=len(REQUESTS) - len(missed), missed=missed)

    active = run()
    with patch("forge_recipes._FRAMING", ()):
        disabled = run()
    return dict(total=len(REQUESTS), enabled=active, disabled=disabled)


def replay(root, changes):
    (root / "research-wiki").mkdir()
    (root / "forge-plan.json").write_text('{"workflow":"architecture"}')
    (root / "question.md").write_text("Illustrative software fixture")
    for key in ("one", "two"):
        change = changes if key == "two" else {}
        if change.get("single"):
            break
        data = {"label": "one" if change.get("copy") else key}
        # Exercise the reader for a complete, non-synthetic study with mock inputs.
        # These temporary files never leave this software test.
        if changes.get("reports"):
            data.update(
                study_id=change.get("study_id", key),
                status=change.get("status", "complete"),
                synthetic=change.get("synthetic", False),
                learning_window=change.get("window", [8, 32]),
                window_coverage={"status": change.get("coverage", "covered")},
            )
        path = root / (key + ".json")
        path.write_text(json.dumps(data))
        reason = change.get("reason", "failed-prediction")
        event = argparse.Namespace(
            project=root,
            action="learn",
            source=[path.name],
            scope=change.get("scope", "loss"),
            before=change.get("before", "lower loss"),
            after="compare to reference",
            premise=change.get("premise", "depth")
            if reason == "failed-prediction"
            else None,
            fix=change.get("fix", key) if reason == "failed-prediction" else None,
            reason=reason,
        )
        with redirect_stdout(io.StringIO()):
            forge_evidence._handle(event)
    if "stale" in changes:
        (root / changes["stale"]).write_text("amended")
    events = forge_evidence._events(root)
    return {
        "off": False,
        "count_only": sum(e["status"] == "failed-prediction" for e in events) >= 2,
        "scoped": "attack-premise" in forge_evidence.step_context(root, "decision"),
    }


def alerts():
    arms = {}
    for name, target, changes in PAIRS:
        with tempfile.TemporaryDirectory() as folder:
            for arm, result in replay(Path(folder).resolve(), changes).items():
                counts = arms.setdefault(arm, dict(hits=0, false_alarms=[], misses=[]))
                if result and target:
                    counts["hits"] += 1
                if result != target:
                    counts["false_alarms" if result else "misses"].append(name)
    return dict(total=len(PAIRS), positives=sum(case[1] for case in PAIRS), **arms)


if __name__ == "__main__":
    market = Path(os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace"))
    report = dict(
        version=forge.VERSION,
        guide_bytes=forge.GUIDE.stat().st_size,
        scope=routing(forge.registry_at(market)),
        premise=alerts(),
        measures="Synthetic software fixtures only. No model generation or scientific outcomes.",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
