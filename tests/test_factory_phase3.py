import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.factory import MAX_CODING_PROPOSAL_FILES, MAX_PROPOSAL_FILE_BYTES, MAX_PROPOSAL_TOTAL_BYTES
from app.main import app


def _sample_requirements_payload():
    return {
        "problem_statement": "Users need a local CLI/web task tracker to manage study goals cleanly.",
        "intended_users": ["Students"],
        "functional_requirements": [
            "Create and list tasks stored in a local module",
            "Mark tasks as completed",
        ],
        "non_functional_requirements": [
            "All files remain clean UTF-8 text under workspace containment",
        ],
        "assumptions": ["Runs locally without external databases"],
        "open_questions": ["None"],
    }


def _sample_design_payload():
    return {
        "design_summary": "Simple modular Python app separating task storage and helper API.",
        "components": [
            {
                "name": "Task Store",
                "responsibility": "Manage task creation and listing in workspace.",
            },
            {
                "name": "Task Formatter",
                "responsibility": "Format task items for clean display.",
            },
        ],
        "data_flow": [
            "Caller adds a task into Task Store.",
            "Task Formatter prepares output for callers.",
        ],
        "implementation_tasks": [
            {
                "id": "TASK-1",
                "description": "Implement task storage module in src/task_store.py.",
                "acceptance_criteria": [
                    "TaskStore can add and list tasks cleanly.",
                ],
                "dependencies": [],
            },
            {
                "id": "TASK-2",
                "description": "Add formatting helper in src/formatter.py.",
                "acceptance_criteria": [
                    "format_tasks outputs readable text lines.",
                ],
                "dependencies": ["TASK-1"],
            },
        ],
        "risks": ["Duplicate IDs if caller bypasses TaskStore."],
        "assumptions": ["Single-user local execution."],
        "decisions_requiring_review": ["Confirm module directory naming under src/."],
        "mermaid_diagram": "flowchart TD\n  Store[Task Store] --> Fmt[Task Formatter]",
    }


def _sample_coding_proposal_payload(
    path="src/task_store.py",
    change_type="create",
    content="class TaskStore:\n    def __init__(self):\n        self.tasks = []\n",
):
    return {
        "approach_summary": "Create a focused, clean TaskStore class for TASK-1.",
        "files": [
            {
                "path": path,
                "change_type": change_type,
                "content": content,
                "reason": "Implement TaskStore required by TASK-1.",
            }
        ],
        "notes": ["Review TaskStore API before starting TASK-2."],
    }


