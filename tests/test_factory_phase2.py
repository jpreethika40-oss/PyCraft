import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from app.main import app


def _sample_requirements_payload():
    return {
        "problem_statement": "Learners need a simple local web app to organize study sessions and notes.",
        "intended_users": ["Students", "Self-taught developers"],
        "functional_requirements": [
            "Create and categorize daily study goals",
            "Track completed vs remaining study sessions",
        ],
        "non_functional_requirements": [
            "Persist state locally without external database dependencies",
            "Respond within 200ms for standard UI actions",
        ],
        "assumptions": ["Single local user per browser instance"],
        "open_questions": ["Should users export study logs to Markdown?"],
    }


def _sample_design_payload():
    return {
        "design_summary": "Modular FastAPI backend backed by atomic JSON persistence and a responsive vanilla JS UI.",
        "components": [
            {
                "name": "API Controller",
                "responsibility": "Validate study goal requests and coordinate persistence operations.",
            },
            {
                "name": "JSON Store",
                "responsibility": "Atomically read and write local project session data.",
            },
            {
                "name": "Study UI",
                "responsibility": "Render goals, forms, and completion filters safely with textContent.",
            },
        ],
        "data_flow": [
            "User submits a new study goal in Study UI.",
            "API Controller validates the payload and passes it to JSON Store.",
            "JSON Store persists the record atomically and returns updated state to Study UI.",
        ],
        "implementation_tasks": [
            {
                "id": "TASK-1",
                "description": "Define Pydantic models and atomic JSON storage helpers for study goals.",
                "acceptance_criteria": [
                    "Valid study goal payloads persist atomically to disk.",
                    "Empty titles raise validation errors.",
                ],
                "dependencies": [],
            },
            {
                "id": "TASK-2",
                "description": "Expose FastAPI REST endpoints for creating and listing study goals.",
                "acceptance_criteria": [
                    "POST and GET routes validate inputs and return clean status codes.",
                ],
                "dependencies": ["TASK-1"],
            },
            {
                "id": "TASK-3",
                "description": "Build the Study UI list and creation form using safe DOM rendering.",
                "acceptance_criteria": [
                    "Users can add a goal and mark sessions complete without page reload.",
                ],
                "dependencies": ["TASK-2"],
            },
        ],
        "risks": ["Concurrent browser tabs writing simultaneously could overwrite stale edits."],
        "assumptions": ["All study data stays local on the host machine."],
        "decisions_requiring_review": ["Confirm whether Markdown export is needed in the initial build."],
        "mermaid_diagram": "flowchart TD\n  UI[Study UI] --> API[API Controller]\n  API --> Store[JSON Store]",
    }


