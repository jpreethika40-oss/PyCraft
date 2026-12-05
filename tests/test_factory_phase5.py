import asyncio
import json
import os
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
        "problem_statement": "Build an arithmetic utility add(a, b) with reliable behavior.",
        "intended_users": ["Developers"],
        "functional_requirements": [
            "REQ-1: add(a, b) returns the numeric sum of a and b.",
        ],
        "non_functional_requirements": ["Zero external dependencies"],
        "assumptions": ["Runs cleanly on Python 3.10+."],
        "open_questions": [],
    }


def _sample_design_payload() -> dict:
    return {
        "design_summary": "A lightweight calc.py module with unit tests.",
        "components": [
            {
                "name": "Calculator Module",
                "responsibility": "Provides calc.add(a, b) arithmetic helper.",
            }
        ],
        "data_flow": ["Caller invokes calc.add(a, b) and receives numeric sum."],
        "implementation_tasks": [
            {
                "id": "TASK-001",
                "description": "Implement calc.py add(a, b) function",
                "acceptance_criteria": ["calc.add(2, 3) returns 5"],
                "dependencies": [],
            }
        ],
        "risks": ["Operator typo could invert subtraction instead of addition."],
        "assumptions": ["Uses unittest standard library."],
        "decisions_requiring_review": [],
        "mermaid_diagram": "flowchart LR\n  Caller --> calc[calc.py]",
    }


def _sample_test_plan_payload(task_id: str = "TASK-001") -> dict:
    return {
        "task_id": task_id,
        "test_objective": "Verify calc.add(a, b) against REQ-1 and TASK-001.",
        "summary": "Runs unittest assertions covering addition behavior.",
        "test_cases": [
            {
                "id": "TC-001",
                "title": "Verify add(2, 3) equals 5",
                "requirement_or_task_ref": "REQ-1 / TASK-001",
                "setup_inputs": ["Import add from calc module"],
                "steps": ["Assert add(2, 3) == 5"],
                "expected_result": "Assertion passes returning 5.",
                "priority": "high",
                "test_type": "automated",
            }
        ],
        "proposed_test_files": [],
        "notes": [],
    }


def _sample_diagnosis_payload(
    repair_files: list | None = None,
    affected_files: list | None = None,
) -> dict:
    return {
        "problem_summary": "calc.add(2, 3) returned -1 instead of 5 in test_calc.py.",
        "observed_evidence": [
            "Saved unittest stderr shows AssertionError: -1 != 5 in TestCalc.test_add.",
            "calc.py defines `return a - b` inside add(a, b).",
        ],
        "likely_cause_hypotheses": [
            {
                "hypothesis": "calc.add uses subtraction (`a - b`) instead of addition (`a + b`).",
                "confidence": "high",
                "is_proven": True,
                "basis": "Assertion output (-1 != 5) matches `return a - b` observed in calc.py.",
            },
            {
                "hypothesis": "No secondary caller bug identified unless callers expect type coercion.",
                "confidence": "low",
                "is_proven": False,
                "basis": "Only integer addition was exercised by TC-001 so far.",
            },
        ],
        "affected_files": affected_files if affected_files is not None else ["calc.py"],
        "linked_requirement_refs": ["REQ-1"],
        "linked_task_ids": ["TASK-001"],
        "linked_test_case_ids": ["TC-001"],
        "recommended_repair": "Replace `return a - b` with `return a + b` in calc.py.",
        "verification_steps": [
            "Approve and apply the repair proposal.",
            "Go to Stage 4 and explicitly approve running python -m unittest discover.",
            "Verify exit code 0 and TC-001 AssertionError disappears.",
        ],
        "confidence_notes": [
            "High confidence on integer addition bug; string/non-numeric inputs remain untested."
        ],
        "repair_files": repair_files if repair_files is not None else [],
    }


def _patch_gemini(raw_text: str, captured: dict | None = None):
    class FakeModels:
        def generate_content(self, **kwargs):
            if captured is not None:
                captured["model"] = kwargs.get("model")
                contents = kwargs.get("contents") or []
                parts_text = []
                for item in contents:
                    for part in getattr(item, "parts", []) or []:
                        if getattr(part, "text", None):
                            parts_text.append(part.text)
                captured["contents"] = "\n".join(parts_text)
                cfg = kwargs.get("config")
                captured["system_instruction"] = getattr(cfg, "system_instruction", None)
            return SimpleNamespace(text=raw_text)

    return patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels()))


