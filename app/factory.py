"""Factory Foundation, Requirements Analyst, and Design Agent service for PyCraft (Phases 1 & 2).

Provides:
- Persistent project storage separate from the user's code workspace (atomic JSON files).
- Structured RequirementsDraft and DesignDraft validation and project stage state management.
- Requirements Analyst (Phase 1) and Design Agent (Phase 2) specialist roles backed by
  the configured Google Gemini model via `google-genai`.
- Strict stage gating and stale-design tracking preventing unapproved or outdated progression.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import ssl
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.workspace import (
    MAX_FILE_SIZE_BYTES,
    get_workspace_root,
    list_workspace_files,
    read_workspace_file,
    validate_and_resolve_path,
    write_workspace_file,
)

logger = logging.getLogger("pycraft.factory")

# Base directory resolution (matches app/workspace.py patterns)
_APP_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _APP_DIR.parent
_ENV_FILE = _PROJECT_ROOT / ".env"

if _ENV_FILE.exists():
    load_dotenv(dotenv_path=_ENV_FILE)
load_dotenv()

# Model defaults consistent with app/main.py
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]

# Placeholder API keys from .env.example / README that count as unconfigured
_PLACEHOLDER_KEYS = {
    "your_gemini_api_key_here",
    "your_actual_gemini_api_key_here",
    "changeme",
    "replace_me",
}

# Constraints
MAX_PROJECT_NAME_LEN = 120
MAX_IDEA_LEN = 10000
MAX_ITEM_LEN = 2000
MAX_LIST_ITEMS = 50
MAX_TASK_ID_LEN = 64
MAX_MERMAID_LEN = 10000
MAX_JSON_FILE_BYTES = 1024 * 1024  # 1 MB guard per project record
MAX_CODING_PROPOSAL_FILES = 8
MAX_PROPOSAL_FILE_BYTES = MAX_FILE_SIZE_BYTES  # 100 KB per file (matches workspace service)
MAX_PROPOSAL_TOTAL_BYTES = 256 * 1024  # 256 KB total proposed content across files in one proposal
MAX_CODING_CONTEXT_FILES = 10
MAX_CODING_CONTEXT_BYTES = 64 * 1024  # 64 KB total workspace file context for Coding Agent
MAX_CODING_HISTORY_ITEMS = 25
_PROJECT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$")

# Lock protecting concurrent reads/writes of project JSON files
_STORAGE_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------

class FactoryConfigError(Exception):
    """Raised when required Gemini configuration (e.g. API key) is missing or invalid."""


class FactoryUpstreamError(Exception):
    """Raised when Gemini API returns an upstream error (auth, rate limit, timeout, outage)."""
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class FactoryOutputError(Exception):
    """Raised when Gemini returns empty, non-JSON, or structurally unusable requirements output."""


class StageNotApprovedError(Exception):
    """Raised when attempting to advance past requirements before explicit user approval."""


class StageNotImplementedError(Exception):
    """Raised when a later planned stage (such as Coding in Phase 2) is requested."""


class DesignStaleError(Exception):
    """Raised when attempting to approve a design that is stale after requirements changes."""


class CodingProposalStaleError(Exception):
    """Raised when attempting to apply a stale, cancelled, or mismatched coding proposal."""


class OverwriteConfirmationRequiredError(Exception):
    """Raised when applying a coding proposal would overwrite existing workspace file(s) without confirmation."""

    def __init__(
        self,
        message: str,
        existing_files: List[str],
        project: Optional["FactoryProject"] = None,
    ):
        super().__init__(message)
        self.existing_files = existing_files
        self.project = project


class CodingApplyError(Exception):
    """Raised when applying a coding proposal partially fails or completely fails."""

    def __init__(
        self,
        message: str,
        status_code: int,
        apply_status: str,
        applied_files: List["AppliedFileResult"],
        failed_files: List["AppliedFileResult"],
        skipped_files: List[str],
        project: Optional["FactoryProject"] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.apply_status = apply_status
        self.applied_files = applied_files
        self.failed_files = failed_files
        self.skipped_files = skipped_files
        self.project = project


# ---------------------------------------------------------------------------
# Helpers & Configuration
# ---------------------------------------------------------------------------

def _utc_now_iso() -> str:
    """Return current UTC time in clean ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean_text_value(value: Any, field_name: str, max_len: int, allow_empty: bool = False) -> str:
    """Strictly validate that a value is a string without null bytes and within length bounds."""
    if not isinstance(value, str):
        raise ValueError(f"Field '{field_name}' must be a text string.")
    if "\x00" in value:
        raise ValueError(f"Field '{field_name}' contains invalid null byte characters.")
    cleaned = value.strip()
    if not allow_empty and not cleaned:
        raise ValueError(f"Field '{field_name}' cannot be empty.")
    if len(cleaned) > max_len:
        raise ValueError(f"Field '{field_name}' exceeds maximum length of {max_len} characters.")
    return cleaned


def _clean_string_list(value: Any, field_name: str) -> List[str]:
    """Strictly validate a list of non-empty strings (no silent coercion of non-list types)."""
    if not isinstance(value, list):
        raise ValueError(f"Field '{field_name}' must be a list of strings.")
    cleaned_items: List[str] = []
    for idx, item in enumerate(value):
        if not isinstance(item, str):
            raise ValueError(f"Item {idx + 1} in '{field_name}' must be a text string.")
        if "\x00" in item:
            raise ValueError(f"Item {idx + 1} in '{field_name}' contains invalid null bytes.")
        text = item.strip()
        if not text:
            continue
        if len(text) > MAX_ITEM_LEN:
            raise ValueError(
                f"Item in '{field_name}' exceeds maximum length of {MAX_ITEM_LEN} characters."
            )
        cleaned_items.append(text)
    if len(cleaned_items) > MAX_LIST_ITEMS:
        raise ValueError(f"Field '{field_name}' cannot exceed {MAX_LIST_ITEMS} items.")
    return cleaned_items


