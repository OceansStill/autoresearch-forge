"""Offline project preflights against the built skill registry."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import forge
from adapters import container_host


MARKET = Path(
    os.environ.get("FORGE_MARKETPLACE", forge.ROOT / "build/marketplace")
).resolve()
REVIEW = "agentic-scientist-v3:review-paper"
CAMPAIGN = "agentic-scientist-v3:run-campaign"
IDEATION = "evoskills:research-ideation"
SPARK = "researchstudio-idea:idea-spark"
SEARCH = "researchstudio-idea:paper-search"
CLAIM = "aris:result-to-claim"


def present_files(skills, marketplace, pins):
    """Isolate context checks from the external Git checkouts and runtimes."""
    return [{"id": s["id"], "status": "present", "detail": "Fixture"} for s in skills]


class OfflineChecks(unittest.TestCase):
    def start(self, replacement):
        obj = replacement.start()
        self.addCleanup(replacement.stop)
        return obj

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.project = self.home / "local project"
        self.start(
            patch.dict(
                os.environ,
                HOME=str(self.home),
                RESEARCH_PLUGIN_HOME=str(self.home),
                FORGE_MARKETPLACE=str(MARKET),
                PYTHONDONTWRITEBYTECODE="1",
            )
        )
        for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "FORGE_CONTAINER_ENGINE"):
            os.environ.pop(key, None)


class DoctorTests(OfflineChecks):
    def cli(self, command, *args, code=0):
        output = StringIO()
        argv = ["forge.py", command, str(self.project), *map(str, args)]
        with patch.object(sys, "argv", argv), redirect_stdout(output):
            result = forge.main()
        self.assertEqual(result or 0, code, output.getvalue())
        return output.getvalue()

    def create(self, *assignments):
        options = [x for assignment in assignments for x in ("--use", assignment)]
        self.cli(
            "init", "--question", "Private fixture", "--workflow", "custom", *options
        )

    def doctor(self, *args, code=0):
        text = self.cli("doctor", "--json", *args, code=code)
        self.assertNotIn("Private fixture", text)
        return {row["id"]: row for row in json.loads(text)}

    def test_files_only_and_stage_skip_unrelated_probes(self):
        self.create(
            f"proposal={SPARK}", f"writing={REVIEW}", "design=aris:experiment-plan"
        )
        engine = self.start(patch("forge_checks.probe"))
        studio = self.start(patch("forge_checks.studio_check"))
        report = self.doctor("--files-only", code=1)
        self.assertEqual(report[SPARK]["status"], "present")
        self.assertEqual(report[REVIEW]["status"], "missing")
        self.assertEqual(
            list(self.doctor("--stage", "design")), ["aris:experiment-plan"]
        )
        with self.assertRaisesRegex(ValueError, "No results step"):
            self.doctor("--stage", "results")
        engine.assert_not_called()
        studio.assert_not_called()

    def test_paper_skill_reports_scope_material_and_engine_separately(self):
        self.create(f"proposal={REVIEW}", f"writing={REVIEW}")
        self.start(patch("forge.inspect_skills", present_files))
        probe = self.start(
            patch("forge_checks.probe", return_value=("missing", "No image"))
        )
        row = self.doctor("--image", "fixture:v1", code=1)[REVIEW]
        self.assertEqual((row["files"], row["status"]), ("present", "check-scope"))
        for detail in ("proposal", "paper_review_packet.md", "No image"):
            self.assertIn(detail, row["detail"])
        probe.assert_called_once_with(self.home, "fixture:v1")
        packet = self.home / "paper_review_packet.md"
        packet.touch()
        options = ("--stage", "writing", "--context", self.home)
        self.assertEqual(self.doctor(*options, code=1)[REVIEW]["status"], "needs-input")
        packet.write_text("Evidence")
        self.assertEqual(self.doctor(*options, code=1)[REVIEW]["status"], "missing")
        probe.return_value = ("present", "Fixture engine")
        self.assertEqual(self.doctor(*options)[REVIEW]["status"], "present")
        (self.project / packet.name).write_text("Evidence")
        row = self.doctor("--stage", "writing", code=1)[REVIEW]
        self.assertEqual(row["status"], "needs-context")

    def test_valid_writing_use_does_not_mask_another_stage(self):
        # The validation capability alone would also match the evidence stage.
        self.create(f"evidence={REVIEW}", f"writing={REVIEW}")
        (self.home / "paper_review_packet.md").write_text("Packet")
        self.start(patch("forge.inspect_skills", present_files))
        self.start(
            patch("forge_checks.probe", return_value=("present", "Fixture engine"))
        )
        row = self.doctor("--context", self.home, code=1)[REVIEW]
        self.assertEqual(row["status"], "check-scope")

    def test_campaign_checks_scaffold_without_running_it(self):
        self.create(f"results={CAMPAIGN}")
        self.start(patch("forge.inspect_skills", present_files))
        self.start(patch("forge_checks.probe", return_value=("unverified", "Podman")))
        (self.home / "task.md").write_text("Experimental task")
        row = self.doctor("--context", self.home, code=1)[CAMPAIGN]
        self.assertEqual(row["status"], "needs-input")
        self.assertIn("scaffold", row["detail"])
        program = self.home / "program_0"
        for name in ("evaluate.py", "capture.py"):
            (self.home / name).write_text("raise RuntimeError('Must never be run')")
        program.write_text("A file is not a program directory")
        self.assertEqual(
            self.doctor("--context", self.home, code=1)[CAMPAIGN]["status"],
            "needs-input",
        )
        program.unlink()
        program.mkdir()
        self.assertEqual(
            self.doctor("--context", self.home, code=1)[CAMPAIGN]["status"],
            "needs-input",
        )
        (program / "program.py").write_text("raise RuntimeError('Must never be run')")
        for name in ("evaluate.py", "capture.py"):
            script = self.home / name
            code = script.read_text()
            script.write_text("")
            self.assertEqual(
                self.doctor("--context", self.home, code=1)[CAMPAIGN]["status"],
                "needs-input",
            )
            script.write_text(code)
        with patch("subprocess.run") as run:
            row = self.doctor("--context", self.home, code=1)[CAMPAIGN]
            self.assertEqual(row["status"], "unverified")
            run.assert_not_called()

    def test_evo_workspace_is_not_a_session_check(self):
        self.create(f"directions={IDEATION}")
        self.start(patch("forge.inspect_skills", present_files))
        workspace = self.home / "evo"
        row = self.doctor("--evo-workspace", workspace, code=1)[IDEATION]
        self.assertEqual(row["status"], "needs-context")
        workspace.mkdir()
        row = self.doctor("--evo-workspace", workspace)[IDEATION]
        self.assertEqual(row["status"], "present")
        self.assertIn("unchecked", row["detail"])

    def test_studio_imports_use_the_managed_interpreter_and_correct_scope(self):
        self.create(
            f"proposal={SPARK}", f"novelty={SEARCH},researchstudio-idea:scoop-check"
        )
        python = self.home / "envs/researchstudio-idea/bin/python"
        python.parent.mkdir(parents=True)
        python.touch()

        def imports(cmd, **kwargs):
            self.assertEqual(cmd[:4], [str(python), "-I", "-B", "-c"])
            self.assertTrue({"requests", "openreview"}.issubset(cmd[5:]))
            missing = ["pymupdf"] if "pymupdf" in cmd[5:] else []
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(missing))

        with patch("subprocess.run", side_effect=imports) as run:
            rows = self.doctor(code=1)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(rows[SEARCH]["status"], "present")
            for key in (SPARK, "researchstudio-idea:scoop-check"):
                self.assertEqual(rows[key]["status"], "missing")
                self.assertIn("pymupdf", rows[key]["detail"])
        with patch("subprocess.run", side_effect=OSError):
            self.assertEqual(self.doctor(code=1)[SEARCH]["status"], "missing")

    def test_role_is_project_local_and_audit_is_required_for_claims(self):
        self.create(f"decision={CLAIM}")
        role = self.project / ".codex/agents/aris-fanout-leaf.toml"
        source = MARKET / "plugins/aris/agents" / role.name
        self.assertEqual(role.read_bytes(), source.read_bytes())
        self.assertIn('sandbox_mode = "read-only"', role.read_text())
        self.assertEqual(self.doctor(code=1)[CLAIM]["status"], "needs-input")
        review = {"status": "pass", "inputs_bound": False, "families": "same"}
        with patch("forge_checks.review_context", return_value=review):
            row = self.doctor(code=1)[CLAIM]
            self.assertEqual(row["status"], "unverified")
            self.assertIn("provisional", row["detail"])
            review.update(inputs_bound=True, families="distinct", status="fail")
            self.assertEqual(self.doctor(code=1)[CLAIM]["status"], "check-audit")
            review["status"] = "pass"
            self.assertEqual(self.doctor()[CLAIM]["status"], "present")

    def test_legacy_question_and_handoffs_require_rechecking_after_replan(self):
        self.create("proposal=aris:formula-derivation")
        path = self.project / forge.PLAN
        old = json.loads(path.read_text())
        old["version"] = "3.0.0"
        old.pop("question_sha256")
        path.write_text(json.dumps(old))
        note = self.project / "handoffs/proposal.md"
        note.write_text("Old derivation")
        self.cli("replan")
        self.assertEqual(note.read_text(), "Old derivation")
        self.assertIn("stale", self.cli("status"))
        note.write_text("Rechecked derivation")
        self.doctor()
        (self.project / "question.md").write_text("Changed question")
        row = self.doctor(code=1)["aris:formula-derivation"]
        self.assertEqual(row["status"], "stale")
        self.assertIn("question.md", row["detail"])

    def test_stale_propagates_in_custom_order_only(self):
        self.create(
            "decision=aris:experiment-audit",
            "proposal=aris:formula-derivation",
            "evidence=aris:research-lit",
        )
        for name in ("decision", "proposal", "evidence"):
            (self.project / f"handoffs/{name}.md").write_text("Prior note")
        self.cli("replan", "--use", "proposal=aris:proof-checker")
        self.doctor("--stage", "decision")
        record = json.loads(self.cli("step", "evidence", "--json"))
        self.assertEqual(
            record["recheck"], ["handoffs/proposal.md", "handoffs/evidence.md"]
        )
        (self.project / "handoffs/proposal.md").write_text("Reviewed proposal")
        self.doctor("--stage", "proposal")
        row = self.doctor("--stage", "evidence", code=1)["aris:research-lit"]
        self.assertEqual(row["status"], "stale")
        self.assertNotIn("handoffs/proposal.md", row["detail"])


class ContainerProbeTests(OfflineChecks):
    def setUp(self):
        super().setUp()
        self.start(patch("shutil.which", return_value="/fixture/bin/tool"))
        self.service = self.start(patch("subprocess.Popen"))
        self.run = self.start(patch("subprocess.run"))
        self.run.return_value.returncode = 0

    def test_explicit_endpoint_wins_and_only_inspects_local_image(self):
        os.environ.update(
            DOCKER_HOST="unix:///fixture", FORGE_CONTAINER_ENGINE="podman"
        )
        self.assertEqual(container_host.probe(self.home, "local:v1")[0], "present")
        self.service.assert_not_called()
        self.assertEqual(
            [c.args[0] for c in self.run.call_args_list],
            [["docker", "info"], ["docker", "image", "inspect", "local:v1"]],
        )
        self.run.side_effect = [
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 1),
        ]
        self.assertEqual(container_host.probe(self.home, "absent")[0], "missing")

    def test_rootless_podman_stays_unverified_and_cleans_up(self):
        (self.home / "container-engine").write_text("podman")
        service = self.service.return_value
        service.poll.return_value = None
        self.start(patch("os.geteuid", return_value=1000, create=True))
        self.start(patch.object(Path, "is_socket", return_value=True))
        self.assertEqual(container_host.probe(self.home, "fixture")[0], "unverified")
        socket = self.service.call_args.args[0][-1]
        self.assertTrue(socket.startswith("unix://"))
        self.assertEqual(self.run.call_args.kwargs["env"]["DOCKER_HOST"], socket)
        self.assertNotIn("DOCKER_HOST", os.environ)
        service.terminate.assert_called_once()
        service.wait.assert_called_once()
