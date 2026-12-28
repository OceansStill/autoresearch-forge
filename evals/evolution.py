"""Rehearse a two-generation selector update using only invented votes in a temporary project."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from build import ROOT
from forge_evolution import History, _arm_id


def demo():
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        project, vault = root / "rehearsal", root / "questions"
        schedule = [False, False, True, False, True, True]
        batches = 9
        for index in range(batches):
            batch = vault / str(index)
            batch.mkdir(parents=True)
            for task in ("a", "b"):
                (batch / f"{task}.md").write_text(f"Software test {index} {task}")

        def cli(*args):
            return subprocess.check_output(
                [sys.executable, "-B", ROOT / "forge.py", *args], text=True
            )

        def evolve(action, *args):
            return json.loads(cli("evolve", action, project, *args))

        cli(
            "init",
            project,
            "--question",
            "Design an update",
            "--workflow",
            "architecture",
        )
        (project / "note").write_text("Exercise a change in the stated comparison.")
        lesson = cli(
            "evidence",
            "learn",
            project,
            "--source",
            "note",
            "--scope",
            "Disposable rehearsal",
            "--before",
            "Compare average outcomes",
            "--after",
            "Compare paired changes",
        ).split()[0]
        evolve("init", "--holdouts", vault, "--model", "scripted fixtures only")
        log = []
        for index, prefer_new in enumerate(schedule):
            name = f"r{index + 1}"
            proposal = evolve("propose", name, "--lesson", lesson, "--auto")
            evolve("open", name, "--holdouts", vault)
            history = History(project / "evolution")
            assert not history.config["prospective"]
            trial = history.trials[name]
            batch = history.root / "trials" / name

            def panel(task):
                return trial["transfer"] if task.name.startswith("transfer-") else trial

            for task in batch.iterdir():
                group = panel(task)
                candidate = _arm_id(group["candidate"])
                for arm in (group["control"], group["candidate"]):
                    folder = task / _arm_id(arm)
                    shutil.copyfile(folder / "brief.md", folder / "sent.md")
                    value = "Red" if folder.name == candidate else "Blue"
                    (folder / "answer.md").write_text(
                        f"{value} fixture {index} {task.name}"
                    )
            evolve("blind", name)
            # Only this disposable fixture sees the mapping before declaring a vote.
            for task in batch.iterdir():
                candidate = _arm_id(panel(task)["candidate"])
                key = json.loads((task / "key.json").read_text())["mapping"]
                label = next(
                    k for k, v in key.items() if (v == candidate) == prefer_new
                )
                form = task / "assessment.json"
                vote = json.loads(form.read_text())
                vote.update(mechanisms="A,B", group_reason="Scripted test.")
                quotes = {
                    k: (task / v / "answer.md").read_text() for k, v in key.items()
                }
                for axis in vote["criteria"].values():
                    axis.update(choice=label, reason="Scripted test.", quotes=quotes)
                form.write_text(json.dumps(vote))
            result = evolve("decide", name)
            state = evolve("status")
            assert not result["researcher_changed"] and not state["recheck"]
            log.append(
                dict(
                    trial=name,
                    layer=proposal["kind"],
                    control=proposal["control"],
                    candidate=proposal["candidate"],
                    repair=proposal["repair"],
                    transfer=proposal["transfer"],
                    retained=result["score"]["retain"],
                    selector_generation=state["policy"]["generation"],
                    researcher_generation=state["researcher_generation"],
                )
            )
        assert [row["selector_generation"] for row in log] == [0, 0, 1, 1, 2, 2]
        assert state["researcher_generation"] == 1 and state["remaining"] == 0
        for _ in range(3):
            evolve("rollback", "--reason", "Rehearsal complete")
        assert not evolve("status")["active"]
        return dict(
            software_fixture_only=True,
            scope="Scripted votes in rehearsal mode. No models, training or scientific results.",
            tasks=batches * 2,
            trials=log,
            restored_initial_pair=True,
        )


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