def get_gemini_config() -> tuple[str, List[str]]:
    """
    Validate and return (api_key, models_to_try) from environment configuration.
    Raises FactoryConfigError before any Gemini client/call is made if unconfigured.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key.lower() in _PLACEHOLDER_KEYS:
        raise FactoryConfigError(
            "The Gemini API key is not configured. Please set GEMINI_API_KEY in your .env file or environment."
        )

    configured_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
    if configured_model:
        models_to_try = [configured_model] + [m for m in FALLBACK_MODELS if m != configured_model]
    else:
        models_to_try = list(FALLBACK_MODELS)

    return api_key, models_to_try


def redact_secret(text: str, secret: str) -> str:
    """Scrub API key occurrences from any error message or log string."""
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


# ---------------------------------------------------------------------------
# Pydantic Data Models
# ---------------------------------------------------------------------------

class RequirementsDraft(BaseModel):
    """Structured software requirements generated or edited for a Factory project."""

    problem_statement: str = Field(..., description="Concise summary of the problem and project goal.")
    intended_users: List[str] = Field(..., description="Target user roles or audiences.")
    functional_requirements: List[str] = Field(..., description="Core features and behaviors the software must provide.")
    non_functional_requirements: List[str] = Field(..., description="Quality, security, usability, and operational needs.")
    assumptions: List[str] = Field(..., description="Assumptions identified due to unprovided details.")
    open_questions: List[str] = Field(..., description="Questions needing user clarification before Design.")

    @field_validator("problem_statement", mode="before")
    @classmethod
    def _validate_problem_statement(cls, v: Any) -> str:
        return _clean_text_value(v, "problem_statement", MAX_IDEA_LEN, allow_empty=False)

    @field_validator(
        "intended_users",
        "functional_requirements",
        "non_functional_requirements",
        "assumptions",
        "open_questions",
        mode="before",
    )
    @classmethod
    def _validate_string_lists(cls, v: Any, info: Any) -> List[str]:
        return _clean_string_list(v, info.field_name)


def validate_analyst_draft_completeness(draft: RequirementsDraft) -> None:
    """Verify AI-generated draft includes essential minimum content."""
    if not draft.problem_statement.strip():
        raise FactoryOutputError("Generated draft is missing a problem statement.")
    if not draft.intended_users:
        raise FactoryOutputError("Generated draft did not include any intended users.")
    if not draft.functional_requirements:
        raise FactoryOutputError("Generated draft did not include any functional requirements.")


def validate_draft_for_approval(draft: Optional[RequirementsDraft]) -> None:
    """Verify a project has valid, non-empty requirements before allowing approval."""
    if draft is None:
        raise ValueError("Cannot approve requirements because no requirements draft exists yet.")
    if not draft.problem_statement.strip():
        raise ValueError("Problem statement must not be empty before approving requirements.")
    if not draft.intended_users:
        raise ValueError("Please include at least one intended user before approving requirements.")
    if not draft.functional_requirements:
        raise ValueError("Please include at least one functional requirement before approving requirements.")


class DesignComponent(BaseModel):
    """A logical system component and its clear responsibility."""

    name: str = Field(..., description="Component name.")
    responsibility: str = Field(..., description="Primary responsibility of this component.")

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, v: Any) -> str:
        return _clean_text_value(v, "component.name", MAX_PROJECT_NAME_LEN, allow_empty=False)

    @field_validator("responsibility", mode="before")
    @classmethod
    def _validate_responsibility(cls, v: Any) -> str:
        return _clean_text_value(v, "component.responsibility", MAX_ITEM_LEN, allow_empty=False)


class ImplementationTask(BaseModel):
    """An ordered implementation task with a stable ID, acceptance criteria, and dependencies."""

    id: str = Field(..., description="Stable task identifier, e.g. 'TASK-1'.")
    description: str = Field(..., description="Clear description of what the task implements.")
    acceptance_criteria: List[str] = Field(
        ..., description="Measurable conditions verifying task completion."
    )
    dependencies: List[str] = Field(
        default_factory=list, description="IDs of tasks that should be completed before this task."
    )

    @field_validator("id", mode="before")
    @classmethod
    def _validate_id(cls, v: Any) -> str:
        clean_id = _clean_text_value(v, "task.id", MAX_TASK_ID_LEN, allow_empty=False)
        if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$", clean_id):
            raise ValueError(
                "Task ID must contain only letters, numbers, '.', '_', or '-'."
            )
        return clean_id

    @field_validator("description", mode="before")
    @classmethod
    def _validate_description(cls, v: Any) -> str:
        return _clean_text_value(v, "task.description", MAX_ITEM_LEN, allow_empty=False)

    @field_validator("acceptance_criteria", "dependencies", mode="before")
    @classmethod
    def _validate_task_lists(cls, v: Any, info: Any) -> List[str]:
        if info.field_name == "dependencies" and v is None:
            return []
        return _clean_string_list(v, f"task.{info.field_name}")


def _clean_optional_mermaid(v: Any) -> Optional[str]:
    """Validate optional Mermaid source text cleanly without executing or allowing HTML/null bytes."""
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError("Field 'mermaid_diagram' must be a text string or null.")
    if "\x00" in v:
        raise ValueError("Field 'mermaid_diagram' contains invalid null byte characters.")
    text = v.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    if not text:
        return None
    if len(text) > MAX_MERMAID_LEN:
        raise ValueError(f"Field 'mermaid_diagram' exceeds maximum length of {MAX_MERMAID_LEN} characters.")
    return text


class DesignDraft(BaseModel):
    """Structured software design proposal and implementation task plan (Phase 2)."""

    design_summary: str = Field(..., description="Concise summary of the proposed architecture and approach.")
    components: List[DesignComponent] = Field(..., description="Proposed system components and responsibilities.")
    data_flow: List[str] = Field(..., description="Ordered description of how data moves between components.")
    implementation_tasks: List[ImplementationTask] = Field(
        ..., description="Ordered list of implementation tasks with stable IDs and criteria."
    )
    risks: List[str] = Field(..., description="Key technical or delivery risks identified.")
    assumptions: List[str] = Field(..., description="Design assumptions where requirements were unstated.")
    decisions_requiring_review: List[str] = Field(
        ..., description="Open design choices or trade-offs needing explicit user confirmation."
    )
    mermaid_diagram: Optional[str] = Field(
        default=None, description="Optional Mermaid diagram source showing the architecture."
    )

    @field_validator("design_summary", mode="before")
    @classmethod
    def _validate_design_summary(cls, v: Any) -> str:
        return _clean_text_value(v, "design_summary", MAX_IDEA_LEN, allow_empty=False)

    @field_validator("components", "implementation_tasks", mode="before")
    @classmethod
    def _validate_object_lists(cls, v: Any, info: Any) -> List[Any]:
        if not isinstance(v, list):
            raise ValueError(f"Field '{info.field_name}' must be a list.")
        if len(v) > MAX_LIST_ITEMS:
            raise ValueError(f"Field '{info.field_name}' cannot exceed {MAX_LIST_ITEMS} items.")
        return v

    @field_validator(
        "data_flow",
        "risks",
        "assumptions",
        "decisions_requiring_review",
        mode="before",
    )
    @classmethod
    def _validate_string_lists(cls, v: Any, info: Any) -> List[str]:
        return _clean_string_list(v, info.field_name)

    @field_validator("mermaid_diagram", mode="before")
    @classmethod
    def _validate_mermaid(cls, v: Any) -> Optional[str]:
        return _clean_optional_mermaid(v)


def _validate_design_semantics(draft: DesignDraft, error_cls: type[Exception]) -> None:
    """Shared structural completeness checks for DesignDraft generation, edits, and approval."""
    if not draft.design_summary.strip():
        raise error_cls("Design summary cannot be empty.")
    if not draft.components:
        raise error_cls("Design must propose at least one component.")
    if not draft.data_flow:
        raise error_cls("Design must include at least one data flow step between components.")
    if not draft.implementation_tasks:
        raise error_cls("Design must include at least one ordered implementation task.")

    seen_ids: set[str] = set()
    for task in draft.implementation_tasks:
        if task.id in seen_ids:
            raise error_cls(f"Duplicate task ID '{task.id}' found in implementation tasks.")
        seen_ids.add(task.id)
        if not task.acceptance_criteria:
            raise error_cls(f"Task '{task.id}' must include at least one acceptance criterion.")

    for task in draft.implementation_tasks:
        for dep in task.dependencies:
            if dep == task.id:
                raise error_cls(f"Task '{task.id}' cannot depend on itself.")
            if dep not in seen_ids:
                raise error_cls(f"Task '{task.id}' references unknown dependency '{dep}'.")


def validate_design_output_completeness(draft: DesignDraft) -> None:
    """Validate AI-generated DesignDraft completeness before persisting."""
    _validate_design_semantics(draft, FactoryOutputError)


def validate_design_for_save(draft: DesignDraft) -> None:
    """Validate user-edited DesignDraft before saving."""
    _validate_design_semantics(draft, ValueError)


def _derive_task_title(description: str) -> str:
    """Derive a concise readable title from an implementation task description."""
    text = (description or "").strip()
    if not text:
        return "Untitled Task"
    first_line = text.splitlines()[0].strip()
    sentence = first_line.split(". ")[0].strip()
    candidate = sentence or first_line
    if len(candidate) > MAX_PROJECT_NAME_LEN:
        return candidate[: MAX_PROJECT_NAME_LEN - 3].rstrip() + "..."
    return candidate


def validate_coding_file_path(
    rel_path_str: str,
    workspace_root: Optional[Path] = None,
) -> str:
    """
    Validate a proposed workspace-relative file path using PyCraft's existing
    workspace containment, exclusion, traversal, hidden-file, and symlink protections.
    Returns the canonical workspace-relative POSIX path.
    """
    if workspace_root is None:
        workspace_root = get_workspace_root()
    resolved_target = validate_and_resolve_path(
        rel_path_str,
        workspace_root=workspace_root,
        for_write=True,
    )
    resolved_root = workspace_root.resolve()
    return resolved_target.relative_to(resolved_root).as_posix()


class ProposedFileChange(BaseModel):
    """A single validated file change inside a Phase 3 Coding Agent proposal."""

    path: str = Field(..., description="Workspace-relative target file path.")
    change_type: Literal["create", "update"] = Field(
        ..., description="Whether this file is new ('create') or modifying an existing file ('update')."
    )
    content: str = Field(..., description="Complete proposed UTF-8 text file content.")
    reason: str = Field(..., description="Brief explanation for why this file is changed.")

    @field_validator("path", mode="before")
    @classmethod
    def _validate_path_text(cls, v: Any) -> str:
        return _clean_text_value(v, "file.path", 500, allow_empty=False)

    @field_validator("content", mode="before")
    @classmethod
    def _validate_content_text(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Field 'file.content' must be a text string.")
        if "\x00" in v:
            raise ValueError("Field 'file.content' contains binary null bytes and cannot be written as text.")
        if not v.strip():
            raise ValueError("Field 'file.content' cannot be empty.")
        try:
            encoded = v.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("Field 'file.content' must be valid UTF-8 text.") from exc
        if len(encoded) > MAX_PROPOSAL_FILE_BYTES:
            max_kb = MAX_PROPOSAL_FILE_BYTES // 1024
            raise ValueError(f"Proposed file content exceeds maximum size of {max_kb} KB.")
        return v

    @field_validator("reason", mode="before")
    @classmethod
    def _validate_reason_text(cls, v: Any) -> str:
        return _clean_text_value(v, "file.reason", MAX_ITEM_LEN, allow_empty=False)


class CodingProposalDraft(BaseModel):
    """Structured coding proposal returned by the Coding Agent specialist role (Phase 3)."""

    approach_summary: str = Field(..., description="Concise explanation of the implementation approach.")
    files: List[ProposedFileChange] = Field(
        ..., description="Ordered list of focused file changes (1 to 8 files)."
    )
    notes: List[str] = Field(
        default_factory=list, description="Optional implementation notes or caveats for reviewer."
    )

    @field_validator("approach_summary", mode="before")
    @classmethod
    def _validate_approach_summary(cls, v: Any) -> str:
        return _clean_text_value(v, "approach_summary", MAX_IDEA_LEN, allow_empty=False)

    @field_validator("files", mode="before")
    @classmethod
    def _validate_files_list(cls, v: Any) -> List[Any]:
        if not isinstance(v, list):
            raise ValueError("Field 'files' must be a list of file changes.")
        if not v:
            raise ValueError("Proposal must include at least one file change.")
        if len(v) > MAX_CODING_PROPOSAL_FILES:
            raise ValueError(
                f"Proposal cannot exceed {MAX_CODING_PROPOSAL_FILES} files per task."
            )
        return v

    @field_validator("notes", mode="before")
    @classmethod
    def _validate_notes(cls, v: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, "notes")


def validate_coding_proposal_completeness(
    draft: CodingProposalDraft,
    workspace_root: Optional[Path] = None,
) -> CodingProposalDraft:
    """
    Validate completeness, unique normalized workspace-relative paths, workspace safety,
    file count cap, and cumulative byte size limit before saving a coding proposal.
    """
    if not draft.approach_summary.strip():
        raise FactoryOutputError("Generated coding proposal is missing an approach summary.")
    if not draft.files:
        raise FactoryOutputError("Generated coding proposal must include at least one file change.")
    if len(draft.files) > MAX_CODING_PROPOSAL_FILES:
        raise FactoryOutputError(
            f"Coding proposal proposes {len(draft.files)} files, exceeding the limit of {MAX_CODING_PROPOSAL_FILES} files."
        )

    if workspace_root is None:
        workspace_root = get_workspace_root()

    seen_paths: set[str] = set()
    total_bytes = 0
    normalized_files: List[ProposedFileChange] = []

    for item in draft.files:
        try:
            canonical_path = validate_coding_file_path(item.path, workspace_root=workspace_root)
        except Exception as exc:
            raise FactoryOutputError(
                f"Coding proposal proposed an invalid or unsafe file path '{item.path}': {exc}"
            ) from exc

        if canonical_path in seen_paths:
            raise FactoryOutputError(
                f"Coding proposal contains duplicate entries for file '{canonical_path}'."
            )
        seen_paths.add(canonical_path)

        content_bytes = len(item.content.encode("utf-8"))
        if content_bytes > MAX_PROPOSAL_FILE_BYTES:
            max_kb = MAX_PROPOSAL_FILE_BYTES // 1024
            raise FactoryOutputError(
                f"Proposed content for '{canonical_path}' exceeds the {max_kb} KB per-file limit."
            )
        total_bytes += content_bytes
        if total_bytes > MAX_PROPOSAL_TOTAL_BYTES:
            total_kb = MAX_PROPOSAL_TOTAL_BYTES // 1024
            raise FactoryOutputError(
                f"Combined size of proposed files exceeds the {total_kb} KB per-proposal limit."
            )

        normalized_files.append(
            ProposedFileChange(
                path=canonical_path,
                change_type=item.change_type,
                content=item.content,
                reason=item.reason,
            )
        )

    return CodingProposalDraft(
        approach_summary=draft.approach_summary,
        files=normalized_files,
        notes=draft.notes,
    )


class AppliedFileResult(BaseModel):
    """Outcome record for a single proposed file during workspace application."""

    path: str
    change_type: Literal["create", "update"]
    operation: Optional[Literal["created", "updated"]] = None
    bytes_written: int = 0
    reason: Optional[str] = None
    error: Optional[str] = None


class CodingProposalRecord(BaseModel):
    """Persisted pending/completed coding proposal bound strictly to an approved design task."""

    proposal_id: str
    proposal_hash: str = ""
    task_id: str
    task_title: str
    task_description: str
    created_at: str
    updated_at: str
    based_on_requirements_approved_at: Optional[str] = None
    based_on_design_approved_at: Optional[str] = None
    context_files_read: List[str] = Field(default_factory=list)
    approach_summary: str
    files: List[ProposedFileChange]
    notes: List[str] = Field(default_factory=list)
    status: Literal[
        "pending_review", "stale", "applied", "partial_failure", "failed", "cancelled"
    ] = Field(default="pending_review")
    stale: bool = Field(default=False)
    stale_reason: Optional[str] = Field(default=None)
    applied_at: Optional[str] = Field(default=None)
    applied_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)


class CodingTaskState(BaseModel):
    """Per-task status tracking across Phase 3 Coding execution."""

    task_id: str
    task_title: str
    status: Literal[
        "planned",
        "proposal_ready",
        "stale",
        "applied",
        "partial_failure",
        "failed",
        "cancelled",
    ] = Field(default="planned")
    active_proposal_id: Optional[str] = Field(default=None)
    last_updated_at: Optional[str] = Field(default=None)
    last_applied_at: Optional[str] = Field(default=None)
    files_changed: List[str] = Field(default_factory=list)
    applied_file_results: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)
    last_error: Optional[str] = Field(default=None)
    stale_reason: Optional[str] = Field(default=None)


class GenerateCodingProposalRequest(BaseModel):
    task_id: str = Field(..., description="ID of an implementation task from the approved design.")

    @field_validator("task_id", mode="before")
    @classmethod
    def _validate_task_id(cls, v: Any) -> str:
        return _clean_text_value(v, "task_id", MAX_TASK_ID_LEN, allow_empty=False)


class CancelCodingProposalRequest(BaseModel):
    proposal_id: Optional[str] = Field(
        default=None, description="Optional pending proposal ID to cancel."
    )


class ApproveAndApplyProposalRequest(BaseModel):
    proposal_id: str = Field(..., description="Exact ID of the pending proposal being approved.")
    approved: bool = Field(
        default=True, description="Explicit confirmation to apply the inspected proposal."
    )
    confirmed_overwrite_paths: List[str] = Field(
        default_factory=list,
        description="Workspace-relative file paths for which overwriting an existing file was explicitly confirmed.",
    )

    @field_validator("proposal_id", mode="before")
    @classmethod
    def _validate_proposal_id(cls, v: Any) -> str:
        return _clean_text_value(v, "proposal_id", 64, allow_empty=False)


class ApplyCodingProposalResponse(BaseModel):
    status: str
    detail: str
    proposal_id: str
    task_id: str
    applied_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)
    project: "FactoryProject"


class FactoryProject(BaseModel):
    """Complete persisted Factory project record (Phases 1, 2 & 3)."""

    id: str = Field(..., description="Unique safe project identifier.")
    name: str = Field(..., description="Human-readable project name.")
    idea: str = Field(..., description="User's software idea description.")
    created_at: str = Field(..., description="UTC ISO-8601 creation timestamp.")
    updated_at: str = Field(..., description="UTC ISO-8601 last modified timestamp.")
    current_stage: Literal["requirements", "design", "coding"] = Field(default="requirements")
    next_stage: Literal["design", "coding", "testing"] = Field(default="design")
    next_stage_status: str = Field(default="locked_until_requirements_approved")
    next_stage_note: str = Field(
        default="Approve requirements first to unlock the Design stage."
    )
    requirements_status: Literal["not_generated", "draft", "approved"] = Field(default="not_generated")
    requirements_approved: bool = Field(default=False)
    approved_at: Optional[str] = Field(default=None)
    analyst_role: str = Field(default="Requirements Analyst")
    requirements: Optional[RequirementsDraft] = Field(default=None)

    # Phase 2: Design stage state (defaults keep Phase 1 records backwards-compatible)
    design_status: Literal["not_generated", "draft", "stale", "approved"] = Field(default="not_generated")
    design_approved: bool = Field(default=False)
    design_stale: bool = Field(default=False)
    design_stale_reason: Optional[str] = Field(default=None)
    design_approved_at: Optional[str] = Field(default=None)
    design_generated_at: Optional[str] = Field(default=None)
    design_updated_at: Optional[str] = Field(default=None)
    design_based_on_requirements_approved_at: Optional[str] = Field(default=None)
    design_role: str = Field(default="Design Agent")
    design: Optional[DesignDraft] = Field(default=None)

    # Phase 3: Task-based Coding stage state (defaults keep Phase 1 & 2 records backwards-compatible)
    coding_role: str = Field(default="Coding Agent")
    coding_status: Literal[
        "not_started", "proposal_ready", "stale", "applied", "partial_failure", "failed"
    ] = Field(default="not_started")
    selected_task_id: Optional[str] = Field(default=None)
    pending_coding_proposal: Optional[CodingProposalRecord] = Field(default=None)
    coding_task_states: Dict[str, CodingTaskState] = Field(default_factory=dict)
    coding_history: List[CodingProposalRecord] = Field(default_factory=list)


class FactoryProjectSummary(BaseModel):
    """Lightweight project summary for listing saved Factory projects."""

    id: str
    name: str
    idea_preview: str
    created_at: str
    updated_at: str
    current_stage: str
    next_stage: str
    next_stage_status: str
    requirements_status: str
    requirements_approved: bool
    approved_at: Optional[str] = None
    design_status: str = "not_generated"
    design_approved: bool = False
    design_stale: bool = False
    design_approved_at: Optional[str] = None
    coding_status: str = "not_started"
    has_pending_coding_proposal: bool = False
    coding_applied_tasks: int = 0
    coding_total_tasks: int = 0


ApplyCodingProposalResponse.model_rebuild()


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., description="Project name (1-120 characters).")
    idea: str = Field(..., description="User's software idea description.")

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, v: Any) -> str:
        return _clean_text_value(v, "name", MAX_PROJECT_NAME_LEN, allow_empty=False)

    @field_validator("idea", mode="before")
    @classmethod
    def _validate_idea(cls, v: Any) -> str:
        return _clean_text_value(v, "idea", MAX_IDEA_LEN, allow_empty=False)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = None
    idea: Optional[str] = None

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _clean_text_value(v, "name", MAX_PROJECT_NAME_LEN, allow_empty=False)

    @field_validator("idea", mode="before")
    @classmethod
    def _validate_idea(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _clean_text_value(v, "idea", MAX_IDEA_LEN, allow_empty=False)


class GenerateRequirementsRequest(BaseModel):
    idea: Optional[str] = Field(default=None, description="Optional updated idea text to analyze.")

    @field_validator("idea", mode="before")
    @classmethod
    def _validate_idea(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _clean_text_value(v, "idea", MAX_IDEA_LEN, allow_empty=False)


class ApproveRequirementsRequest(BaseModel):
    approved: bool = Field(default=True, description="Explicit confirmation to approve requirements.")


class ApproveDesignRequest(BaseModel):
    approved: bool = Field(default=True, description="Explicit confirmation to approve the design proposal.")


class StageAccessResponse(BaseModel):
    status: str = Field(default="ok")
    stage: str
    allowed: bool = Field(default=True)
    message: str


# ---------------------------------------------------------------------------
# Project Persistence (Separate from user's workspace/)
# ---------------------------------------------------------------------------

def get_factory_root() -> Path:
    """
    Resolve and return the canonical directory used to store Factory project metadata.
    Uses PYCRAFT_FACTORY_DIR env var if set; otherwise defaults to '<project_root>/factory_data'.
    Strictly separated from the user code workspace directory.
    """
    env_path = os.getenv("PYCRAFT_FACTORY_DIR", "").strip()
    if env_path:
        env_p = Path(env_path)
        root = env_p.resolve() if env_p.is_absolute() else (_PROJECT_ROOT / env_p).resolve()
    else:
        root = (_PROJECT_ROOT / "factory_data").resolve()

    projects_dir = root / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)
    return root


def _get_projects_dir(factory_root: Optional[Path] = None) -> Path:
    """Return the validated projects directory inside factory_root."""
    root = factory_root.resolve() if factory_root is not None else get_factory_root()
    projects_dir = (root / "projects").resolve()
    projects_dir.mkdir(parents=True, exist_ok=True)
    return projects_dir


def validate_project_id(project_id: str) -> str:
    """Ensure a project ID is a safe alphanumeric slug (blocks traversal or path characters)."""
    if not isinstance(project_id, str):
        raise ValueError("Project ID must be a text string.")
    clean_id = project_id.strip()
    if not _PROJECT_ID_PATTERN.match(clean_id):
        raise ValueError("Invalid project identifier format.")
    return clean_id


def _resolve_project_file(project_id: str, factory_root: Optional[Path] = None) -> Path:
    """Resolve the JSON storage path for a project ID safely within projects_dir."""
    clean_id = validate_project_id(project_id)
    projects_dir = _get_projects_dir(factory_root)
    target = (projects_dir / f"{clean_id}.json").resolve()
    try:
        target.relative_to(projects_dir)
    except ValueError as exc:
        raise PermissionError("Invalid project storage reference.") from exc
    return target


def _write_project_atomic(project: FactoryProject, factory_root: Optional[Path] = None) -> None:
    """Atomically persist a validated FactoryProject record as JSON."""
    target = _resolve_project_file(project.id, factory_root)
    serialized = project.model_dump_json(indent=2)
    if len(serialized.encode("utf-8")) > MAX_JSON_FILE_BYTES:
        raise ValueError("Project record exceeds maximum storage size limit.")

    parent_dir = target.parent
    parent_dir.mkdir(parents=True, exist_ok=True)

    temp_file = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        dir=parent_dir,
        delete=False,
        prefix=f".tmp_{project.id}_",
    )
    temp_path = Path(temp_file.name)
    try:
        temp_file.write(serialized)
        temp_file.flush()
        os.fsync(temp_file.fileno())
        temp_file.close()
        os.replace(temp_path, target)
    except Exception:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
        raise


def _load_project_from_file(path: Path) -> FactoryProject:
    """Read and validate a stored FactoryProject JSON file safely."""
    if path.stat().st_size > MAX_JSON_FILE_BYTES:
        raise ValueError("Stored project data exceeds size limit.")
    raw_text = path.read_text(encoding="utf-8")
    data = json.loads(raw_text)
    project = FactoryProject.model_validate(data)
    if (
        project.design is None
        and project.next_stage == "design"
        and project.next_stage_status == "not_implemented_in_phase_1"
    ):
        if project.requirements_approved:
            project.next_stage_status = "ready"
            project.next_stage_note = (
                "Requirements are approved. You can now generate the Design proposal."
            )
        else:
            project.next_stage_status = "locked_until_requirements_approved"
            project.next_stage_note = (
                "Approve requirements first to unlock the Design stage."
            )
    elif (
        project.design_approved
        and not project.design_stale
        and project.next_stage == "coding"
        and project.next_stage_status == "not_implemented_in_phase_2"
    ):
        project.next_stage_status = "ready"
        project.next_stage_note = (
            "Design approved! Select an implementation task below to prepare a coding proposal."
        )
    return project


def to_project_summary(project: FactoryProject) -> FactoryProjectSummary:
    """Build a concise summary model for listing projects without leaking any internal paths."""
    preview = project.idea if len(project.idea) <= 120 else project.idea[:117] + "..."
    total_tasks = (
        len(project.design.implementation_tasks) if project.design is not None else 0
    )
    applied_tasks = sum(
        1 for st in project.coding_task_states.values() if st.status == "applied"
    )
    return FactoryProjectSummary(
        id=project.id,
        name=project.name,
        idea_preview=preview,
        created_at=project.created_at,
        updated_at=project.updated_at,
        current_stage=project.current_stage,
        next_stage=project.next_stage,
        next_stage_status=project.next_stage_status,
        requirements_status=project.requirements_status,
        requirements_approved=project.requirements_approved,
        approved_at=project.approved_at,
        design_status=project.design_status,
        design_approved=project.design_approved,
        design_stale=project.design_stale,
        design_approved_at=project.design_approved_at,
        coding_status=project.coding_status,
        has_pending_coding_proposal=project.pending_coding_proposal is not None,
        coding_applied_tasks=applied_tasks,
        coding_total_tasks=total_tasks,
    )


def list_projects(factory_root: Optional[Path] = None) -> List[FactoryProjectSummary]:
    """List all valid persisted Factory projects ordered by most recently updated."""
    with _STORAGE_LOCK:
        projects_dir = _get_projects_dir(factory_root)
        summaries: List[FactoryProjectSummary] = []

        for entry in projects_dir.iterdir():
            if entry.name.startswith(".") or entry.suffix.lower() != ".json" or not entry.is_file():
                continue
            try:
                proj = _load_project_from_file(entry)
                summaries.append(to_project_summary(proj))
            except Exception as exc:
                logger.warning(f"Skipping invalid project file '{entry.name}': {exc}")
                continue

        summaries.sort(key=lambda p: p.updated_at, reverse=True)
        return summaries


def get_project(project_id: str, factory_root: Optional[Path] = None) -> FactoryProject:
    """Load and return a single persisted Factory project by ID."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        try:
            return _load_project_from_file(target)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise ValueError(f"Stored data for project '{project_id}' is corrupted or invalid.") from exc


