"""Automated tests for PyCraft Factory Phase 1: Factory Foundation & Requirements Analyst.

Verifies:
1. Project creation, listing, retrieval, and persistence across simulated restarts.
2. Isolation from the user code workspace and zero leakage of absolute paths or API keys.
3. Requirements Analyst generation using mocked Gemini responses (valid JSON, fenced JSON, parsed object).
4. Missing configuration safeguard: Gemini generation is never attempted when API key is missing/placeholder.
5. Invalid / malformed Gemini outputs and upstream errors handled safely without corrupting stored records.
6. Reviewing, editing, and explicitly approving requirements (and resetting approval on edits).
7. Strict stage gate blocking Design / later stages before approval, and marking Design not implemented in Phase 1.
8. UI HTML/CSS/JS integration and preservation of existing PyCraft chat and workspace rules.
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.factory import (
    FactoryConfigError,
    FactoryOutputError,
    FactoryProject,
    RequirementsDraft,
    approve_project_requirements,
    check_next_stage_access,
    create_project,
    get_project,
    list_projects,
)
from app.main import app


VALID_ANALYST_JSON = json.dumps({
    "problem_statement": "Solo learners need a simple way to track daily study goals and reflect on progress.",
    "intended_users": [
        "Students managing self-paced study plans",
        "Independent learners tracking daily habits",
    ],
    "functional_requirements": [
        "Allow users to create, edit, and mark daily study tasks complete.",
        "Show a daily completion summary and streak count.",
    ],
    "non_functional_requirements": [
        "Responsive browser UI usable on desktop and mobile screens.",
        "Persist tasks reliably between sessions (exact storage backend unconfirmed).",
    ],
    "assumptions": [
        "Assumes single-user local usage initially since multi-user accounts were not mentioned.",
        "Assumes web browser delivery unless a native mobile app is requested.",
    ],
    "open_questions": [
        "Should reminders or email notifications be included?",
        "Does the user need CSV or Markdown export for study logs?",
    ],
})


class FactoryPersistenceAndStageTests(unittest.TestCase):
    """Test project creation, validation, persistence, editing, approval, and stage gating."""

    def setUp(self):
        self.factory_dir = tempfile.mkdtemp(prefix="pycraft_factory_test_")
        self.workspace_dir = tempfile.mkdtemp(prefix="pycraft_ws_isolation_")
        self.env_patch = patch.dict(
            os.environ,
            {
                "PYCRAFT_FACTORY_DIR": self.factory_dir,
                "PYCRAFT_WORKSPACE": self.workspace_dir,
                "GEMINI_API_KEY": "fake-test-api-key-999",
            },
        )
        self.env_patch.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env_patch.stop()
        shutil.rmtree(self.factory_dir, ignore_errors=True)
        shutil.rmtree(self.workspace_dir, ignore_errors=True)

    def test_create_list_get_and_persist_across_restarts(self):
        """Projects persist on disk separately from workspace and reopen identically via fresh client."""
        create_res = self.client.post(
            "/factory/projects",
            json={
                "name": "Study Buddy",
                "idea": "A simple web app to track daily study goals and notes.",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        proj_id = created["id"]

        self.assertEqual(created["name"], "Study Buddy")
        self.assertEqual(created["current_stage"], "requirements")
        self.assertEqual(created["next_stage"], "design")
        self.assertEqual(created["next_stage_status"], "locked_until_requirements_approved")
        self.assertEqual(created["requirements_status"], "not_generated")
        self.assertFalse(created["requirements_approved"])
        self.assertIsNone(created["requirements"])

        # Ensure no files were created in workspace/
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])
        # Ensure JSON file exists under PYCRAFT_FACTORY_DIR/projects
        saved_file = Path(self.factory_dir) / "projects" / f"{proj_id}.json"
        self.assertTrue(saved_file.exists())

        # Simulate page refresh / application restart with a fresh TestClient
        fresh_client = TestClient(app)
        list_res = fresh_client.get("/factory/projects")
        self.assertEqual(list_res.status_code, 200)
        list_data = list_res.json()
        self.assertEqual(list_data["count"], 1)
        self.assertEqual(list_data["projects"][0]["id"], proj_id)
        self.assertEqual(list_data["projects"][0]["name"], "Study Buddy")

        get_res = fresh_client.get(f"/factory/projects/{proj_id}")
        self.assertEqual(get_res.status_code, 200)
        reopened = get_res.json()
        self.assertEqual(reopened["id"], proj_id)
        self.assertEqual(reopened["idea"], "A simple web app to track daily study goals and notes.")

    def test_invalid_project_input_and_no_path_leakage(self):
        """Empty fields, invalid project IDs, and missing IDs return safe errors with no machine paths."""
        # Empty name / idea
        res_empty = self.client.post("/factory/projects", json={"name": "   ", "idea": "Valid idea"})
        self.assertEqual(res_empty.status_code, 422)

        res_empty_idea = self.client.post("/factory/projects", json={"name": "Valid", "idea": "   "})
        self.assertEqual(res_empty_idea.status_code, 422)

        # Path traversal or malformed project ID rejected cleanly without leaking directory paths
        res_bad_id = self.client.get("/factory/projects/..bad_id!")
        self.assertEqual(res_bad_id.status_code, 400)
        self.assertNotIn(self.factory_dir, res_bad_id.text)

        res_slash_id = self.client.get("/factory/projects/..%2Fsecret")
        self.assertIn(res_slash_id.status_code, (400, 404))
        self.assertNotIn(self.factory_dir, res_slash_id.text)

        res_missing = self.client.get("/factory/projects/proj_doesnotexist123")
        self.assertEqual(res_missing.status_code, 404)
        self.assertNotIn(self.factory_dir, res_missing.text)

    def test_corrupted_project_json_handled_safely(self):
        """Corrupted stored JSON is skipped cleanly in list_projects and rejected safely on get_project."""
        projects_dir = Path(self.factory_dir) / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        (projects_dir / "proj_corrupted99.json").write_text("{not valid json", encoding="utf-8")

        # Create one valid project alongside corrupted file
        created = self.client.post(
            "/factory/projects",
            json={"name": "Healthy App", "idea": "A healthy app idea."},
        ).json()

        # Listing must not crash and must return valid project only
        list_res = self.client.get("/factory/projects")
        self.assertEqual(list_res.status_code, 200)
        ids = [p["id"] for p in list_res.json()["projects"]]
        self.assertEqual(ids, [created["id"]])

        # Fetching corrupted project directly returns safe 400 without machine path
        corrupt_res = self.client.get("/factory/projects/proj_corrupted99")
        self.assertEqual(corrupt_res.status_code, 400)
        self.assertNotIn(self.factory_dir, corrupt_res.text)

    @patch("app.factory.genai.Client")
    def test_generate_edit_approve_and_stage_gate_workflow(self, mock_client_cls):
        """Full Phase 1 flow: create -> generate -> edit -> approve -> stage gate."""
        mock_response = MagicMock()
        mock_response.parsed = None
        mock_response.text = VALID_ANALYST_JSON

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        # 1. Create project
        proj = self.client.post(
            "/factory/projects",
            json={"name": "Study Tracker", "idea": "Track daily study goals."},
        ).json()
        proj_id = proj["id"]

        # Stage gate BEFORE generation/approval must block Design (HTTP 409)
        gate_before = self.client.post(f"/factory/projects/{proj_id}/stages/design")
        self.assertEqual(gate_before.status_code, 409)
        self.assertIn("approved", gate_before.json()["detail"].lower())

        # Cannot approve before requirements exist (HTTP 400)
        approve_empty = self.client.post(f"/factory/projects/{proj_id}/requirements/approve")
        self.assertEqual(approve_empty.status_code, 400)

        # 2. Generate requirements via Requirements Analyst
        gen_res = self.client.post(f"/factory/projects/{proj_id}/requirements/generate")
        self.assertEqual(gen_res.status_code, 200)
        gen_data = gen_res.json()

        self.assertEqual(gen_data["requirements_status"], "draft")
        self.assertFalse(gen_data["requirements_approved"])
        self.assertIsNone(gen_data["approved_at"])
        req = gen_data["requirements"]
        self.assertEqual(
            req["problem_statement"],
            "Solo learners need a simple way to track daily study goals and reflect on progress.",
        )
        self.assertEqual(len(req["intended_users"]), 2)
        self.assertEqual(len(req["functional_requirements"]), 2)
        self.assertEqual(len(req["non_functional_requirements"]), 2)
        self.assertEqual(len(req["assumptions"]), 2)
        self.assertEqual(len(req["open_questions"]), 2)

        # Verify Gemini was called with Requirements Analyst prompt and project idea
        mock_client.models.generate_content.assert_called_once()
        call_kwargs = mock_client.models.generate_content.call_args.kwargs
        self.assertIn("Requirements Analyst", call_kwargs["config"].system_instruction)
        self.assertEqual(call_kwargs["config"].response_mime_type, "application/json")

        # Stage gate STILL blocks Design while requirements are only a draft (not approved yet)
        gate_draft = self.client.post(f"/factory/projects/{proj_id}/stages/design")
        self.assertEqual(gate_draft.status_code, 409)

        # 3. Edit requirements
        edited_payload = {
            "problem_statement": "Solo learners need a lightweight tool to plan and reflect on daily study goals.",
            "intended_users": ["University students", "Self-taught developers"],
            "functional_requirements": [
                "Create, edit, and complete daily study tasks.",
                "Export weekly study summary as Markdown.",
            ],
            "non_functional_requirements": ["Works cleanly offline or locally in browser."],
            "assumptions": ["Single local user profile."],
            "open_questions": [],
        }
        edit_res = self.client.put(
            f"/factory/projects/{proj_id}/requirements",
            json=edited_payload,
        )
        self.assertEqual(edit_res.status_code, 200)
        edited_data = edit_res.json()
        self.assertEqual(edited_data["requirements_status"], "draft")
        self.assertFalse(edited_data["requirements_approved"])
        self.assertEqual(edited_data["requirements"]["intended_users"], ["University students", "Self-taught developers"])
        self.assertEqual(edited_data["requirements"]["open_questions"], [])

        # 4. Reject approval if approved=False
        bad_approve = self.client.post(
            f"/factory/projects/{proj_id}/requirements/approve",
            json={"approved": False},
        )
        self.assertEqual(bad_approve.status_code, 400)

        # 5. Explicitly approve requirements
        approve_res = self.client.post(
            f"/factory/projects/{proj_id}/requirements/approve",
            json={"approved": True},
        )
        self.assertEqual(approve_res.status_code, 200)
        approved_data = approve_res.json()
        self.assertTrue(approved_data["requirements_approved"])
        self.assertEqual(approved_data["requirements_status"], "approved")
        self.assertIsNotNone(approved_data["approved_at"])

        # Reopen after approval and verify saved state
        reopened = self.client.get(f"/factory/projects/{proj_id}").json()
        self.assertTrue(reopened["requirements_approved"])
        self.assertEqual(reopened["requirements_status"], "approved")
        self.assertEqual(
            reopened["requirements"]["problem_statement"],
            edited_payload["problem_statement"],
        )

        # 6. After requirements approval, Design stage gate unlocks (200) while Coding remains blocked (409)
        gate_after = self.client.post(f"/factory/projects/{proj_id}/stages/design")
        self.assertEqual(gate_after.status_code, 200)
        self.assertTrue(gate_after.json()["allowed"])
        coding_before_design = self.client.post(f"/factory/projects/{proj_id}/stages/coding")
        self.assertEqual(coding_before_design.status_code, 409)

        # 7. Editing previously approved requirements resets approval to draft!
        re_edit = self.client.put(
            f"/factory/projects/{proj_id}/requirements",
            json={
                **edited_payload,
                "assumptions": ["Updated assumption requiring fresh approval."],
            },
        )
        self.assertEqual(re_edit.status_code, 200)
        self.assertFalse(re_edit.json()["requirements_approved"])
        self.assertEqual(re_edit.json()["requirements_status"], "draft")

        # Workspace directory must still be completely untouched
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])


class RequirementsAnalystSafetyAndErrorsTests(unittest.TestCase):
    """Verify config guards, malformed Gemini output handling, and secret redaction."""

    def setUp(self):
        self.factory_dir = tempfile.mkdtemp(prefix="pycraft_factory_err_")
        self.workspace_dir = tempfile.mkdtemp(prefix="pycraft_ws_err_")
        self.env_patch = patch.dict(
            os.environ,
            {
                "PYCRAFT_FACTORY_DIR": self.factory_dir,
                "PYCRAFT_WORKSPACE": self.workspace_dir,
                "GEMINI_API_KEY": "secret-key-abc-123",
            },
        )
        self.env_patch.start()
        self.client = TestClient(app)

        # Create a sample project to test against
        self.project_id = self.client.post(
            "/factory/projects",
            json={"name": "Habit App", "idea": "Track daily habits in browser."},
        ).json()["id"]

    def tearDown(self):
        self.env_patch.stop()
        shutil.rmtree(self.factory_dir, ignore_errors=True)
        shutil.rmtree(self.workspace_dir, ignore_errors=True)

    @patch("app.factory.genai.Client")
    def test_missing_api_key_does_not_call_gemini(self, mock_client_cls):
        """When GEMINI_API_KEY is missing/empty or placeholder, Gemini must NEVER be called."""
        for bad_key in ["", "   ", "your_gemini_api_key_here", "your_actual_gemini_api_key_here"]:
            with patch.dict(os.environ, {"GEMINI_API_KEY": bad_key}):
                res = self.client.post(f"/factory/projects/{self.project_id}/requirements/generate")
                self.assertEqual(res.status_code, 500)
                self.assertIn("GEMINI_API_KEY", res.json()["detail"])

        mock_client_cls.assert_not_called()

    @patch("app.factory.genai.Client")
    def test_markdown_fenced_json_is_accepted_cleanly(self, mock_client_cls):
        """Analyst output wrapped in ```json fences parses cleanly when valid."""
        mock_response = MagicMock()
        mock_response.parsed = None
        mock_response.text = f"```json\n{VALID_ANALYST_JSON}\n```"

        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response
        mock_client_cls.return_value = mock_client

        res = self.client.post(f"/factory/projects/{self.project_id}/requirements/generate")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["requirements_status"], "draft")

    @patch("app.factory.genai.Client")
    def test_malformed_and_invalid_model_outputs_rejected_safely(self, mock_client_cls):
        """Empty, non-JSON, missing fields, or wrong types must return 502 and not overwrite stored project."""
        bad_outputs = [
            "",  # empty
            "Sure! Here are some ideas for your app in plain prose without JSON.",  # non-JSON
            "[]",  # JSON array instead of object
            json.dumps({"problem_statement": "Only problem statement"}),  # missing required keys
            json.dumps({
                "problem_statement": "Valid problem",
                "intended_users": [],  # empty required list
                "functional_requirements": ["Do X"],
                "non_functional_requirements": [],
                "assumptions": [],
                "open_questions": [],
            }),
            json.dumps({
                "problem_statement": "Valid problem",
                "intended_users": "Should be a list not a string",  # wrong type
                "functional_requirements": ["Do X"],
                "non_functional_requirements": [],
                "assumptions": [],
                "open_questions": [],
            }),
        ]

        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        for raw_text in bad_outputs:
            mock_resp = MagicMock()
            mock_resp.parsed = None
            mock_resp.text = raw_text
            mock_client.models.generate_content.return_value = mock_resp

            res = self.client.post(f"/factory/projects/{self.project_id}/requirements/generate")
            self.assertEqual(res.status_code, 502)
            # Project must remain cleanly untouched
            proj = self.client.get(f"/factory/projects/{self.project_id}").json()
            self.assertEqual(proj["requirements_status"], "not_generated")
            self.assertIsNone(proj["requirements"])

    @patch("app.factory.genai.Client")
    def test_upstream_error_redacts_api_key(self, mock_client_cls):
        """Upstream SDK failures never expose API keys or stack traces."""
        from google.genai import errors

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = errors.APIError(
            code=401,
            response_json={"error": {"message": "401 INVALID_ARGUMENT for key secret-key-abc-123"}},
        )
        mock_client_cls.return_value = mock_client

        res = self.client.post(f"/factory/projects/{self.project_id}/requirements/generate")
        self.assertEqual(res.status_code, 401)
        self.assertNotIn("secret-key-abc-123", res.text)
        self.assertIn("GEMINI_API_KEY", res.json()["detail"])


class FactoryInterfaceAndPreservationTests(unittest.TestCase):
    """Verify UI HTML/CSS/JS contains Factory controls while preserving PyCraft UI rules."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_factory_ui_elements_present_and_chat_preserved(self):
        """Verify Factory entry points, forms, editors, and clean branding rules."""
        html = self.client.get("/").text

        # Factory navigation entry points & sections
        self.assertIn('id="header-factory-btn"', html)
        self.assertIn('id="sidebar-factory-btn"', html)
        self.assertIn('id="factory-view"', html)
        self.assertIn('id="factory-project-list"', html)
        self.assertIn('id="factory-create-form"', html)
        self.assertIn('id="factory-generate-btn"', html)
        self.assertIn('id="factory-approve-btn"', html)
        self.assertIn('id="factory-req-view"', html)
        self.assertIn('id="factory-req-edit-form"', html)
        self.assertIn('id="factory-advance-design-btn"', html)

        # Preserve existing test_workspace rule (no 'Phase 1' badge clutter in index.html)
        self.assertNotIn("Phase 1", html)
        self.assertNotIn("powered by", html.lower())

        # CSS & JS served cleanly
        css = self.client.get("/static/styles.css").text
        self.assertIn(".factory-view[hidden]", css)
        self.assertIn(".factory-body", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("showFactoryView", js)
        self.assertIn("/factory/projects", js)
        self.assertIn("Not implemented in Phase 3", js)


if __name__ == "__main__":
    unittest.main()