class TestFactoryPhase3CodingAgent(unittest.TestCase):
    """Automated test suite for Factory Phase 3: Task-based Coding Agent & Proposal Workflow."""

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
                "GEMINI_API_KEY": "test_fake_secret_key_for_coding_tests",
                "GEMINI_MODEL": "gemini-test-coding-model",
            },
        )
        self.env_patcher.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env_patcher.stop()
        self.temp_workspace_dir.cleanup()
        self.temp_factory_dir.cleanup()

    def _create_project(self, name="Study Tracker", idea="Local study tracker tool."):
        res = self.client.post("/factory/projects", json={"name": name, "idea": idea})
        self.assertEqual(res.status_code, 201)
        return res.json()

    def _create_approved_project(self, approve_design=True):
        proj = self._create_project()
        proj_id = proj["id"]
        self.assertEqual(
            self.client.put(
                f"/factory/projects/{proj_id}/requirements",
                json=_sample_requirements_payload(),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{proj_id}/requirements/approve",
                json={"approved": True},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.put(
                f"/factory/projects/{proj_id}/design",
                json=_sample_design_payload(),
            ).status_code,
            200,
        )
        if approve_design:
            self.assertEqual(
                self.client.post(
                    f"/factory/projects/{proj_id}/design/approve",
                    json={"approved": True},
                ).status_code,
                200,
            )
        return self.client.get(f"/factory/projects/{proj_id}").json()

    def _mock_proposal_client(self, payload_dict=None):
        payload = payload_dict if payload_dict is not None else _sample_coding_proposal_payload()

        class FakeModels:
            def generate_content(self, **kwargs):
                return SimpleNamespace(text=json.dumps(payload))

        return SimpleNamespace(models=FakeModels())

    def test_coding_blocked_until_requirements_and_design_approved(self):
        """Coding stage & proposal generation are blocked (409) until both requirements and design are approved."""
        proj = self._create_project()
        proj_id = proj["id"]

        with patch("app.factory.genai.Client") as mock_client:
            # 1. No requirements or design -> 409
            r1 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
            self.assertEqual(r1.status_code, 409)

            # 2. Draft requirements only -> 409
            self.client.put(f"/factory/projects/{proj_id}/requirements", json=_sample_requirements_payload())
            r2 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
            self.assertEqual(r2.status_code, 409)

            # 3. Approved requirements, unapproved draft design -> 409
            self.client.post(f"/factory/projects/{proj_id}/requirements/approve", json={"approved": True})
            self.client.put(f"/factory/projects/{proj_id}/design", json=_sample_design_payload())
            r3 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
            self.assertEqual(r3.status_code, 409)

            # 4. Approve design then edit requirements (design becomes stale) -> 409
            self.client.post(f"/factory/projects/{proj_id}/design/approve", json={"approved": True})
            self.client.put(
                f"/factory/projects/{proj_id}/requirements",
                json={**_sample_requirements_payload(), "problem_statement": "Changed scope"},
            )
            r4 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
            self.assertEqual(r4.status_code, 409)

            mock_client.assert_not_called()

        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

    def test_only_task_from_approved_design_can_be_selected(self):
        """Coding proposal rejects task IDs not in the approved design without invoking Gemini."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        with patch("app.factory.genai.Client") as mock_client:
            bad_task = self.client.post(
                f"/factory/projects/{proj_id}/coding/propose",
                json={"task_id": "TASK-999"},
            )
            self.assertEqual(bad_task.status_code, 400)
            self.assertIn("not part of the currently approved design", bad_task.json()["detail"])
            mock_client.assert_not_called()

    def test_coding_agent_context_safe_workspace_reads_and_proposal_persistence(self):
        """Coding Agent receives approved context + safely read workspace files and saves pending proposal outside workspace."""
        # Populate safe readable files AND excluded/sensitive/binary/oversized files
        ws = Path(self.workspace_dir)
        (ws / "src").mkdir(parents=True, exist_ok=True)
        (ws / "src" / "models.py").write_text("# Safe existing module\nclass Item:\n    pass\n", encoding="utf-8")
        (ws / "notes.txt").write_text("Project note about task_store\n", encoding="utf-8")
        (ws / ".env").write_text("SECRET_SHOULD_NOT_BE_READ=supersecret123\n", encoding="utf-8")
        (ws / "credentials.json").write_text('{"token": "topsecret"}\n', encoding="utf-8")
        (ws / ".git").mkdir(exist_ok=True)
        (ws / ".git" / "config").write_text("git-internal-config\n", encoding="utf-8")
        (ws / "binary.dat").write_bytes(b"\x00\x01\x02BINARY")
        (ws / "huge.txt").write_text("A" * (MAX_PROPOSAL_FILE_BYTES + 2048), encoding="utf-8")

        proj = self._create_approved_project()
        proj_id = proj["id"]
        captured_calls = []

        class CapturingModels:
            def generate_content(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(text=json.dumps(_sample_coding_proposal_payload()))

        with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=CapturingModels())):
            res = self.client.post(
                f"/factory/projects/{proj_id}/coding/propose",
                json={"task_id": "TASK-1"},
            )

        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Verify Gemini call context and instructions
        self.assertEqual(len(captured_calls), 1)
        call_kwargs = captured_calls[0]
        self.assertEqual(call_kwargs["model"], "gemini-test-coding-model")
        sys_inst = call_kwargs["config"].system_instruction
        self.assertIn("Coding Agent", sys_inst)
        prompt_sent = call_kwargs["contents"][0].parts[0].text
        self.assertIn(_sample_requirements_payload()["problem_statement"], prompt_sent)
        self.assertIn(_sample_design_payload()["design_summary"], prompt_sent)
        self.assertIn("TASK-1", prompt_sent)
        self.assertIn("TaskStore can add and list tasks cleanly.", prompt_sent)
        self.assertIn("src/models.py", prompt_sent)
        self.assertIn("# Safe existing module", prompt_sent)
        self.assertIn("notes.txt", prompt_sent)
        self.assertNotIn("SECRET_SHOULD_NOT_BE_READ", prompt_sent)
        self.assertNotIn("topsecret", prompt_sent)
        self.assertNotIn("git-internal-config", prompt_sent)

        # Proposal stored without writing src/task_store.py to workspace/
        self.assertFalse((ws / "src" / "task_store.py").exists())
        pending = data["pending_coding_proposal"]
        self.assertIsNotNone(pending)
        self.assertEqual(pending["task_id"], "TASK-1")
        self.assertTrue(pending["task_title"])
        self.assertEqual(pending["status"], "pending_review")
        self.assertIn("src/models.py", pending["context_files_read"])
        self.assertEqual(pending["files"][0]["path"], "src/task_store.py")
        self.assertEqual(pending["files"][0]["change_type"], "create")
        self.assertEqual(data["coding_task_states"]["TASK-1"]["status"], "proposal_ready")

        # Verify persistence across fresh TestClient restart
        reopened = TestClient(app).get(f"/factory/projects/{proj_id}").json()
        self.assertEqual(reopened["pending_coding_proposal"]["proposal_id"], pending["proposal_id"])
        self.assertEqual(reopened["coding_task_states"]["TASK-1"]["status"], "proposal_ready")

    def test_cancel_proposal_leaves_workspace_untouched(self):
        """Cancelling a pending proposal clears it and leaves all workspace files unmodified."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client()):
            propose_res = self.client.post(
                f"/factory/projects/{proj_id}/coding/propose",
                json={"task_id": "TASK-1"},
            )
        self.assertEqual(propose_res.status_code, 200)
        prop_id = propose_res.json()["pending_coding_proposal"]["proposal_id"]

        cancel_res = self.client.post(
            f"/factory/projects/{proj_id}/coding/cancel",
            json={"proposal_id": prop_id},
        )
        self.assertEqual(cancel_res.status_code, 200)
        cancel_data = cancel_res.json()
        self.assertIsNone(cancel_data["pending_coding_proposal"])
        self.assertEqual(cancel_data["coding_task_states"]["TASK-1"]["status"], "cancelled")
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

        # Trying to apply cancelled proposal fails cleanly
        apply_after_cancel = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_id, "approved": True},
        )
        self.assertEqual(apply_after_cancel.status_code, 400)

    def test_approval_applies_only_exact_displayed_proposal_and_persists(self):
        """Applying requires exact proposal_id and writes only the displayed proposal's files."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        prop_a_payload = _sample_coding_proposal_payload(
            path="old_a.py",
            change_type="create",
            content="# Proposal A content\n",
        )
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(prop_a_payload)):
            res_a = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
        prop_a_id = res_a.json()["pending_coding_proposal"]["proposal_id"]

        prop_b_payload = _sample_coding_proposal_payload(
            path="src/task_store.py",
            change_type="create",
            content="# Proposal B approved content\nVALUE = 42\n",
        )
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(prop_b_payload)):
            res_b = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
        prop_b_id = res_b.json()["pending_coding_proposal"]["proposal_id"]

        # Applying stale Proposal A ID is rejected (409) and touches nothing
        stale_apply = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_a_id, "approved": True},
        )
        self.assertEqual(stale_apply.status_code, 409)
        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

        # Unconfirmed approved=false is rejected (400)
        unapproved = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_b_id, "approved": False},
        )
        self.assertEqual(unapproved.status_code, 400)

        # Approving exact Proposal B writes ONLY Proposal B's file
        apply_res = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_b_id, "approved": True},
        )
        self.assertEqual(apply_res.status_code, 200)
        apply_data = apply_res.json()
        self.assertEqual(apply_data["status"], "applied")
        self.assertEqual(len(apply_data["applied_files"]), 1)
        self.assertEqual(apply_data["applied_files"][0]["path"], "src/task_store.py")
        self.assertEqual(apply_data["applied_files"][0]["operation"], "created")

        ws = Path(self.workspace_dir)
        self.assertFalse((ws / "old_a.py").exists())
        self.assertTrue((ws / "src" / "task_store.py").exists())
        self.assertEqual((ws / "src" / "task_store.py").read_text(encoding="utf-8"), "# Proposal B approved content\nVALUE = 42\n")

        # Verify persisted task completion & files changed survive restart
        reopened = TestClient(app).get(f"/factory/projects/{proj_id}").json()
        self.assertIsNone(reopened["pending_coding_proposal"])
        self.assertEqual(reopened["coding_task_states"]["TASK-1"]["status"], "applied")
        self.assertEqual(reopened["coding_task_states"]["TASK-1"]["files_changed"], ["src/task_store.py"])

    def test_existing_file_overwrite_confirmation_is_enforced(self):
        """Factory approval never silently overwrites existing workspace files without explicit overwrite confirmation."""
        ws = Path(self.workspace_dir)
        (ws / "src").mkdir(parents=True, exist_ok=True)
        existing_file = ws / "src" / "app.py"
        existing_file.write_text("# Original untouched content\n", encoding="utf-8")

        proj = self._create_approved_project()
        proj_id = proj["id"]

        multi_payload = {
            "approach_summary": "Update existing app.py and create helper.py.",
            "files": [
                {
                    "path": "src/helper.py",
                    "change_type": "create",
                    "content": "def help_fn():\n    return True\n",
                    "reason": "New helper file.",
                },
                {
                    "path": "src/app.py",
                    "change_type": "update",
                    "content": "# Replaced after confirmation\n",
                    "reason": "Integrate helper.",
                },
            ],
            "notes": [],
        }

        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(multi_payload)):
            prop_res = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"})
        prop_id = prop_res.json()["pending_coding_proposal"]["proposal_id"]

        # First attempt without confirmed_overwrite_paths -> 409 Conflict! Neither file touched!
        conflict_res = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_id, "approved": True, "confirmed_overwrite_paths": []},
        )
        self.assertEqual(conflict_res.status_code, 409)
        conflict_data = conflict_res.json()
        self.assertEqual(conflict_data["conflict_type"], "overwrite_confirmation_required")
        self.assertEqual(conflict_data["existing_files"], ["src/app.py"])
        self.assertEqual(existing_file.read_text(encoding="utf-8"), "# Original untouched content\n")
        self.assertFalse((ws / "src" / "helper.py").exists())

        # Second attempt WITH explicit confirmation for src/app.py succeeds cleanly
        confirmed_res = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={
                "proposal_id": prop_id,
                "approved": True,
                "confirmed_overwrite_paths": ["src/app.py"],
            },
        )
        self.assertEqual(confirmed_res.status_code, 200)
        self.assertEqual(existing_file.read_text(encoding="utf-8"), "# Replaced after confirmation\n")
        self.assertEqual((ws / "src" / "helper.py").read_text(encoding="utf-8"), "def help_fn():\n    return True\n")

    def test_invalid_paths_oversized_files_and_malformed_proposals_rejected(self):
        """Malformed outputs, path traversal, excluded files, and size/count limits are safely rejected."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        bad_responses = [
            "",
            "not json",
            json.dumps({"approach_summary": "No files", "files": [], "notes": []}),
            json.dumps(_sample_coding_proposal_payload(path="../outside.py")),
            json.dumps(_sample_coding_proposal_payload(path="/etc/passwd")),
            json.dumps(_sample_coding_proposal_payload(path="C:\\Windows\\system32\\bad.py")),
            json.dumps(_sample_coding_proposal_payload(path=".env")),
            json.dumps(_sample_coding_proposal_payload(path=".git/config")),
            json.dumps(_sample_coding_proposal_payload(path="api_key_secret.txt")),
            json.dumps(_sample_coding_proposal_payload(path="image.png")),
            json.dumps(_sample_coding_proposal_payload(content="hello\x00binary")),
            json.dumps(_sample_coding_proposal_payload(content="   ")),
            json.dumps(_sample_coding_proposal_payload(content="X" * (MAX_PROPOSAL_FILE_BYTES + 10))),
            # Too many files (> MAX_CODING_PROPOSAL_FILES)
            json.dumps(
                {
                    "approach_summary": "Too many files",
                    "files": [
                        {
                            "path": f"file_{i}.py",
                            "change_type": "create",
                            "content": f"# {i}\n",
                            "reason": "Exceeds limit",
                        }
                        for i in range(MAX_CODING_PROPOSAL_FILES + 1)
                    ],
                    "notes": [],
                }
            ),
            # Cumulative size > MAX_PROPOSAL_TOTAL_BYTES across 4 files of 80 KB each (= 320 KB > 256 KB)
            json.dumps(
                {
                    "approach_summary": "Too much cumulative content",
                    "files": [
                        {
                            "path": f"big_{i}.py",
                            "change_type": "create",
                            "content": "Y" * (80 * 1024),
                            "reason": "Exceeds cumulative size",
                        }
                        for i in range(4)
                    ],
                    "notes": [],
                }
            ),
            # Duplicate file paths in one proposal
            json.dumps(
                {
                    "approach_summary": "Duplicate files",
                    "files": [
                        {"path": "dup.py", "change_type": "create", "content": "a=1\n", "reason": "1"},
                        {"path": "./dup.py", "change_type": "create", "content": "a=2\n", "reason": "2"},
                    ],
                    "notes": [],
                }
            ),
        ]

        for bad_raw in bad_responses:
            class BadModels:
                def generate_content(self, **kwargs):
                    return SimpleNamespace(text=bad_raw)

            with patch("app.factory.genai.Client", return_value=SimpleNamespace(models=BadModels())):
                res = self.client.post(
                    f"/factory/projects/{proj_id}/coding/propose",
                    json={"task_id": "TASK-1"},
                )
            self.assertEqual(res.status_code, 502)
            persisted = self.client.get(f"/factory/projects/{proj_id}").json()
            self.assertIsNone(persisted["pending_coding_proposal"])

        self.assertEqual(list(Path(self.workspace_dir).iterdir()), [])

    def test_partial_apply_failure_reports_accurately_and_does_not_mark_complete(self):
        """If applying multi-file proposal partially fails, task is marked partial_failure, never complete."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        # Pre-create a directory at 'src/conflict_dir' to trigger IsADirectoryError on the 2nd file at apply time
        ws = Path(self.workspace_dir)
        (ws / "src" / "conflict_dir").mkdir(parents=True, exist_ok=True)

        # Generate valid proposal on file1 first, then simulate conflict/tampered second file that cannot write cleanly
        three_file_payload = {
            "approach_summary": "Write first file, fail on second, skip third.",
            "files": [
                {
                    "path": "src/first_ok.py",
                    "change_type": "create",
                    "content": "OK = True\n",
                    "reason": "First file.",
                },
                {
                    "path": "src/conflict_dir",
                    "change_type": "create",
                    "content": "Cannot overwrite dir\n",
                    "reason": "Collides with existing directory.",
                },
                {
                    "path": "src/third_skipped.py",
                    "change_type": "create",
                    "content": "SKIPPED = True\n",
                    "reason": "Should be skipped.",
                },
            ],
            "notes": [],
        }

        # Directly inject proposal record if pre-validation rejects existing directory on propose:
        # First verify propose rejects existing directory safely with 502!
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(three_file_payload)):
            rejected_propose = self.client.post(
                f"/factory/projects/{proj_id}/coding/propose",
                json={"task_id": "TASK-1"},
            )
        self.assertEqual(rejected_propose.status_code, 502)

        # Now generate a clean 3-file proposal before 'src/second_target.py' becomes a directory on disk
        clean_payload = {
            "approach_summary": "Write three clean files.",
            "files": [
                {"path": "src/first_ok.py", "change_type": "create", "content": "OK = True\n", "reason": "1"},
                {"path": "src/second_target.py", "change_type": "create", "content": "FAIL = True\n", "reason": "2"},
                {"path": "src/third_skipped.py", "change_type": "create", "content": "SKIP = True\n", "reason": "3"},
            ],
            "notes": [],
        }
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(clean_payload)):
            ok_propose = self.client.post(
                f"/factory/projects/{proj_id}/coding/propose",
                json={"task_id": "TASK-1"},
            )
        self.assertEqual(ok_propose.status_code, 200)
        prop_id = ok_propose.json()["pending_coding_proposal"]["proposal_id"]

        # Create directory collision at src/second_target.py between propose and apply!
        (ws / "src" / "second_target.py").mkdir(parents=True, exist_ok=True)

        partial_res = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop_id, "approved": True},
        )
        self.assertEqual(partial_res.status_code, 400)
        body = partial_res.json()
        self.assertEqual(body["status"], "partial_failure")
        self.assertEqual([f["path"] for f in body["applied_files"]], ["src/first_ok.py"])
        self.assertEqual([f["path"] for f in body["failed_files"]], ["src/second_target.py"])
        self.assertEqual(body["skipped_files"], ["src/third_skipped.py"])

        # Task MUST NOT be marked applied/complete; persisted state is partial_failure
        reopened = TestClient(app).get(f"/factory/projects/{proj_id}").json()
        self.assertEqual(reopened["coding_task_states"]["TASK-1"]["status"], "partial_failure")
        self.assertNotEqual(reopened["coding_task_states"]["TASK-1"]["status"], "applied")
        self.assertEqual(reopened["pending_coding_proposal"]["status"], "partial_failure")
        self.assertFalse((ws / "src" / "third_skipped.py").exists())
        self.assertTrue((ws / "src" / "first_ok.py").exists())

    def test_stale_invalidation_when_design_or_requirements_change(self):
        """Editing requirements or design marks coding tasks/proposals stale and prevents applying old proposals."""
        proj = self._create_approved_project()
        proj_id = proj["id"]

        # Apply TASK-1
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client()):
            p1 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-1"}).json()
        prop1_id = p1["pending_coding_proposal"]["proposal_id"]
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{proj_id}/coding/apply",
                json={"proposal_id": prop1_id, "approved": True},
            ).status_code,
            200,
        )

        # Prepare pending proposal for TASK-2
        p2_payload = _sample_coding_proposal_payload(path="src/formatter.py", content="def fmt(x):\n    return str(x)\n")
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(p2_payload)):
            p2 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-2"}).json()
        prop2_id = p2["pending_coding_proposal"]["proposal_id"]

        # Edit design -> TASK-1 and TASK-2 states and pending proposal become stale!
        updated_design = {
            **_sample_design_payload(),
            "design_summary": "Refactored architecture after review.",
        }
        edit_design_res = self.client.put(f"/factory/projects/{proj_id}/design", json=updated_design)
        self.assertEqual(edit_design_res.status_code, 200)
        stale_data = edit_design_res.json()
        self.assertEqual(stale_data["coding_status"], "stale")
        self.assertEqual(stale_data["coding_task_states"]["TASK-1"]["status"], "stale")
        self.assertEqual(stale_data["coding_task_states"]["TASK-2"]["status"], "stale")
        self.assertTrue(stale_data["pending_coding_proposal"]["stale"])
        self.assertEqual(stale_data["pending_coding_proposal"]["status"], "stale")

        # Even after re-approving design, old pending proposal MUST remain un-apply-able (409)
        self.client.post(f"/factory/projects/{proj_id}/design/approve", json={"approved": True})
        stale_apply = self.client.post(
            f"/factory/projects/{proj_id}/coding/apply",
            json={"proposal_id": prop2_id, "approved": True},
        )
        self.assertEqual(stale_apply.status_code, 409)
        self.assertFalse((Path(self.workspace_dir) / "src" / "formatter.py").exists())

        # Regenerating proposal against new approved design clears stale for TASK-2 and allows apply
        with patch("app.factory.genai.Client", return_value=self._mock_proposal_client(p2_payload)):
            fresh_p2 = self.client.post(f"/factory/projects/{proj_id}/coding/propose", json={"task_id": "TASK-2"}).json()
        fresh_prop2_id = fresh_p2["pending_coding_proposal"]["proposal_id"]
        self.assertFalse(fresh_p2["pending_coding_proposal"]["stale"])
        self.assertEqual(
            self.client.post(
                f"/factory/projects/{proj_id}/coding/apply",
                json={"proposal_id": fresh_prop2_id, "approved": True},
            ).status_code,
            200,
        )
        self.assertTrue((Path(self.workspace_dir) / "src" / "formatter.py").exists())

    def test_backwards_compatibility_stage_gates_and_ui_contracts(self):
        """Phase 1/2 records load safely, Testing stage remains 501, and UI keeps safe textContent rendering."""
        # Phase 2 JSON without Phase 3 keys loads cleanly
        projects_dir = Path(self.factory_dir) / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        phase2_record = {
            "id": "proj_phase2legacy",
            "name": "Phase 2 Project",
            "idea": "Simple tool.",
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:10:00Z",
            "current_stage": "design",
            "next_stage": "coding",
            "next_stage_status": "not_implemented_in_phase_2",
            "next_stage_note": "Old note.",
            "requirements_status": "approved",
            "requirements_approved": True,
            "approved_at": "2026-01-01T10:05:00Z",
            "analyst_role": "Requirements Analyst",
            "requirements": _sample_requirements_payload(),
            "design_status": "approved",
            "design_approved": True,
            "design_approved_at": "2026-01-01T10:10:00Z",
            "design_role": "Design Agent",
            "design": _sample_design_payload(),
        }
        (projects_dir / "proj_phase2legacy.json").write_text(json.dumps(phase2_record), encoding="utf-8")

        loaded = self.client.get("/factory/projects/proj_phase2legacy").json()
        self.assertEqual(loaded["coding_status"], "not_started")
        self.assertEqual(loaded["next_stage_status"], "ready")
        self.assertIsNone(loaded["pending_coding_proposal"])

        # Coding and Testing stage gates unlocked (200); Debugging blocked without failed run (409); Documentation unavailable in Phase 5 (501)
        self.assertEqual(self.client.post("/factory/projects/proj_phase2legacy/stages/coding").status_code, 200)
        self.assertEqual(self.client.post("/factory/projects/proj_phase2legacy/stages/testing").status_code, 200)
        self.assertEqual(self.client.post("/factory/projects/proj_phase2legacy/stages/debugging").status_code, 409)
        doc_gate = self.client.post("/factory/projects/proj_phase2legacy/stages/documentation")
        self.assertEqual(doc_gate.status_code, 501)
        self.assertIn("not implemented in Phase 5", doc_gate.json()["detail"])

        # UI markup, CSS, JS contracts & Phase label rule
        html = self.client.get("/").text
        for html_id in [
            'id="factory-coding-card"',
            'id="factory-propose-coding-btn"',
            'id="factory-coding-task-list"',
            'id="factory-coding-proposal-panel"',
            'id="factory-cancel-proposal-btn"',
            'id="factory-apply-proposal-btn"',
            'id="factory-coding-apply-report"',
            'id="factory-coding-stale-banner"',
            'id="factory-testing-stage-card"',
        ]:
            self.assertIn(html_id, html)
        for forbidden in ("Phase 1", "Phase 2", "Phase 3", "Phase 4"):
            self.assertNotIn(forbidden, html)

        css = self.client.get("/static/styles.css").text
        self.assertIn(".coding-task-option", css)
        self.assertIn(".coding-proposal-panel", css)
        self.assertIn(".coding-file-card", css)
        self.assertIn(".status-partial-failure", css)

        js = self.client.get("/static/app.js").text
        self.assertIn("renderCodingSection", js)
        self.assertIn("executeApplyCodingProposal", js)
        self.assertIn("/coding/propose", js)
        self.assertIn("/coding/cancel", js)
        self.assertIn("/coding/apply", js)
        self.assertIn("codeEl.textContent = item.content", js)
        self.assertIn("overwrite_confirmation_required", js)
        self.assertIn("Documentation Stage (Not implemented in Phase 5)", js)


if __name__ == "__main__":
    unittest.main()