def _mark_coding_stale_if_present(project: FactoryProject, reason: str) -> None:
    """Mark any pending proposal and dependent task states stale whenever requirements or design change."""
    now = _utc_now_iso()
    marked_any = False

    if project.pending_coding_proposal is not None and project.pending_coding_proposal.status not in (
        "applied",
        "cancelled",
    ):
        project.pending_coding_proposal.stale = True
        project.pending_coding_proposal.status = "stale"
        project.pending_coding_proposal.stale_reason = reason
        project.pending_coding_proposal.updated_at = now
        marked_any = True

    for task_state in project.coding_task_states.values():
        if task_state.status in ("proposal_ready", "applied", "partial_failure", "failed"):
            task_state.status = "stale"
            task_state.stale_reason = reason
            task_state.last_updated_at = now
            marked_any = True

    if marked_any:
        project.coding_status = "stale"


def _mark_design_stale_if_present(project: FactoryProject, reason: str) -> None:
    """Invalidate design approval and mark existing design/coding state stale whenever upstream inputs change."""
    if project.design is not None:
        project.design_approved = False
        project.design_approved_at = None
        project.design_stale = True
        project.design_status = "stale"
        project.design_stale_reason = reason

    _mark_coding_stale_if_present(project, reason)

    project.current_stage = "requirements"
    project.next_stage = "design"
    project.next_stage_status = "locked_until_requirements_approved"
    project.next_stage_note = (
        "Requirements changed. Re-approve requirements before regenerating or approving the design."
        if project.design is not None
        else "Approve requirements first to unlock the Design stage."
    )