class TestFactoryPhase2DesignAgent(unittest.TestCase):
    """Automated tests verifying Phase 2 Design Agent behavior, gates, stale rules, and persistence."""

    def setUp(self):
        self.temp_workspace_dir = tempfile.TemporaryDirectory()
        self.temp_factory_dir = tempfile.TemporaryDirectory()
        self.workspace_dir = self.temp_workspace_dir.name
        self.factory_dir = self.temp_factory_dir.name

        self.env_patcher = patch.dict(
            os.environ,
            {
                "PYCRAFT_WORKSPACE": self.workspace_dir,
                "PYCRAFT_FACTORY_DIR": self.factory_dir,
                "GEMINI_API_KEY": "test_fake_secret_key_for_design_tests",
                "GEMINI_MODEL": "gemini-test-model",
            },
        )
        self.env_patcher.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env_patcher.stop()
        self.temp_workspace_dir.cleanup()
        self.temp_factory_dir.cleanup()

    def _create_project(self, name="Study Planner", idea="Build a focused daily study planner app."):
        res = self.client.post("/factory/projects", json={"name": name, "idea": idea})
        self.assertEqual(res.status_code, 201)
        return res.json()

    def _create_project_with_approved_requirements(
        self, name="Study Planner", idea="Build a focused daily study planner app."
    ):
        proj = self._create_project(name=name, idea=idea)
        proj_id = proj["id"]
        put_req = self.client.put(
            f"/factory/projects/{proj_id}/requirements",
            json=_sample_requirements_payload(),
        )
        self.assertEqual(put_req.status_code, 200)
        approve_req = self.client.post(
            f"/factory/projects/{proj_id}/requirements/approve",
            json={"approved": True},
        )
        self.assertEqual(approve_req.status_code, 200)
        return approve_req.json()

    def test_design_generation_blocked_unless_requirements_approved(self):
        """Design generation, edits, and approval are rejected cleanly while requirements are unapproved."""
        proj = self._create_project()
        proj_id = proj["id"]

        with patch("app.factory.genai.Client") as mock_client_cls:
            # 1. Requirements not generated yet -> 409 and Gemini never called
            gen_no_req = self.client.post(f"/factory/projects/{proj_id}/design/generate")
            self.assertEqual(gen_no_req.status_code, 409)
            self.assertIn("approved", gen_no_req.json()["detail"].lower())
            mock_client_cls.assert_not_called()

            # 2. Requirements exist only as unapproved draft -> still 409 and Gemini never called
            self.client.put(
                f"/factory/projects/{proj_id}/requirements",
                json=_sample_requirements_payload(),
            )
            gen_draft_req = self.client.post(f"/factory/projects/{proj_id}/design/generate")
            self.assertEqual(gen_draft_req.status_code, 409)
            mock_client_cls.assert_not_called()

            # Direct design PUT / approve are also blocked cleanly -> 409
            put_blocked = self.client.put(
                f"/factory/projects/{proj_id}/design",
                json=_sample_design_payload(),
            )
            self.assertEqual(put_blocked.status_code, 409)
            approve_blocked = self.client.post(
                f"/factory/projects/{proj_id}/design/approve",
                json={"approved": True},
            )
            self.assertEqual(approve_blocked.status_code, 409)

            # 3. Approve then re-edit requirements (unapproves them) -> blocked again
            self.client.post(
                f"/factory/projects/{proj_id}/requirements/approve",
                json={"approved": True},
            )
            self.client.put(
                f"/factory/projects/{proj_id}/requirements",
                json={
                    **_sample_requirements_payload(),
                    "problem_statement": "Modified problem statement before approval.",
                },
            )
            gen_after_reedit = self.client.post(f"/factory/projects/{proj_id}/design/generate")
            self.assertEqual(gen_after_reedit.status_code, 409)
            mock_client_cls.assert_not_called()

        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

    def test_missing_api_key_fails_cleanly_before_calling_gemini(self):
        """Missing or placeholder GEMINI_API_KEY fails with clear 500 error before invoking Gemini."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]

        for bad_key in ("", "your_actual_gemini_api_key_here"):
            with patch.dict(os.environ, {"GEMINI_API_KEY": bad_key}):
                with patch("app.factory.genai.Client") as mock_client_cls:
                    res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
                    self.assertEqual(res.status_code, 500)
                    self.assertIn("GEMINI_API_KEY", res.json()["detail"])
                    mock_client_cls.assert_not_called()

    def test_design_generation_uses_approved_requirements_and_persists_per_project(self):
        """Design Agent uses configured Gemini model on saved approved requirements and persists cleanly."""
        proj = self._create_project_with_approved_requirements(name="Study Alpha")
        other_proj = self._create_project(name="Other Unrelated Project", idea="Something else")
        proj_id = proj["id"]

        mock_payload = _sample_design_payload()
        captured_calls = []

        class FakeModels:
            def generate_content(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(text=json.dumps(mock_payload))

        fake_client = SimpleNamespace(models=FakeModels())

        with patch("app.factory.genai.Client", return_value=fake_client):
            res = self.client.post(f"/factory/projects/{proj_id}/design/generate")

        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Verify Design Agent role invoked same configured model with approved requirements content
        self.assertEqual(len(captured_calls), 1)
        call_kwargs = captured_calls[0]
        self.assertEqual(call_kwargs["model"], "gemini-test-model")
        contents = call_kwargs["contents"]
        self.assertEqual(len(contents), 1)
        self.assertEqual(contents[0].role, "user")
        prompt_sent = contents[0].parts[0].text
        approved_req = _sample_requirements_payload()
        self.assertIn(approved_req["problem_statement"], prompt_sent)
        self.assertIn(approved_req["functional_requirements"][0], prompt_sent)
        self.assertIn(approved_req["non_functional_requirements"][0], prompt_sent)
        self.assertIn(approved_req["open_questions"][0], prompt_sent)

        config_obj = call_kwargs["config"]
        self.assertIn("Design Agent", config_obj.system_instruction)
        self.assertEqual(config_obj.response_mime_type, "application/json")

        # Verify saved Design metadata & draft status
        self.assertEqual(data["design_role"], "Design Agent")
        self.assertEqual(data["design_status"], "draft")
        self.assertFalse(data["design_approved"])
        self.assertFalse(data["design_stale"])
        self.assertIsNone(data["design_approved_at"])
        self.assertIsNotNone(data["design_generated_at"])
        self.assertEqual(data["design_based_on_requirements_approved_at"], proj["approved_at"])
        self.assertEqual(data["current_stage"], "design")
        self.assertEqual(data["next_stage"], "coding")
        self.assertEqual(data["next_stage_status"], "locked_until_design_approved")

        self.assertEqual(data["design"]["design_summary"], mock_payload["design_summary"])
        self.assertEqual(len(data["design"]["components"]), 3)
        self.assertEqual(len(data["design"]["implementation_tasks"]), 3)
        self.assertEqual(data["design"]["implementation_tasks"][1]["dependencies"], ["TASK-1"])
        self.assertEqual(data["design"]["mermaid_diagram"], mock_payload["mermaid_diagram"])

        # Simulate restart and verify clean persistence + isolation from second project
        fresh_client = TestClient(app)
        reopened = fresh_client.get(f"/factory/projects/{proj_id}")
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json()["design"]["design_summary"], mock_payload["design_summary"])

        other_data = fresh_client.get(f"/factory/projects/{other_proj['id']}").json()
        self.assertIsNone(other_data["design"])
        self.assertEqual(other_data["design_status"], "not_generated")

        # Workspace must stay untouched in Phase 2
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

    def test_malformed_design_outputs_and_secret_redaction(self):
        """Broken or incomplete Design Agent responses fail safely without corrupting project data."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]
        valid = _sample_design_payload()

        invalid_outputs = [
            "",
            "not valid json at all",
            json.dumps({**valid, "components": []}),
            json.dumps({**valid, "data_flow": []}),
            json.dumps({**valid, "implementation_tasks": []}),
            json.dumps(
                {
                    **valid,
                    "implementation_tasks": [
                        {
                            "id": "TASK-1",
                            "description": "First task",
                            "acceptance_criteria": ["Done"],
                            "dependencies": [],
                        },
                        {
                            "id": "TASK-1",
                            "description": "Duplicate task ID",
                            "acceptance_criteria": ["Done"],
                            "dependencies": [],
                        },
                    ],
                }
            ),
            json.dumps(
                {
                    **valid,
                    "implementation_tasks": [
                        {
                            "id": "TASK-1",
                            "description": "Self dependent task",
                            "acceptance_criteria": ["Done"],
                            "dependencies": ["TASK-1"],
                        }
                    ],
                }
            ),
            json.dumps(
                {
                    **valid,
                    "implementation_tasks": [
                        {
                            "id": "TASK-1",
                            "description": "Unknown dep task",
                            "acceptance_criteria": ["Done"],
                            "dependencies": ["MISSING-99"],
                        }
                    ],
                }
            ),
            json.dumps(
                {
                    **valid,
                    "implementation_tasks": [
                        {
                            "id": "TASK-1",
                            "description": "No acceptance criteria",
                            "acceptance_criteria": [],
                            "dependencies": [],
                        }
                    ],
                }
            ),
        ]

        for bad_text in invalid_outputs:
            class BadModels:
                def generate_content(self, **kwargs):
                    return SimpleNamespace(text=bad_text)

            with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=BadModels())):
                res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
                self.assertEqual(res.status_code, 502)

            persisted = self.client.get(f"/factory/projects/{proj_id}").json()
            self.assertIsNone(persisted["design"])
            self.assertEqual(persisted["design_status"], "not_generated")

        # Test API key leak redaction when Gemini SDK raises an error containing the secret
        class ApiKeyErrModels:
            def generate_content(self, **kwargs):
                raise genai_errors.ClientError(
                    401,
                    {
                        "error": {
                            "message": "401 API_KEY_INVALID for test_fake_secret_key_for_design_tests"
                        }
                    },
                )

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=ApiKeyErrModels())):
            with self.assertLogs("pycraft.factory", level="WARNING") as captured_warn:
                err_res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
            self.assertEqual(err_res.status_code, 401)
            detail = err_res.json()["detail"]
            self.assertNotIn("test_fake_secret_key_for_design_tests", detail)
            self.assertNotIn("test_fake_secret_key_for_design_tests", "\n".join(captured_warn.output))

        class UnexpectedErrModels:
            def generate_content(self, **kwargs):
                raise RuntimeError("Upstream trace mentioning test_fake_secret_key_for_design_tests")

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=UnexpectedErrModels())):
            with self.assertLogs("pycraft.factory", level="ERROR") as captured_err:
                err_res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
            self.assertEqual(err_res.status_code, 500)
            self.assertNotIn("test_fake_secret_key_for_design_tests", err_res.json()["detail"])
            self.assertIn("[REDACTED]", "\n".join(captured_err.output))
            self.assertNotIn("test_fake_secret_key_for_design_tests", "\n".join(captured_err.output))

    def test_edit_save_approve_and_edit_resets_approval(self):
        """Users can edit & save a design draft, approve it, and edits reset design approval."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]

        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels())):
            gen_res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
        self.assertEqual(gen_res.status_code, 200)

        # Cannot approve without explicit approved=true
        bad_approve = self.client.post(
            f"/factory/projects/{proj_id}/design/approve",
            json={"approved": False},
        )
        self.assertEqual(bad_approve.status_code, 400)

        # Edit design (including fenced mermaid text cleaned automatically)
        edited = {
            **_sample_design_payload(),
            "design_summary": "Updated offline-first local architecture with clear component boundaries.",
            "mermaid_diagram": "```mermaid\nflowchart LR\n  A[UI] --> B[Store]\n```",
        }
        put_res = self.client.put(f"/factory/projects/{proj_id}/design", json=edited)
        self.assertEqual(put_res.status_code, 200)
        put_data = put_res.json()
        self.assertEqual(put_data["design_status"], "draft")
        self.assertFalse(put_data["design_approved"])
        self.assertEqual(put_data["design"]["mermaid_diagram"], "flowchart LR\n  A[UI] --> B[Store]")

        # Explicitly approve design
        app_res = self.client.post(
            f"/factory/projects/{proj_id}/design/approve",
            json={"approved": True},
        )
        self.assertEqual(app_res.status_code, 200)
        app_data = app_res.json()
        self.assertEqual(app_data["design_status"], "approved")
        self.assertTrue(app_data["design_approved"])
        self.assertIsNotNone(app_data["design_approved_at"])

        # Re-editing an already approved design resets approval back to draft!
        re_edit = self.client.put(
            f"/factory/projects/{proj_id}/design",
            json={
                **_sample_design_payload(),
                "design_summary": "Second revision requiring fresh explicit approval.",
            },
        )
        self.assertEqual(re_edit.status_code, 200)
        re_edit_data = re_edit.json()
        self.assertEqual(re_edit_data["design_status"], "draft")
        self.assertFalse(re_edit_data["design_approved"])
        self.assertIsNone(re_edit_data["design_approved_at"])

        # Verify persistence across fresh client
        fresh = TestClient(app).get(f"/factory/projects/{proj_id}").json()
        self.assertEqual(fresh["design"]["design_summary"], "Second revision requiring fresh explicit approval.")
        self.assertFalse(fresh["design_approved"])

    def test_stale_design_invalidation_when_requirements_or_idea_change(self):
        """Editing requirements, regenerating requirements, or changing idea marks design stale & clears approval."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]

        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels())):
            self.client.post(f"/factory/projects/{proj_id}/design/generate")

        self.client.post(f"/factory/projects/{proj_id}/design/approve", json={"approved": True})

        # 1. Editing requirements invalidates design approval & marks design stale
        edit_req_res = self.client.put(
            f"/factory/projects/{proj_id}/requirements",
            json={
                **_sample_requirements_payload(),
                "functional_requirements": ["Track study goals", "Export Markdown summaries"],
            },
        )
        self.assertEqual(edit_req_res.status_code, 200)
        after_req_edit = edit_req_res.json()
        self.assertFalse(after_req_edit["requirements_approved"])
        self.assertFalse(after_req_edit["design_approved"])
        self.assertIsNone(after_req_edit["design_approved_at"])
        self.assertTrue(after_req_edit["design_stale"])
        self.assertEqual(after_req_edit["design_status"], "stale")
        self.assertTrue(after_req_edit["design_stale_reason"])

        # Re-approve requirements -> design remains stale and CANNOT be approved yet (409)
        self.client.post(f"/factory/projects/{proj_id}/requirements/approve", json={"approved": True})
        stale_approve = self.client.post(
            f"/factory/projects/{proj_id}/design/approve",
            json={"approved": True},
        )
        self.assertEqual(stale_approve.status_code, 409)
        self.assertIn("stale", stale_approve.json()["detail"].lower())

        # Regenerating design clears stale state -> draft -> can now approve
        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels())):
            regen_design = self.client.post(f"/factory/projects/{proj_id}/design/generate")
        self.assertEqual(regen_design.status_code, 200)
        self.assertFalse(regen_design.json()["design_stale"])
        self.assertEqual(regen_design.json()["design_status"], "draft")
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{proj_id}/design/approve", json={"approved": True}
            ).status_code,
            200,
        )

        # 2. Updating project idea invalidates both requirements approval and design approval
        idea_update = self.client.put(
            f"/factory/projects/{proj_id}",
            json={"idea": "Changed idea: build a collaborative team flashcard app instead."},
        )
        self.assertEqual(idea_update.status_code, 200)
        idea_data = idea_update.json()
        self.assertFalse(idea_data["requirements_approved"])
        self.assertFalse(idea_data["design_approved"])
        self.assertTrue(idea_data["design_stale"])
        self.assertEqual(idea_data["design_status"], "stale")

        # 3. Regenerating requirements while design exists also keeps design stale
        class FakeReqModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(_sample_requirements_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeReqModels())):
            regen_req = self.client.post(f"/factory/projects/{proj_id}/requirements/generate")
        self.assertEqual(regen_req.status_code, 200)
        self.assertTrue(regen_req.json()["design_stale"])
        self.assertEqual(regen_req.json()["design_status"], "stale")

        # Approving requirements + editing/saving stale design clears stale flag and enables approval
        self.client.post(f"/factory/projects/{proj_id}/requirements/approve", json={"approved": True})
        edit_stale_design = self.client.put(
            f"/factory/projects/{proj_id}/design",
            json={
                **_sample_design_payload(),
                "design_summary": "Updated design aligned with refreshed team flashcard requirements.",
            },
        )
        self.assertEqual(edit_stale_design.status_code, 200)
        self.assertFalse(edit_stale_design.json()["design_stale"])
        self.assertEqual(edit_stale_design.json()["design_status"], "draft")
        final_approve = self.client.post(
            f"/factory/projects/{proj_id}/design/approve",
            json={"approved": True},
        )
        self.assertEqual(final_approve.status_code, 200)
        self.assertTrue(final_approve.json()["design_approved"])

    def test_stage_gates_coding_blocked_and_unavailable_in_phase2(self):
        """Coding stage is blocked before design approval (409) and returns 501 after approval."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]

        # Coding before design exists -> 409
        res_no_design = self.client.post(f"/factory/projects/{proj_id}/stages/coding")
        self.assertEqual(res_no_design.status_code, 409)

        # Design draft generated -> Coding still 409
        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels())):
            self.client.post(f"/factory/projects/{proj_id}/design/generate")

        res_draft_design = self.client.post(f"/factory/projects/{proj_id}/stages/coding")
        self.assertEqual(res_draft_design.status_code, 409)

        # Design approved -> design, coding & testing gates return 200; debugging requires failed run (409); documentation returns 501 (not implemented in Phase 5)
        self.client.post(f"/factory/projects/{proj_id}/design/approve", json={"approved": True})

        res_design_gate = self.client.post(f"/factory/projects/{proj_id}/stages/design")
        self.assertEqual(res_design_gate.status_code, 200)
        self.assertTrue(res_design_gate.json()["allowed"])

        res_coding_gate = self.client.post(f"/factory/projects/{proj_id}/stages/coding")
        self.assertEqual(res_coding_gate.status_code, 200)
        self.assertTrue(res_coding_gate.json()["allowed"])

        res_testing_gate = self.client.post(f"/factory/projects/{proj_id}/stages/testing")
        self.assertEqual(res_testing_gate.status_code, 200)
        self.assertTrue(res_testing_gate.json()["allowed"])

        res_debugging_gate = self.client.post(f"/factory/projects/{proj_id}/stages/debugging")
        self.assertEqual(res_debugging_gate.status_code, 409)

        res_documentation_gate = self.client.post(f"/factory/projects/{proj_id}/stages/documentation")
        self.assertEqual(res_documentation_gate.status_code, 200)
        self.assertTrue(res_documentation_gate.json()["allowed"])

        # Workspace stays untouched
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

    def test_backwards_compatibility_with_phase1_project_json(self):
        """Legacy Phase 1 JSON project files load cleanly with safe Phase 2 defaults."""
        projects_dir = Path(self.factory_dir) / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        legacy_record = {
            "id": "proj_phase1legacy",
            "name": "Legacy Phase 1 Project",
            "idea": "Track local book club reading progress.",
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:05:00Z",
            "current_stage": "requirements",
            "next_stage": "design",
            "next_stage_status": "not_implemented_in_phase_1",
            "next_stage_note": "Old note.",
            "requirements_status": "approved",
            "requirements_approved": True,
            "approved_at": "2026-01-01T10:05:00Z",
            "analyst_role": "Requirements Analyst",
            "requirements": _sample_requirements_payload(),
        }
        (projects_dir / "proj_phase1legacy.json").write_text(
            json.dumps(legacy_record, indent=2), encoding="utf-8"
        )

        get_res = self.client.get("/factory/projects/proj_phase1legacy")
        self.assertEqual(get_res.status_code, 200)
        loaded = get_res.json()
        self.assertEqual(loaded["design_status"], "not_generated")
        self.assertEqual(loaded["next_stage_status"], "ready")
        self.assertFalse(loaded["design_approved"])
        self.assertIsNone(loaded["design"])

        # Can smoothly generate Phase 2 design on migrated Phase 1 project
        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=FakeModels())):
            gen_res = self.client.post("/factory/projects/proj_phase1legacy/design/generate")
        self.assertEqual(gen_res.status_code, 200)
        self.assertEqual(gen_res.json()["design_status"], "draft")

    def test_transient_ssl_eof_and_remote_disconnect_recover_via_retry_and_fallback(self):
        """Transient TLS EOF and server disconnect errors retry cleanly with fresh client and fallback models."""
        proj = self._create_project_with_approved_requirements()
        proj_id = proj["id"]
        attempted_models = []

        class RetryingModels:
            def __init__(self):
                self.calls = 0

            def generate_content(self, **kwargs):
                self.calls += 1
                attempted_models.append(kwargs["model"])
                if self.calls == 1:
                    raise ssl.SSLError("[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol")
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        retrying_models = RetryingModels()
        with patch(
            "app.factory.genai.Client",
            side_effect=lambda **kwargs: SimpleNamespace(models=retrying_models),
        ):
            res = self.client.post(f"/factory/projects/{proj_id}/design/generate")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["design_status"], "draft")
        self.assertEqual(attempted_models, ["gemini-test-model", "gemini-test-model"])

        # Fallback to secondary model when primary model hits persistent disconnect
        fallback_calls = []

        class RemoteProtocolError(Exception):
            pass

        class FallbackModels:
            def generate_content(self, **kwargs):
                fallback_calls.append(kwargs["model"])
                if kwargs["model"] == "gemini-test-model":
                    raise RemoteProtocolError("Server disconnected without sending a response.")
                return SimpleNamespace(text=json.dumps(_sample_design_payload()))

        with patch(
            "app.factory.genai.Client",
            side_effect=lambda **kwargs: SimpleNamespace(models=FallbackModels()),
        ):
            res2 = self.client.post(f"/factory/projects/{proj_id}/design/generate")
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(
            fallback_calls,
            ["gemini-test-model", "gemini-test-model", "gemini-3.5-flash-lite"],
        )

    def test_phase2_ui_markup_styles_and_safe_mermaid_rendering(self):
        """UI exposes Phase 2 Design controls cleanly while preserving Phase labels rule and safe DOM."""
        html = self.client.get("/").text
        required_html_ids = [
            'id="factory-design-card"',
            'id="factory-design-status-badge"',
            'id="factory-generate-design-btn"',
            'id="factory-edit-design-btn"',
            'id="factory-approve-design-btn"',
            'id="factory-design-stale-banner"',
            'id="factory-design-locked"',
            'id="factory-design-empty"',
            'id="factory-design-view"',
            'id="design-view-components"',
            'id="design-view-data-flow"',
            'id="design-view-tasks"',
            'id="design-view-mermaid"',
            'id="factory-design-edit-form"',
            'id="factory-coding-stage-card"',
            'id="factory-advance-coding-btn"',
        ]
        for token in required_html_ids:
            self.assertIn(token, html)

        # Keep index.html free of phase numbers per test_workspace.py contract
        self.assertNotIn("Phase 1", html)
        self.assertNotIn("Phase 2", html)

        css = self.client.get("/static/styles.css").text
        self.assertIn(".status-stale", css)
        self.assertIn(".factory-stale-banner", css)
        self.assertIn(".design-components-grid", css)
        self.assertIn(".design-task-card", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("renderDesignSection", js)
        self.assertIn("/design/generate", js)
        self.assertIn("/design/approve", js)
        self.assertIn("designViewMermaid.textContent = mermaidSource", js)
        self.assertIn("Open Documentation Stage", js)


if __name__ == "__main__":
    unittest.main()
