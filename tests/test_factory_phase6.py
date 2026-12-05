import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main_module


def _sample_requirements_payload() -> dict:
    return {
        "problem_statement": "Build a clean CLI/module helper add(a, b) with accurate docs.",
        "intended_users": ["Python Developers"],
        "functional_requirements": [
            "REQ-1: add(a, b) returns the numeric sum of two numbers.",
        ],
        "non_functional_requirements": ["Uses Python standard library only."],
        "assumptions": ["Runs on Python 3.10+."],
        "open_questions": [],
    }


def _sample_design_payload() -> dict:
    return {
        "design_summary": "Single calc.py module paired with unit tests.",
        "components": [
            {
                "name": "Calculator Module",
                "responsibility": "Exposes add(a, b) helper in calc.py.",
            }
        ],
        "data_flow": ["Caller passes numeric arguments to calc.add(a, b) and receives sum."],
        "implementation_tasks": [
            {
                "id": "TASK-001",
                "description": "Implement add(a, b) in calc.py",
                "acceptance_criteria": ["add(2, 3) returns 5"],
                "dependencies": [],
            }
        ],
        "risks": ["Documentation drift if tests or code change later."],
        "assumptions": ["unittest standard library is available."],
        "decisions_requiring_review": [],
        "mermaid_diagram": "flowchart LR\n  User --> calc[calc.py]",
    }


def _sample_test_plan_payload(task_id: str = "TASK-001") -> dict:
    return {
        "task_id": task_id,
        "test_objective": "Verify calc.add(a, b) behavior against REQ-1.",
        "summary": "Executes Python unittest suite in workspace.",
        "test_cases": [
            {
                "id": "TC-001",
                "title": "Verify add(2, 3) == 5",
                "requirement_or_task_ref": "REQ-1 / TASK-001",
                "setup_inputs": ["Import calc.add"],
                "steps": ["Assert add(2, 3) == 5"],
                "expected_result": "Passes with value 5.",
                "priority": "high",
                "test_type": "automated",
            }
        ],
        "proposed_test_files": [],
        "notes": [],
    }


def _sample_documentation_payload(
    target_path: str = "README.md",
    markdown_content: str | None = None,
    test_run_id: str | None = None,
    diagnosis_id: str | None = None,
) -> dict:
    content = markdown_content or (
        "# Sample Calculator Project\n\n"
        "## Overview & Purpose\n"
        "Provides reliable addition via `calc.py`.\n\n"
        "## Main Features\n"
        "- Implements `REQ-1`: `add(a, b)` numeric addition.\n\n"
        "## Architecture & Components\n"
        "- **Calculator Module (`calc.py`)**: Exposes `add(a, b)`.\n\n"
        "## Setup & Run Instructions\n"
        "Verified from `requirements.txt`:\n"
        "```powershell\n"
        "python -m unittest discover -v\n"
        "```\n"
        "- Unconfirmed: No dedicated CLI entrypoint exists; run via Python import.\n\n"
        "## Usage\n"
        "Import `add` from `calc`.\n\n"
        "## Tests & Results\n"
        + (f"Saved test run `{test_run_id}` recorded.\n\n" if test_run_id else "Tests were not run yet.\n\n")
        + "## Possible Future Improvements (Suggestions)\n"
        "- Optional subtraction and multiplication helpers.\n"
    )
    return {
        "title": "Sample Calculator Documentation",
        "target_path": target_path,
        "summary": "End-to-end documentation grounded in requirements, design, code, and test results.",
        "markdown_content": content,
        "setup_verified_from_files": ["requirements.txt", "calc.py"],
        "unconfirmed_commands_notes": ["No web entrypoint manifest exists; usage via Python module import."],
        "referenced_requirements": ["REQ-1: add(a, b) returns the numeric sum of two numbers."],
        "referenced_task_ids": ["TASK-001"],
        "referenced_test_run_id": test_run_id,
        "referenced_debugging_diagnosis_id": diagnosis_id,
    }


def _patch_gemini(response_text: str):
    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text=response_text)

    return patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels()))