def create_project(
    name: str,
    idea: str,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Create and persist a new Factory project."""
    clean_name = _clean_text_value(name, "name", MAX_PROJECT_NAME_LEN)
    clean_idea = _clean_text_value(idea, "idea", MAX_IDEA_LEN)
    now = _utc_now_iso()
    project_id = f"proj_{uuid.uuid4().hex[:12]}"

    project = FactoryProject(
        id=project_id,
        name=clean_name,
        idea=clean_idea,
        created_at=now,
        updated_at=now,
        current_stage="requirements",
        next_stage="design",
        next_stage_status="locked_until_requirements_approved",
        next_stage_note="Approve requirements first to unlock the Design stage.",
        requirements_status="not_generated",
        requirements_approved=False,
        approved_at=None,
        analyst_role="Requirements Analyst",
        requirements=None,
        design_status="not_generated",
        design_approved=False,
        design_stale=False,
        design_stale_reason=None,
        design_approved_at=None,
        design_generated_at=None,
        design_updated_at=None,
        design_based_on_requirements_approved_at=None,
        design_role="Design Agent",
        design=None,
    )

    with _STORAGE_LOCK:
        _write_project_atomic(project, factory_root)
    return project


def update_project_details(
    project_id: str,
    name: Optional[str] = None,
    idea: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Update a project's name and/or idea. Changing the idea invalidates prior approvals."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        changed = False
        if name is not None:
            clean_name = _clean_text_value(name, "name", MAX_PROJECT_NAME_LEN)
            if clean_name != project.name:
                project.name = clean_name
                changed = True

        if idea is not None:
            clean_idea = _clean_text_value(idea, "idea", MAX_IDEA_LEN)
            if clean_idea != project.idea:
                project.idea = clean_idea
                # Modifying the core idea requires re-approval of requirements and marks design stale
                if project.requirements is not None:
                    project.requirements_status = "draft"
                project.requirements_approved = False
                project.approved_at = None
                _mark_design_stale_if_present(
                    project,
                    "Project idea changed after this design was generated.",
                )
                changed = True

        if changed:
            project.updated_at = _utc_now_iso()
            _write_project_atomic(project, factory_root)
        return project


def save_generated_requirements(
    project_id: str,
    draft: RequirementsDraft,
    updated_idea: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Persist an AI-generated requirements draft and invalidate prior requirements/design approvals."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        if updated_idea is not None:
            project.idea = _clean_text_value(updated_idea, "idea", MAX_IDEA_LEN)

        project.requirements = draft
        project.requirements_status = "draft"
        project.requirements_approved = False
        project.approved_at = None
        _mark_design_stale_if_present(
            project,
            "Requirements were regenerated after this design was created.",
        )
        project.updated_at = _utc_now_iso()
        _write_project_atomic(project, factory_root)
        return project


def update_project_requirements(
    project_id: str,
    draft: RequirementsDraft,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Save user-edited requirements. Marks requirements unapproved and existing design stale."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        project.requirements = draft
        project.requirements_status = "draft"
        project.requirements_approved = False
        project.approved_at = None
        _mark_design_stale_if_present(
            project,
            "Requirements were edited after this design was created.",
        )
        project.updated_at = _utc_now_iso()
        _write_project_atomic(project, factory_root)
        return project


def approve_project_requirements(
    project_id: str,
    approved: bool = True,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Explicitly approve validated requirements and unlock the Design stage."""
    if not approved:
        raise ValueError("Explicit confirmation (approved=true) is required to approve requirements.")

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        validate_draft_for_approval(project.requirements)

        now = _utc_now_iso()
        project.requirements_approved = True
        project.requirements_status = "approved"
        project.approved_at = now
        project.updated_at = now

        if project.design is None:
            project.current_stage = "requirements"
            project.next_stage = "design"
            project.next_stage_status = "ready"
            project.next_stage_note = "Requirements are approved. You can now generate the Design proposal."
        else:
            project.current_stage = "design"
            project.next_stage = "coding"
            project.next_stage_status = "not_implemented_in_phase_2"
            if project.design_stale:
                project.next_stage_note = (
                    "Requirements re-approved. Review, regenerate, or edit & save the stale design before approving."
                )
            else:
                project.next_stage_note = (
                    "Design is ready for review. Coding is the next planned stage and is not implemented in Phase 2."
                )

        _write_project_atomic(project, factory_root)
        return project


def _require_approved_requirements(project: FactoryProject) -> None:
    """Guard enforcing that requirements are saved and explicitly approved."""
    if (
        not project.requirements_approved
        or project.requirements_status != "approved"
        or project.requirements is None
    ):
        raise StageNotApprovedError(
            "Requirements must be explicitly reviewed and approved before using the Design stage."
        )


def save_generated_design(
    project_id: str,
    draft: DesignDraft,
    expected_requirements_approved_at: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Persist an AI-generated DesignDraft from approved requirements as unapproved draft."""
    validate_design_output_completeness(draft)

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _require_approved_requirements(project)
        if (
            expected_requirements_approved_at is not None
            and project.approved_at != expected_requirements_approved_at
        ):
            raise StageNotApprovedError(
                "Requirements approval changed while generating design. Please generate again."
            )

        now = _utc_now_iso()
        project.design = draft
        project.design_status = "draft"
        project.design_approved = False
        project.design_approved_at = None
        project.design_stale = False
        project.design_stale_reason = None
        project.design_generated_at = now
        project.design_updated_at = now
        project.design_based_on_requirements_approved_at = project.approved_at
        project.updated_at = now
        project.current_stage = "design"
        project.next_stage = "coding"
        project.next_stage_status = "locked_until_design_approved"
        project.next_stage_note = (
            "Design draft ready for review. Approve the design before selecting coding tasks."
        )
        _mark_coding_stale_if_present(
            project,
            "Design was regenerated after coding work began.",
        )
        _write_project_atomic(project, factory_root)
        return project


def update_project_design(
    project_id: str,
    draft: DesignDraft,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Validate and save user edits to DesignDraft. Always clears design approval until re-approved."""
    validate_design_for_save(draft)

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _require_approved_requirements(project)

        now = _utc_now_iso()
        project.design = draft
        project.design_status = "draft"
        project.design_approved = False
        project.design_approved_at = None
        project.design_stale = False
        project.design_stale_reason = None
        if project.design_generated_at is None:
            project.design_generated_at = now
        project.design_updated_at = now
        project.design_based_on_requirements_approved_at = project.approved_at
        project.updated_at = now
        project.current_stage = "design"
        project.next_stage = "coding"
        project.next_stage_status = "locked_until_design_approved"
        project.next_stage_note = (
            "Design edits saved as draft. Explicitly approve the design before coding."
        )
        _mark_coding_stale_if_present(
            project,
            "Design was edited after coding work began.",
        )
        _write_project_atomic(project, factory_root)
        return project


def _reconcile_coding_task_states(project: FactoryProject) -> None:
    """Ensure coding_task_states contains entries for all tasks in the approved design."""
    if project.design is None:
        return

    reconciled: Dict[str, CodingTaskState] = {}
    for task in project.design.implementation_tasks:
        existing = project.coding_task_states.get(task.id)
        title = _derive_task_title(task.description)
        if existing is not None:
            existing.task_title = title
            reconciled[task.id] = existing
        else:
            reconciled[task.id] = CodingTaskState(
                task_id=task.id,
                task_title=title,
                status="planned",
            )
    project.coding_task_states = reconciled

    if project.selected_task_id not in reconciled:
        project.selected_task_id = (
            project.design.implementation_tasks[0].id
            if project.design.implementation_tasks
            else None
        )


def approve_project_design(
    project_id: str,
    approved: bool = True,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Explicitly approve a current, validated DesignDraft and unlock Phase 3 Coding."""
    if not approved:
        raise ValueError("Explicit confirmation (approved=true) is required to approve design.")

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _require_approved_requirements(project)

        if project.design is None:
            raise ValueError("Cannot approve design because no design draft exists yet.")

        if project.design_stale or project.design_status == "stale":
            raise DesignStaleError(
                "This design is marked stale because requirements changed. Regenerate or edit and save the design before approving."
            )

        validate_design_for_save(project.design)

        now = _utc_now_iso()
        project.design_approved = True
        project.design_status = "approved"
        project.design_approved_at = now
        project.design_updated_at = now
        project.updated_at = now
        project.current_stage = "design"
        project.next_stage = "coding"
        project.next_stage_status = "ready"
        project.next_stage_note = (
            "Design approved! Select an implementation task below to prepare a coding proposal."
        )
        _reconcile_coding_task_states(project)
        _write_project_atomic(project, factory_root)
        return project


def check_next_stage_access(
    project_id: str,
    stage_name: str,
    factory_root: Optional[Path] = None,
) -> StageAccessResponse:
    """
    Enforce the Phase 3 stage gates:
    - 'design' requires approved requirements (returns StageAccessResponse when unlocked).
    - 'coding' requires both approved requirements and a current approved design (HTTP 409 otherwise).
    - Later stages ('testing', 'debugging', 'documentation') require approved requirements
      and design (HTTP 409 otherwise) and remain unimplemented in Phase 3 (HTTP 501).
    """
    clean_stage = stage_name.strip().lower()
    allowed_later_stages = {"design", "coding", "testing", "debugging", "documentation"}
    if clean_stage not in allowed_later_stages:
        raise ValueError(f"Unknown stage '{stage_name}'.")

    project = get_project(project_id, factory_root=factory_root)
    if not project.requirements_approved or project.requirements_status != "approved":
        raise StageNotApprovedError(
            "Requirements must be explicitly reviewed and approved before moving to the Design stage."
        )

    if clean_stage == "design":
        return StageAccessResponse(
            status="ok",
            stage="design",
            allowed=True,
            message="Design stage is unlocked and available.",
        )

    if (
        not project.design_approved
        or project.design_status != "approved"
        or project.design_stale
    ):
        raise StageNotApprovedError(
            "Design must be explicitly reviewed and approved before moving to the Coding stage."
        )

    if clean_stage == "coding":
        return StageAccessResponse(
            status="ok",
            stage="coding",
            allowed=True,
            message="Coding stage is unlocked and available.",
        )

    raise StageNotImplementedError(
        f"The '{clean_stage.title()}' stage is planned next and is not implemented in Phase 3."
    )


def _require_approved_design_and_task(
    project: FactoryProject,
    task_id: str,
) -> ImplementationTask:
    """
    Enforce that both requirements and design are currently approved (non-stale),
    and verify that task_id exists inside the currently approved design's task list.
    """
    _require_approved_requirements(project)
    if (
        not project.design_approved
        or project.design_status != "approved"
        or project.design_stale
        or project.design is None
    ):
        raise StageNotApprovedError(
            "Design must be explicitly reviewed and approved (and not stale) before generating or applying coding changes."
        )

    clean_task_id = _clean_text_value(task_id, "task_id", MAX_TASK_ID_LEN, allow_empty=False)
    for task in project.design.implementation_tasks:
        if task.id == clean_task_id:
            return task

    raise ValueError(
        f"Task '{clean_task_id}' is not part of the currently approved design."
    )


def _compute_proposal_hash(task_id: str, files: List[ProposedFileChange]) -> str:
    """Compute a deterministic digest binding approval to exact proposed files and content."""
    payload = {
        "task_id": task_id,
        "files": [
            {
                "path": f.path,
                "change_type": f.change_type,
                "content": f.content,
            }
            for f in files
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _refresh_overall_coding_status(project: FactoryProject) -> None:
    """Compute summary coding_status consistently from pending proposal and task states."""
    if project.pending_coding_proposal is not None:
        if project.pending_coding_proposal.stale or project.pending_coding_proposal.status == "stale":
            project.coding_status = "stale"
            return
        if project.pending_coding_proposal.status == "pending_review":
            project.coding_status = "proposal_ready"
            return
        if project.pending_coding_proposal.status == "partial_failure":
            project.coding_status = "partial_failure"
            return
        if project.pending_coding_proposal.status == "failed":
            project.coding_status = "failed"
            return

    statuses = {st.status for st in project.coding_task_states.values()}
    if "stale" in statuses:
        project.coding_status = "stale"
    elif "partial_failure" in statuses:
        project.coding_status = "partial_failure"
    elif "failed" in statuses:
        project.coding_status = "failed"
    elif "applied" in statuses:
        project.coding_status = "applied"
    else:
        project.coding_status = "not_started"


def gather_coding_context(
    project: FactoryProject,
    task: ImplementationTask,
    workspace_root: Optional[Path] = None,
) -> tuple[List[str], Dict[str, str]]:
    """
    Safely discover and read relevant workspace files for the selected task using
    PyCraft's existing sandboxed workspace tools (list_workspace_files & read_workspace_file).
    Never reads hidden, excluded, sensitive, binary, oversized, or escaping files.
    """
    if workspace_root is None:
        workspace_root = get_workspace_root()

    all_workspace_files = list_workspace_files(workspace_root=workspace_root)
    if not all_workspace_files:
        return [], {}

    # Tokenize task & design keywords to prioritize most relevant files cleanly
    keyword_sources: List[str] = [
        task.id,
        task.description,
        *task.acceptance_criteria,
        *task.dependencies,
    ]
    if project.design is not None:
        keyword_sources.append(project.design.design_summary)
        for comp in project.design.components:
            keyword_sources.append(comp.name)
            keyword_sources.append(comp.responsibility)

    prev_changed_paths: set[str] = set()
    for state in project.coding_task_states.values():
        for changed in state.files_changed:
            prev_changed_paths.add(changed)

    tokens = {
        tok
        for text in keyword_sources
        for tok in re.findall(r"[a-zA-Z0-9_]{3,}", text.lower())
    }

    def score_path(rel_path: str) -> tuple[int, str]:
        lower_path = rel_path.lower()
        path_tokens = set(re.findall(r"[a-zA-Z0-9_]{3,}", lower_path))
        overlap = len(path_tokens & tokens)
        bonus = 3 if rel_path in prev_changed_paths else 0
        # Sort highest score first, then alphabetically
        return (-(overlap + bonus), rel_path)

    ranked_files = sorted(all_workspace_files, key=score_path)
    read_contents: Dict[str, str] = {}
    cumulative_bytes = 0

    for rel_path in ranked_files:
        if len(read_contents) >= MAX_CODING_CONTEXT_FILES:
            break
        try:
            clean_rel, text_content, file_size = read_workspace_file(
                rel_path,
                workspace_root=workspace_root,
            )
        except Exception as exc:
            logger.debug(f"Skipping unreadable workspace file '{rel_path}' during context read: {exc}")
            continue

        if cumulative_bytes + file_size > MAX_CODING_CONTEXT_BYTES:
            if not read_contents:
                # Truncate single large allowed file safely to fit context budget
                snippet = text_content.encode("utf-8")[:MAX_CODING_CONTEXT_BYTES].decode(
                    "utf-8", errors="ignore"
                )
                read_contents[clean_rel] = snippet + "\n... [truncated for context budget]"
            break

        read_contents[clean_rel] = text_content
        cumulative_bytes += file_size

    return all_workspace_files, read_contents


def prepare_coding_task_context(
    project_id: str,
    task_id: str,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> tuple[FactoryProject, ImplementationTask, List[str], Dict[str, str]]:
    """
    Validate approved requirements/design + task selection and safely read
    relevant workspace files as context without modifying any workspace files.
    """
    project = get_project(project_id, factory_root=factory_root)
    task = _require_approved_design_and_task(project, task_id)
    all_files, context_files = gather_coding_context(
        project=project,
        task=task,
        workspace_root=workspace_root,
    )
    return project, task, all_files, context_files


def save_generated_coding_proposal(
    project_id: str,
    task_id: str,
    draft: CodingProposalDraft,
    context_files_read: List[str],
    expected_requirements_approved_at: Optional[str] = None,
    expected_design_approved_at: Optional[str] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Validate and store a generated CodingProposalRecord on the project outside the workspace.
    Never modifies any file inside the user's code workspace.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    validated_draft = validate_coding_proposal_completeness(draft, workspace_root=ws_root)

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        task = _require_approved_design_and_task(project, task_id)
        if (
            expected_requirements_approved_at is not None
            and project.approved_at != expected_requirements_approved_at
        ) or (
            expected_design_approved_at is not None
            and project.design_approved_at != expected_design_approved_at
        ):
            raise StageNotApprovedError(
                "Requirements or design approval changed while preparing the coding proposal. Please generate again."
            )

        now = _utc_now_iso()
        proposal_id = f"prop_{uuid.uuid4().hex[:12]}"
        task_title = _derive_task_title(task.description)
        proposal_hash = _compute_proposal_hash(task.id, validated_draft.files)

        record = CodingProposalRecord(
            proposal_id=proposal_id,
            proposal_hash=proposal_hash,
            task_id=task.id,
            task_title=task_title,
            task_description=task.description,
            created_at=now,
            updated_at=now,
            based_on_requirements_approved_at=project.approved_at,
            based_on_design_approved_at=project.design_approved_at,
            context_files_read=list(context_files_read),
            approach_summary=validated_draft.approach_summary,
            files=validated_draft.files,
            notes=validated_draft.notes,
            status="pending_review",
            stale=False,
            stale_reason=None,
        )

        # If replacing a previous non-applied pending proposal, archive it as cancelled cleanly
        if (
            project.pending_coding_proposal is not None
            and project.pending_coding_proposal.status not in ("applied", "cancelled")
        ):
            prior = project.pending_coding_proposal.model_copy(deep=True)
            prior.status = "cancelled"
            prior.updated_at = now
            project.coding_history = (project.coding_history + [prior])[-MAX_CODING_HISTORY_ITEMS:]

        _reconcile_coding_task_states(project)
        project.selected_task_id = task.id
        project.pending_coding_proposal = record

        task_state = project.coding_task_states[task.id]
        task_state.status = "proposal_ready"
        task_state.active_proposal_id = proposal_id
        task_state.last_updated_at = now
        task_state.stale_reason = None
        task_state.last_error = None
        task_state.failed_files = []
        task_state.skipped_files = []

        project.current_stage = "coding"
        project.next_stage = "testing"
        project.next_stage_status = "not_implemented_in_phase_3"
        project.next_stage_note = (
            f"Proposal ready for review ({task.id}). Approve to apply changes to workspace; Testing is not implemented in Phase 3."
        )
        _refresh_overall_coding_status(project)
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def cancel_coding_proposal(
    project_id: str,
    proposal_id: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Cancel the current pending coding proposal without modifying any workspace files."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        pending = project.pending_coding_proposal
        if pending is None:
            raise ValueError("There is no pending coding proposal to cancel.")

        if proposal_id is not None and proposal_id.strip() and pending.proposal_id != proposal_id.strip():
            raise CodingProposalStaleError(
                "The specified proposal does not match the current pending proposal."
            )

        now = _utc_now_iso()
        cancelled = pending.model_copy(deep=True)
        cancelled.status = "cancelled"
        cancelled.updated_at = now
        project.coding_history = (project.coding_history + [cancelled])[-MAX_CODING_HISTORY_ITEMS:]
        project.pending_coding_proposal = None

        task_state = project.coding_task_states.get(pending.task_id)
        if task_state is not None:
            task_state.active_proposal_id = None
            task_state.last_updated_at = now
            if task_state.status != "stale":
                task_state.status = "cancelled"
            task_state.last_error = None

        _refresh_overall_coding_status(project)
        project.updated_at = now
        if project.design_approved and not project.design_stale:
            project.next_stage = "coding"
            project.next_stage_status = "ready"
            project.next_stage_note = (
                "Coding proposal cancelled. Select a task to prepare a new proposal."
            )
        _write_project_atomic(project, factory_root)
        return project


def _map_workspace_write_error_status(exc: Exception) -> int:
    """Map workspace write exceptions consistently with app/main.py HTTP semantics."""
    if isinstance(exc, FileExistsError):
        return 409
    if isinstance(exc, PermissionError):
        return 403
    if isinstance(exc, IsADirectoryError):
        return 400
    if isinstance(exc, ValueError):
        if "exceeds maximum allowed file size" in str(exc):
            return 413
        if "binary" in str(exc) or "UTF-8" in str(exc):
            return 415
        return 400
    return 500


def apply_coding_proposal(
    project_id: str,
    proposal_id: str,
    approved: bool = True,
    confirmed_overwrite_paths: Optional[List[str]] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> ApplyCodingProposalResponse:
    """
    Explicitly approve and apply the exact displayed coding proposal to the configured workspace.

    Safeguards:
    - Requires approved=True and matching exact proposal_id.
    - Blocks unless requirements and design are approved and current (non-stale).
    - Blocks stale, cancelled, or already-applied proposals (HTTP 409).
    - Revalidates every path and size constraint using app.workspace safeguards.
    - Respects existing-file overwrite confirmation rules: unless an existing file path
      was explicitly listed in confirmed_overwrite_paths, rejects with 409 Conflict
      before touching workspace files.
    - Accurately records partial vs total apply failures without marking the task complete.
    """
    if not approved:
        raise ValueError(
            "Explicit approval (approved=true) is required before applying proposed changes."
        )

    clean_proposal_id = _clean_text_value(proposal_id, "proposal_id", 64, allow_empty=False)
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    confirmed_overwrite_set: set[str] = set()
    for raw_confirm_path in (confirmed_overwrite_paths or []):
        clean_confirmed = validate_coding_file_path(raw_confirm_path, workspace_root=ws_root)
        confirmed_overwrite_set.add(clean_confirmed)

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        pending = project.pending_coding_proposal
        if pending is None:
            raise ValueError("There is no pending coding proposal to apply.")

        if pending.proposal_id != clean_proposal_id:
            raise CodingProposalStaleError(
                "This proposal no longer matches the active pending proposal. Please refresh before approving."
            )

        _require_approved_design_and_task(project, pending.task_id)

        if pending.stale or pending.status == "stale":
            raise CodingProposalStaleError(
                pending.stale_reason
                or "This coding proposal is stale because upstream requirements or design changed. Generate a new proposal instead."
            )

        if pending.status in ("applied", "cancelled"):
            raise CodingProposalStaleError(
                f"This coding proposal has already been {pending.status}."
            )

        if (
            pending.based_on_requirements_approved_at != project.approved_at
            or pending.based_on_design_approved_at != project.design_approved_at
        ):
            now = _utc_now_iso()
            pending.stale = True
            pending.status = "stale"
            pending.stale_reason = (
                "Requirements or design approval changed after this proposal was generated."
            )
            pending.updated_at = now
            if pending.task_id in project.coding_task_states:
                project.coding_task_states[pending.task_id].status = "stale"
                project.coding_task_states[pending.task_id].stale_reason = pending.stale_reason
            _refresh_overall_coding_status(project)
            _write_project_atomic(project, factory_root)
            raise CodingProposalStaleError(pending.stale_reason)

        # Pre-check existing workspace files requiring explicit overwrite confirmation
        unconfirmed_existing: List[str] = []
        for item in pending.files:
            try:
                resolved = validate_and_resolve_path(item.path, workspace_root=ws_root, for_write=True)
                canonical = resolved.relative_to(ws_root.resolve()).as_posix()
                if resolved.exists() and canonical not in confirmed_overwrite_set:
                    unconfirmed_existing.append(canonical)
            except Exception:
                # Defer invalid/excluded/traversal path failures to the write phase so exact errors are reported cleanly
                continue

        if unconfirmed_existing:
            raise OverwriteConfirmationRequiredError(
                message=(
                    "Existing workspace file(s) require explicit overwrite confirmation before applying changes: "
                    + ", ".join(unconfirmed_existing)
                ),
                existing_files=unconfirmed_existing,
                project=project,
            )

        # Execute each proposed write strictly through app.workspace safeguards
        applied_results: List[AppliedFileResult] = []
        failed_results: List[AppliedFileResult] = []
        skipped_paths: List[str] = []
        now = _utc_now_iso()
        failure_exc: Optional[Exception] = None

        _reconcile_coding_task_states(project)
        task_state = project.coding_task_states[pending.task_id]

        for idx, item in enumerate(pending.files):
            try:
                resolved = validate_and_resolve_path(
                    item.path,
                    workspace_root=ws_root,
                    for_write=True,
                )
                canonical = resolved.relative_to(ws_root.resolve()).as_posix()
                allow_overwrite = canonical in confirmed_overwrite_set

                written_rel, operation, size_bytes = write_workspace_file(
                    rel_path_str=item.path,
                    content=item.content,
                    overwrite=allow_overwrite,
                    workspace_root=ws_root,
                )
                applied_results.append(
                    AppliedFileResult(
                        path=written_rel,
                        change_type=item.change_type,
                        operation=operation,  # type: ignore[arg-type]
                        bytes_written=size_bytes,
                        reason=item.reason,
                    )
                )
            except Exception as exc:
                failure_exc = exc
                failed_results.append(
                    AppliedFileResult(
                        path=item.path,
                        change_type=item.change_type,
                        reason=item.reason,
                        error=str(exc),
                    )
                )
                skipped_paths = [rem.path for rem in pending.files[idx + 1 :]]
                break

        if failure_exc is not None:
            apply_status = "partial_failure" if applied_results else "failed"
            pending.status = apply_status
            pending.updated_at = now
            pending.applied_files = applied_results
            pending.failed_files = failed_results
            pending.skipped_files = skipped_paths

            task_state.status = apply_status
            task_state.last_updated_at = now
            task_state.files_changed = [res.path for res in applied_results]
            task_state.applied_file_results = applied_results
            task_state.failed_files = failed_results
            task_state.skipped_files = skipped_paths
            task_state.last_error = str(failure_exc)

            project.coding_status = apply_status
            project.current_stage = "coding"
            project.updated_at = now
            _write_project_atomic(project, factory_root)

            summary_msg = (
                f"Partially applied task '{pending.task_id}': wrote {len(applied_results)} file(s), "
                f"failed on '{failed_results[0].path}' ({failed_results[0].error}). "
                "Task was NOT marked complete."
                if applied_results
                else f"Failed to apply task '{pending.task_id}' on '{failed_results[0].path}': {failed_results[0].error}"
            )
            raise CodingApplyError(
                message=summary_msg,
                status_code=_map_workspace_write_error_status(failure_exc),
                apply_status=apply_status,
                applied_files=applied_results,
                failed_files=failed_results,
                skipped_files=skipped_paths,
                project=project,
            )

        # Complete success across all proposed files
        pending.status = "applied"
        pending.applied_at = now
        pending.updated_at = now
        pending.applied_files = applied_results
        pending.failed_files = []
        pending.skipped_files = []

        project.coding_history = (project.coding_history + [pending.model_copy(deep=True)])[
            -MAX_CODING_HISTORY_ITEMS:
        ]
        project.pending_coding_proposal = None

        task_state.status = "applied"
        task_state.active_proposal_id = None
        task_state.last_updated_at = now
        task_state.last_applied_at = now
        task_state.files_changed = [res.path for res in applied_results]
        task_state.applied_file_results = applied_results
        task_state.failed_files = []
        task_state.skipped_files = []
        task_state.last_error = None
        task_state.stale_reason = None

        project.current_stage = "coding"
        project.next_stage = "testing"
        project.next_stage_status = "not_implemented_in_phase_3"
        project.next_stage_note = (
            f"Changes applied for {pending.task_id}! Testing is the next planned stage and is not implemented in Phase 3."
        )
        _refresh_overall_coding_status(project)
        project.updated_at = now
        _write_project_atomic(project, factory_root)

        return ApplyCodingProposalResponse(
            status="applied",
            detail=(
                f"Applied {len(applied_results)} file change(s) for task '{pending.task_id}' "
                f"({pending.task_title})."
            ),
            proposal_id=clean_proposal_id,
            task_id=pending.task_id,
            applied_files=applied_results,
            failed_files=[],
            skipped_files=[],
            project=project,
        )


# ---------------------------------------------------------------------------
# Requirements Analyst Specialist Role (Configured Gemini Model)
# ---------------------------------------------------------------------------

REQUIREMENTS_ANALYST_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Requirements Analyst role, a specialist software analysis role "
    "operating on the configured Gemini model.\n"
    "Your task is to analyze the user's project name and software idea and produce a clear, "
    "honest, structured Phase 1 requirements draft.\n\n"
    "Strict Rules:\n"
    "1. Ground every statement in the user's stated project name and software idea.\n"
    "2. NEVER invent unprovided facts (such as specific technologies, user counts, deadlines, "
    "budgets, hardware, or compliance rules) as confirmed facts.\n"
    "3. Whenever important details are missing or uncertain (such as authentication, platform, "
    "storage, integrations, offline vs. online use, or roles), place them explicitly in "
    "`assumptions` (marked as tentative) or `open_questions` for the user to clarify.\n"
    "4. Do NOT output code, file layouts, architecture blueprints, or fake implementation claims.\n"
    "5. Return ONLY valid JSON matching the requested schema containing: "
    "`problem_statement` (string), `intended_users` (list of strings), "
    "`functional_requirements` (list of strings), `non_functional_requirements` (list of strings), "
    "`assumptions` (list of strings), and `open_questions` (list of strings)."
)


def _extract_response_text(response: Any) -> str:
    """Safely extract text content from a Gemini response object."""
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    candidates = getattr(response, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        parts = getattr(content, "parts", None) or []
        combined = "".join(
            p.text for p in parts if isinstance(getattr(p, "text", None), str)
        ).strip()
        if combined:
            return combined

    return ""


def _strip_json_fences(raw_text: str) -> str:
    """Strip optional markdown ```json fences around JSON text."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def _parse_structured_output(
    response: Any,
    model_cls: type[BaseModel],
    completeness_fn: Any,
    role_label: str,
) -> Any:
    """
    Shared strict parser and Pydantic validator for specialist Factory Gemini roles.
    Raises FactoryOutputError on empty, malformed, incomplete, or invalid-type responses.
    """
    parsed_obj = getattr(response, "parsed", None)
    if isinstance(parsed_obj, model_cls):
        completeness_fn(parsed_obj)
        return parsed_obj
    if isinstance(parsed_obj, dict):
        try:
            validated = model_cls.model_validate(parsed_obj)
            completeness_fn(validated)
            return validated
        except (ValidationError, ValueError) as exc:
            raise FactoryOutputError(
                f"The {role_label} returned an incomplete or invalid structure. Please try again."
            ) from exc

    raw_text = _extract_response_text(response)
    if not raw_text:
        raise FactoryOutputError(
            f"The {role_label} returned an empty response. Please try again."
        )

    cleaned_json = _strip_json_fences(raw_text)
    try:
        payload = json.loads(cleaned_json)
    except json.JSONDecodeError as exc:
        raise FactoryOutputError(
            f"The {role_label} did not return valid structured JSON. Please try again."
        ) from exc

    if not isinstance(payload, dict):
        raise FactoryOutputError(
            f"The {role_label} returned an unexpected response format instead of a JSON object."
        )

    try:
        validated = model_cls.model_validate(payload)
        completeness_fn(validated)
        return validated
    except (ValidationError, ValueError) as exc:
        raise FactoryOutputError(
            f"The {role_label} output failed validation: {exc}"
        ) from exc


_TRANSIENT_ATTEMPTS_PER_MODEL = 2

_TRANSIENT_EXC_TYPE_NAMES = {
    "remoteprotocolerror",
    "readtimeout",
    "connecttimeout",
    "writetimeout",
    "pooltimeout",
    "timeoutexception",
    "connecterror",
    "readerror",
    "writeerror",
    "networkerror",
    "transporterror",
    "protocolerror",
    "remotedisconnected",
    "sslerror",
}

_TRANSIENT_MESSAGE_MARKERS = (
    "unexpected_eof_while_reading",
    "eof occurred in violation of protocol",
    "server disconnected without sending a response",
    "remoteprotocolerror",
    "connection aborted",
    "connection reset",
    "broken pipe",
    "timed out",
    "timeout",
)


def _is_transient_transport_error(exc: Exception) -> bool:
    """Identify retryable TLS, socket, protocol EOF, or timeout errors."""
    current: Optional[BaseException] = exc
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        if isinstance(
            current,
            (
                ssl.SSLError,
                TimeoutError,
                ConnectionResetError,
                ConnectionAbortedError,
                BrokenPipeError,
            ),
        ):
            return True
        if type(current).__name__.lower() in _TRANSIENT_EXC_TYPE_NAMES:
            return True
        msg = str(current).lower()
        if any(marker in msg for marker in _TRANSIENT_MESSAGE_MARKERS):
            return True
        current = current.__cause__ or current.__context__
    return False


async def _invoke_structured_gemini_role(
    *,
    role_label: str,
    system_instruction: str,
    prompt: str,
    response_schema: type[BaseModel],
    parser_fn: Any,
) -> Any:
    """
    Invoke the configured Gemini model for a Factory specialist role with structured output,
    transient TLS/network retries using fresh HTTP clients, fallback model handling,
    strict validation, and secret redaction.
    """
    api_key, models_to_try = get_gemini_config()

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    last_error_detail: Optional[str] = None
    last_status_code: int = 502

    for model_name in models_to_try:
        for attempt in range(1, _TRANSIENT_ATTEMPTS_PER_MODEL + 1):
            try:
                client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(timeout=60000),
                )
                logger.info(
                    f"{role_label} invoking configured model: {model_name} (attempt {attempt}/{_TRANSIENT_ATTEMPTS_PER_MODEL})"
                )
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=[types.Content(role="user", parts=[types.Part.from_text(text=prompt)])],
                    config=config,
                )
                return parser_fn(response)

            except FactoryOutputError:
                raise

            except (errors.APIError, errors.ClientError, errors.ServerError) as exc:
                raw_err = str(exc.message) if hasattr(exc, "message") and exc.message else str(exc)
                err_text = redact_secret(raw_err, api_key)
                logger.warning(f"{role_label} model {model_name} API error: {err_text}")

                if "401" in err_text or "INVALID_ARGUMENT" in err_text or "API_KEY_INVALID" in err_text:
                    raise FactoryUpstreamError(
                        "Invalid or unauthorized API key. Please verify your GEMINI_API_KEY.",
                        status_code=401,
                    ) from exc
                if "429" in err_text or "RESOURCE_EXHAUSTED" in err_text:
                    raise FactoryUpstreamError(
                        "Gemini rate limit reached. Please wait a few moments before trying again.",
                        status_code=429,
                    ) from exc
                if "404" in err_text or "NOT_FOUND" in err_text:
                    last_status_code = 502
                    last_error_detail = f"Configured model '{model_name}' was unavailable."
                    break
                if "503" in err_text or "UNAVAILABLE" in err_text or "high demand" in err_text:
                    last_status_code = 503
                    last_error_detail = "The AI service is currently busy. Please try again shortly."
                    break

                raise FactoryUpstreamError(
                    f"Gemini API returned an error: {err_text}",
                    status_code=502,
                ) from exc

            except Exception as exc:
                err_text = redact_secret(str(exc), api_key)
                is_transient = _is_transient_transport_error(exc)
                if is_transient:
                    logger.warning(
                        f"{role_label} transient connection error on {model_name} (attempt {attempt}/{_TRANSIENT_ATTEMPTS_PER_MODEL}): {err_text}"
                    )
                    if "timed out" in err_text.lower() or "timeout" in err_text.lower():
                        last_status_code = 504
                        last_error_detail = f"The request to the {role_label} timed out. Please try again."
                    else:
                        last_status_code = 503
                        last_error_detail = (
                            f"Temporary network/TLS connection interruption while contacting Gemini for {role_label.lower()}. "
                            "Please click Generate again."
                        )
                    if attempt < _TRANSIENT_ATTEMPTS_PER_MODEL:
                        await asyncio.sleep(0.35 * attempt)
                        continue
                    break

                logger.error(f"{role_label} error on model {model_name}: {err_text}")
                raise FactoryUpstreamError(
                    f"An error occurred while contacting the AI service for {role_label.lower()}. Please try again.",
                    status_code=500,
                ) from exc

    raise FactoryUpstreamError(
        last_error_detail or f"Unable to complete {role_label.lower()} with the configured AI service.",
        status_code=last_status_code,
    )


def parse_and_validate_analyst_output(response: Any) -> RequirementsDraft:
    """Parse and strictly validate Gemini's Requirements Analyst output."""
    return _parse_structured_output(
        response=response,
        model_cls=RequirementsDraft,
        completeness_fn=validate_analyst_draft_completeness,
        role_label="Requirements Analyst",
    )


async def generate_requirements_draft(
    project_name: str,
    project_idea: str,
) -> RequirementsDraft:
    """Run the Requirements Analyst role using PyCraft's configured Gemini integration."""
    clean_name = _clean_text_value(project_name, "name", MAX_PROJECT_NAME_LEN)
    clean_idea = _clean_text_value(project_idea, "idea", MAX_IDEA_LEN)

    prompt = (
        f"Project Name: {clean_name}\n\n"
        f"Software Idea:\n{clean_idea}\n\n"
        "Please analyze this software idea and produce the structured Phase 1 requirements draft."
    )

    return await _invoke_structured_gemini_role(
        role_label="Requirements Analyst",
        system_instruction=REQUIREMENTS_ANALYST_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=RequirementsDraft,
        parser_fn=parse_and_validate_analyst_output,
    )


# ---------------------------------------------------------------------------
# Design Agent Specialist Role (Phase 2 — Same Configured Gemini Model)
# ---------------------------------------------------------------------------

DESIGN_AGENT_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Design Agent role, a specialist software architecture and implementation "
    "planning role operating on the configured Gemini model.\n"
    "Your task is to read a project's APPROVED requirements and produce a clear, realistic "
    "design proposal and ordered implementation task plan.\n\n"
    "Strict Rules:\n"
    "1. Ground your entire design in the exact approved requirements provided.\n"
    "2. NEVER invent unprovided confirmed requirements. Any unstated technical choices or "
    "trade-offs (such as specific databases, hosting, UI frameworks, or auth mechanisms) "
    "must be placed transparently in `assumptions` or `decisions_requiring_review`.\n"
    "3. Do NOT write source code, create files, or pretend implementation work is done.\n"
    "4. Provide:\n"
    "   - `design_summary`: clear summary of the proposed architecture.\n"
    "   - `components`: list of objects `{ \"name\": ..., \"responsibility\": ... }`.\n"
    "   - `data_flow`: ordered list of step-by-step strings showing how data flows between components.\n"
    "   - `implementation_tasks`: ordered list of objects `{ \"id\": \"TASK-1\", \"description\": ..., "
    "\"acceptance_criteria\": [...], \"dependencies\": [...] }` with unique stable task IDs and valid dependency IDs.\n"
    "   - `risks`: list of technical/project risks.\n"
    "   - `assumptions`: list of tentative technical assumptions.\n"
    "   - `decisions_requiring_review`: list of design choices for the user to approve or adjust.\n"
    "   - `mermaid_diagram`: optional plain-text Mermaid diagram source (e.g. `flowchart TD ...`) or null.\n"
    "5. Keep descriptions clear and concise (aim for 3-6 focused components, 4-7 ordered tasks with crisp acceptance criteria, and a compact Mermaid diagram or null) for fast review.\n"
    "6. Return ONLY valid JSON matching the requested schema."
)


def parse_and_validate_design_output(response: Any) -> DesignDraft:
    """Parse and strictly validate Gemini's Design Agent output."""
    return _parse_structured_output(
        response=response,
        model_cls=DesignDraft,
        completeness_fn=validate_design_output_completeness,
        role_label="Design Agent",
    )


def _format_approved_requirements_prompt(
    project_name: str,
    project_idea: str,
    reqs: RequirementsDraft,
) -> str:
    """Serialize approved requirements cleanly into the Design Agent prompt."""
    def fmt_list(items: List[str]) -> str:
        return "\n".join(f"- {item}" for item in items) if items else "- (None)"

    return (
        f"Project Name: {project_name}\n\n"
        f"Original Idea:\n{project_idea}\n\n"
        "Approved Requirements:\n"
        f"Problem Statement:\n{reqs.problem_statement}\n\n"
        f"Intended Users:\n{fmt_list(reqs.intended_users)}\n\n"
        f"Functional Requirements:\n{fmt_list(reqs.functional_requirements)}\n\n"
        f"Non-Functional Requirements:\n{fmt_list(reqs.non_functional_requirements)}\n\n"
        f"Approved Assumptions:\n{fmt_list(reqs.assumptions)}\n\n"
        f"Open Questions Noted in Requirements:\n{fmt_list(reqs.open_questions)}\n\n"
        "Generate a structured software design proposal and ordered implementation task plan "
        "strictly grounded in these approved requirements."
    )


async def generate_design_draft(
    project_name: str,
    project_idea: str,
    approved_requirements: RequirementsDraft,
) -> DesignDraft:
    """Run the Design Agent role using PyCraft's configured Gemini integration."""
    clean_name = _clean_text_value(project_name, "name", MAX_PROJECT_NAME_LEN)
    clean_idea = _clean_text_value(project_idea, "idea", MAX_IDEA_LEN)
    prompt = _format_approved_requirements_prompt(clean_name, clean_idea, approved_requirements)

    return await _invoke_structured_gemini_role(
        role_label="Design Agent",
        system_instruction=DESIGN_AGENT_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=DesignDraft,
        parser_fn=parse_and_validate_design_output,
    )


# ---------------------------------------------------------------------------
# Coding Agent Specialist Role (Phase 3 — Same Configured Gemini Model)
# ---------------------------------------------------------------------------

CODING_AGENT_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Coding Agent role, a specialist software implementation role "
    "operating on the configured Gemini model.\n"
    "Your job is to prepare a clean, focused, reviewable code change proposal for ONLY the ONE "
    "selected implementation task from an approved design.\n\n"
    "Strict Rules:\n"
    "1. Work strictly within the approved requirements, approved design, selected task, and safely read workspace files provided.\n"
    "2. Do NOT alter requirements, the approved design, or the task plan.\n"
    "3. You are ONLY preparing a pending proposal for human review — NEVER claim files were already written, tests were run, or shell commands executed.\n"
    "4. Make the smallest focused changes needed for the selected task.\n"
    "5. Follow workspace safety rules strictly:\n"
    f"   - Maximum {MAX_CODING_PROPOSAL_FILES} files per proposal.\n"
    "   - Use ONLY clean workspace-relative paths (e.g. 'src/app.py', 'index.html'). NEVER use absolute paths, '..', hidden dotfiles (like .env, .git), credentials, or binary files.\n"
    "   - Set `change_type` to 'update' if the file path is already listed under Existing Workspace Files, or 'create' if it is a new file.\n"
    "   - Provide COMPLETE, working UTF-8 file contents for every proposed file (never placeholders or ellipsis like '# ... rest unchanged ...').\n"
    "6. Keep explanations crisp and practical:\n"
    "   - `approach_summary`: brief overview of the implementation approach for this task.\n"
    "   - `files`: list of `{ \"path\", \"change_type\", \"content\", \"reason\" }`.\n"
    "   - `notes`: optional short notes for the reviewer (e.g. manual checks or next task hooks).\n"
    "7. Return ONLY valid JSON matching the requested schema."
)


def parse_and_validate_coding_output(response: Any) -> CodingProposalDraft:
    """Parse and strictly validate Gemini's Coding Agent output."""
    return _parse_structured_output(
        response=response,
        model_cls=CodingProposalDraft,
        completeness_fn=validate_coding_proposal_completeness,
        role_label="Coding Agent",
    )


def _format_coding_prompt(
    project: FactoryProject,
    task: ImplementationTask,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
) -> str:
    """Assemble strict approved context and safe workspace contents for the Coding Agent."""
    reqs = project.requirements
    design = project.design
    assert reqs is not None and design is not None

    def fmt_list(items: List[str]) -> str:
        return "\n".join(f"- {item}" for item in items) if items else "- (None)"

    components_text = "\n".join(
        f"- {c.name}: {c.responsibility}" for c in design.components
    )
    tasks_overview = "\n".join(
        f"- {t.id}{' [SELECTED]' if t.id == task.id else ''}: {t.description}"
        for t in design.implementation_tasks
    )

    workspace_listing = (
        "\n".join(f"- {p}" for p in all_workspace_files[:50])
        if all_workspace_files
        else "- (Workspace is currently empty)"
    )

    if context_files:
        file_blocks = []
        for path, content in context_files.items():
            file_blocks.append(f"--- BEGIN WORKSPACE FILE: {path} ---\n{content}\n--- END WORKSPACE FILE: {path} ---")
        context_text = "\n\n".join(file_blocks)
    else:
        context_text = "(No existing readable workspace files yet.)"

    task_title = _derive_task_title(task.description)
    deps_text = ", ".join(task.dependencies) if task.dependencies else "None"

    return (
        f"Project Name: {project.name}\n\n"
        "Approved Requirements Summary:\n"
        f"Problem Statement: {reqs.problem_statement}\n"
        f"Intended Users:\n{fmt_list(reqs.intended_users)}\n"
        f"Functional Requirements:\n{fmt_list(reqs.functional_requirements)}\n"
        f"Non-Functional Requirements:\n{fmt_list(reqs.non_functional_requirements)}\n\n"
        "Approved Design Overview:\n"
        f"Design Summary: {design.design_summary}\n"
        f"Components:\n{components_text}\n"
        f"Data Flow:\n{fmt_list(design.data_flow)}\n"
        f"Ordered Task Plan:\n{tasks_overview}\n\n"
        "=== SELECTED TASK FOR THIS PROPOSAL ===\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task_title}\n"
        f"Task Description: {task.description}\n"
        f"Dependencies: {deps_text}\n"
        f"Acceptance Criteria:\n{fmt_list(task.acceptance_criteria)}\n\n"
        "=== EXISTING WORKSPACE FILES ===\n"
        f"{workspace_listing}\n\n"
        "=== SAFELY READ WORKSPACE FILE CONTENTS ===\n"
        f"{context_text}\n\n"
        f"Prepare a focused change proposal implementing ONLY task '{task.id}'."
    )


async def generate_coding_proposal_draft(
    project: FactoryProject,
    task: ImplementationTask,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
) -> CodingProposalDraft:
    """Run the Coding Agent specialist role on approved project context and safe workspace reads."""
    prompt = _format_coding_prompt(
        project=project,
        task=task,
        all_workspace_files=all_workspace_files,
        context_files=context_files,
    )
    return await _invoke_structured_gemini_role(
        role_label="Coding Agent",
        system_instruction=CODING_AGENT_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=CodingProposalDraft,
        parser_fn=parse_and_validate_coding_output,
    )
