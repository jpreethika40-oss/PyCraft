import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.factory as factory_module
import app.main as main_module


def _sample_requirements_payload() -> dict:
    return {
        "problem_statement": "Build a clean arithmetic utility and verify it thoroughly.",
        "intended_users": ["Developers", "QA Engineers"],
        "functional_requirements": [
            "REQ-1: Provide an add(a, b) helper function returning numeric sum.",
            "REQ-2: Handle negative integers and zero accurately.",
        ],
        "non_functional_requirements": ["Zero external runtime dependencies"],
        "assumptions": ["Runs on Python 3.10+."],
        "open_questions": [],
    }


def _sample_design_payload() -> dict:
    return {
        "design_summary": "A lightweight calc.py module paired with unit tests.",
        "components": [
            {
                "name": "Calculator Module",
                "responsibility": "Implements add(a, b) and arithmetic helpers in calc.py.",
            }
        ],
        "data_flow": ["Caller invokes calc.add(a, b) and receives int/float sum."],
        "implementation_tasks": [
            {
                "id": "TASK-001",
                "description": "Implement calc.py arithmetic functions",
                "acceptance_criteria": [
                    "calc.add(2, 3) returns 5",
                    "calc.add(-1, 1) returns 0",
                ],
                "dependencies": [],
            },
            {
                "id": "TASK-002",
                "description": "Add edge-case validation for calc.py",
                "acceptance_criteria": ["Supports float inputs cleanly"],
                "dependencies": ["TASK-001"],
            },
        ],
        "risks": ["Missing unit coverage for negative inputs."],
        "assumptions": ["Standard library unittest is available."],
        "decisions_requiring_review": ["Confirm numeric precision handling."],
        "mermaid_diagram": "flowchart LR\n  Caller --> calc[calc.py]",
    }


def _sample_test_plan_payload(
    task_id: str = "TASK-001",
    proposed_files: list | None = None,
) -> dict:
    return {
        "test_objective": "Verify calc.add behavior and edge cases against REQ-1 and TASK-001.",
        "summary": "Combines a manual smoke review case with automated Python unittest assertions.",
        "test_cases": [
            {
                "id": "TC-001",
                "title": "Verify positive addition and zero handling",
                "requirement_or_task_ref": "REQ-1 / TASK-001",
                "setup_inputs": ["Import calc.add from workspace module"],
                "steps": [
                    "Call calc.add(2, 3)",
                    "Call calc.add(0, -4)",
                ],
                "expected_result": "Returns 5 and -4 respectively.",
                "priority": "high",
                "test_type": "automated",
            },
            {
                "id": "TC-002",
                "title": "Inspect code style and zero-dependency compliance",
                "requirement_or_task_ref": "TASK-001",
                "setup_inputs": ["Open calc.py in PyCraft workspace viewer"],
                "steps": ["Confirm only standard library types are used."],
                "expected_result": "No third-party imports exist in calc.py.",
                "priority": "medium",
                "test_type": "manual",
            },
        ],
        "proposed_test_files": proposed_files if proposed_files is not None else [],
        "notes": ["Tests require explicit user approval before saving or executing."],
    }


def _mock_gemini_client_for_response(raw_text: str, captured: dict | None = None):
    class FakeModels:
        def generate_content(self, **kwargs):
            if captured is not None:
                captured["model"] = kwargs.get("model")
                contents = kwargs.get("contents") or []
                prompt_parts = []
                for content_item in contents:
                    for part in getattr(content_item, "parts", []) or []:
                        if getattr(part, "text", None):
                            prompt_parts.append(part.text)
                captured["contents"] = "\n".join(prompt_parts)
                config = kwargs.get("config")
                captured["system_instruction"] = getattr(config, "system_instruction", None)
            return SimpleNamespace(text=raw_text)

    return SimpleNamespace(models=FakeModels())


def _patch_gemini_client(raw_text: str, captured: dict | None = None):
    fake_client = _mock_gemini_client_for_response(raw_text, captured=captured)
    return patch("app.factory.genai.Client", return_value=fake_client)