class FactoryPhase5Tests(unittest.TestCase):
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
                "GEMINI_API_KEY": "fake-secret-key-for-phase5-tests",
                "GEMINI_MODEL": "gemini-test-phase5-model",
            },
        )
        self.env_patcher.start()
        self.client = TestClient(main_module.app)

    def tearDown(self):
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def _setup_project_with_run(
        self,
        *,
        buggy_code: bool = True,
        create_test_file: bool = True,
        execute_run: bool = True,
    ) -> tuple[str, str, str]:
        created = self.client.post(
            "/factory/projects",
            json={"name": "Calc Debug Project", "idea": "Arithmetic utility with unit tests."},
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

        # Apply TASK-001 via Coding Agent
        code_body = "def add(a, b):\n    return a - b\n" if buggy_code else "def add(a, b):\n    return a + b\n"
        coding_payload = {
            "task_id": "TASK-001",
            "task_title": "Implement calc.py",
            "approach_summary": "Create calc.py",
            "files": [
                {
                    "path": "calc.py",
                    "change_type": "create",
                    "content": code_body,
                    "reason": "Implement add(a, b)",
                }
            ],
            "notes": [],
        }
        with _patch_gemini(json.dumps(coding_payload)):
            prop = self.client.post(
                f"/factory/projects/{project_id}/coding/propose",
                json={"task_id": "TASK-001"},
            ).json()
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/coding/apply",
                json={
                    "proposal_id": prop["pending_coding_proposal"]["proposal_id"],
                    "approved": True,
                    "confirmed_overwrite_paths": ["calc.py"],
                },
            ).status_code,
            200,
        )

        if create_test_file:
            (self.workspace_dir / "test_calc.py").write_text(
                "import unittest\nfrom calc import add\n\n"
                "class TestCalc(unittest.TestCase):\n"
                "    def test_add(self):\n"
                "        self.assertEqual(add(2, 3), 5)\n",
                encoding="utf-8",
            )

        with _patch_gemini(json.dumps(_sample_test_plan_payload())):
            plan_res = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
            self.assertEqual(plan_res.status_code, 200)
        plan_id = plan_res.json()["testing_state"]["current_plan"]["plan_id"]
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/plan/approve",
                json={"plan_id": plan_id, "approved": True},
            ).status_code,
            200,
        )

        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        cmd_display = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")["command_display"]

        if execute_run:
            run_res = self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest",
                    "working_dir": ".",
                    "expected_command": cmd_display,
                    "approved_execution": True,
                },
            )
            self.assertEqual(run_res.status_code, 200)
            run_id = run_res.json()["testing_state"]["last_run"]["run_id"]
        else:
            run_id = ""

        return project_id, plan_id, run_id

    def test_eligibility_blocks_missing_passing_not_run_stale_and_unapproved_states(self):
        # 1) No test run yet -> blocked (409) and summary reports unavailable
        no_run_id, _, _ = self._setup_project_with_run(execute_run=False)
        self.assertEqual(
            self.client.post(f"/factory/projects/{no_run_id}/debugging/investigate").status_code,
            409,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{no_run_id}/stages/debugging").status_code,
            409,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{no_run_id}/stages/documentation").status_code,
            501,
        )

        # 2) Passing test run -> blocked (409)
        pass_id, _, _ = self._setup_project_with_run(buggy_code=False, create_test_file=True, execute_run=True)
        pass_loaded = self.client.get(f"/factory/projects/{pass_id}").json()
        self.assertEqual(pass_loaded["testing_state"]["last_run"]["status"], "passed")
        self.assertEqual(
            self.client.post(f"/factory/projects/{pass_id}/debugging/investigate").status_code,
            409,
        )

        # 3) Zero-test 'not_run' -> blocked (409)
        if (self.workspace_dir / "test_calc.py").exists():
            (self.workspace_dir / "test_calc.py").unlink()
        not_run_id, _, _ = self._setup_project_with_run(buggy_code=True, create_test_file=False, execute_run=True)
        nr_loaded = self.client.get(f"/factory/projects/{not_run_id}").json()
        self.assertEqual(nr_loaded["testing_state"]["last_run"]["status"], "not_run")
        self.assertEqual(
            self.client.post(f"/factory/projects/{not_run_id}/debugging/investigate").status_code,
            409,
        )

        # 4) Failed run becomes STALE after workspace file change -> blocked (409)
        fail_id, _, _ = self._setup_project_with_run(buggy_code=True, create_test_file=True, execute_run=True)
        # Clear workspace first inside same temp setup: already isolated per test class, so write into calc.py directly
        (self.workspace_dir / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        stale_res = self.client.post(f"/factory/projects/{fail_id}/debugging/investigate")
        self.assertEqual(stale_res.status_code, 409)
        self.assertIn("stale", stale_res.json()["detail"].lower())

        # 5) Upstream design edited after failed run -> blocked (409)
        fail2_id, _, _ = self._setup_project_with_run(buggy_code=True, create_test_file=True, execute_run=True)
        self.assertEqual(
            self.client.put(f"/factory/projects/{fail2_id}/design", json=_sample_design_payload()).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{fail2_id}/debugging/investigate").status_code,
            409,
        )

    def test_debugging_agent_receives_exact_output_separates_evidence_and_never_modifies_files(self):
        project_id, plan_id, run_id = self._setup_project_with_run(
            buggy_code=True, create_test_file=True, execute_run=True
        )
        # Plant secret, binary, and oversized workspace files
        (self.workspace_dir / ".env").write_text("GEMINI_API_KEY=top-secret-debug-token\n", encoding="utf-8")
        (self.workspace_dir / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.workspace_dir / "big.txt").write_text("A" * 120_000, encoding="utf-8")

        calc_before = (self.workspace_dir / "calc.py").read_text(encoding="utf-8")
        captured = {}
        diag_payload = _sample_diagnosis_payload(repair_files=[])

        with _patch_gemini(json.dumps(diag_payload), captured=captured):
            res = self.client.post(
                f"/factory/projects/{project_id}/debugging/investigate",
                json={"run_id": run_id, "focus_test_case_ids": ["TC-001"]},
            )

        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Specialist role shares configured Gemini model and receives exact context
        self.assertEqual(data["debugging_role"], "Debugging Agent")
        self.assertEqual(captured["model"], "gemini-test-phase5-model")
        self.assertIn("Debugging Agent", captured["system_instruction"])
        self.assertIn(run_id, captured["contents"])
        self.assertIn("Status: failed", captured["contents"])
        self.assertIn("AssertionError", captured["contents"])
        self.assertIn("REQ-1", captured["contents"])
        self.assertIn("TASK-001", captured["contents"])
        self.assertIn("[USER-SELECTED FAILING CASE]", captured["contents"])
        self.assertIn("return a - b", captured["contents"])

        # Secrets and excluded files never leak into prompt or response
        self.assertNotIn("top-secret-debug-token", captured["contents"])
        self.assertNotIn(".env", captured["contents"])
        self.assertNotIn("img.png", captured["contents"])
        self.assertNotIn("big.txt", captured["contents"])
        self.assertNotIn("fake-secret-key-for-phase5-tests", res.text)

        # Workspace files untouched and no extra test runs started automatically
        self.assertEqual((self.workspace_dir / "calc.py").read_text(encoding="utf-8"), calc_before)
        self.assertEqual(len(data["testing_state"]["run_history"]), 1)

        # Diagnosis separates observed_evidence from likely_cause_hypotheses cleanly
        ds = data["debugging_state"]
        self.assertEqual(ds["status"], "diagnosis_ready")
        diag = ds["current_diagnosis"]
        self.assertEqual(diag["run_id"], run_id)
        self.assertEqual(len(diag["observed_evidence"]), 2)
        self.assertTrue(diag["likely_cause_hypotheses"][0]["is_proven"])
        self.assertFalse(diag["likely_cause_hypotheses"][1]["is_proven"])
        self.assertEqual(diag["linked_task_ids"], ["TASK-001"])
        self.assertEqual(diag["linked_test_case_ids"], ["TC-001"])
        self.assertIn("AssertionError", diag["test_output_excerpt"])

    def test_timed_out_run_eligible_and_malformed_or_unsafe_output_rejected(self):
        project_id, plan_id, _ = self._setup_project_with_run(
            buggy_code=True, create_test_file=False, execute_run=False
        )
        (self.workspace_dir / "test_slow.py").write_text(
            "import time\nimport unittest\n\n"
            "class TestSlow(unittest.TestCase):\n"
            "    def test_wait(self):\n"
            "        time.sleep(3)\n",
            encoding="utf-8",
        )
        with _patch_gemini(json.dumps(_sample_test_plan_payload())):
            gen = self.client.post(
                f"/factory/projects/{project_id}/testing/plan/generate",
                json={"task_id": "TASK-001"},
            )
        plan2_id = gen.json()["testing_state"]["current_plan"]["plan_id"]
        self.client.post(
            f"/factory/projects/{project_id}/testing/plan/approve",
            json={"plan_id": plan2_id, "approved": True},
        )
        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        cmd = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")["command_display"]

        timed_proj = asyncio.run(
            factory_module.run_approved_test_suite(
                project_id=project_id,
                plan_id=plan2_id,
                preset_id="python_unittest",
                working_dir=".",
                expected_command=cmd,
                approved_execution=True,
                timeout_seconds=1,
            )
        )
        self.assertEqual(timed_proj.testing_state.last_run.status, "timed_out")

        # Malformed JSON -> 502
        with _patch_gemini("not json"):
            bad = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
            self.assertEqual(bad.status_code, 502)

        # Unsafe repair path (../escape.py) -> 502
        bad_repair_payload = _sample_diagnosis_payload(
            repair_files=[
                {
                    "path": "../escape.py",
                    "change_type": "create",
                    "content": "print('evil')\n",
                    "reason": "Escape",
                }
            ]
        )
        with _patch_gemini(json.dumps(bad_repair_payload)):
            bad_path = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
            self.assertEqual(bad_path.status_code, 502)

        # Sensitive excluded path in affected_files / repair_files (.env) -> 502
        secret_diag = _sample_diagnosis_payload(
            repair_files=[
                {
                    "path": ".env",
                    "change_type": "create",
                    "content": "BAD=1\n",
                    "reason": "Secret",
                }
            ]
        )
        with _patch_gemini(json.dumps(secret_diag)):
            bad_secret = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
            self.assertEqual(bad_secret.status_code, 502)

        # Valid timed_out investigation succeeds cleanly
        timeout_diag = _sample_diagnosis_payload(repair_files=[], affected_files=["test_slow.py"])
        with _patch_gemini(json.dumps(timeout_diag)):
            ok = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.json()["debugging_state"]["current_diagnosis"]["test_status_investigated"], "timed_out")

    def test_cancel_and_apply_repair_workflow_overwrite_staleness_and_manual_retest(self):
        project_id, plan_id, run_id = self._setup_project_with_run(
            buggy_code=True, create_test_file=True, execute_run=True
        )
        repair_files = [
            {
                "path": "calc.py",
                "change_type": "update",
                "content": "def add(a, b):\n    return a + b\n",
                "reason": "Fix subtraction typo in calc.add",
            },
            {
                "path": "calc_meta.py",
                "change_type": "create",
                "content": "VERSION = '1.0.1'\n",
                "reason": "Track patched build helper cleanly",
            },
        ]
        diag_payload = _sample_diagnosis_payload(repair_files=repair_files)

        with _patch_gemini(json.dumps(diag_payload)):
            inv1 = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
        self.assertEqual(inv1.status_code, 200)
        prop1_id = inv1.json()["debugging_state"]["pending_repair_proposal"]["proposal_id"]

        # Canceling leaves calc.py buggy and does not create calc_meta.py
        cancelled = self.client.post(
            f"/factory/projects/{project_id}/debugging/repair/cancel",
            json={"proposal_id": prop1_id},
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["debugging_state"]["status"], "repair_cancelled")
        self.assertIn("return a - b", (self.workspace_dir / "calc.py").read_text(encoding="utf-8"))
        self.assertFalse((self.workspace_dir / "calc_meta.py").exists())

        # Re-investigate to prepare a fresh proposal
        with _patch_gemini(json.dumps(diag_payload)):
            inv2 = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
        self.assertEqual(inv2.status_code, 200)
        prop2_id = inv2.json()["debugging_state"]["pending_repair_proposal"]["proposal_id"]

        # Unapproved apply rejected (400)
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/debugging/repair/apply",
                json={"proposal_id": prop2_id, "approved": False, "confirmed_overwrite_paths": []},
            ).status_code,
            400,
        )

        # Existing calc.py triggers explicit overwrite confirmation (409)
        needs_confirm = self.client.post(
            f"/factory/projects/{project_id}/debugging/repair/apply",
            json={"proposal_id": prop2_id, "approved": True, "confirmed_overwrite_paths": []},
        )
        self.assertEqual(needs_confirm.status_code, 409)
        self.assertEqual(needs_confirm.json()["conflict_type"], "overwrite_confirmation_required")
        self.assertEqual(needs_confirm.json()["existing_files"], ["calc.py"])
        self.assertIn("return a - b", (self.workspace_dir / "calc.py").read_text(encoding="utf-8"))

        # Confirm overwrite -> writes repair files cleanly, marks old run stale, does NOT auto-run tests
        applied = self.client.post(
            f"/factory/projects/{project_id}/debugging/repair/apply",
            json={"proposal_id": prop2_id, "approved": True, "confirmed_overwrite_paths": ["calc.py"]},
        )
        self.assertEqual(applied.status_code, 200)
        app_data = applied.json()
        self.assertEqual(app_data["status"], "applied")
        self.assertIn("return a + b", (self.workspace_dir / "calc.py").read_text(encoding="utf-8"))
        self.assertTrue((self.workspace_dir / "calc_meta.py").exists())

        proj_after = app_data["project"]
        self.assertEqual(proj_after["debugging_state"]["status"], "repair_applied")
        self.assertTrue(proj_after["testing_state"]["last_run"]["stale"])
        self.assertEqual(len(proj_after["testing_state"]["run_history"]), 1)

        # Cannot investigate the now-stale failure run again
        self.assertEqual(
            self.client.post(f"/factory/projects/{project_id}/debugging/investigate").status_code,
            409,
        )

        # Phase 4 still requires separate explicit execution approval
        presets = self.client.get(f"/factory/projects/{project_id}/testing/presets").json()
        cmd = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")["command_display"]
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{project_id}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": "python_unittest",
                    "working_dir": ".",
                    "expected_command": cmd,
                    "approved_execution": False,
                },
            ).status_code,
            400,
        )

        # Approve and run Phase 4 tests -> passes cleanly after repair!
        retest = self.client.post(
            f"/factory/projects/{project_id}/testing/run",
            json={
                "plan_id": plan_id,
                "preset_id": "python_unittest",
                "working_dir": ".",
                "expected_command": cmd,
                "approved_execution": True,
            },
        )
        self.assertEqual(retest.status_code, 200)
        retest_proj = retest.json()
        self.assertEqual(retest_proj["testing_state"]["last_run"]["status"], "passed")
        self.assertEqual(retest_proj["debugging_state"]["status"], "unavailable")
        self.assertEqual(len(retest_proj["debugging_state"]["history"]), 2)
        self.assertEqual(len(retest_proj["debugging_state"]["applied_repairs_history"]), 1)

    def test_persistence_across_restart_and_ui_contracts(self):
        project_id, _, run_id = self._setup_project_with_run(
            buggy_code=True, create_test_file=True, execute_run=True
        )
        repair_files = [
            {
                "path": "calc.py",
                "change_type": "update",
                "content": "def add(a, b):\n    return a + b\n",
                "reason": "Fix calc.add",
            }
        ]
        with _patch_gemini(json.dumps(_sample_diagnosis_payload(repair_files=repair_files))):
            inv = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
        self.assertEqual(inv.status_code, 200)

        # Reload with fresh FastAPI TestClient
        fresh_client = TestClient(main_module.app)
        loaded = fresh_client.get(f"/factory/projects/{project_id}").json()
        self.assertEqual(loaded["debugging_state"]["status"], "repair_awaiting_approval")
        self.assertEqual(loaded["debugging_state"]["current_diagnosis"]["run_id"], run_id)
        self.assertEqual(loaded["debugging_state"]["pending_repair_proposal"]["files"][0]["path"], "calc.py")

        # External modification to workspace marks pending repair proposal stale
        (self.workspace_dir / "calc.py").write_text("def add(a, b):\n    return 0\n", encoding="utf-8")
        stale_loaded = fresh_client.get(f"/factory/projects/{project_id}").json()
        self.assertEqual(stale_loaded["debugging_state"]["status"], "stale")
        self.assertTrue(stale_loaded["debugging_state"]["pending_repair_proposal"]["stale"])

        prop_id = stale_loaded["debugging_state"]["pending_repair_proposal"]["proposal_id"]
        self.assertEqual(
            fresh_client.post(
                f"/factory/projects/{project_id}/debugging/repair/apply",
                json={"proposal_id": prop_id, "approved": True, "confirmed_overwrite_paths": ["calc.py"]},
            ).status_code,
            409,
        )

    def test_partial_failure_repair_apply_and_ui_contracts(self):
        project_id, _, _ = self._setup_project_with_run(
            buggy_code=True, create_test_file=True, execute_run=True
        )
        repair_files = [
            {
                "path": "calc_fixed.py",
                "change_type": "create",
                "content": "def add(a, b):\n    return a + b\n",
                "reason": "First repair file",
            },
            {
                "path": "fail_second.py",
                "change_type": "create",
                "content": "x = 1\n",
                "reason": "Second repair file",
            },
            {
                "path": "skipped_third.py",
                "change_type": "create",
                "content": "y = 2\n",
                "reason": "Third repair file",
            },
        ]
        with _patch_gemini(json.dumps(_sample_diagnosis_payload(repair_files=repair_files))):
            inv = self.client.post(f"/factory/projects/{project_id}/debugging/investigate")
        self.assertEqual(inv.status_code, 200)
        prop_id = inv.json()["debugging_state"]["pending_repair_proposal"]["proposal_id"]

        orig_write = factory_module.write_workspace_file

        def _partial_fail_write(rel_path_str, content, overwrite=False, workspace_root=None):
            if "fail_second.py" in rel_path_str:
                raise PermissionError("Simulated permission error on second repair file.")
            return orig_write(rel_path_str, content, overwrite=overwrite, workspace_root=workspace_root)

        with patch("app.factory.write_workspace_file", side_effect=_partial_fail_write):
            res = self.client.post(
                f"/factory/projects/{project_id}/debugging/repair/apply",
                json={"proposal_id": prop_id, "approved": True, "confirmed_overwrite_paths": []},
            )
        self.assertEqual(res.status_code, 403)
        body = res.json()
        self.assertEqual(body["status"], "partial_failure")
        self.assertEqual([f["path"] for f in body["applied_files"]], ["calc_fixed.py"])
        self.assertEqual([f["path"] for f in body["failed_files"]], ["fail_second.py"])
        self.assertEqual(body["skipped_files"], ["skipped_third.py"])

        # Partial write still marks old test run stale and never triggers automatic re-run
        proj = body["project"]
        self.assertEqual(proj["debugging_state"]["status"], "partial_failure")
        self.assertTrue(proj["testing_state"]["last_run"]["stale"])

        # UI HTML / CSS / JS contracts
        html = self.client.get("/").text
        for html_id in [
            'id="factory-debugging-card"',
            'id="factory-investigate-failure-btn"',
            'id="factory-debugging-evidence-panel"',
            'id="debugging-test-output-code"',
            'id="factory-debugging-diagnosis-panel"',
            'id="debugging-hypotheses-list"',
            'id="factory-debugging-proposal-panel"',
            'id="factory-cancel-repair-btn"',
            'id="factory-apply-repair-btn"',
            'id="factory-debugging-retest-banner"',
            'id="factory-documentation-stage-card"',
        ]:
            self.assertIn(html_id, html)
        for forbidden in ("Phase 1", "Phase 2", "Phase 3", "Phase 4", "Phase 5"):
            self.assertNotIn(forbidden, html)

        css = self.client.get("/static/styles.css").text
        self.assertIn(".debugging-hypothesis-card", css)
        self.assertIn(".debugging-retest-banner", css)
        self.assertIn(".status-repair-awaiting-approval", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("renderDebuggingSection", js)
        self.assertIn("executeApplyRepairProposal", js)
        self.assertIn("/debugging/investigate", js)
        self.assertIn("/debugging/repair/cancel", js)
        self.assertIn("/debugging/repair/apply", js)
        self.assertIn("debuggingTestOutputCode.textContent", js)
        self.assertIn("factoryInvestigateFailureBtn.hidden = !elig.eligible", js)
        self.assertIn("Documentation Stage (Not implemented in Phase 5)", js)


if __name__ == "__main__":
    unittest.main()