class FactoryPhase6Tests(unittest.TestCase):
    """Automated tests for Phase 6 Documentation Agent and end-to-end 6-stage Factory workflow."""

    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.workspace_dir = Path(self._temp_dir.name) / "workspace"
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.factory_dir = Path(self._temp_dir.name) / "factory_data"
        self.factory_dir.mkdir(parents=True, exist_ok=True)

        self._orig_ws_env = os.environ.get("PYCRAFT_WORKSPACE")
        self._orig_factory_env = os.environ.get("PYCRAFT_FACTORY_DIR")
        self._orig_key = os.environ.get("GEMINI_API_KEY")
        self._orig_model = os.environ.get("GEMINI_MODEL")

        os.environ["PYCRAFT_WORKSPACE"] = str(self.workspace_dir)
        os.environ["PYCRAFT_FACTORY_DIR"] = str(self.factory_dir)
        os.environ["GEMINI_API_KEY"] = "test-phase6-secret-key-987654"
        os.environ["GEMINI_MODEL"] = "gemini-test-phase6-model"

        self.client = TestClient(main_module.app)

    def tearDown(self):
        for env_key, orig in (
            ("PYCRAFT_WORKSPACE", self._orig_ws_env),
            ("PYCRAFT_FACTORY_DIR", self._orig_factory_env),
            ("GEMINI_API_KEY", self._orig_key),
            ("GEMINI_MODEL", self._orig_model),
        ):
            if orig is None:
                os.environ.pop(env_key, None)
            else:
                os.environ[env_key] = orig
        self._temp_dir.cleanup()

    def _create_approved_project(
        self,
        with_coding: bool = False,
        with_passed_test: bool = False,
        with_failed_and_debugged: bool = False,
    ) -> tuple[str, str | None, str | None]:
        proj = self.client.post(
            "/factory/projects",
            json={"name": "Calc Docs Project", "idea": "Build and test a calculator module."},
        ).json()
        pid = proj["id"]

        self.assertEqual(
            self.client.put(f"/factory/projects/{pid}/requirements", json=_sample_requirements_payload()).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{pid}/requirements/approve", json={"approved": True}).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(f"/factory/projects/{pid}/design", json=_sample_design_payload()).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/factory/projects/{pid}/design/approve", json={"approved": True}).status_code,
            200,
        )

        run_id = None
        diag_id = None
        if with_coding or with_passed_test or with_failed_and_debugged:
            code_str = (
                "def add(a, b):\n    return a - b\n"
                if with_failed_and_debugged
                else "def add(a, b):\n    return a + b\n"
            )
            coding_draft = {
                "approach_summary": "Implement calc.py",
                "files": [
                    {
                        "path": "calc.py",
                        "change_type": "create",
                        "content": code_str,
                        "reason": "Implement add helper",
                    }
                ],
                "notes": [],
            }
            with _patch_gemini(json.dumps(coding_draft)):
                prop = self.client.post(f"/factory/projects/{pid}/coding/propose", json={"task_id": "TASK-001"})
            self.assertEqual(prop.status_code, 200)
            prop_id = prop.json()["pending_coding_proposal"]["proposal_id"]
            overwrite_paths = ["calc.py"] if (self.workspace_dir / "calc.py").exists() else []
            self.assertEqual(
                self.client.post(
                    f"/factory/projects/{pid}/coding/apply",
                    json={"proposal_id": prop_id, "approved": True, "confirmed_overwrite_paths": overwrite_paths},
                ).status_code,
                200,
            )

        if with_passed_test or with_failed_and_debugged:
            (self.workspace_dir / "test_calc.py").write_text(
                "import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n",
                encoding="utf-8",
            )
            with _patch_gemini(json.dumps(_sample_test_plan_payload("TASK-001"))):
                plan_res = self.client.post(
                    f"/factory/projects/{pid}/testing/plan/generate",
                    json={"task_id": "TASK-001"},
                )
            self.assertEqual(plan_res.status_code, 200)
            plan_id = plan_res.json()["testing_state"]["current_plan"]["plan_id"]
            self.assertEqual(
                self.client.post(
                    f"/factory/projects/{pid}/testing/plan/approve",
                    json={"plan_id": plan_id, "approved": True},
                ).status_code,
                200,
            )
            presets = self.client.get(f"/factory/projects/{pid}/testing/presets").json()
            preset = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")
            run_res = self.client.post(
                f"/factory/projects/{pid}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": preset["preset_id"],
                    "working_dir": ".",
                    "expected_command": preset["command_display"],
                    "approved_execution": True,
                },
            )
            self.assertEqual(run_res.status_code, 200)
            run_id = run_res.json()["testing_state"]["last_run"]["run_id"]

        if with_failed_and_debugged:
            diag_payload = {
                "problem_summary": "calc.add returned -1 instead of 5.",
                "observed_evidence": ["AssertionError: -1 != 5"],
                "likely_cause_hypotheses": [
                    {
                        "hypothesis": "calc.py subtracted instead of adding.",
                        "confidence": "high",
                        "is_proven": True,
                        "basis": "calc.py contains return a - b.",
                    }
                ],
                "affected_files": ["calc.py"],
                "linked_requirement_refs": ["REQ-1"],
                "linked_task_ids": ["TASK-001"],
                "linked_test_case_ids": ["TC-001"],
                "recommended_repair": "Replace a - b with a + b.",
                "verification_steps": ["Re-run unittest."],
                "confidence_notes": [],
                "repair_files": [],
            }
            with _patch_gemini(json.dumps(diag_payload)):
                dbg_res = self.client.post(f"/factory/projects/{pid}/debugging/investigate")
            self.assertEqual(dbg_res.status_code, 200)
            diag_id = dbg_res.json()["debugging_state"]["current_diagnosis"]["diagnosis_id"]

        return pid, run_id, diag_id

    def test_documentation_blocked_when_requirements_or_design_missing_unapproved_or_stale(self):
        created = self.client.post(
            "/factory/projects",
            json={"name": "Blocked Docs Test", "idea": "Ensure gating blocks early doc generation."},
        ).json()
        pid = created["id"]

        # 1) No requirements -> blocked (409)
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/stages/documentation").status_code, 409)
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/documentation/generate").status_code, 409)

        # 2) Draft requirements only -> still blocked (409)
        self.client.put(f"/factory/projects/{pid}/requirements", json=_sample_requirements_payload())
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/documentation/generate").status_code, 409)

        # 3) Approved requirements, no design / draft design -> blocked (409)
        self.client.post(f"/factory/projects/{pid}/requirements/approve", json={"approved": True})
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/documentation/generate").status_code, 409)
        self.client.put(f"/factory/projects/{pid}/design", json=_sample_design_payload())
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/documentation/generate").status_code, 409)

        # 4) Design approved, then requirements edited -> upstream approval reset & design stale -> documentation blocked (409)
        self.client.post(f"/factory/projects/{pid}/design/approve", json={"approved": True})
        self.assertEqual(self.client.post(f"/factory/projects/{pid}/stages/documentation").status_code, 200)
        self.client.put(f"/factory/projects/{pid}/requirements", json=_sample_requirements_payload())
        stale_gate = self.client.post(f"/factory/projects/{pid}/documentation/generate")
        self.assertEqual(stale_gate.status_code, 409)
        self.assertIn("requirements", stale_gate.json()["detail"].lower())

        # Re-approve requirements (design remains stale) -> still blocked citing design (409)
        self.client.post(f"/factory/projects/{pid}/requirements/approve", json={"approved": True})
        stale_design_gate = self.client.post(f"/factory/projects/{pid}/documentation/generate")
        self.assertEqual(stale_design_gate.status_code, 409)
        self.assertIn("design", stale_design_gate.json()["detail"].lower())

    def test_documentation_agent_context_manifests_and_secret_path_hygiene(self):
        # Plant manifest + sensitive/excluded files inside workspace
        (self.workspace_dir / "requirements.txt").write_text("fastapi==0.115.0\nuvicorn==0.30.0\n", encoding="utf-8")
        (self.workspace_dir / ".env").write_text("GEMINI_API_KEY=test-phase6-secret-key-987654\n", encoding="utf-8")
        (self.workspace_dir / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.workspace_dir / "oversized.txt").write_text("B" * 120_000, encoding="utf-8")

        pid, run_id, diag_id = self._create_approved_project(with_failed_and_debugged=True)
        captured_calls = []

        class SpyModels:
            def generate_content(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(
                    text=json.dumps(
                        _sample_documentation_payload(
                            target_path="docs/GUIDE.md",
                            test_run_id=run_id,
                            diagnosis_id=diag_id,
                        )
                    )
                )

        # Unsafe target paths blocked before generation
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid}/documentation/generate",
                json={"target_path": "../escape.md"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid}/documentation/generate",
                json={"target_path": ".env"},
            ).status_code,
            403,
        )

        # Valid generation captures context without touching workspace
        before_files = sorted(p.name for p in self.workspace_dir.iterdir())
        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=SpyModels())):
            gen_res = self.client.post(
                f"/factory/projects/{pid}/documentation/generate",
                json={"target_path": "docs/GUIDE.md", "focus_notes": "Keep setup concise."},
            )
        self.assertEqual(gen_res.status_code, 200)
        after_files = sorted(p.name for p in self.workspace_dir.iterdir())
        self.assertEqual(before_files, after_files)
        self.assertFalse((self.workspace_dir / "docs" / "GUIDE.md").exists())

        raw_contents = captured_calls[-1]["contents"]
        if isinstance(raw_contents, str):
            prompt_sent = raw_contents
        else:
            prompt_sent = "\n".join(
                getattr(part, "text", "") or ""
                for item in raw_contents
                for part in (getattr(item, "parts", None) or [])
            )
        self.assertIn("fastapi==0.115.0", prompt_sent)
        self.assertIn("Calculator Module", prompt_sent)
        self.assertIn("TASK-001", prompt_sent)
        self.assertIn(run_id, prompt_sent)
        self.assertIn(diag_id, prompt_sent)
        self.assertNotIn("test-phase6-secret-key-987654", prompt_sent)
        self.assertNotIn(str(self.workspace_dir), prompt_sent)
        self.assertNotIn("BBBBBBBB", prompt_sent)

        # Reject model outputs leaking API keys or machine-specific paths (502)
        for bad_markdown in (
            "# Docs\nUse key AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123456 directly.\n",
            "# Docs\nFound at C:\\Users\\developer\\Desktop\\secret.txt\n",
            "# Docs\nLook inside /home/alice/secrets\n",
        ):
            bad_payload = _sample_documentation_payload(markdown_content=bad_markdown)
            with _patch_gemini(json.dumps(bad_payload)):
                bad_res = self.client.post(
                    f"/factory/projects/{pid}/documentation/generate",
                    json={"target_path": "README.md"},
                )
            self.assertEqual(bad_res.status_code, 502)

    def test_draft_edit_cancel_approval_overwrite_confirmation_and_persistence(self):
        (self.workspace_dir / "requirements.txt").write_text("# standard library only\n", encoding="utf-8")
        (self.workspace_dir / "README.md").write_text("# Existing Original README\nKeep me until confirmed.\n", encoding="utf-8")

        pid, run_id, _ = self._create_approved_project(with_passed_test=True)

        # 1) Generate documentation targeting existing README.md -> stays pending outside workspace
        with _patch_gemini(json.dumps(_sample_documentation_payload(target_path="README.md", test_run_id=run_id))):
            gen = self.client.post(
                f"/factory/projects/{pid}/documentation/generate",
                json={"target_path": "README.md"},
            )
        self.assertEqual(gen.status_code, 200)
        body = gen.json()
        self.assertEqual(body["documentation_state"]["status"], "awaiting_approval")
        prop = body["documentation_state"]["pending_proposal"]
        self.assertEqual(prop["target_path"], "README.md")
        self.assertEqual(prop["change_type"], "update")
        self.assertIn("# Existing Original README", (self.workspace_dir / "README.md").read_text(encoding="utf-8"))

        # 2) Edit draft -> updates hash & content without writing files; rejects machine paths (400)
        bad_edit = self.client.put(
            f"/factory/projects/{pid}/documentation/draft",
            json={
                "proposal_id": prop["proposal_id"],
                "target_path": "docs/GUIDE.md",
                "markdown_content": "# Guide\nPath C:\\Users\\someone\\secret\n",
            },
        )
        self.assertEqual(bad_edit.status_code, 400)

        edited = self.client.put(
            f"/factory/projects/{pid}/documentation/draft",
            json={
                "proposal_id": prop["proposal_id"],
                "target_path": "docs/GUIDE.md",
                "title": "Edited Guide Title",
                "summary": "Edited summary.",
                "markdown_content": "# Edited Calculator Guide\n\nVerified tested run.\n",
            },
        )
        self.assertEqual(edited.status_code, 200)
        edited_prop = edited.json()["documentation_state"]["pending_proposal"]
        self.assertNotEqual(edited_prop["proposal_hash"], prop["proposal_hash"])
        self.assertFalse((self.workspace_dir / "docs" / "GUIDE.md").exists())

        # 3) Cancel proposal -> leaves workspace files unchanged
        cancelled = self.client.post(
            f"/factory/projects/{pid}/documentation/cancel",
            json={"proposal_id": edited_prop["proposal_id"]},
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["documentation_state"]["status"], "cancelled")
        self.assertFalse((self.workspace_dir / "docs" / "GUIDE.md").exists())

        # 4) Regenerate targeting existing README.md, check approval & overwrite guards
        with _patch_gemini(json.dumps(_sample_documentation_payload(target_path="README.md", test_run_id=run_id))):
            gen2 = self.client.post(
                f"/factory/projects/{pid}/documentation/generate",
                json={"target_path": "README.md"},
            )
        self.assertEqual(gen2.status_code, 200)
        prop2 = gen2.json()["documentation_state"]["pending_proposal"]

        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid}/documentation/apply",
                json={"proposal_id": prop2["proposal_id"], "approved": False},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid}/documentation/apply",
                json={"proposal_id": prop2["proposal_id"], "approved": True, "expected_proposal_hash": "wrong-hash"},
            ).status_code,
            409,
        )

        # Existing README.md requires overwrite confirmation (409)
        conflict = self.client.post(
            f"/factory/projects/{pid}/documentation/apply",
            json={
                "proposal_id": prop2["proposal_id"],
                "approved": True,
                "expected_proposal_hash": prop2["proposal_hash"],
                "confirmed_overwrite_paths": [],
            },
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["conflict_type"], "overwrite_confirmation_required")
        self.assertIn("README.md", conflict.json()["existing_files"])
        self.assertIn("# Existing Original README", (self.workspace_dir / "README.md").read_text(encoding="utf-8"))

        # Confirmed save writes README.md, marks project completed, keeps Stage 4 'passed' clean
        applied = self.client.post(
            f"/factory/projects/{pid}/documentation/apply",
            json={
                "proposal_id": prop2["proposal_id"],
                "approved": True,
                "expected_proposal_hash": prop2["proposal_hash"],
                "confirmed_overwrite_paths": ["README.md"],
            },
        )
        self.assertEqual(applied.status_code, 200)
        app_proj = applied.json()["project"]
        self.assertEqual(app_proj["documentation_state"]["status"], "applied")
        self.assertEqual(app_proj["documentation_state"]["saved_document_path"], "README.md")
        self.assertEqual(app_proj["next_stage"], "completed")
        self.assertFalse(app_proj["testing_state"]["last_run"]["stale"])
        self.assertIn("# Sample Calculator Project", (self.workspace_dir / "README.md").read_text(encoding="utf-8"))

        # Reload via fresh client simulates restart/refresh
        fresh_client = TestClient(main_module.app)
        reloaded = fresh_client.get(f"/factory/projects/{pid}").json()
        self.assertEqual(reloaded["documentation_state"]["status"], "applied")
        self.assertEqual(reloaded["documentation_state"]["saved_document_path"], "README.md")
        summaries = fresh_client.get("/factory/projects").json()["projects"]
        match = next(s for s in summaries if s["id"] == pid)
        self.assertEqual(match["documentation_status"], "applied")
        self.assertEqual(match["saved_documentation_path"], "README.md")

    def test_staleness_on_source_edit_test_run_debug_and_upstream_changes(self):
        # 1) Saved documentation turns stale when source code changes
        pid, run_id, _ = self._create_approved_project(with_passed_test=True)
        with _patch_gemini(json.dumps(_sample_documentation_payload(target_path="README.md", test_run_id=run_id))):
            gen = self.client.post(f"/factory/projects/{pid}/documentation/generate", json={"target_path": "README.md"})
        prop_id = gen.json()["documentation_state"]["pending_proposal"]["proposal_id"]
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid}/documentation/apply",
                json={"proposal_id": prop_id, "approved": True},
            ).status_code,
            200,
        )

        # Edit calc.py -> saved documentation turns stale on next fetch
        (self.workspace_dir / "calc.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
        stale_loaded = self.client.get(f"/factory/projects/{pid}").json()
        self.assertEqual(stale_loaded["documentation_state"]["status"], "stale")
        self.assertTrue(stale_loaded["documentation_state"]["stale"])

        # 2) Pending documentation draft turns stale when test run executes afterwards -> apply blocked (409)
        with _patch_gemini(json.dumps(_sample_documentation_payload(target_path="docs/A.md"))):
            pid2, _, _ = self._create_approved_project(with_passed_test=True)
            gen2 = self.client.post(f"/factory/projects/{pid2}/documentation/generate", json={"target_path": "docs/A.md"})
        prop2 = gen2.json()["documentation_state"]["pending_proposal"]

        presets = self.client.get(f"/factory/projects/{pid2}/testing/presets").json()
        preset = next(p for p in presets["presets"] if p["preset_id"] == "python_unittest")
        proj2 = self.client.get(f"/factory/projects/{pid2}").json()
        plan_id = proj2["testing_state"]["current_plan"]["plan_id"]
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid2}/testing/run",
                json={
                    "plan_id": plan_id,
                    "preset_id": preset["preset_id"],
                    "working_dir": ".",
                    "expected_command": preset["command_display"],
                    "approved_execution": True,
                },
            ).status_code,
            200,
        )
        blocked_apply = self.client.post(
            f"/factory/projects/{pid2}/documentation/apply",
            json={"proposal_id": prop2["proposal_id"], "approved": True},
        )
        self.assertEqual(blocked_apply.status_code, 409)
        self.assertIn("stale", blocked_apply.json()["detail"].lower())

        # 3) Upstream design edit marks regenerated draft stale too
        with _patch_gemini(json.dumps(_sample_documentation_payload(target_path="docs/B.md"))):
            gen3 = self.client.post(f"/factory/projects/{pid2}/documentation/generate", json={"target_path": "docs/B.md"})
        prop3_id = gen3.json()["documentation_state"]["pending_proposal"]["proposal_id"]
        self.client.put(f"/factory/projects/{pid2}/design", json=_sample_design_payload())
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{pid2}/documentation/apply",
                json={"proposal_id": prop3_id, "approved": True},
            ).status_code,
            409,
        )

    def test_end_to_end_6_stage_ui_contracts_and_backwards_compatibility(self):
        # Verify legacy Phase 5 record without documentation_state loads cleanly
        projects_dir = self.factory_dir / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        legacy_p5 = {
            "id": "proj_phase5legacy",
            "name": "Legacy Phase 5 Project",
            "idea": "Existing project from Phase 5.",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:10:00Z",
            "current_stage": "design",
            "next_stage": "coding",
            "next_stage_status": "ready",
            "next_stage_note": "Design approved.",
            "requirements_status": "approved",
            "requirements_approved": True,
            "approved_at": "2026-01-01T00:05:00Z",
            "requirements": _sample_requirements_payload(),
            "design_status": "approved",
            "design_approved": True,
            "design_stale": False,
            "design_approved_at": "2026-01-01T00:10:00Z",
            "design": _sample_design_payload(),
        }
        (projects_dir / "proj_phase5legacy.json").write_text(json.dumps(legacy_p5), encoding="utf-8")

        loaded = self.client.get("/factory/projects/proj_phase5legacy").json()
        self.assertIsNone(loaded["documentation_state"])
        self.assertEqual(
            self.client.post("/factory/projects/proj_phase5legacy/stages/documentation").status_code,
            200,
        )

        # Verify UI markup, CSS, JS contracts & zero Phase number leaks in index.html
        html = self.client.get("/").text
        for html_id in [
            'id="factory-stage-pill-requirements"',
            'id="factory-advance-requirements-btn"',
            'id="factory-stage-pill-design"',
            'id="factory-stage-pill-coding"',
            'id="factory-stage-pill-testing"',
            'id="factory-stage-pill-debugging"',
            'id="factory-stage-pill-documentation"',
            'id="factory-documentation-card"',
            'id="factory-generate-doc-btn"',
            'id="factory-doc-proposal-panel"',
            'id="factory-doc-edit-form"',
            'id="factory-cancel-doc-btn"',
            'id="factory-apply-doc-btn"',
            'id="doc-open-in-workspace-btn"',
        ]:
            self.assertIn(html_id, html)
        for forbidden in ("Phase 1", "Phase 2", "Phase 3", "Phase 4", "Phase 5", "Phase 6"):
            self.assertNotIn(forbidden, html)

        css = self.client.get("/static/styles.css").text
        self.assertIn(".stage-step-card.stage-stale", css)
        self.assertIn(".stage-step-card.stage-awaiting-review", css)
        self.assertIn(".doc-preview-pre", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("renderDocumentationSection", js)
        self.assertIn("executeApplyDocumentationProposal", js)
        self.assertIn("/documentation/generate", js)
        self.assertIn("/documentation/draft", js)
        self.assertIn("/documentation/cancel", js)
        self.assertIn("/documentation/apply", js)
        self.assertIn("docProposalContentPreview.textContent", js)


if __name__ == "__main__":
    unittest.main()