class FactoryPhase4Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_dir = Path(self.temp_dir.name) / "workspace"
        self.factory_dir = Path(self.temp_dir.name) / "factory"
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.factory_dir.mkdir(parents=True, exist_ok=True)

        self.env_patcher = patch.dict(
            os.environ,
            {
                "PYCRAFT_WORKSPACE": str(self.workspace_dir),
                "PYCRAFT_FACTORY_DIR": str(self.factory_dir),
                "GEMINI_API_KEY": "fake-secret-key-for-phase4-tests",
                "GEMINI_MODEL": "gemini-test-phase4-model",
            },
        )
        self.env_patcher.start()
        self.client = TestClient(main_module.app)

    def tearDown(self):
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def _create_approved_project(self, apply_task_1: bool = False) -> str:
        created = self.client.post(
            "/factory/projects",
            json={"name": "Calc Factory", "idea": "Build and test a calculator utility."},
        )
        self.assertEqual(created.status_code, 201)
        project_id = created.json()["id"]

        self.assertEqual(
            self.client.put(
                f"/factory/projects/{project_id}/requirements",
                json=_sample_requirements_payload(),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/requirements/approve",
                json={"approved": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(
                f"/factory/projects/{project_id}/design",
                json=_sample_design_payload(),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/design/approve",
                json={"approved": True},
            ).status_code,
            200,
        )

        if apply_task_1:
            coding_payload = {
                "task_id": "TASK-001",
                "task_title": "Implement calc.py",
                "approach_summary": "Create calc.py with add(a, b).",
                "files": [
                    {
                        "path": "calc.py",
                        "change_type": "create",
                        "content": "def add(a, b):\n    return a + b\n",
                        "reason": "Implement arithmetic helper",
                    }
                ],
                "notes": [],
            }
            with _patch_gemini_client(json.dumps(coding_payload)):
                prop_res = self.client.post(
                    f"/factory/projects/{project_id}/coding/propose",
                    json={"task_id": "TASK-001"},
                )
                self.assertEqual(prop_res.status_code, 200)
                proposal_id = prop_res.json()["pending_coding_proposal"]["proposal_id"]

            apply_res = self.client.post(
                f"/factory/projects/{project_id}/coding/apply",
                json={"proposal_id": proposal_id, "approved": True},
            )
            self.assertEqual(apply_res.status_code, 200)

        return project_id

    def test_testing_blocked_until_approvals_and_stage_gates(self):
        created = self.client.post(
            "/factory/projects",
            json={"name": "Gate Check", "idea": "Check testing gates."},
        )
        project_id = created.json()["id"]

        # Blocked before requirements approved
        res1 = self.client.post(
            f"/factory/projects/{project_id}/testing/plan/generate",
            json={"task_id": "TASK-001"},
        )
        self.assertEqual(res1.status_code, 409)

        # Presets check returns 404 for unknown project
        self.assertEqual(
            self.client.get("/factory/projects/proj_missing/testing/presets").status_code,
            404,
        )

        # Create fully approved project
        approved_id = self._create_approved_project(apply_task_1=False)

        # Unknown task rejected cleanly with 400
        bad_task = self.client.post(
            f"/factory/projects/{approved_id}/testing/plan/generate",
            json={"task_id": "TASK-999"},
        )
        self.assertEqual(bad_task.status_code, 400)

        # Stage gate checks: testing unlocked (200), debugging requires failure (409), documentation 501
        self.assertEqual(
            self.client.post(f"/factory/projects/{approved_id}/stages/testing").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{approved_id}/stages/debugging").status_code,
            409,
        )
        doc_gate = self.client.post(f"/factory/projects/{approved_id}/stages/documentation")
        self.assertEqual(doc_gate.status_code, 501)
        self.assertIn("not implemented in Phase 5", doc_gate.json()["detail"])

    def test_testing_agent_safe_context_excludes_secrets_and_never_writes_files(self):
        project_id = self._create_approved_project(apply_task_1=True)

        # Plant sensitive, binary, and oversized workspace files that MUST NOT be read
        (self.workspace_dir / ".env").write_text("GEMINI_API_KEY=super-secret-token\n", encoding="utf-8")
        (self.workspace_dir / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.workspace_dir / "oversized.txt").write_text("X" * 120_000, encoding="utf-8")

        captured = {}
        payload = _sample_test_plan_payload(
            task_id="TASK-001",
            proposed_files=[
                {
                    "path": "test_calc.py",
                    "change_type": "create",
                    "content": (
                        "import unittest\n"
                        "from calc import add\n\n"
                        "class TestCalc(unittest.TestCase):\n"
                        "    def test_add(self):\n"
                        "        self.assertEqual(add(2, 3), 5)\n"
                    ),
                    "reason": "Automated unit test for calc.add",
                }
            ],
        )
        with _patch_gemini_client(json.dumps(payload), captured=captured):
            res = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )

        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Specialist role shares configured Gemini model cleanly
        self.assertEqual(data["testing_role"], "Testing Agent")
        self.assertEqual(captured["model"], "gemini-test-phase4-model")
        self.assertIn("Testing Agent", captured["system_instruction"])

        # Prompt contains safe source file and approved task/req, never secrets or binary/oversized files
        self.assertIn("calc.py", captured["contents"])
        self.assertIn("REQ-1", captured["contents"])
        self.assertNotIn("super-secret-token", captured["contents"])
        self.assertNotIn(".env", captured["contents"])
        self.assertNotIn("logo.png", captured["contents"])
        self.assertNotIn("oversized.txt", captured["contents"])

        # No API secrets in HTTP response, and test file was NOT written to workspace yet!
        self.assertNotIn("fake-secret-key-for-phase4-tests", res.text)
        self.assertFalse((self.workspace_dir / "test_calc.py").exists())

        testing_state = data["testing_state"]
        self.assertEqual(testing_state["status"], "plan_ready")
        self.assertFalse(testing_state["current_plan"]["approved"])
        self.assertEqual(len(testing_state["current_plan"]["test_cases"]), 2)
        self.assertEqual(
            testing_state["current_plan"]["test_cases"][0]["requirement_or_task_ref"],
            "REQ-1 / TASK-001",
        )
        self.assertEqual(testing_state["pending_test_file_proposal"]["status"], "pending_review")
        self.assertEqual(testing_state["pending_test_file_proposal"]["files"][0]["path"], "test_calc.py")

    def test_malformed_and_unsafe_testing_output_rejected(self):
        project_id = self._create_approved_project(apply_task_1=True)

        # Malformed JSON
        with _patch_gemini_client("not json at all"):
            bad_json = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
            self.assertEqual(bad_json.status_code, 502)

        # Traversal test path
        traversal_payload = _sample_test_plan_payload(
            proposed_files=[
                {
                    "path": "../escape_test.py",
                    "change_type": "create",
                    "content": "print('bad')\n",
                    "reason": "Escape attempt",
                }
            ]
        )
        with _patch_gemini_client(json.dumps(traversal_payload)):
            bad_path = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
            self.assertEqual(bad_path.status_code, 502)

        # Secret/excluded test path (.env)
        secret_payload = _sample_test_plan_payload(
            proposed_files=[
                {
                    "path": ".env",
                    "change_type": "create",
                    "content": "SECRET=1\n",
                    "reason": "Invalid target",
                }
            ]
        )
        with _patch_gemini_client(json.dumps(secret_payload)):
            bad_secret = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
            self.assertEqual(bad_secret.status_code, 502)

        # Verify nothing was stored on disk
        loaded = self.client.get(f"/factory/projects/{project_id}").json()
        self.assertIsNone(loaded["testing_state"])

    def test_three_separate_approvals_cancel_and_overwrite_confirmation(self):
        project_id = self._create_approved_project(apply_task_1=True)
        existing_test = self.workspace_dir / "test_calc.py"
        existing_test.write_text("# existing test file\n", encoding="utf-8")

        plan_payload = _sample_test_plan_payload(
            proposed_files=[
                {
                    "path": "test_calc.py",
                    "change_type": "update",
                    "content": (
                        "import unittest\nfrom calc import add\n\n"
                        "class TestCalc(unittest.TestCase):\n"
                        "    def test_add(self):\n"
                        "        self.assertEqual(add(2, 3), 5)\n"
                    ),
                    "reason": "Update calc tests",
                },
                {
                    "path": "test_extra.py",
                    "change_type": "create",
                    "content": (
                        "import unittest\nfrom calc import add\n\n"
                        "class TestExtra(unittest.TestCase):\n"
                        "    def test_neg(self):\n"
                        "        self.assertEqual(add(-1, 1), 0)\n"
                    ),
                    "reason": "Extra negative test",
                },
            ]
        )

        with _patch_gemini_client(json.dumps(plan_payload)):
            gen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        self.assertEqual(gen.status_code, 200)
        plan_id = gen.json()["testing_state"]["current_plan"]["plan_id"]
        prop_id = gen.json()["testing_state"]["pending_test_file_proposal"]["proposal_id"]

        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        unittest_preset = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")

        # 1) Cannot run before approving plan
        run_before_plan = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": unittest_preset["command_display"],
                "approved_execution": True,
            },
        )
        self.assertEqual(run_before_plan.status_code, 409)

        # 2) Approve plan explicitly (does not save files or run tests)
        approve_plan = self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan_id, "approved": True},
        )
        self.assertEqual(approve_plan.status_code, 200)
        self.assertTrue(approve_plan.json()["testing_state"]["current_plan"]["approved"])
        self.assertEqual(existing_test.read_text(encoding="utf-8"), "# existing test file\n")
        self.assertIsNone(approve_plan.json()["testing_state"]["last_run"])

        # 3) Cannot run while proposed test files are still pending review
        run_while_pending = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": unittest_preset["command_display"],
                "approved_execution": True,
            },
        )
        self.assertEqual(run_while_pending.status_code, 409)

        # 4) Reject apply when approved=False -> 400
        no_approval_apply = self.client.post(
            f"/factory/projects/{project_id}/testing/files/apply",
            json={"proposal_id": prop_id, "approved": False, "confirmed_overwrite_paths": []},
        )
        self.assertEqual(no_approval_apply.status_code, 400)

        # 5) Overwrite confirmation required when existing test file would be overwritten
        needs_confirm = self.client.post(
            f"/factory/projects/{project_id}/testing/files/apply",
            json={"proposal_id": prop_id, "approved": True, "confirmed_overwrite_paths": []},
        )
        self.assertEqual(needs_confirm.status_code, 409)
        self.assertEqual(needs_confirm.json()["conflict_type"], "overwrite_confirmation_required")
        self.assertEqual(needs_confirm.json()["existing_files"], ["test_calc.py"])
        self.assertEqual(existing_test.read_text(encoding="utf-8"), "# existing test file\n")

        # 6) Confirm overwrite -> saves files cleanly, still does NOT auto-run tests
        applied = self.client.post(
            f"/factory/projects/{project_id}/testing/files/apply",
            json={
                "proposal_id": prop_id,
                "approved": True,
                "confirmed_overwrite_paths": ["test_calc.py"],
            },
        )
        self.assertEqual(applied.status_code, 200)
        self.assertEqual(applied.json()["status"], "applied")
        self.assertTrue((self.workspace_dir / "test_extra.py").exists())
        self.assertIn("TestCalc", existing_test.read_text(encoding="utf-8"))
        self.assertIsNone(applied.json()["project"]["testing_state"]["last_run"])

        # 7) Cancelling pending files leaves disk untouched and clears pending proposal
        with _patch_gemini_client(json.dumps(plan_payload)):
            regen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        self.assertEqual(regen.status_code, 200)
        regen_plan_id = regen.json()["testing_state"]["current_plan"]["plan_id"]
        regen_prop_id = regen.json()["testing_state"]["pending_test_file_proposal"]["proposal_id"]

        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/plan/approve",
                json={"plan_id": regen_plan_id, "approved": True},
            ).status_code,
            200,
        )
        before_cancel = existing_test.read_text(encoding="utf-8")
        cancelled = self.client.post(
            f"/factory/projects/{project_id}/testing/files/cancel",
            json={"proposal_id": regen_prop_id},
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertIsNone(cancelled.json()["testing_state"]["pending_test_file_proposal"])
        self.assertEqual(existing_test.read_text(encoding="utf-8"), before_cancel)

    def test_safe_execution_pass_fail_zero_tests_truncation_timeout_and_security_guards(self):
        project_id = self._create_approved_project(apply_task_1=True)

        # Write a passing unittest that ALSO asserts GEMINI_API_KEY was stripped from child env
        (self.workspace_dir / "test_calc.py").write_text(
            "import os\nimport unittest\nfrom calc import add\n\n"
            "class TestCalc(unittest.TestCase):\n"
            "    def test_add_and_no_secret_env(self):\n"
            "        self.assertIsNone(os.environ.get('GEMINI_API_KEY'))\n"
            "        self.assertEqual(add(4, 6), 10)\n",
            encoding="utf-8",
        )

        # Generate & approve plan (no proposed files needed)
        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan_id = gen.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan_id, "approved": True},
        )

        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        self.assertEqual(presets["detected_stack"], "python")
        self.assertTrue(presets["execution_supported"])
        unittest_preset = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")
        cmd_display = unittest_preset["command_display"]

        # Security blocks: unapproved execution, mismatched command, arbitrary preset, traversal cwd
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest",
                    "working_dir": ".",
                    "expected_command": cmd_display,
                    "approved_execution": False,
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest",
                    "working_dir": ".",
                    "expected_command": "rm -rf /",
                    "approved_execution": True,
                },
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest && whoami",
                    "working_dir": ".",
                    "expected_command": cmd_display,
                    "approved_execution": True,
                },
            ).status_code,
            400,
        )
        self.assertIn(
            self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest",
                    "working_dir": "../outside",
                    "expected_command": cmd_display,
                    "approved_execution": True,
                },
            ).status_code,
            (400, 403),
        )

        # Approved valid run -> passes cleanly AND child env lacked GEMINI_API_KEY
        passed = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd_display,
                "approved_execution": True,
            },
        )
        self.assertEqual(passed.status_code, 200)
        run_res = passed.json()["testing_state"]["last_run"]
        self.assertEqual(run_res["status"], "passed")
        self.assertEqual(run_res["exit_code"], 0)
        combined_pass_output = f"{run_res['stdout']}\n{run_res['stderr']}"
        self.assertIn("OK", combined_pass_output)

        # Failing test -> MUST report failed and MUST NOT alter calc.py
        calc_before = (self.workspace_dir / "calc.py").read_text(encoding="utf-8")
        (self.workspace_dir / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\n"
            "class TestFail(unittest.TestCase):\n"
            "    def test_broken(self):\n"
            "        self.assertEqual(add(2, 3), 999)\n",
            encoding="utf-8",
        )
        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen2 = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan2_id = gen2.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan2_id, "approved": True},
        )
        failed = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan2_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd_display,
                "approved_execution": True,
            },
        )
        self.assertEqual(failed.status_code, 200)
        fail_run = failed.json()["testing_state"]["last_run"]
        self.assertEqual(fail_run["status"], "failed")
        self.assertNotEqual(fail_run["exit_code"], 0)
        self.assertIn("FAILED", f"{fail_run['stdout']}\n{fail_run['stderr']}")
        self.assertEqual((self.workspace_dir / "calc.py").read_text(encoding="utf-8"), calc_before)

        # Output truncation test
        (self.workspace_dir / "test_calc.py").write_text(
            "import unittest\n\n"
            "class TestVerbose(unittest.TestCase):\n"
            "    def test_huge_output(self):\n"
            "        print('Z' * 25000)\n",
            encoding="utf-8",
        )
        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen3 = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan3_id = gen3.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan3_id, "approved": True},
        )
        trunc_res = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan3_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd_display,
                "approved_execution": True,
            },
        ).json()["testing_state"]["last_run"]
        self.assertTrue(trunc_res["output_truncated"])

        # Zero tests discovered in empty subdir -> status == "not_run" (never claims "passed")
        empty_pkg = self.workspace_dir / "empty_sub"
        empty_pkg.mkdir(parents=True, exist_ok=True)
        (empty_pkg / "helper.py").write_text("x = 1\n", encoding="utf-8")
        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen_empty = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan_empty_id = gen_empty.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan_empty_id, "approved": True},
        )
        sub_presets = self.client.get(
            f"/factory/projects/{project_id}/testing/presets",
            params={"working_dir": "empty_sub"},
        ).json()
        sub_unittest = next(p for p in sub_presets["presets"] if p["preset_id"] == "python_unittest")
        zero_res = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_empty_id,
                "preset_id": "python_unittest",
                "working_dir": "empty_sub",
                "expected_command": sub_unittest["command_display"],
                "approved_execution": True,
            },
        ).json()["testing_state"]["last_run"]
        self.assertEqual(zero_res["status"], "not_run")

        # Timeout test (timeout_seconds=1 on sleeping test -> status == "timed_out")
        (self.workspace_dir / "test_calc.py").write_text(
            "import time\nimport unittest\n\n"
            "class TestSlow(unittest.TestCase):\n"
            "    def test_sleep(self):\n"
            "        time.sleep(3)\n",
            encoding="utf-8",
        )
        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen4 = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan4_id = gen4.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan4_id, "approved": True},
        )
        timed = asyncio.run(
            factory_module.run_approved_test_suite(
                project_id=project_id,
                plan_id=plan4_id,
                preset_id="python_unittest",
                working_dir=".",
                expected_command=cmd_display,
                approved_execution=True,
                timeout_seconds=1,
            )
        )
        self.assertEqual(timed.testing_state.last_run.status, "timed_out")
        self.assertTrue(timed.testing_state.last_run.timed_out)

    def test_static_web_stack_has_no_supported_cli_runner(self):
        project_id = self._create_approved_project(apply_task_1=False)
        (self.workspace_dir / "index.html").write_text("<h1>Hello</h1>", encoding="utf-8")

        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        self.assertEqual(presets["detected_stack"], "static_web")
        self.assertFalse(presets["execution_supported"])
        self.assertEqual(presets["presets"], [])

        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        self.assertEqual(gen.status_code, 200)
        plan_id = gen.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan_id, "approved": True},
        )

        # Attempting to execute tests against unsupported static stack fails cleanly
        blocked = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": "python -m unittest discover -v",
                "approved_execution": True,
            },
        )
        self.assertEqual(blocked.status_code, 400)

        # Even if an unrelated Python file (without test*.py) exists alongside a static HTML project,
        # presets should still detect static_web instead of misleadingly offering Python unittest.
        coding_html_payload = {
            "task_id": "TASK-001",
            "task_title": "Create index.html",
            "approach_summary": "Write static HTML page.",
            "files": [
                {
                    "path": "index.html",
                    "change_type": "update",
                    "content": "<h1>Homework Tracker</h1>",
                    "reason": "Build static UI",
                }
            ],
            "notes": [],
        }
        with _patch_gemini_client(json.dumps(coding_html_payload)):
            prop_res = self.client.post(
                f"/factory/projects/{project_id}/coding/propose",
                json={"task_id": "TASK-001"},
            )
            self.assertEqual(prop_res.status_code, 200)
            html_prop_id = prop_res.json()["pending_coding_proposal"]["proposal_id"]

        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/coding/apply",
                json={
                    "proposal_id": html_prop_id,
                    "approved": True,
                    "confirmed_overwrite_paths": ["index.html"],
                },
            ).status_code,
            200,
        )
        (self.workspace_dir / "stray_old_script.py").write_text("print('unrelated')\n", encoding="utf-8")

        mixed_presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        self.assertEqual(mixed_presets["detected_stack"], "static_web")
        self.assertFalse(mixed_presets["execution_supported"])
        self.assertEqual(mixed_presets["presets"], [])

        # If a Node built-in test file (tests/test_ui.test.mjs) is proposed & approved/saved for the web app,
        # node_test preset unlocks cleanly even when stray_old_script.py exists, and executes real tests!
        web_plan_payload = _sample_test_plan_payload(
            proposed_files=[
                {
                    "path": "tests/test_ui.test.mjs",
                    "change_type": "create",
                    "content": (
                        "import test from 'node:test';\n"
                        "import assert from 'node:assert/strict';\n"
                        "import fs from 'node:fs';\n\n"
                        "test('index.html contains Homework Tracker heading', () => {\n"
                        "  const html = fs.readFileSync('index.html', 'utf8');\n"
                        "  assert.match(html, /Homework Tracker/);\n"
                        "});\n"
                    ),
                    "reason": "Automated Node built-in verification test for index.html",
                }
            ]
        )
        with _patch_gemini_client(json.dumps(web_plan_payload)):
            gen_web = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        self.assertEqual(gen_web.status_code, 200)
        web_plan_id = gen_web.json()["testing_state"]["current_plan"]["plan_id"]
        web_prop_id = gen_web.json()["testing_state"]["pending_test_file_proposal"]["proposal_id"]

        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/plan/approve",
                json={"plan_id": web_plan_id, "approved": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/files/apply",
                json={"proposal_id": web_prop_id, "approved": True, "confirmed_overwrite_paths": []},
            ).status_code,
            200,
        )

        node_presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        self.assertEqual(node_presets["detected_stack"], "node")
        self.assertTrue(node_presets["execution_supported"])
        node_preset = next(p for p in node_presets["presets"] if p["preset_id"] == "node_test")

        node_run = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": web_plan_id,
                "preset_id": "node_test",
                "working_dir": ".",
                "expected_command": node_preset["command_display"],
                "approved_execution": True,
            },
        )
        self.assertEqual(node_run.status_code, 200)
        last_node_run = node_run.json()["testing_state"]["last_run"]
        self.assertEqual(last_node_run["status"], "passed")
        self.assertEqual(last_node_run["exit_code"], 0)
        self.assertIn("ok 1", last_node_run["stdout"])

    def test_persistence_live_staleness_and_ui_contracts(self):
        project_id = self._create_approved_project(apply_task_1=True)
        (self.workspace_dir / "test_calc.py").write_text(
            "import unittest\nfrom calc import add\n\n"
            "class TestCalc(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(add(1, 2), 3)\n",
            encoding="utf-8",
        )

        with _patch_gemini_client(json.dumps(_sample_test_plan_payload())):
            gen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan_id = gen.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan_id, "approved": True},
        )
        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        cmd_display = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")["command_display"]

        ran = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd_display,
                "approved_execution": True,
            },
        )
        self.assertEqual(ran.status_code, 200)
        self.assertEqual(ran.json()["testing_state"]["status"], "passed")

        # Persistence across fresh client instance
        fresh_client = TestClient(main_module.app)
        reloaded = fresh_client.get(f"/factory/projects/{project_id}").json()
        self.assertEqual(reloaded["testing_state"]["status"], "passed")
        self.assertEqual(reloaded["testing_state"]["last_run"]["status"], "passed")

        # Modifying workspace code directly -> marks testing state stale automatically!
        (self.workspace_dir / "calc.py").write_text(
            "def add(a, b):\n    return a + b + 1\n",
            encoding="utf-8",
        )
        stale_loaded = fresh_client.get(f"/factory/projects/{project_id}").json()
        self.assertEqual(stale_loaded["testing_state"]["status"], "stale")
        self.assertTrue(stale_loaded["testing_state"]["current_plan"]["stale"])
        self.assertTrue(stale_loaded["testing_state"]["last_run"]["stale"])

        # Cannot re-run tests on stale plan
        stale_run = fresh_client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd_display,
                "approved_execution": True,
            },
        )
        self.assertEqual(stale_run.status_code, 409)

        # UI markup, CSS, and JS contracts
        html = self.client.get("/").text
        for html_id in [
            'id="factory-testing-card"',
            'id="factory-generate-test-plan-btn"',
            'id="factory-approve-test-plan-btn"',
            'id="factory-cancel-test-files-btn"',
            'id="factory-apply-test-files-btn"',
            'id="testing-preset-select"',
            'id="testing-workdir-input"',
            'id="testing-command-preview"',
            'id="testing-approve-exec-checkbox"',
            'id="factory-run-tests-btn"',
            'id="testing-run-output-code"',
            'id="factory-debugging-stage-card"',
        ]:
            self.assertIn(html_id, html)
        for forbidden in ("Phase 1", "Phase 2", "Phase 3", "Phase 4", "Phase 5"):
            self.assertNotIn(forbidden, html)

        css = self.client.get("/static/styles.css").text
        self.assertIn(".testing-case-card", css)
        self.assertIn(".testing-warning-box", css)
        self.assertIn(".testing-output-pre", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("renderTestingSection", js)
        self.assertIn("executeApplyTestFilesProposal", js)
        self.assertIn("loadTestingPresets", js)
        self.assertIn("/testing/plan/generate", js)
        self.assertIn("/testing/plan/approve", js)
        self.assertIn("/testing/files/apply", js)
        self.assertIn("/testing/run", js)
        self.assertIn("testingRunOutputCode.textContent", js)
        self.assertIn("Documentation Stage (Not implemented in Phase 5)", js)


if __name__ == "__main__":
    unittest.main()
