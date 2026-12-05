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
import importlib.util
import json
import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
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
MAX_TEST_CASES = 30
MAX_TEST_RUN_HISTORY = 15
TEST_EXECUTION_TIMEOUT_SECONDS = 20
MAX_TEST_OUTPUT_CHARS = 16000
MAX_DEBUGGING_HISTORY_ITEMS = 10
MAX_DEBUG_EVIDENCE_EXCERPT_CHARS = 8000
MAX_DOC_CONTEXT_FILES = 15
MAX_DOC_CONTEXT_BYTES = 96 * 1024
MAX_DOC_HISTORY_ITEMS = 10
DEFAULT_DOC_TARGET_PATH = "README.md"
EXECUTION_WARNING_NOTICE = (
    "Approving this test run executes the displayed command directly inside your "
    "configured workspace directory (without shell interpretation). Workspace path "
    "restrictions are not a full operating-system sandbox."
)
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


class TestingStaleError(Exception):
    """Raised when attempting to approve or execute a stale Phase 4 test plan or test files."""


class TestExecutionBlockedError(Exception):
    """Raised when a test execution request violates preset allowlist, approval, or runner constraints."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class DebuggingBlockedError(Exception):
    """Raised when Debugging investigation or repair apply violates eligibility or stale rules."""

    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


class DocumentationBlockedError(Exception):
    """Raised when Documentation generation, edit, cancel, or save violates stage/stale rules."""

    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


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


_SECRET_TOKEN_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Google/Gemini API key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("API key token", re.compile(r"\b(?:sk|rk|pk)-(?:live|test|proj|[A-Za-z0-9])[A-Za-z0-9_-]{14,}\b")),
    ("GitHub personal access token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[0-9A-Za-z]{20,}\b")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[0-9A-Za-z_]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
)

_SECRET_ASSIGNMENT_REGEX = re.compile(
    r"(?i)\b(GEMINI_API_KEY|API_KEY|SECRET_KEY|ACCESS_TOKEN|AUTH_TOKEN|PASSWORD)\b\s*[:=]\s*['\"]?([^\s'\"`<>]{12,})['\"]?"
)
_SAFE_PLACEHOLDER_PREFIXES = (
    "your_",
    "your-",
    "replace_",
    "example",
    "placeholder",
    "[redacted",
    "changeme",
    "xxx",
    "dummy",
    "fake_",
    "test_",
)

_MACHINE_PATH_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Windows drive path", re.compile(r"\b[A-Za-z]:\\(?:Users|Windows|Program Files|[^\s\\/:*?\"<>|]+\\[^\s`\"']*)")),
    ("Windows forward-slash drive path", re.compile(r"\b[A-Za-z]:/(?:Users|Windows|Program Files|[^\s/`\"']+)")),
    ("UNC network path", re.compile(r"\\\\[A-Za-z0-9_.-]+\\[^\s`\"']+")),
    ("POSIX user home path", re.compile(r"(?<![A-Za-z0-9_.-])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s`\"']*)?")),
)


def _scrub_secrets_and_machine_paths(
    text: str,
    workspace_root: Optional[Path] = None,
) -> str:
    """Scrub configured secrets, token strings, and local machine paths from prompt evidence."""
    if not text:
        return ""
    cleaned = text
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and api_key.lower() not in _PLACEHOLDER_KEYS:
        cleaned = redact_secret(cleaned, api_key)

    for root_candidate in (workspace_root, _PROJECT_ROOT, Path.home()):
        if root_candidate is None:
            continue
        for variant in {str(root_candidate), root_candidate.as_posix()}:
            if variant and len(variant) >= 4:
                cleaned = cleaned.replace(variant, "workspace")

    for _, pat in _SECRET_TOKEN_REGEXES:
        cleaned = pat.sub("[REDACTED]", cleaned)

    def _scrub_assign(match: re.Match[str]) -> str:
        val = match.group(2)
        if val.lower().startswith(_SAFE_PLACEHOLDER_PREFIXES) or val.startswith("$"):
            return match.group(0)
        return f"{match.group(1)}=[REDACTED]"

    cleaned = _SECRET_ASSIGNMENT_REGEX.sub(_scrub_assign, cleaned)
    for _, pat in _MACHINE_PATH_REGEXES:
        cleaned = pat.sub("<workspace-path>", cleaned)
    return cleaned


def _find_secret_or_machine_path_issue(
    text: str,
    workspace_root: Optional[Path] = None,
) -> Optional[str]:
    """Return a descriptive error string if text contains secret-like values or machine-specific paths."""
    if not text:
        return None

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key and api_key.lower() not in _PLACEHOLDER_KEYS and len(api_key) >= 8 and api_key in text:
        return "Generated or edited documentation cannot include the configured API key value."

    for label, pat in _SECRET_TOKEN_REGEXES:
        if pat.search(text):
            return f"Documentation cannot expose secret-like credential values ({label})."

    for match in _SECRET_ASSIGNMENT_REGEX.finditer(text):
        val = match.group(2)
        if not (val.lower().startswith(_SAFE_PLACEHOLDER_PREFIXES) or val.startswith("$")):
            return f"Documentation cannot include real credential/password values for '{match.group(1)}'."

    roots_to_check = [Path.home(), _PROJECT_ROOT]
    if workspace_root is not None:
        roots_to_check.append(workspace_root)
    for r in roots_to_check:
        for variant in {str(r), r.as_posix()}:
            if variant and len(variant) >= 4 and variant in text:
                return "Documentation cannot expose machine-specific absolute directory paths."

    for label, pat in _MACHINE_PATH_REGEXES:
        if pat.search(text):
            return f"Documentation cannot contain machine-specific absolute paths ({label}). Use workspace-relative paths instead."

    return None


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


class TestCaseSpec(BaseModel):
    """Single traceable test case generated by the Phase 4 Testing Agent."""

    id: str = Field(..., description="Stable test case identifier, e.g. 'TC-1'.")
    title: str = Field(..., description="Short readable summary of the test case.")
    requirement_or_task_ref: str = Field(
        ..., description="Requirement ID/text or Design task ID covered by this test case."
    )
    setup_inputs: List[str] = Field(
        default_factory=list, description="Preconditions, test data, or setup inputs."
    )
    steps: List[str] = Field(..., description="Ordered verification steps or test method.")
    expected_result: str = Field(..., description="Expected observable outcome.")
    priority: Literal["high", "medium", "low"] = Field(default="medium")
    test_type: Literal["manual", "automated"] = Field(default="automated")

    @field_validator("id", mode="before")
    @classmethod
    def _validate_id(cls, v: Any) -> str:
        clean_id = _clean_text_value(v, "test_case.id", MAX_TASK_ID_LEN, allow_empty=False)
        if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$", clean_id):
            raise ValueError(
                "Test case ID must contain only letters, numbers, '.', '_', or '-'."
            )
        return clean_id

    @field_validator("title", mode="before")
    @classmethod
    def _validate_title(cls, v: Any) -> str:
        return _clean_text_value(v, "test_case.title", 240, allow_empty=False)

    @field_validator("requirement_or_task_ref", mode="before")
    @classmethod
    def _validate_ref(cls, v: Any) -> str:
        return _clean_text_value(v, "test_case.requirement_or_task_ref", 300, allow_empty=False)

    @field_validator("expected_result", mode="before")
    @classmethod
    def _validate_expected(cls, v: Any) -> str:
        return _clean_text_value(v, "test_case.expected_result", MAX_ITEM_LEN, allow_empty=False)

    @field_validator("setup_inputs", "steps", mode="before")
    @classmethod
    def _validate_case_lists(cls, v: Any, info: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, f"test_case.{info.field_name}")


class TestingPlanDraft(BaseModel):
    """Structured test plan (and optional proposed test files) produced by the Testing Agent."""

    test_objective: str = Field(..., description="Overall objective of testing this task/feature.")
    summary: str = Field(..., description="Concise testing strategy grounded in approved docs.")
    test_cases: List[TestCaseSpec] = Field(
        ..., description="Traceable test cases covering acceptance criteria and requirements."
    )
    proposed_test_files: List[ProposedFileChange] = Field(
        default_factory=list,
        description="Optional automated test files proposed for user review (never written automatically).",
    )
    notes: List[str] = Field(default_factory=list)

    @field_validator("test_objective", "summary", mode="before")
    @classmethod
    def _validate_text_fields(cls, v: Any, info: Any) -> str:
        return _clean_text_value(v, info.field_name, MAX_IDEA_LEN, allow_empty=False)

    @field_validator("test_cases", mode="before")
    @classmethod
    def _validate_test_cases(cls, v: Any) -> List[Any]:
        if not isinstance(v, list):
            raise ValueError("Field 'test_cases' must be a list.")
        if not v:
            raise ValueError("Test plan must contain at least one test case.")
        if len(v) > MAX_TEST_CASES:
            raise ValueError(f"Test plan cannot exceed {MAX_TEST_CASES} test cases.")
        return v

    @field_validator("proposed_test_files", mode="before")
    @classmethod
    def _validate_proposed_test_files(cls, v: Any) -> List[Any]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("Field 'proposed_test_files' must be a list.")
        if len(v) > MAX_CODING_PROPOSAL_FILES:
            raise ValueError(
                f"Proposed test files cannot exceed {MAX_CODING_PROPOSAL_FILES} files."
            )
        return v

    @field_validator("notes", mode="before")
    @classmethod
    def _validate_notes(cls, v: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, "notes")


class TestRunnerPreset(BaseModel):
    """Allowlisted safe test command preset appropriate to the detected project stack."""

    preset_id: str
    label: str
    stack: str
    command_display: str
    working_dir: str = "."
    available: bool = True
    unavailable_reason: Optional[str] = None
    execution_notice: str = EXECUTION_WARNING_NOTICE


class TestPresetsResponse(BaseModel):
    """Detected project stack and allowlisted presets without executing any command."""

    detected_stack: str
    execution_supported: bool
    reason: str
    discovered_test_files: List[str] = Field(default_factory=list)
    presets: List[TestRunnerPreset] = Field(default_factory=list)


class TestPlanRecord(BaseModel):
    """Persisted Phase 4 test plan linked to approved requirements, design, task, and code state."""

    plan_id: str
    plan_hash: str
    task_id: str
    task_title: str
    test_objective: str
    summary: str
    test_cases: List[TestCaseSpec]
    notes: List[str] = Field(default_factory=list)
    context_files_read: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    approved: bool = False
    approved_at: Optional[str] = None
    based_on_requirements_approved_at: Optional[str] = None
    based_on_design_approved_at: Optional[str] = None
    code_fingerprint: Optional[str] = None
    stale: bool = False
    stale_reason: Optional[str] = None


class TestRunRecord(BaseModel):
    """Captured outcome of a single explicitly approved test execution."""

    run_id: str
    plan_id: str
    task_id: str
    preset_id: str
    command_display: str
    working_dir: str
    started_at: str
    finished_at: str
    duration_ms: int
    status: Literal["passed", "failed", "timed_out", "not_run"]
    exit_code: Optional[int] = None
    timed_out: bool = False
    output_truncated: bool = False
    stdout: str = ""
    stderr: str = ""
    detail: str = ""
    workspace_fingerprint: Optional[str] = None
    stale: bool = False
    stale_reason: Optional[str] = None


class TestingState(BaseModel):
    """Phase 4 Testing workflow state stored cleanly inside FactoryProject."""

    role: str = Field(default="Testing Agent")
    status: Literal[
        "plan_needed",
        "plan_ready",
        "test_files_awaiting_approval",
        "ready_to_run",
        "running",
        "passed",
        "failed",
        "timed_out",
        "not_run",
        "stale",
    ] = Field(default="plan_needed")
    selected_task_id: Optional[str] = Field(default=None)
    current_plan: Optional[TestPlanRecord] = Field(default=None)
    pending_test_file_proposal: Optional[CodingProposalRecord] = Field(default=None)
    last_run: Optional[TestRunRecord] = Field(default=None)
    run_history: List[TestRunRecord] = Field(default_factory=list)
    applied_test_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_test_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_test_files: List[str] = Field(default_factory=list)
    last_file_error: Optional[str] = Field(default=None)
    stale: bool = Field(default=False)
    stale_reason: Optional[str] = Field(default=None)


class GenerateTestPlanRequest(BaseModel):
    task_id: str = Field(..., description="Approved design task ID or feature scope to test.")

    @field_validator("task_id", mode="before")
    @classmethod
    def _validate_task_id(cls, v: Any) -> str:
        return _clean_text_value(v, "task_id", MAX_TASK_ID_LEN, allow_empty=False)


class ApproveTestPlanRequest(BaseModel):
    plan_id: str = Field(..., description="Exact ID of the test plan being reviewed and approved.")
    approved: bool = Field(default=True)

    @field_validator("plan_id", mode="before")
    @classmethod
    def _validate_plan_id(cls, v: Any) -> str:
        return _clean_text_value(v, "plan_id", 64, allow_empty=False)


class CancelTestFilesRequest(BaseModel):
    proposal_id: Optional[str] = None


class ApproveTestFilesRequest(BaseModel):
    proposal_id: str = Field(..., description="Exact ID of the pending test file proposal.")
    approved: bool = Field(default=True)
    confirmed_overwrite_paths: List[str] = Field(default_factory=list)

    @field_validator("proposal_id", mode="before")
    @classmethod
    def _validate_proposal_id(cls, v: Any) -> str:
        return _clean_text_value(v, "proposal_id", 64, allow_empty=False)


class RunTestsRequest(BaseModel):
    plan_id: str = Field(..., description="Exact ID of the approved current test plan.")
    preset_id: str = Field(..., description="Allowlisted supported test runner preset ID.")
    working_dir: str = Field(
        default=".", description="Workspace-relative working directory inside workspace root."
    )
    expected_command: str = Field(
        ..., description="Exact displayed preset command reviewed and approved by the user."
    )
    approved_execution: bool = Field(
        default=False,
        description="Explicit per-run authorization acknowledging code execution inside the workspace.",
    )

    @field_validator("plan_id", "preset_id", "expected_command", mode="before")
    @classmethod
    def _validate_required_strings(cls, v: Any, info: Any) -> str:
        return _clean_text_value(v, info.field_name, 500, allow_empty=False)

    @field_validator("working_dir", mode="before")
    @classmethod
    def _validate_wd(cls, v: Any) -> str:
        if v is None:
            return "."
        return _clean_text_value(v, "working_dir", 300, allow_empty=False)


class DebuggingHypothesis(BaseModel):
    """Structured likely-cause candidate explicitly labeled as hypothesis vs proven cause."""

    hypothesis: str = Field(..., description="Possible root cause or failure mechanism.")
    confidence: Literal["high", "medium", "low"] = Field(default="medium")
    is_proven: bool = Field(
        default=False,
        description="True ONLY if directly proven by test output and inspected code; otherwise False.",
    )
    basis: str = Field(..., description="Concrete evidence or gap explaining why this cause is suspected.")

    @field_validator("hypothesis", "basis", mode="before")
    @classmethod
    def _validate_hypothesis_text(cls, v: Any, info: Any) -> str:
        return _clean_text_value(v, f"hypothesis.{info.field_name}", MAX_ITEM_LEN, allow_empty=False)


class DebuggingDiagnosisDraft(BaseModel):
    """Structured diagnosis and optional repair file changes returned by the Phase 5 Debugging Agent."""

    problem_summary: str = Field(..., description="Concise summary of the test failure or timeout.")
    observed_evidence: List[str] = Field(
        ..., description="Factual observations copied/grounded from saved test output or workspace files."
    )
    likely_cause_hypotheses: List[DebuggingHypothesis] = Field(
        ..., description="Likely cause(s), explicitly labeled as hypotheses unless directly proven."
    )
    affected_files: List[str] = Field(
        default_factory=list,
        description="Workspace-relative file path(s) involved in the issue, or [] if inconclusive.",
    )
    linked_requirement_refs: List[str] = Field(
        default_factory=list,
        description="Approved requirement IDs or statements affected by this failure.",
    )
    linked_task_ids: List[str] = Field(
        default_factory=list,
        description="Related approved design implementation task IDs (e.g. 'TASK-1').",
    )
    linked_test_case_ids: List[str] = Field(
        default_factory=list,
        description="Test case IDs (e.g. 'TC-1') from the saved test plan linked to this failure.",
    )
    recommended_repair: str = Field(
        ..., description="Recommended fix or next investigative step if evidence is insufficient."
    )
    verification_steps: List[str] = Field(
        ..., description="How the user can verify whether an applied repair resolved the failure."
    )
    confidence_notes: List[str] = Field(
        default_factory=list,
        description="Assumptions, missing context, or uncertainty notes needing user review.",
    )
    repair_files: List[ProposedFileChange] = Field(
        default_factory=list,
        description="Optional proposed file changes with complete proposed contents (never written automatically).",
    )

    @field_validator("problem_summary", "recommended_repair", mode="before")
    @classmethod
    def _validate_diag_text(cls, v: Any, info: Any) -> str:
        return _clean_text_value(v, info.field_name, MAX_IDEA_LEN, allow_empty=False)

    @field_validator(
        "observed_evidence",
        "affected_files",
        "linked_requirement_refs",
        "linked_task_ids",
        "linked_test_case_ids",
        "verification_steps",
        "confidence_notes",
        mode="before",
    )
    @classmethod
    def _validate_diag_lists(cls, v: Any, info: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, info.field_name)

    @field_validator("likely_cause_hypotheses", mode="before")
    @classmethod
    def _validate_hypotheses(cls, v: Any) -> List[Any]:
        if not isinstance(v, list) or not v:
            raise ValueError("Field 'likely_cause_hypotheses' must contain at least one hypothesis.")
        if len(v) > 15:
            raise ValueError("Field 'likely_cause_hypotheses' cannot exceed 15 items.")
        return v

    @field_validator("repair_files", mode="before")
    @classmethod
    def _validate_repair_files(cls, v: Any) -> List[Any]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("Field 'repair_files' must be a list.")
        if len(v) > MAX_CODING_PROPOSAL_FILES:
            raise ValueError(
                f"Repair proposal cannot exceed {MAX_CODING_PROPOSAL_FILES} files."
            )
        return v


class DebuggingDiagnosisRecord(BaseModel):
    """Persisted Phase 5 debugging diagnosis linked to one exact saved test run."""

    diagnosis_id: str
    run_id: str
    plan_id: Optional[str] = None
    task_id: Optional[str] = None
    test_status_investigated: Literal["failed", "timed_out"]
    test_exit_code: Optional[int] = None
    test_command_display: str = ""
    test_output_excerpt: str = ""
    problem_summary: str
    observed_evidence: List[str] = Field(default_factory=list)
    likely_cause_hypotheses: List[DebuggingHypothesis] = Field(default_factory=list)
    affected_files: List[str] = Field(default_factory=list)
    linked_requirement_refs: List[str] = Field(default_factory=list)
    linked_task_ids: List[str] = Field(default_factory=list)
    linked_test_case_ids: List[str] = Field(default_factory=list)
    recommended_repair: str
    verification_steps: List[str] = Field(default_factory=list)
    confidence_notes: List[str] = Field(default_factory=list)
    context_files_read: List[str] = Field(default_factory=list)
    created_at: str
    based_on_requirements_approved_at: Optional[str] = None
    based_on_design_approved_at: Optional[str] = None
    workspace_fingerprint: Optional[str] = None
    stale: bool = False
    stale_reason: Optional[str] = None


class DebuggingRepairProposalRecord(BaseModel):
    """Persisted Phase 5 repair proposal awaiting explicit user approval before workspace write."""

    proposal_id: str
    proposal_hash: str
    diagnosis_id: str
    run_id: str
    task_id: Optional[str] = None
    approach_summary: str
    files: List[ProposedFileChange]
    notes: List[str] = Field(default_factory=list)
    context_files_read: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    based_on_requirements_approved_at: Optional[str] = None
    based_on_design_approved_at: Optional[str] = None
    workspace_fingerprint: Optional[str] = None
    status: Literal[
        "pending_review", "applied", "partial_failure", "failed", "cancelled", "stale"
    ] = "pending_review"
    stale: bool = False
    stale_reason: Optional[str] = None
    applied_at: Optional[str] = None
    applied_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)


class DebuggingState(BaseModel):
    """Phase 5 Debugging workflow state stored cleanly inside FactoryProject."""

    role: str = Field(default="Debugging Agent")
    status: Literal[
        "unavailable",
        "ready_to_investigate",
        "diagnosis_ready",
        "repair_awaiting_approval",
        "repair_cancelled",
        "repair_applied",
        "partial_failure",
        "failed",
        "stale",
    ] = Field(default="unavailable")
    current_diagnosis: Optional[DebuggingDiagnosisRecord] = Field(default=None)
    pending_repair_proposal: Optional[DebuggingRepairProposalRecord] = Field(default=None)
    history: List[DebuggingDiagnosisRecord] = Field(default_factory=list)
    applied_repairs_history: List[DebuggingRepairProposalRecord] = Field(default_factory=list)
    applied_repair_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_repair_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_repair_files: List[str] = Field(default_factory=list)
    last_error: Optional[str] = Field(default=None)
    stale: bool = Field(default=False)
    stale_reason: Optional[str] = None


class InvestigateFailureRequest(BaseModel):
    run_id: Optional[str] = Field(
        default=None, description="Optional saved TestRunRecord ID to verify against current last_run."
    )
    focus_test_case_ids: List[str] = Field(
        default_factory=list, description="Optional list of failing test case IDs to focus on."
    )

    @field_validator("run_id", mode="before")
    @classmethod
    def _validate_run_id(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _clean_text_value(v, "run_id", 64, allow_empty=False)

    @field_validator("focus_test_case_ids", mode="before")
    @classmethod
    def _validate_focus_ids(cls, v: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, "focus_test_case_ids")


class CancelRepairProposalRequest(BaseModel):
    proposal_id: Optional[str] = None


class ApproveRepairProposalRequest(BaseModel):
    proposal_id: str = Field(..., description="Exact ID of the pending repair proposal.")
    approved: bool = Field(default=True)
    confirmed_overwrite_paths: List[str] = Field(default_factory=list)

    @field_validator("proposal_id", mode="before")
    @classmethod
    def _validate_prop_id(cls, v: Any) -> str:
        return _clean_text_value(v, "proposal_id", 64, allow_empty=False)


# ---------------------------------------------------------------------------
# Phase 6: Documentation Agent Models
# ---------------------------------------------------------------------------

class DocumentationDraft(BaseModel):
    """Structured documentation draft returned by the Phase 6 Documentation Agent."""

    title: str = Field(..., description="Concise project documentation title.")
    target_path: str = Field(
        default=DEFAULT_DOC_TARGET_PATH,
        description="Safe workspace-relative target path (e.g. 'README.md' or 'docs/GUIDE.md').",
    )
    summary: str = Field(..., description="Short summary of what this documentation covers.")
    markdown_content: str = Field(
        ...,
        description=(
            "Complete UTF-8 Markdown document covering: Project overview, Main features, Architecture & components, "
            "Setup & run instructions grounded in inspected files, Usage guide, Accurate tests & results summary, "
            "and Clearly labeled possible future improvements."
        ),
    )
    setup_verified_from_files: List[str] = Field(
        default_factory=list,
        description="Workspace files actually inspected to confirm setup/run instructions.",
    )
    unconfirmed_commands_notes: List[str] = Field(
        default_factory=list,
        description="Any setup/run commands or steps that could not be verified from workspace files.",
    )
    referenced_requirements: List[str] = Field(
        default_factory=list,
        description="Approved functional/non-functional requirement references covered.",
    )
    referenced_task_ids: List[str] = Field(
        default_factory=list,
        description="Implementation task IDs reflected in this document.",
    )
    referenced_test_run_id: Optional[str] = Field(
        default=None,
        description="Exact saved TestRunRecord ID cited, or None if no run exists.",
    )
    referenced_debugging_diagnosis_id: Optional[str] = Field(
        default=None,
        description="Exact saved DebuggingDiagnosisRecord ID cited, or None if none exists.",
    )

    @field_validator("title", mode="before")
    @classmethod
    def _validate_doc_title(cls, v: Any) -> str:
        return _clean_text_value(v, "title", MAX_PROJECT_NAME_LEN + 80, allow_empty=False)

    @field_validator("target_path", mode="before")
    @classmethod
    def _validate_doc_path_text(cls, v: Any) -> str:
        if v is None or (isinstance(v, str) and not v.strip()):
            return DEFAULT_DOC_TARGET_PATH
        return _clean_text_value(v, "target_path", 500, allow_empty=False)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_doc_summary(cls, v: Any) -> str:
        return _clean_text_value(v, "summary", MAX_IDEA_LEN, allow_empty=False)

    @field_validator("markdown_content", mode="before")
    @classmethod
    def _validate_doc_markdown(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Field 'markdown_content' must be a string.")
        if "\x00" in v:
            raise ValueError("Field 'markdown_content' cannot contain null bytes.")
        if not v.strip():
            raise ValueError("Field 'markdown_content' cannot be empty.")
        try:
            encoded = v.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("Field 'markdown_content' must be valid UTF-8 text.") from exc
        if len(encoded) > MAX_PROPOSAL_FILE_BYTES:
            max_kb = MAX_PROPOSAL_FILE_BYTES // 1024
            raise ValueError(f"Generated documentation exceeds maximum allowed size of {max_kb} KB.")
        return v

    @field_validator(
        "setup_verified_from_files",
        "unconfirmed_commands_notes",
        "referenced_requirements",
        "referenced_task_ids",
        mode="before",
    )
    @classmethod
    def _validate_doc_lists(cls, v: Any, info: Any) -> List[str]:
        if v is None:
            return []
        return _clean_string_list(v, info.field_name)

    @field_validator("referenced_test_run_id", "referenced_debugging_diagnosis_id", mode="before")
    @classmethod
    def _validate_optional_ref_ids(cls, v: Any, info: Any) -> Optional[str]:
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return None
        return _clean_text_value(v, info.field_name, 80, allow_empty=False)


class DocumentationProposalRecord(BaseModel):
    """Persisted Phase 6 documentation proposal saved with the Factory project until approved."""

    proposal_id: str
    proposal_hash: str
    target_path: str
    change_type: Literal["create", "update"] = "create"
    title: str
    summary: str
    markdown_content: str
    setup_verified_from_files: List[str] = Field(default_factory=list)
    unconfirmed_commands_notes: List[str] = Field(default_factory=list)
    referenced_requirements: List[str] = Field(default_factory=list)
    referenced_task_ids: List[str] = Field(default_factory=list)
    referenced_test_run_id: Optional[str] = None
    referenced_debugging_diagnosis_id: Optional[str] = None
    context_files_read: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    applied_at: Optional[str] = None
    based_on_requirements_approved_at: Optional[str] = None
    based_on_design_approved_at: Optional[str] = None
    based_on_coding_status: str = "not_started"
    based_on_coding_applied_count: int = 0
    based_on_last_test_run_id: Optional[str] = None
    based_on_last_test_status: Optional[str] = None
    based_on_last_diagnosis_id: Optional[str] = None
    based_on_debugging_status: Optional[str] = None
    workspace_fingerprint: Optional[str] = None
    status: Literal[
        "pending_review", "stale", "applied", "partial_failure", "failed", "cancelled"
    ] = "pending_review"
    stale: bool = False
    stale_reason: Optional[str] = None
    applied_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)


class DocumentationState(BaseModel):
    """Per-project Phase 6 Documentation Agent state persisted in project JSON."""

    role: str = Field(default="Documentation Agent")
    status: Literal[
        "not_started",
        "awaiting_approval",
        "stale",
        "cancelled",
        "applied",
        "partial_failure",
        "failed",
    ] = "not_started"
    pending_proposal: Optional[DocumentationProposalRecord] = None
    saved_document_path: Optional[str] = None
    saved_at: Optional[str] = None
    applied_files: List[AppliedFileResult] = Field(default_factory=list)
    failed_files: List[AppliedFileResult] = Field(default_factory=list)
    skipped_files: List[str] = Field(default_factory=list)
    history: List[DocumentationProposalRecord] = Field(default_factory=list)
    last_error: Optional[str] = None
    stale: bool = False
    stale_reason: Optional[str] = None


class GenerateDocumentationRequest(BaseModel):
    target_path: Optional[str] = Field(
        default=DEFAULT_DOC_TARGET_PATH,
        description="Optional preferred workspace-relative output path (defaults to README.md).",
    )
    focus_notes: Optional[str] = Field(
        default=None,
        description="Optional user guidance for sections or audience focus.",
    )

    @field_validator("target_path", mode="before")
    @classmethod
    def _validate_target_path(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return DEFAULT_DOC_TARGET_PATH
        return _clean_text_value(v, "target_path", 500, allow_empty=False)

    @field_validator("focus_notes", mode="before")
    @classmethod
    def _validate_focus_notes(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _clean_text_value(v, "focus_notes", MAX_ITEM_LEN, allow_empty=False)


class UpdateDocumentationDraftRequest(BaseModel):
    proposal_id: str = Field(..., description="Active pending documentation proposal ID being edited.")
    target_path: str = Field(..., description="Edited workspace-relative target path.")
    markdown_content: str = Field(..., description="Complete edited Markdown document content.")
    title: Optional[str] = None
    summary: Optional[str] = None

    @field_validator("proposal_id", mode="before")
    @classmethod
    def _validate_pid(cls, v: Any) -> str:
        return _clean_text_value(v, "proposal_id", 64, allow_empty=False)

    @field_validator("target_path", mode="before")
    @classmethod
    def _validate_tp(cls, v: Any) -> str:
        return _clean_text_value(v, "target_path", 500, allow_empty=False)

    @field_validator("markdown_content", mode="before")
    @classmethod
    def _validate_mc(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Field 'markdown_content' must be a text string.")
        if "\x00" in v:
            raise ValueError("Field 'markdown_content' cannot contain null bytes.")
        if not v.strip():
            raise ValueError("Field 'markdown_content' cannot be empty.")
        encoded = v.encode("utf-8")
        if len(encoded) > MAX_PROPOSAL_FILE_BYTES:
            max_kb = MAX_PROPOSAL_FILE_BYTES // 1024
            raise ValueError(f"Edited documentation exceeds maximum size of {max_kb} KB.")
        return v

    @field_validator("title", mode="before")
    @classmethod
    def _validate_t(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _clean_text_value(v, "title", MAX_PROJECT_NAME_LEN + 80, allow_empty=False)

    @field_validator("summary", mode="before")
    @classmethod
    def _validate_s(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _clean_text_value(v, "summary", MAX_IDEA_LEN, allow_empty=False)


class CancelDocumentationRequest(BaseModel):
    proposal_id: Optional[str] = None


class ApproveDocumentationRequest(BaseModel):
    proposal_id: str = Field(..., description="Exact pending documentation proposal ID reviewed by the user.")
    approved: bool = Field(default=True, description="Explicit confirmation to write the document into workspace.")
    expected_proposal_hash: Optional[str] = Field(
        default=None,
        description="Optional SHA-256 content/path hash matching the exact reviewed draft.",
    )
    confirmed_overwrite_paths: List[str] = Field(
        default_factory=list,
        description="Existing workspace-relative paths explicitly confirmed by the user for overwrite.",
    )

    @field_validator("proposal_id", mode="before")
    @classmethod
    def _validate_proposal_id(cls, v: Any) -> str:
        return _clean_text_value(v, "proposal_id", 64, allow_empty=False)


class FactoryProject(BaseModel):
    """Complete persisted Factory project record (Phases 1, 2, 3, 4, 5 & 6)."""

    id: str = Field(..., description="Unique safe project identifier.")
    name: str = Field(..., description="Human-readable project name.")
    idea: str = Field(..., description="User's software idea description.")
    created_at: str = Field(..., description="UTC ISO-8601 creation timestamp.")
    updated_at: str = Field(..., description="UTC ISO-8601 last modified timestamp.")
    current_stage: Literal[
        "requirements", "design", "coding", "testing", "debugging", "documentation"
    ] = Field(default="requirements")
    next_stage: Literal[
        "design", "coding", "testing", "debugging", "documentation", "completed"
    ] = Field(default="design")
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

    # Phase 4: Testing stage state (defaults keep Phase 1-3 records backwards-compatible)
    testing_role: str = Field(default="Testing Agent")
    testing_state: Optional[TestingState] = Field(default=None)

    # Phase 5: Debugging stage state (defaults keep Phase 1-4 records backwards-compatible)
    debugging_role: str = Field(default="Debugging Agent")
    debugging_state: Optional[DebuggingState] = Field(default=None)

    # Phase 6: Documentation stage state (defaults keep Phase 1-5 records backwards-compatible)
    documentation_role: str = Field(default="Documentation Agent")
    documentation_state: Optional[DocumentationState] = Field(default=None)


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
    testing_status: str = "plan_needed"
    has_approved_test_plan: bool = False
    last_test_run_status: Optional[str] = None
    debugging_status: str = "unavailable"
    has_pending_repair_proposal: bool = False
    documentation_status: str = "not_started"
    has_pending_documentation_proposal: bool = False
    saved_documentation_path: Optional[str] = None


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
        for attempt in range(5):
            try:
                os.replace(temp_path, target)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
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
    elif (
        project.next_stage == "debugging"
        and project.next_stage_status == "not_implemented_in_phase_4"
    ):
        eligible, elig_reason = _check_debugging_eligibility(project)
        if eligible:
            project.next_stage_status = "ready"
            project.next_stage_note = (
                "An unsuccessful test run is ready for investigation in Stage 5 (Debugging)."
            )
        else:
            project.next_stage_status = "blocked_until_failed_test_run"
            project.next_stage_note = elig_reason
    return project


def _check_debugging_eligibility(project: FactoryProject) -> tuple[bool, str]:
    """
    Determine whether the project has an eligible, non-stale failed or timed_out test run
    under current approved requirements and design.
    """
    if not project.requirements_approved or project.requirements_status != "approved":
        return False, "Requirements must be approved before investigating failures."
    if (
        not project.design_approved
        or project.design_status != "approved"
        or project.design_stale
        or project.design is None
    ):
        return False, "Design must be approved and non-stale before investigating failures."

    ts = project.testing_state
    if ts is None or ts.last_run is None:
        return False, "No saved test run exists yet. Run an approved test suite first."

    last_run = ts.last_run
    if last_run.stale or ts.stale:
        raw_reason = (
            last_run.stale_reason
            or ts.stale_reason
            or "Source or test files changed after this test run."
        )
        if "stale" not in raw_reason.lower():
            return (
                False,
                f"The latest test result is stale: {raw_reason} Run tests again before debugging.",
            )
        return False, raw_reason

    if last_run.status == "passed":
        return False, "The latest test run passed cleanly. Debugging is available only for failed or timed-out runs."
    if last_run.status == "not_run":
        return (
            False,
            "The latest test run executed 0 tests ('not_run'). Save automated tests and run them before investigating failures.",
        )
    if last_run.status not in ("failed", "timed_out"):
        return False, f"Test status '{last_run.status}' is not eligible for debugging."

    plan = ts.current_plan
    if (
        plan is not None
        and (
            plan.based_on_requirements_approved_at != project.approved_at
            or plan.based_on_design_approved_at != project.design_approved_at
        )
    ):
        return False, "Requirements or design changed after this test plan/run. Regenerate and re-run tests first."

    return True, f"Test run '{last_run.run_id}' ({last_run.status}) is ready to investigate."


def _compute_debugging_effective_status(project: FactoryProject) -> str:
    """Compute accurate Phase 5 Debugging status from persisted records and live eligibility."""
    ds = project.debugging_state
    eligible, _ = _check_debugging_eligibility(project)

    if ds is None:
        return "ready_to_investigate" if eligible else "unavailable"

    if ds.stale:
        return "stale"

    pending = ds.pending_repair_proposal
    if pending is not None:
        if pending.stale or pending.status == "stale":
            return "stale"
        if pending.status == "pending_review":
            return "repair_awaiting_approval"
        if pending.status == "partial_failure":
            return "partial_failure"
        if pending.status == "failed":
            return "failed"

    if ds.status == "repair_applied":
        ts = project.testing_state
        if ts is not None and ts.last_run is not None and not ts.last_run.stale:
            if ts.last_run.status in ("failed", "timed_out") and eligible:
                return "ready_to_investigate"
            return "unavailable"
        return "repair_applied"

    if ds.status == "repair_cancelled":
        if eligible:
            return "repair_cancelled"
        return "unavailable"

    if ds.current_diagnosis is not None and not ds.current_diagnosis.stale:
        ts = project.testing_state
        if ts is not None and ts.last_run is not None:
            if ts.last_run.run_id == ds.current_diagnosis.run_id and not ts.last_run.stale and eligible:
                return "diagnosis_ready"
            if eligible:
                return "ready_to_investigate"
        return "unavailable"

    return "ready_to_investigate" if eligible else "unavailable"


def _check_documentation_eligibility(project: FactoryProject) -> tuple[bool, str]:
    """Determine whether Phase 6 Documentation can be generated/saved cleanly."""
    if not project.requirements_approved or project.requirements_status != "approved" or project.requirements is None:
        return False, "Requirements must be approved before generating project documentation."
    if (
        not project.design_approved
        or project.design_status != "approved"
        or project.design_stale
        or project.design is None
    ):
        return False, "Design must be approved and non-stale before generating project documentation."
    return True, "Approved requirements and design are ready for Documentation."


def _compute_documentation_effective_status(project: FactoryProject) -> str:
    """Compute accurate Phase 6 Documentation status from persisted records and approvals."""
    doc_state = project.documentation_state
    if doc_state is None:
        return "not_started"
    if doc_state.stale:
        return "stale"

    pending = doc_state.pending_proposal
    if pending is not None:
        if pending.stale or pending.status == "stale":
            return "stale"
        if pending.status == "pending_review":
            return "awaiting_approval"
        if pending.status == "partial_failure":
            return "partial_failure"
        if pending.status == "failed":
            return "failed"
        if pending.status == "cancelled":
            return "cancelled"

    if doc_state.status == "applied" and doc_state.saved_document_path:
        return "applied"
    if doc_state.status in ("cancelled", "partial_failure", "failed", "stale"):
        return doc_state.status
    return "not_started"


def to_project_summary(project: FactoryProject) -> FactoryProjectSummary:
    """Build a concise summary model for listing projects without leaking any internal paths."""
    preview = project.idea if len(project.idea) <= 120 else project.idea[:117] + "..."
    total_tasks = (
        len(project.design.implementation_tasks) if project.design is not None else 0
    )
    applied_tasks = sum(
        1 for st in project.coding_task_states.values() if st.status == "applied"
    )
    doc_status = _compute_documentation_effective_status(project)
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
        testing_status=(project.testing_state.status if project.testing_state else "plan_needed"),
        has_approved_test_plan=bool(
            project.testing_state
            and project.testing_state.current_plan
            and project.testing_state.current_plan.approved
            and not project.testing_state.current_plan.stale
        ),
        last_test_run_status=(
            project.testing_state.last_run.status
            if project.testing_state and project.testing_state.last_run
            else None
        ),
        debugging_status=_compute_debugging_effective_status(project),
        has_pending_repair_proposal=bool(
            project.debugging_state
            and project.debugging_state.pending_repair_proposal
            and project.debugging_state.pending_repair_proposal.status == "pending_review"
            and not project.debugging_state.pending_repair_proposal.stale
        ),
        documentation_status=doc_status,
        has_pending_documentation_proposal=bool(
            project.documentation_state
            and project.documentation_state.pending_proposal
            and project.documentation_state.pending_proposal.status == "pending_review"
            and not project.documentation_state.pending_proposal.stale
        ),
        saved_documentation_path=(
            project.documentation_state.saved_document_path
            if project.documentation_state and not project.documentation_state.stale
            else None
        ),
    )


def _is_test_file_path(rel_path: str) -> bool:
    """Identify whether a workspace-relative path looks like an automated test file."""
    norm = rel_path.replace("\\", "/").lower()
    name = norm.rsplit("/", 1)[-1]
    parts = norm.split("/")
    if any(part in ("test", "tests", "__tests__") for part in parts[:-1]):
        return True
    if name.startswith("test_") or "_test." in name or ".test." in name or ".spec." in name:
        return True
    return False


def compute_workspace_fingerprints(
    workspace_root: Optional[Path] = None,
) -> tuple[str, str]:
    """
    Compute deterministic SHA-256 digests over safe readable files in the workspace:
    returns (all_files_fingerprint, non_test_code_fingerprint).
    Never reads hidden, excluded, sensitive, binary, or escaping files.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    files = list_workspace_files(workspace_root=ws_root)
    all_hasher = hashlib.sha256()
    code_hasher = hashlib.sha256()

    for rel_path in files:
        try:
            clean_rel, text_content, _ = read_workspace_file(rel_path, workspace_root=ws_root)
            digest = hashlib.sha256(text_content.encode("utf-8")).hexdigest()
        except Exception:
            digest = "unreadable"
            clean_rel = rel_path
        entry = f"{clean_rel}:{digest}\n".encode("utf-8")
        all_hasher.update(entry)
        if not _is_test_file_path(clean_rel):
            code_hasher.update(entry)

    return all_hasher.hexdigest(), code_hasher.hexdigest()


def _refresh_live_testing_staleness(
    project: FactoryProject,
    workspace_root: Optional[Path] = None,
) -> bool:
    """
    Detect if workspace code or test files changed outside the Testing workflow
    (e.g., via Chat tools, Workspace API, or manual edits) and mark affected
    test plans / test runs stale with an explicit explanation.
    Returns True if project state was updated.
    """
    ts = project.testing_state
    if ts is None or (ts.current_plan is None and ts.last_run is None):
        return False

    try:
        all_fp, code_fp = compute_workspace_fingerprints(workspace_root)
    except Exception:
        return False

    changed = False
    now = _utc_now_iso()

    if (
        ts.current_plan is not None
        and not ts.current_plan.stale
        and ts.current_plan.code_fingerprint is not None
        and ts.current_plan.code_fingerprint != code_fp
    ):
        reason = "Source code in the workspace changed after this test plan was prepared."
        _mark_testing_stale_if_present(
            project,
            reason,
            stale_plan=True,
            stale_files=True,
            stale_run=True,
        )
        _mark_debugging_stale_if_present(project, reason)
        _mark_documentation_stale_if_present(project, reason)
        changed = True
    elif (
        ts.last_run is not None
        and not ts.last_run.stale
        and ts.last_run.workspace_fingerprint is not None
        and ts.last_run.workspace_fingerprint != all_fp
    ):
        reason = "Workspace files or tests changed after this test run completed."
        ts.last_run.stale = True
        ts.last_run.stale_reason = reason
        ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]
        if (
            project.debugging_state is not None
            and project.debugging_state.status != "repair_applied"
        ):
            _mark_debugging_stale_if_present(project, reason)
        _mark_documentation_stale_if_present(project, reason)
        project.updated_at = now
        changed = True

    return changed


def _mark_debugging_stale_if_present(project: FactoryProject, reason: str) -> bool:
    """Mark active Phase 5 diagnosis and any unapplied repair proposal stale."""
    ds = project.debugging_state
    if ds is None:
        return False

    now = _utc_now_iso()
    marked = False

    if ds.current_diagnosis is not None and not ds.current_diagnosis.stale:
        ds.current_diagnosis.stale = True
        ds.current_diagnosis.stale_reason = reason
        marked = True

    if (
        ds.pending_repair_proposal is not None
        and ds.pending_repair_proposal.status not in ("applied", "cancelled")
        and not ds.pending_repair_proposal.stale
    ):
        ds.pending_repair_proposal.stale = True
        ds.pending_repair_proposal.status = "stale"
        ds.pending_repair_proposal.stale_reason = reason
        ds.pending_repair_proposal.updated_at = now
        marked = True

    if ds.status in ("diagnosis_ready", "repair_awaiting_approval", "repair_cancelled", "ready_to_investigate"):
        if marked or ds.pending_repair_proposal is not None or ds.current_diagnosis is not None:
            ds.stale = True
            ds.stale_reason = reason
            ds.status = "stale"
            marked = True

    return marked


def _refresh_live_debugging_staleness(
    project: FactoryProject,
    workspace_root: Optional[Path] = None,
) -> bool:
    """Ensure Phase 5 debugging status stays aligned with upstream approvals and workspace files."""
    ds = project.debugging_state
    if ds is None:
        return False

    changed = False
    pending = ds.pending_repair_proposal

    if (
        pending is not None
        and pending.status == "pending_review"
        and not pending.stale
        and pending.workspace_fingerprint is not None
    ):
        try:
            all_fp, _ = compute_workspace_fingerprints(workspace_root)
            if pending.workspace_fingerprint != all_fp:
                _mark_debugging_stale_if_present(
                    project,
                    "Workspace files changed after this repair proposal was prepared. Re-run tests and regenerate debugging diagnosis.",
                )
                return True
        except Exception:
            pass

    new_status = _compute_debugging_effective_status(project)
    if ds.status != new_status:
        ds.status = new_status  # type: ignore[assignment]
        changed = True
    return changed


def _mark_documentation_stale_if_present(project: FactoryProject, reason: str) -> bool:
    """Mark pending or previously applied Phase 6 documentation stale when upstream evidence changes."""
    doc_state = project.documentation_state
    if doc_state is None:
        return False

    now = _utc_now_iso()
    marked = False

    pending = doc_state.pending_proposal
    if (
        pending is not None
        and pending.status not in ("applied", "cancelled")
        and not pending.stale
    ):
        pending.stale = True
        pending.status = "stale"
        pending.stale_reason = reason
        pending.updated_at = now
        marked = True

    if doc_state.history:
        latest = doc_state.history[-1]
        if latest.status == "applied" and not latest.stale:
            latest.stale = True
            latest.stale_reason = reason
            latest.updated_at = now
            marked = True

    if doc_state.status in ("awaiting_approval", "applied", "partial_failure", "failed"):
        doc_state.stale = True
        doc_state.stale_reason = reason
        doc_state.status = "stale"
        marked = True
    elif marked:
        doc_state.stale = True
        doc_state.stale_reason = reason

    return marked


def _capture_doc_baseline_snapshot(
    project: FactoryProject,
    workspace_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Capture upstream approval timestamps, workspace digest, and test/debug state IDs."""
    all_fp, _ = compute_workspace_fingerprints(workspace_root)
    applied_count = sum(1 for st in project.coding_task_states.values() if st.status == "applied")
    ts = project.testing_state
    ds = project.debugging_state
    return {
        "req_approved_at": project.approved_at,
        "design_approved_at": project.design_approved_at,
        "coding_status": project.coding_status,
        "coding_applied_count": applied_count,
        "last_test_run_id": ts.last_run.run_id if ts and ts.last_run else None,
        "last_test_status": (
            ("stale" if ts.last_run.stale else ts.last_run.status)
            if ts and ts.last_run
            else None
        ),
        "last_diagnosis_id": ds.current_diagnosis.diagnosis_id if ds and ds.current_diagnosis else None,
        "debugging_status": _compute_debugging_effective_status(project),
        "workspace_fingerprint": all_fp,
    }


def _refresh_live_documentation_staleness(
    project: FactoryProject,
    workspace_root: Optional[Path] = None,
) -> bool:
    """Detect workspace or upstream project changes affecting Phase 6 documentation."""
    doc_state = project.documentation_state
    if doc_state is None:
        return False

    target_rec: Optional[DocumentationProposalRecord] = None
    if (
        doc_state.pending_proposal is not None
        and doc_state.pending_proposal.status not in ("cancelled",)
    ):
        target_rec = doc_state.pending_proposal
    elif doc_state.status == "applied" and doc_state.history:
        target_rec = doc_state.history[-1]

    if target_rec is not None and not target_rec.stale:
        snap = _capture_doc_baseline_snapshot(project, workspace_root=workspace_root)
        reason: Optional[str] = None
        if not project.requirements_approved or project.approved_at != target_rec.based_on_requirements_approved_at:
            reason = "Requirements changed or require re-approval after this documentation was generated."
        elif (
            not project.design_approved
            or project.design_stale
            or project.design_approved_at != target_rec.based_on_design_approved_at
        ):
            reason = "Approved design changed or became stale after this documentation was generated."
        elif (
            target_rec.workspace_fingerprint is not None
            and target_rec.workspace_fingerprint != snap["workspace_fingerprint"]
        ):
            reason = "Workspace files changed after this documentation was prepared. Regenerate to reflect current code."
        elif (
            target_rec.based_on_last_test_run_id != snap["last_test_run_id"]
            or target_rec.based_on_last_test_status != snap["last_test_status"]
        ):
            reason = "Test run results changed after this documentation was generated. Regenerate to report current results."
        elif (
            target_rec.based_on_last_diagnosis_id != snap["last_diagnosis_id"]
            or target_rec.based_on_debugging_status != snap["debugging_status"]
        ):
            reason = "Debugging findings or repairs changed after this documentation was generated."
        elif (
            target_rec.based_on_coding_applied_count != snap["coding_applied_count"]
            or target_rec.based_on_coding_status != snap["coding_status"]
        ):
            reason = "Implemented Coding task state changed after this documentation was generated."

        if reason:
            _mark_documentation_stale_if_present(project, reason)
            return True

    new_status = _compute_documentation_effective_status(project)
    if doc_state.status != new_status:
        doc_state.status = new_status  # type: ignore[assignment]
        return True
    return False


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
                changed_t = _refresh_live_testing_staleness(proj)
                changed_d = _refresh_live_debugging_staleness(proj)
                changed_doc = _refresh_live_documentation_staleness(proj)
                if changed_t or changed_d or changed_doc:
                    _write_project_atomic(proj, factory_root)
                summaries.append(to_project_summary(proj))
            except Exception as exc:
                logger.warning(f"Skipping invalid project file '{entry.name}': {exc}")
                continue

        summaries.sort(key=lambda p: p.updated_at, reverse=True)
        return summaries


def get_project(
    project_id: str,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """Load and return a single persisted Factory project by ID."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        try:
            proj = _load_project_from_file(target)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise ValueError(f"Stored data for project '{project_id}' is corrupted or invalid.") from exc
        changed_t = _refresh_live_testing_staleness(proj, workspace_root=workspace_root)
        changed_d = _refresh_live_debugging_staleness(proj, workspace_root=workspace_root)
        changed_doc = _refresh_live_documentation_staleness(proj, workspace_root=workspace_root)
        if changed_t or changed_d or changed_doc:
            _write_project_atomic(proj, factory_root)
        return proj


def _mark_testing_stale_if_present(
    project: FactoryProject,
    reason: str,
    stale_plan: bool = True,
    stale_files: bool = True,
    stale_run: bool = True,
) -> None:
    """Mark affected Phase 4 test plan, pending test files, and run results stale."""
    ts = project.testing_state
    if ts is None:
        return

    now = _utc_now_iso()
    marked = False

    if stale_plan and ts.current_plan is not None:
        ts.current_plan.stale = True
        ts.current_plan.stale_reason = reason
        ts.current_plan.updated_at = now
        marked = True

    if (
        stale_files
        and ts.pending_test_file_proposal is not None
        and ts.pending_test_file_proposal.status not in ("applied", "cancelled")
    ):
        ts.pending_test_file_proposal.stale = True
        ts.pending_test_file_proposal.status = "stale"
        ts.pending_test_file_proposal.stale_reason = reason
        ts.pending_test_file_proposal.updated_at = now
        marked = True

    if stale_run and ts.last_run is not None:
        ts.last_run.stale = True
        ts.last_run.stale_reason = reason
        marked = True

    if marked:
        ts.stale = True
        ts.stale_reason = reason
        ts.status = "stale"

    _mark_debugging_stale_if_present(project, reason)
    _mark_documentation_stale_if_present(project, reason)


def _mark_coding_stale_if_present(project: FactoryProject, reason: str) -> None:
    """Mark any pending proposal, dependent coding task states, and testing state stale."""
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

    _mark_testing_stale_if_present(project, reason)
    _mark_documentation_stale_if_present(project, reason)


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
    Enforce the Phase 6 stage gates across all 6 SDLC stages:
    - 'design' requires approved requirements.
    - 'coding', 'testing', and 'documentation' require approved requirements and a current approved design.
    - 'debugging' requires approved requirements, current approved design, and either an eligible
      failed/timed_out non-stale test run OR an active post-repair debugging record.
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
            f"Design must be explicitly reviewed and approved before moving to the {clean_stage.title()} stage."
        )

    if clean_stage in {"coding", "testing"}:
        return StageAccessResponse(
            status="ok",
            stage=clean_stage,
            allowed=True,
            message=f"{clean_stage.title()} stage is unlocked and available.",
        )

    if clean_stage == "debugging":
        eligible, elig_reason = _check_debugging_eligibility(project)
        has_active = bool(
            project.debugging_state
            and project.debugging_state.status
            in (
                "ready_to_investigate",
                "diagnosis_ready",
                "repair_awaiting_approval",
                "repair_cancelled",
                "repair_applied",
            )
        )
        if not eligible and not has_active:
            raise DebuggingBlockedError(elig_reason, status_code=409)
        return StageAccessResponse(
            status="ok",
            stage="debugging",
            allowed=True,
            message=elig_reason if eligible else "Debugging stage has an active record.",
        )

    doc_eligible, doc_msg = _check_documentation_eligibility(project)
    if not doc_eligible:
        raise DocumentationBlockedError(doc_msg, status_code=409)
    return StageAccessResponse(
        status="ok",
        stage="documentation",
        allowed=True,
        message=doc_msg,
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


def _execute_workspace_file_writes(
    files: List[ProposedFileChange],
    confirmed_overwrite_set: set[str],
    ws_root: Path,
    project: FactoryProject,
) -> tuple[List[AppliedFileResult], List[AppliedFileResult], List[str], Optional[Exception]]:
    """
    Shared safe workspace proposal applier reused by Phase 3 Coding and Phase 4 Testing.
    Enforces upfront existing-file overwrite confirmation, revalidates every path through
    app.workspace containment rules, writes atomically, and captures accurate partial failures.
    """
    unconfirmed_existing: List[str] = []
    for item in files:
        try:
            resolved = validate_and_resolve_path(item.path, workspace_root=ws_root, for_write=True)
            canonical = resolved.relative_to(ws_root.resolve()).as_posix()
            if resolved.exists() and canonical not in confirmed_overwrite_set:
                unconfirmed_existing.append(canonical)
        except Exception:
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

    applied_results: List[AppliedFileResult] = []
    failed_results: List[AppliedFileResult] = []
    skipped_paths: List[str] = []
    failure_exc: Optional[Exception] = None

    for idx, item in enumerate(files):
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
            skipped_paths = [rem.path for rem in files[idx + 1 :]]
            break

    return applied_results, failed_results, skipped_paths, failure_exc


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

        applied_results, failed_results, skipped_paths, failure_exc = _execute_workspace_file_writes(
            files=pending.files,
            confirmed_overwrite_set=confirmed_overwrite_set,
            ws_root=ws_root,
            project=project,
        )

        now = _utc_now_iso()
        _reconcile_coding_task_states(project)
        task_state = project.coding_task_states[pending.task_id]

        if applied_results:
            _mark_testing_stale_if_present(
                project,
                f"Workspace code changed when Coding task '{pending.task_id}' applied file updates.",
                stale_plan=True,
                stale_files=True,
                stale_run=True,
            )
            _mark_documentation_stale_if_present(
                project,
                f"Workspace code changed when Coding task '{pending.task_id}' applied file updates.",
            )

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
        project.next_stage_status = "ready"
        project.next_stage_note = (
            f"Changes applied for {pending.task_id}! Proceed to Testing below to generate a test plan."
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


# ---------------------------------------------------------------------------
# Phase 4: Testing Agent Specialist Role & Safe Allowlisted Test Runner
# ---------------------------------------------------------------------------

def _validate_workspace_working_dir(
    working_dir: str,
    workspace_root: Optional[Path] = None,
) -> tuple[str, Path]:
    """
    Validate that a requested working directory resolves cleanly inside workspace_root.
    Rejects empty paths, null bytes, absolute paths, '..' traversals, hidden/excluded dirs,
    non-directories, and symlink escapes.
    Returns (clean_relative_posix_dir, resolved_dir_path).
    """
    ws_root = (workspace_root if workspace_root is not None else get_workspace_root()).resolve()
    clean = working_dir.strip() if isinstance(working_dir, str) else ""
    if not clean:
        raise TestExecutionBlockedError("Working directory cannot be empty.", status_code=400)
    if "\x00" in clean:
        raise TestExecutionBlockedError("Working directory contains invalid null byte characters.", status_code=400)
    if clean.startswith(("/", "\\")) or (len(clean) >= 2 and clean[1] == ":"):
        raise TestExecutionBlockedError(
            "Absolute working directories are not allowed. Use '.' or a workspace-relative subdirectory.",
            status_code=400,
        )

    normalized = clean.replace("\\", "/")
    raw_parts = [p for p in normalized.split("/") if p]
    if ".." in raw_parts or ".." in Path(clean).parts:
        raise TestExecutionBlockedError("Path traversal ('..') is not permitted in working directory.", status_code=400)

    filtered = [p for p in raw_parts if p != "."]
    if not filtered:
        return ".", ws_root

    # Reuse path exclusion checks against every segment
    from app.workspace import is_excluded_name

    for part in filtered:
        if is_excluded_name(part):
            raise TestExecutionBlockedError(
                f"Access to excluded or hidden directory '{part}' is not permitted.",
                status_code=403,
            )

    candidate = ws_root.joinpath(*filtered)
    try:
        resolved = candidate.resolve()
    except Exception as exc:
        raise TestExecutionBlockedError(f"Could not resolve working directory: {exc}", status_code=400) from exc

    try:
        resolved.relative_to(ws_root)
    except ValueError as exc:
        raise TestExecutionBlockedError(
            "Access denied: working directory resolves outside the workspace boundary.",
            status_code=403,
        ) from exc

    rel_resolved = resolved.relative_to(ws_root).as_posix()
    for part in Path(rel_resolved).parts:
        if is_excluded_name(part):
            raise TestExecutionBlockedError(
                "Access to excluded or hidden working directory is not permitted.",
                status_code=403,
            )

    if not resolved.exists() or not resolved.is_dir():
        raise TestExecutionBlockedError(
            f"Working directory '{normalized}' does not exist or is not a directory inside workspace.",
            status_code=400,
        )

    return rel_resolved, resolved


def _is_python_test_file(rel_path: str) -> bool:
    """Return True if a workspace-relative Python file matches standard test discovery naming."""
    name = rel_path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test") or name.endswith("_test.py"))


def _is_node_test_file(rel_path: str) -> bool:
    """Return True if a workspace-relative JS/MJS file matches Node test runner naming."""
    return rel_path.endswith((".test.js", ".test.mjs", ".spec.js", ".spec.mjs"))


def _project_is_static_web_without_python_tests(
    project: Optional[FactoryProject],
    scoped_files: List[str],
    rel_working_dir: str,
) -> bool:
    """
    Prevent unrelated '.py' files elsewhere in workspace from masking a pure HTML/JS project
    when no automated test files exist and the project itself has no Python deliverables.
    """
    if project is None or rel_working_dir != ".":
        return False

    py_test_files = [f for f in scoped_files if _is_python_test_file(f)]
    node_test_files = [f for f in scoped_files if _is_node_test_file(f)]
    html_files = [f for f in scoped_files if f.endswith((".html", ".htm"))]
    if py_test_files or node_test_files or not html_files:
        return False

    project_files: set[str] = set()
    for state in project.coding_task_states.values():
        for changed in state.files_changed:
            project_files.add(changed)
    for rec in project.coding_history:
        if rec.status == "applied":
            for applied in rec.applied_files:
                project_files.add(applied.path)
    if project.testing_state is not None:
        for applied_test in project.testing_state.applied_test_files:
            project_files.add(applied_test.path)

    project_has_py = any(p.endswith(".py") for p in project_files)
    project_has_web = any(p.endswith((".html", ".htm", ".css")) for p in project_files)
    if project_files and not project_has_py and project_has_web:
        return True

    ts = project.testing_state
    if ts is not None and ts.current_plan is not None:
        plan_has_auto = any(tc.test_type == "automated" for tc in ts.current_plan.test_cases)
        has_pending_test_files = ts.pending_test_file_proposal is not None
        if not plan_has_auto and not has_pending_test_files and not project_has_py:
            return True

    return False


def _build_preset_definitions(
    files: List[str],
    rel_working_dir: str = ".",
    project: Optional[FactoryProject] = None,
) -> tuple[str, List[tuple[TestRunnerPreset, Optional[List[str]]]]]:
    """
    Detect project stack from readable workspace files and build allowlisted, non-shell
    test runner presets. Never constructs commands from AI-generated strings.
    """
    scoped_files = (
        [f for f in files if f.startswith(rel_working_dir + "/") or rel_working_dir == "."]
        if rel_working_dir != "."
        else files
    )

    py_files = [f for f in scoped_files if f.endswith(".py")]
    py_test_files = [f for f in py_files if _is_python_test_file(f)]
    node_test_files = [f for f in scoped_files if _is_node_test_file(f)]
    html_files = [f for f in scoped_files if f.endswith((".html", ".htm"))]

    results: List[tuple[TestRunnerPreset, Optional[List[str]]]] = []

    use_python = bool(py_test_files) or (
        bool(py_files)
        and not node_test_files
        and not _project_is_static_web_without_python_tests(project, scoped_files, rel_working_dir)
    )

    if use_python:
        # Check if tests are primarily under 'tests/' without root test files
        rel_in_scope = [
            f[len(rel_working_dir) + 1 :] if (rel_working_dir != "." and f.startswith(rel_working_dir + "/")) else f
            for f in py_files
        ]
        has_root_py_tests = any(
            ("/" not in p) and (p.startswith("test") or p.endswith("_test.py"))
            for p in rel_in_scope
        )
        has_tests_subdir = any(p.startswith("tests/") for p in rel_in_scope)
        discover_dir = "tests" if (has_tests_subdir and not has_root_py_tests) else "."

        py_exe = sys.executable or shutil.which("python") or shutil.which("python3")
        py_ok = bool(py_exe and Path(py_exe).exists())
        unittest_cmd_display = f'python -m unittest discover -s {discover_dir} -p "test*.py" -v'
        unittest_argv = (
            [py_exe, "-m", "unittest", "discover", "-s", discover_dir, "-p", "test*.py", "-v"]
            if py_ok
            else None
        )
        results.append(
            (
                TestRunnerPreset(
                    preset_id="python_unittest",
                    label="Python unittest (standard library)",
                    stack="python",
                    command_display=unittest_cmd_display,
                    working_dir=rel_working_dir,
                    available=py_ok,
                    unavailable_reason=None if py_ok else "Python interpreter was not found.",
                ),
                unittest_argv,
            )
        )

        has_pytest = py_ok and (importlib.util.find_spec("pytest") is not None)
        pytest_argv = [py_exe, "-m", "pytest", "-q"] if has_pytest else None
        results.append(
            (
                TestRunnerPreset(
                    preset_id="python_pytest",
                    label="Python pytest",
                    stack="python",
                    command_display="python -m pytest -q",
                    working_dir=rel_working_dir,
                    available=has_pytest,
                    unavailable_reason=(
                        None
                        if has_pytest
                        else "pytest is not installed in this environment (automatic installation is disabled)."
                    ),
                ),
                pytest_argv,
            )
        )
        return "python", results

    if node_test_files:
        node_exe = shutil.which("node")
        node_ok = bool(node_exe)
        rel_node_tests = [
            f[len(rel_working_dir) + 1 :]
            if (rel_working_dir != "." and f.startswith(rel_working_dir + "/"))
            else f
            for f in node_test_files[:20]
        ]
        node_argv = [node_exe, "--test", *rel_node_tests] if node_ok else None
        node_display = "node --test " + " ".join(rel_node_tests)
        results.append(
            (
                TestRunnerPreset(
                    preset_id="node_test",
                    label="Node.js built-in test runner",
                    stack="node",
                    command_display=node_display,
                    working_dir=rel_working_dir,
                    available=node_ok,
                    unavailable_reason=None if node_ok else "Node.js binary was not found on PATH.",
                ),
                node_argv,
            )
        )
        return "node", results

    if html_files:
        return "static_web", []

    return ("empty" if not scoped_files else "other"), []


def detect_workspace_test_environment(
    working_dir: str = ".",
    workspace_root: Optional[Path] = None,
    project: Optional[FactoryProject] = None,
) -> TestPresetsResponse:
    """Inspect workspace stack safely and list supported allowlisted test presets (no execution)."""
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    rel_wd, _ = _validate_workspace_working_dir(working_dir, workspace_root=ws_root)
    files = list_workspace_files(workspace_root=ws_root)
    scoped_files = (
        [f for f in files if f.startswith(rel_wd + "/") or rel_wd == "."]
        if rel_wd != "."
        else files
    )
    stack, preset_pairs = _build_preset_definitions(
        files, rel_working_dir=rel_wd, project=project
    )
    presets = [p for p, _ in preset_pairs]
    any_available = any(p.available for p in presets)

    if stack == "python":
        discovered_test_files = [f for f in scoped_files if _is_python_test_file(f)]
    elif stack == "node":
        discovered_test_files = [
            f
            for f in scoped_files
            if f.endswith((".test.js", ".test.mjs", ".spec.js", ".spec.mjs"))
        ]
    else:
        discovered_test_files = []

    if presets and any_available:
        if discovered_test_files:
            reason = (
                f"Detected {stack} project stack with {len(discovered_test_files)} automated test file(s)."
            )
        else:
            reason = (
                f"Detected {stack} files, but 0 test files matching the runner pattern exist in '{rel_wd}'. "
                "Running now will execute 0 tests ('not_run') until automated test files exist."
            )
    elif presets:
        reason = (
            f"Detected {stack} project stack, but no available test runner binary/module was found."
        )
    elif stack == "static_web":
        reason = (
            "No automated test files (test*.py or *.test.mjs/*.test.js) exist in this directory yet. "
            "If this web app has HTML/JS logic, click 'Regenerate Test Plan' so the Testing Agent can propose an automated test file to save and run — or verify the manual browser test steps above."
        )
    elif stack == "empty":
        reason = "Workspace has no files yet. Create or apply source/test files first."
    else:
        reason = (
            "No supported automated test runner preset exists for the detected files. "
            "The test plan can still be reviewed and approved manually."
        )

    return TestPresetsResponse(
        detected_stack=stack,
        execution_supported=any_available,
        reason=reason,
        discovered_test_files=discovered_test_files[:50],
        presets=presets,
    )


def _derive_testing_state_status(ts: TestingState) -> str:
    """Compute accurate summary status for TestingState."""
    if ts.stale:
        return "stale"
    if ts.current_plan is None:
        return "plan_needed"
    if ts.current_plan.stale:
        return "stale"
    if not ts.current_plan.approved:
        return "plan_ready"
    if (
        ts.pending_test_file_proposal is not None
        and ts.pending_test_file_proposal.status == "pending_review"
        and not ts.pending_test_file_proposal.stale
    ):
        return "test_files_awaiting_approval"
    if ts.last_run is not None and not ts.last_run.stale:
        return ts.last_run.status
    return "ready_to_run"


def prepare_testing_task_context(
    project_id: str,
    task_id: str,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> tuple[FactoryProject, ImplementationTask, List[str], Dict[str, str]]:
    """
    Validate approved requirements & design plus valid task_id, and safely read
    relevant workspace files via app.workspace without writing or running anything.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    project = get_project(project_id, factory_root=factory_root, workspace_root=ws_root)
    task = _require_approved_design_and_task(project, task_id)
    all_files, context_files = gather_coding_context(
        project=project,
        task=task,
        workspace_root=ws_root,
    )
    return project, task, all_files, context_files


def validate_testing_plan_completeness(
    draft: TestingPlanDraft,
    workspace_root: Optional[Path] = None,
) -> TestingPlanDraft:
    """
    Validate Testing Agent output completeness:
    - Non-empty objective, summary, and >=1 test cases.
    - Unique test case IDs, each linked to requirement/task, with steps and expected_result.
    - Any proposed automated test files strictly satisfy Phase 3 workspace path & size caps.
    """
    if not draft.test_objective.strip():
        raise FactoryOutputError("Generated test plan is missing a test objective.")
    if not draft.summary.strip():
        raise FactoryOutputError("Generated test plan is missing a summary.")
    if not draft.test_cases:
        raise FactoryOutputError("Generated test plan must include at least one test case.")

    seen_ids: set[str] = set()
    for tc in draft.test_cases:
        if tc.id in seen_ids:
            raise FactoryOutputError(f"Duplicate test case ID '{tc.id}' found in test plan.")
        seen_ids.add(tc.id)
        if not tc.requirement_or_task_ref.strip():
            raise FactoryOutputError(
                f"Test case '{tc.id}' must link to a requirement or design task."
            )
        if not tc.steps:
            raise FactoryOutputError(
                f"Test case '{tc.id}' must include at least one verification step."
            )

    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    normalized_files: List[ProposedFileChange] = []
    if draft.proposed_test_files:
        file_draft = CodingProposalDraft(
            approach_summary=draft.summary,
            files=draft.proposed_test_files,
            notes=draft.notes,
        )
        validated_files = validate_coding_proposal_completeness(file_draft, workspace_root=ws_root)
        normalized_files = validated_files.files

    return TestingPlanDraft(
        test_objective=draft.test_objective,
        summary=draft.summary,
        test_cases=draft.test_cases,
        proposed_test_files=normalized_files,
        notes=draft.notes,
    )


def save_generated_testing_plan(
    project_id: str,
    task_id: str,
    draft: TestingPlanDraft,
    context_files_read: List[str],
    expected_requirements_approved_at: Optional[str] = None,
    expected_design_approved_at: Optional[str] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Persist generated TestPlanRecord and optional pending_test_file_proposal outside workspace.
    Never modifies any file inside workspace/ and never executes tests.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    validated = validate_testing_plan_completeness(draft, workspace_root=ws_root)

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
                "Requirements or design approval changed while generating the test plan. Please generate again."
            )

        now = _utc_now_iso()
        plan_id = f"plan_{uuid.uuid4().hex[:12]}"
        task_title = _derive_task_title(task.description)
        _, code_fp = compute_workspace_fingerprints(ws_root)

        plan_hash = hashlib.sha256(
            json.dumps(
                {
                    "task_id": task.id,
                    "objective": validated.test_objective,
                    "cases": [tc.model_dump() for tc in validated.test_cases],
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        plan_record = TestPlanRecord(
            plan_id=plan_id,
            plan_hash=plan_hash,
            task_id=task.id,
            task_title=task_title,
            test_objective=validated.test_objective,
            summary=validated.summary,
            test_cases=validated.test_cases,
            notes=validated.notes,
            context_files_read=list(context_files_read),
            created_at=now,
            updated_at=now,
            approved=False,
            approved_at=None,
            based_on_requirements_approved_at=project.approved_at,
            based_on_design_approved_at=project.design_approved_at,
            code_fingerprint=code_fp,
            stale=False,
            stale_reason=None,
        )

        pending_test_files: Optional[CodingProposalRecord] = None
        if validated.proposed_test_files:
            prop_id = f"tprop_{uuid.uuid4().hex[:12]}"
            prop_hash = _compute_proposal_hash(task.id, validated.proposed_test_files)
            pending_test_files = CodingProposalRecord(
                proposal_id=prop_id,
                proposal_hash=prop_hash,
                task_id=task.id,
                task_title=f"Tests for {task.id}: {task_title}",
                task_description=task.description,
                created_at=now,
                updated_at=now,
                based_on_requirements_approved_at=project.approved_at,
                based_on_design_approved_at=project.design_approved_at,
                context_files_read=list(context_files_read),
                approach_summary=validated.summary,
                files=validated.proposed_test_files,
                notes=validated.notes,
                status="pending_review",
                stale=False,
                stale_reason=None,
            )

        existing_history = (
            list(project.testing_state.run_history) if project.testing_state else []
        )
        prior_last_run = project.testing_state.last_run if project.testing_state else None
        if prior_last_run is not None:
            prior_last_run.stale = True
            prior_last_run.stale_reason = "A new test plan was generated."

        ts = TestingState(
            role="Testing Agent",
            status="plan_ready",
            selected_task_id=task.id,
            current_plan=plan_record,
            pending_test_file_proposal=pending_test_files,
            last_run=prior_last_run,
            run_history=existing_history[-MAX_TEST_RUN_HISTORY:],
            applied_test_files=[],
            failed_test_files=[],
            skipped_test_files=[],
            last_file_error=None,
            stale=False,
            stale_reason=None,
        )
        ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]
        project.testing_state = ts
        _mark_debugging_stale_if_present(
            project,
            "A new test plan was generated after earlier debugging results.",
        )
        _mark_documentation_stale_if_present(
            project,
            "A new test plan was generated after earlier documentation.",
        )
        project.current_stage = "testing"
        project.next_stage = "debugging"
        project.next_stage_status = "blocked_until_failed_test_run"
        project.next_stage_note = (
            "Test plan generated for review. Debugging unlocks after a failed or timed-out test run."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def approve_testing_plan(
    project_id: str,
    plan_id: str,
    approved: bool = True,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Explicitly approve the reviewed TestPlanRecord.
    Separate action: does NOT write proposed test files and does NOT run any tests.
    """
    if not approved:
        raise ValueError("Explicit confirmation (approved=true) is required to approve the test plan.")

    clean_plan_id = _clean_text_value(plan_id, "plan_id", 64, allow_empty=False)
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)

        ts = project.testing_state
        if ts is None or ts.current_plan is None:
            raise ValueError("Cannot approve test plan because no test plan exists yet.")

        plan = ts.current_plan
        if plan.plan_id != clean_plan_id:
            raise TestingStaleError(
                "This test plan ID does not match the current generated plan."
            )

        _require_approved_design_and_task(project, plan.task_id)

        if ts.stale or plan.stale:
            raise TestingStaleError(
                plan.stale_reason
                or ts.stale_reason
                or "This test plan is stale because requirements, design, or source code changed. Regenerate the test plan."
            )

        if (
            plan.based_on_requirements_approved_at != project.approved_at
            or plan.based_on_design_approved_at != project.design_approved_at
        ):
            reason = "Requirements or design changed after this test plan was created."
            _mark_testing_stale_if_present(project, reason)
            _write_project_atomic(project, factory_root)
            raise TestingStaleError(reason)

        now = _utc_now_iso()
        plan.approved = True
        plan.approved_at = now
        plan.updated_at = now
        ts.stale = False
        ts.stale_reason = None
        ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]
        project.current_stage = "testing"
        project.next_stage = "debugging"
        project.next_stage_status = "blocked_until_failed_test_run"
        project.next_stage_note = (
            "Test plan approved! Save any proposed test files or approve a test run below. Debugging unlocks if a run fails or times out."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def cancel_test_file_proposal(
    project_id: str,
    proposal_id: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Cancel pending proposed automated test files without modifying workspace files."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        ts = project.testing_state
        if ts is None or ts.pending_test_file_proposal is None:
            raise ValueError("There are no pending test files to cancel.")

        pending = ts.pending_test_file_proposal
        if proposal_id is not None and proposal_id.strip() and pending.proposal_id != proposal_id.strip():
            raise TestingStaleError("Proposal ID does not match the current pending test files.")

        now = _utc_now_iso()
        pending.status = "cancelled"
        pending.updated_at = now
        ts.pending_test_file_proposal = None
        ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def apply_test_file_proposal(
    project_id: str,
    proposal_id: str,
    approved: bool = True,
    confirmed_overwrite_paths: Optional[List[str]] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> ApplyCodingProposalResponse:
    """
    Explicitly approve and write proposed automated test files using PyCraft's existing
    workspace safeguards and overwrite confirmation rules. Does NOT execute tests.
    """
    if not approved:
        raise ValueError(
            "Explicit confirmation (approved=true) is required before saving proposed test files."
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

        _refresh_live_testing_staleness(project, workspace_root=ws_root)

        ts = project.testing_state
        if ts is None or ts.pending_test_file_proposal is None:
            raise ValueError("There are no pending proposed test files to apply.")

        pending = ts.pending_test_file_proposal
        if pending.proposal_id != clean_proposal_id:
            raise TestingStaleError("Proposal ID does not match the current pending test files.")

        _require_approved_design_and_task(project, pending.task_id)

        if ts.stale or pending.stale or pending.status == "stale":
            raise TestingStaleError(
                pending.stale_reason
                or ts.stale_reason
                or "Pending test files are stale because requirements, design, or source code changed."
            )

        if pending.status in ("applied", "cancelled"):
            raise TestingStaleError(f"Pending test files have already been {pending.status}.")

        applied_results, failed_results, skipped_paths, failure_exc = _execute_workspace_file_writes(
            files=pending.files,
            confirmed_overwrite_set=confirmed_overwrite_set,
            ws_root=ws_root,
            project=project,
        )

        now = _utc_now_iso()
        if applied_results and ts.last_run is not None:
            ts.last_run.stale = True
            ts.last_run.stale_reason = "Test files were written/updated in workspace after this run."

        if applied_results:
            _mark_documentation_stale_if_present(
                project,
                "Approved automated test files were written to the workspace after documentation was generated.",
            )

        if failure_exc is not None:
            apply_status = "partial_failure" if applied_results else "failed"
            pending.status = apply_status
            pending.updated_at = now
            pending.applied_files = applied_results
            pending.failed_files = failed_results
            pending.skipped_files = skipped_paths

            ts.applied_test_files = applied_results
            ts.failed_test_files = failed_results
            ts.skipped_test_files = skipped_paths
            ts.last_file_error = str(failure_exc)
            project.updated_at = now
            _write_project_atomic(project, factory_root)

            summary_msg = (
                f"Partially saved test files: wrote {len(applied_results)} file(s), "
                f"failed on '{failed_results[0].path}' ({failed_results[0].error})."
                if applied_results
                else f"Failed saving test file '{failed_results[0].path}': {failed_results[0].error}"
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

        pending.status = "applied"
        pending.applied_at = now
        pending.updated_at = now
        pending.applied_files = applied_results
        ts.applied_test_files = applied_results
        ts.failed_test_files = []
        ts.skipped_test_files = []
        ts.last_file_error = None
        ts.pending_test_file_proposal = None
        ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]
        project.updated_at = now
        _write_project_atomic(project, factory_root)

        return ApplyCodingProposalResponse(
            status="applied",
            detail=f"Saved {len(applied_results)} approved test file(s) safely into workspace.",
            proposal_id=clean_proposal_id,
            task_id=pending.task_id,
            applied_files=applied_results,
            failed_files=[],
            skipped_files=[],
            project=project,
        )


def _truncate_test_output(text: str, max_chars: int = MAX_TEST_OUTPUT_CHARS) -> tuple[str, bool]:
    """Truncate captured stdout/stderr cleanly when exceeding MAX_TEST_OUTPUT_CHARS."""
    if not text:
        return "", False
    if len(text) <= max_chars:
        return text, False
    truncated = text[:max_chars] + f"\n... [output truncated at {max_chars} characters]"
    return truncated, True


def _build_safe_test_env() -> Dict[str, str]:
    """Create a minimal sanitized subprocess environment stripping Gemini API keys."""
    safe_keys = (
        "PATH",
        "SYSTEMROOT",
        "COMSPEC",
        "WINDIR",
        "TEMP",
        "TMP",
        "PATHEXT",
        "HOME",
        "USERPROFILE",
        "LANG",
        "LC_ALL",
    )
    env: Dict[str, str] = {}
    for key in safe_keys:
        val = os.environ.get(key)
        if val is not None:
            env[key] = val
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _did_zero_tests_run(preset_id: str, stdout: str, stderr: str, exit_code: Optional[int]) -> bool:
    """Detect zero-test runs so an empty suite is never falsely reported as passed."""
    combined = f"{stdout}\n{stderr}"
    if preset_id == "python_unittest" and "Ran 0 tests" in combined:
        return True
    if preset_id == "python_pytest" and (exit_code == 5 or "collected 0 items" in combined):
        return True
    if preset_id == "node_test" and ("# tests 0\n" in combined or combined.strip().endswith("# tests 0")):
        return True
    return False


async def run_approved_test_suite(
    project_id: str,
    plan_id: str,
    preset_id: str,
    working_dir: str,
    expected_command: str,
    approved_execution: bool,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
    timeout_seconds: int = TEST_EXECUTION_TIMEOUT_SECONDS,
) -> FactoryProject:
    """
    Execute ONE explicitly approved, allowlisted test preset command inside the
    verified workspace directory without shell interpretation (`shell=False`).
    Never repairs code or modifies workspace files on failure.
    """
    if not approved_execution:
        raise ValueError(
            "Explicit test execution approval (approved_execution=true) is required for each run."
        )

    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    clean_plan_id = _clean_text_value(plan_id, "plan_id", 64, allow_empty=False)
    clean_preset_id = _clean_text_value(preset_id, "preset_id", 64, allow_empty=False)
    clean_expected_cmd = _clean_text_value(expected_command, "expected_command", 500, allow_empty=False)

    # Reject arbitrary shell characters even in preset_id / working_dir inputs
    if any(ch in clean_preset_id for ch in (" ", ";", "&", "|", "`", "$", ">", "<")):
        raise TestExecutionBlockedError(
            "Unsupported preset identifier. Arbitrary shell commands are not allowed.",
            status_code=400,
        )

    rel_wd, resolved_cwd = _validate_workspace_working_dir(working_dir, workspace_root=ws_root)

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)

        ts = project.testing_state
        if ts is None or ts.current_plan is None:
            raise StageNotApprovedError("Generate and approve a test plan before running tests.")

        plan = ts.current_plan
        if plan.plan_id != clean_plan_id:
            raise TestingStaleError("Approved plan ID does not match the current test plan.")

        _require_approved_design_and_task(project, plan.task_id)

        if not plan.approved:
            raise StageNotApprovedError("Explicitly approve the test plan before running tests.")

        if ts.stale or plan.stale:
            raise TestingStaleError(
                plan.stale_reason
                or ts.stale_reason
                or "Test plan is stale because requirements, design, or source code changed. Regenerate and approve the test plan before running."
            )

        if (
            ts.pending_test_file_proposal is not None
            and ts.pending_test_file_proposal.status == "pending_review"
        ):
            raise StageNotApprovedError(
                "Approve and save or cancel the pending proposed test files before running tests."
            )

    files = list_workspace_files(workspace_root=ws_root)
    stack, preset_pairs = _build_preset_definitions(
        files, rel_working_dir=rel_wd, project=project
    )

    matched_preset: Optional[TestRunnerPreset] = None
    matched_argv: Optional[List[str]] = None
    for preset_obj, argv_list in preset_pairs:
        if preset_obj.preset_id == clean_preset_id:
            matched_preset = preset_obj
            matched_argv = argv_list
            break

    if matched_preset is None:
        raise TestExecutionBlockedError(
            f"Unsupported or unrecognized test preset '{clean_preset_id}' for stack '{stack}'. Arbitrary commands are blocked.",
            status_code=400,
        )

    if not matched_preset.available or not matched_argv:
        raise TestExecutionBlockedError(
            matched_preset.unavailable_reason
            or f"Test runner preset '{clean_preset_id}' is unavailable in this environment.",
            status_code=400,
        )

    if clean_expected_cmd != matched_preset.command_display:
        raise TestExecutionBlockedError(
            "Approved command string does not match the allowlisted test runner preset.",
            status_code=400,
        )

    started_at = _utc_now_iso()
    t_start = time.monotonic()
    timed_out = False
    exit_code: Optional[int] = None
    raw_stdout = ""
    raw_stderr = ""
    detail = ""
    run_status: Literal["passed", "failed", "timed_out", "not_run"] = "failed"

    def _run_sync() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            matched_argv,
            cwd=str(resolved_cwd),
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            env=_build_safe_test_env(),
        )

    try:
        proc = await asyncio.to_thread(_run_sync)
        exit_code = proc.returncode
        raw_stdout = proc.stdout or ""
        raw_stderr = proc.stderr or ""
        if _did_zero_tests_run(clean_preset_id, raw_stdout, raw_stderr, exit_code):
            run_status = "not_run"
            detail = "Zero tests were discovered or executed (Ran 0 tests). Save automated tests matching the preset pattern before running."
        elif exit_code == 0:
            run_status = "passed"
            detail = "Test suite passed cleanly (exit code 0)."
        else:
            run_status = "failed"
            detail = f"Test suite exited with failing status code {exit_code}. Review output before moving to Debugging (Phase 5)."
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        run_status = "timed_out"
        if isinstance(exc.stdout, bytes):
            raw_stdout = exc.stdout.decode("utf-8", errors="replace")
        elif isinstance(exc.stdout, str):
            raw_stdout = exc.stdout
        if isinstance(exc.stderr, bytes):
            raw_stderr = exc.stderr.decode("utf-8", errors="replace")
        elif isinstance(exc.stderr, str):
            raw_stderr = exc.stderr
        detail = f"Test execution timed out after {timeout_seconds}s and was terminated."
    except FileNotFoundError as exc:
        run_status = "failed"
        raw_stderr = str(exc)
        detail = "Configured test runner executable could not be started."
    except Exception as exc:
        run_status = "failed"
        raw_stderr = str(exc)
        detail = f"Test execution failed to run: {exc}"

    duration_ms = max(0, int((time.monotonic() - t_start) * 1000))
    finished_at = _utc_now_iso()

    out_text, out_trunc = _truncate_test_output(raw_stdout, MAX_TEST_OUTPUT_CHARS)
    err_text, err_trunc = _truncate_test_output(raw_stderr, MAX_TEST_OUTPUT_CHARS)
    all_fp, _ = compute_workspace_fingerprints(ws_root)

    run_record = TestRunRecord(
        run_id=f"run_{uuid.uuid4().hex[:12]}",
        plan_id=clean_plan_id,
        task_id=plan.task_id,
        preset_id=clean_preset_id,
        command_display=matched_preset.command_display,
        working_dir=rel_wd,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        status=run_status,
        exit_code=exit_code,
        timed_out=timed_out,
        output_truncated=bool(out_trunc or err_trunc),
        stdout=out_text,
        stderr=err_text,
        detail=detail,
        workspace_fingerprint=all_fp,
        stale=False,
        stale_reason=None,
    )

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)
        if project.testing_state is None:
            project.testing_state = TestingState(selected_task_id=plan.task_id)

        project.testing_state.last_run = run_record
        project.testing_state.run_history = (
            project.testing_state.run_history + [run_record]
        )[-MAX_TEST_RUN_HISTORY:]
        project.testing_state.stale = False
        project.testing_state.stale_reason = None
        project.testing_state.status = run_status
        project.current_stage = "testing"

        if run_status in ("failed", "timed_out"):
            project.next_stage = "debugging"
            project.next_stage_status = "ready"
            project.next_stage_note = (
                f"Test run '{run_record.run_id}' {run_status}. Stage 5 (Debugging) is unlocked to investigate the failure."
            )
            if project.debugging_state is None:
                project.debugging_state = DebuggingState(status="ready_to_investigate")
            else:
                if (
                    project.debugging_state.pending_repair_proposal is not None
                    and project.debugging_state.pending_repair_proposal.status == "pending_review"
                ):
                    project.debugging_state.pending_repair_proposal.stale = True
                    project.debugging_state.pending_repair_proposal.status = "stale"
                    project.debugging_state.pending_repair_proposal.stale_reason = (
                        "A newer test run completed after this repair proposal was created."
                    )
                project.debugging_state.stale = False
                project.debugging_state.stale_reason = None
                project.debugging_state.status = "ready_to_investigate"
        elif run_status == "passed":
            project.next_stage = "documentation"
            project.next_stage_status = "ready"
            project.next_stage_note = (
                "Approved tests passed cleanly! Generate or update Stage 6 Documentation when ready."
            )
            if project.debugging_state is not None:
                if (
                    project.debugging_state.pending_repair_proposal is not None
                    and project.debugging_state.pending_repair_proposal.status == "pending_review"
                ):
                    project.debugging_state.pending_repair_proposal.stale = True
                    project.debugging_state.pending_repair_proposal.status = "stale"
                    project.debugging_state.pending_repair_proposal.stale_reason = (
                        "Tests passed on a newer test run."
                    )
                project.debugging_state.stale = False
                project.debugging_state.stale_reason = None
                project.debugging_state.status = "unavailable"
        else:
            project.next_stage = "debugging"
            project.next_stage_status = "blocked_until_failed_test_run"
            project.next_stage_note = (
                "Zero tests ran ('not_run'). Save and run automated tests before investigating failures."
            )
            if project.debugging_state is not None:
                project.debugging_state.stale = False
                project.debugging_state.stale_reason = None
                project.debugging_state.status = "unavailable"

        project.updated_at = finished_at
        _mark_documentation_stale_if_present(
            project,
            f"Test suite run '{run_record.run_id}' ({run_status}) completed after documentation was generated.",
        )
        _write_project_atomic(project, factory_root)
        return project


TESTING_AGENT_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Testing Agent role, a specialist QA and verification role operating "
    "on the configured Gemini model.\n"
    "Your task is to read approved requirements, approved design, one selected implementation task "
    "with its acceptance criteria, and safely read workspace files, then produce a structured, "
    "traceable test plan (and focused automated test files whenever testable logic or markup exists).\n\n"
    "Strict Rules:\n"
    "1. Work strictly from the approved requirements, approved design, selected task, and readable workspace files provided.\n"
    "2. Make every test case explicitly traceable via `requirement_or_task_ref` (naming the requirement and/or task ID covered).\n"
    "3. NEVER invent fake test results, NEVER claim tests already ran, and NEVER output arbitrary shell commands to execute.\n"
    "4. Automated test file proposals (`proposed_test_files`, max 8 files, max 100 KB/file, using `change_type` 'create' or 'update'):\n"
    "   - For Python codebases/modules: propose complete standard-library `unittest` files using paths like `tests/test_<feature>.py`.\n"
    "   - For HTML/CSS/JS web apps with `<script>` logic or `.js`/`.mjs` files (when Node.js `node --test` is listed as available): in addition to manual browser checks, propose zero-dependency Node test files like `tests/test_<feature>.test.mjs` using ONLY built-in `node:test`, `node:assert/strict`, `node:fs`, and `node:vm` (never npm packages like jsdom/playwright/jest) to verify HTML markup/required element IDs, script syntax (`new vm.Script(...)`), and pure JS/storage helpers (providing lightweight plain-object `localStorage` mocks when needed).\n"
    "   - If Node is not listed or only static HTML verification applies without JS logic, you may propose `tests/test_<feature>.py` using `unittest` + `html.parser` to check HTML structure, or `[]` if only manual browser visual checks apply.\n"
    "5. Do NOT trigger automatic code repairs or suggest modifying source files silently.\n"
    "6. Return ONLY valid JSON matching the requested TestingPlanDraft schema."
)


def parse_and_validate_testing_output(response: Any) -> TestingPlanDraft:
    """Parse and strictly validate Gemini's Testing Agent output."""
    return _parse_structured_output(
        response=response,
        model_cls=TestingPlanDraft,
        completeness_fn=validate_testing_plan_completeness,
        role_label="Testing Agent",
    )


def _format_testing_prompt(
    project: FactoryProject,
    task: ImplementationTask,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
) -> str:
    """Assemble approved project context and safe workspace reads for the Testing Agent."""
    reqs = project.requirements
    design = project.design
    assert reqs is not None and design is not None

    def fmt_list(items: List[str]) -> str:
        return "\n".join(f"- {item}" for item in items) if items else "- (None)"

    task_state = project.coding_task_states.get(task.id)
    coding_info = (
        f"Coding status: {task_state.status}; Files changed: {', '.join(task_state.files_changed) or 'None recorded'}"
        if task_state is not None
        else "Coding status: planned / not applied via Coding Agent"
    )

    workspace_listing = (
        "\n".join(f"- {p}" for p in all_workspace_files[:50])
        if all_workspace_files
        else "- (Workspace is currently empty)"
    )

    if context_files:
        context_text = "\n\n".join(
            f"--- BEGIN WORKSPACE FILE: {path} ---\n{content}\n--- END WORKSPACE FILE: {path} ---"
            for path, content in context_files.items()
        )
    else:
        context_text = "(No existing readable workspace files.)"

    task_title = _derive_task_title(task.description)
    available_runners = ["Python standard-library unittest (`test_*.py`)"]
    if shutil.which("node"):
        available_runners.append(
            "Node.js built-in test runner (`node --test tests/*.test.mjs`, zero third-party packages)"
        )

    return (
        f"Project Name: {project.name}\n"
        f"Available Safe Local Runners: {'; '.join(available_runners)}\n\n"
        "Approved Requirements:\n"
        f"Problem Statement: {reqs.problem_statement}\n"
        f"Functional Requirements:\n{fmt_list(reqs.functional_requirements)}\n"
        f"Non-Functional Requirements:\n{fmt_list(reqs.non_functional_requirements)}\n\n"
        "Approved Design Summary:\n"
        f"{design.design_summary}\n"
        f"Components:\n"
        + "\n".join(f"- {c.name}: {c.responsibility}" for c in design.components)
        + "\n\n"
        "=== SELECTED TASK / FEATURE TO TEST ===\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task_title}\n"
        f"Task Description: {task.description}\n"
        f"{coding_info}\n"
        f"Acceptance Criteria:\n{fmt_list(task.acceptance_criteria)}\n\n"
        "=== EXISTING WORKSPACE FILES ===\n"
        f"{workspace_listing}\n\n"
        "=== SAFELY READ WORKSPACE FILE CONTENTS ===\n"
        f"{context_text}\n\n"
        f"Prepare a traceable test plan (and optional proposed automated test files if appropriate) for task '{task.id}'."
    )


async def generate_testing_plan_draft(
    project: FactoryProject,
    task: ImplementationTask,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
) -> TestingPlanDraft:
    """Run the Testing Agent specialist role on approved project context and safe workspace reads."""
    prompt = _format_testing_prompt(
        project=project,
        task=task,
        all_workspace_files=all_workspace_files,
        context_files=context_files,
    )
    return await _invoke_structured_gemini_role(
        role_label="Testing Agent",
        system_instruction=TESTING_AGENT_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=TestingPlanDraft,
        parser_fn=parse_and_validate_testing_output,
    )


# ---------------------------------------------------------------------------
# Phase 5: Debugging Agent Specialist Role & Reviewable Repair Proposals
# ---------------------------------------------------------------------------

def _extract_paths_from_test_output(output_text: str, all_files: List[str]) -> set[str]:
    """Identify workspace-relative files mentioned inside captured test stdout/stderr."""
    if not output_text or not all_files:
        return set()
    normalized_output = output_text.replace("\\", "/")
    matched: set[str] = set()
    for rel_path in all_files:
        norm_rel = rel_path.replace("\\", "/")
        base_name = norm_rel.rsplit("/", 1)[-1]
        if norm_rel in normalized_output or (len(base_name) >= 4 and base_name in normalized_output):
            matched.add(rel_path)
    return matched


def gather_debugging_context(
    project: FactoryProject,
    plan: Optional[TestPlanRecord],
    last_run: TestRunRecord,
    workspace_root: Optional[Path] = None,
) -> tuple[List[str], Dict[str, str]]:
    """
    Safely read relevant workspace files for Debugging investigation via app.workspace.
    Prioritizes files cited in saved test output, coding changes, and saved test files.
    Never reads hidden, excluded, sensitive, binary, oversized, or escaping files.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    all_files = list_workspace_files(workspace_root=ws_root)
    if not all_files:
        return [], {}

    combined_output = f"{last_run.stdout}\n{last_run.stderr}"
    output_cited = _extract_paths_from_test_output(combined_output, all_files)

    task_files: set[str] = set()
    target_task_id = last_run.task_id or (plan.task_id if plan else None)
    for tid, state in project.coding_task_states.items():
        if target_task_id and tid == target_task_id:
            task_files.update(state.files_changed)
    all_coding_files: set[str] = set()
    for state in project.coding_task_states.values():
        all_coding_files.update(state.files_changed)

    applied_tests: set[str] = set()
    if project.testing_state is not None:
        for res in project.testing_state.applied_test_files:
            applied_tests.add(res.path)

    keywords = {
        tok
        for tok in re.findall(r"[a-zA-Z0-9_]{3,}", combined_output.lower())
    }

    def _score_debug_path(rel_path: str) -> tuple[int, str]:
        score = 0
        if rel_path in output_cited:
            score += 10
        if rel_path in task_files:
            score += 6
        if rel_path in all_coding_files:
            score += 4
        if rel_path in applied_tests or _is_test_file_path(rel_path):
            score += 3
        path_tokens = set(re.findall(r"[a-zA-Z0-9_]{3,}", rel_path.lower()))
        score += len(path_tokens & keywords)
        return (-score, rel_path)

    ranked = sorted(all_files, key=_score_debug_path)
    read_contents: Dict[str, str] = {}
    cumulative_bytes = 0

    for rel_path in ranked:
        if len(read_contents) >= MAX_CODING_CONTEXT_FILES:
            break
        try:
            clean_rel, text_content, file_size = read_workspace_file(
                rel_path,
                workspace_root=ws_root,
            )
        except Exception as exc:
            logger.debug(f"Skipping unreadable workspace file '{rel_path}' during debugging: {exc}")
            continue

        if cumulative_bytes + file_size > MAX_CODING_CONTEXT_BYTES:
            if not read_contents:
                snippet = text_content.encode("utf-8")[:MAX_CODING_CONTEXT_BYTES].decode(
                    "utf-8", errors="ignore"
                )
                read_contents[clean_rel] = snippet + "\n... [truncated for context budget]"
            break

        read_contents[clean_rel] = text_content
        cumulative_bytes += file_size

    return all_files, read_contents


def prepare_debugging_context(
    project_id: str,
    run_id: Optional[str] = None,
    focus_test_case_ids: Optional[List[str]] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> tuple[
    FactoryProject,
    Optional[TestPlanRecord],
    TestRunRecord,
    Optional[ImplementationTask],
    List[str],
    Dict[str, str],
    List[str],
]:
    """
    Enforce strict Phase 5 eligibility (approved req/design + non-stale failed/timed_out run)
    and gather read-only workspace context without touching files or executing tests.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    project = get_project(project_id, factory_root=factory_root, workspace_root=ws_root)

    eligible, reason = _check_debugging_eligibility(project)
    if not eligible:
        raise DebuggingBlockedError(reason, status_code=409)

    ts = project.testing_state
    assert ts is not None and ts.last_run is not None
    last_run = ts.last_run

    if run_id is not None and run_id != last_run.run_id:
        raise DebuggingBlockedError(
            "Requested test run ID does not match the current eligible test run.",
            status_code=409,
        )

    plan = ts.current_plan
    related_task: Optional[ImplementationTask] = None
    target_task_id = last_run.task_id or (plan.task_id if plan else None)
    if project.design is not None and target_task_id:
        for task in project.design.implementation_tasks:
            if task.id == target_task_id:
                related_task = task
                break

    clean_focus_ids: List[str] = []
    if focus_test_case_ids and plan is not None:
        valid_tc_ids = {tc.id for tc in plan.test_cases}
        for tc_id in focus_test_case_ids:
            clean_id = _clean_text_value(tc_id, "focus_test_case_ids", MAX_TASK_ID_LEN, allow_empty=False)
            if clean_id not in valid_tc_ids:
                raise ValueError(
                    f"Selected test case '{clean_id}' does not belong to the saved test plan."
                )
            if clean_id not in clean_focus_ids:
                clean_focus_ids.append(clean_id)

    all_files, context_files = gather_debugging_context(
        project=project,
        plan=plan,
        last_run=last_run,
        workspace_root=ws_root,
    )
    return project, plan, last_run, related_task, all_files, context_files, clean_focus_ids


def validate_debugging_draft_completeness(
    draft: DebuggingDiagnosisDraft,
    workspace_root: Optional[Path] = None,
) -> DebuggingDiagnosisDraft:
    """Validate structured Debugging diagnosis fields and all referenced/proposed paths."""
    if not draft.problem_summary.strip():
        raise FactoryOutputError("Debugging Agent output missing 'problem_summary'.")
    if not draft.observed_evidence:
        raise FactoryOutputError("Debugging Agent output must include at least one observed evidence item.")
    if not draft.likely_cause_hypotheses:
        raise FactoryOutputError("Debugging Agent output must include at least one likely-cause hypothesis.")
    if not draft.recommended_repair.strip():
        raise FactoryOutputError("Debugging Agent output missing 'recommended_repair'.")
    if not draft.verification_steps:
        raise FactoryOutputError("Debugging Agent output must include at least one verification step.")

    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    validated_affected: List[str] = []
    for raw_path in draft.affected_files:
        try:
            clean_path = validate_coding_file_path(raw_path, workspace_root=ws_root)
            if clean_path not in validated_affected:
                validated_affected.append(clean_path)
        except Exception as exc:
            raise FactoryOutputError(
                f"Debugging Agent referenced unsafe or invalid affected file path '{raw_path}': {exc}"
            ) from exc
    draft.affected_files = validated_affected

    if draft.repair_files:
        seen_paths: set[str] = set()
        total_bytes = 0
        for item in draft.repair_files:
            try:
                clean_rel = validate_coding_file_path(item.path, workspace_root=ws_root)
            except Exception as exc:
                raise FactoryOutputError(
                    f"Debugging Agent proposed an unsafe repair file path '{item.path}': {exc}"
                ) from exc
            if clean_rel in seen_paths:
                raise FactoryOutputError(
                    f"Debugging Agent proposed duplicate repair file path '{clean_rel}'."
                )
            seen_paths.add(clean_rel)
            item.path = clean_rel
            size_bytes = len(item.content.encode("utf-8"))
            if size_bytes > MAX_PROPOSAL_FILE_BYTES:
                raise FactoryOutputError(
                    f"Proposed repair file '{clean_rel}' exceeds the 100 KB per-file size limit."
                )
            total_bytes += size_bytes

        if total_bytes > MAX_PROPOSAL_TOTAL_BYTES:
            raise FactoryOutputError(
                f"Total size of proposed repair files ({total_bytes} bytes) exceeds maximum limit."
            )

    return draft


def save_generated_debugging_diagnosis(
    project_id: str,
    run_id: str,
    draft: DebuggingDiagnosisDraft,
    context_files_read: List[str],
    expected_requirements_approved_at: Optional[str] = None,
    expected_design_approved_at: Optional[str] = None,
    expected_workspace_fingerprint: Optional[str] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Persist validated Debugging diagnosis and optional pending repair proposal inside
    project metadata WITHOUT touching workspace files or running any tests.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    validated = validate_debugging_draft_completeness(draft, workspace_root=ws_root)
    all_fp, _ = compute_workspace_fingerprints(ws_root)

    if expected_workspace_fingerprint is not None and all_fp != expected_workspace_fingerprint:
        raise DebuggingBlockedError(
            "Workspace files changed while the Debugging Agent was investigating. Re-run tests via Stage 4 before investigating.",
            status_code=409,
        )

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)
        eligible, elig_reason = _check_debugging_eligibility(project)
        if not eligible:
            raise DebuggingBlockedError(elig_reason, status_code=409)

        if (
            expected_requirements_approved_at != project.approved_at
            or expected_design_approved_at != project.design_approved_at
        ):
            raise DebuggingBlockedError(
                "Requirements or design changed while Debugging investigation was running.",
                status_code=409,
            )

        ts = project.testing_state
        assert ts is not None and ts.last_run is not None
        last_run = ts.last_run
        if last_run.run_id != run_id:
            raise DebuggingBlockedError(
                "A different test run became active while Debugging investigation was running.",
                status_code=409,
            )

        raw_combined = f"{last_run.stdout}\n{last_run.stderr}".strip()
        if len(raw_combined) > MAX_DEBUG_EVIDENCE_EXCERPT_CHARS:
            excerpt = raw_combined[:MAX_DEBUG_EVIDENCE_EXCERPT_CHARS] + "\n... [excerpt truncated]"
        else:
            excerpt = raw_combined or last_run.detail

        now = _utc_now_iso()
        diag_id = f"diag_{uuid.uuid4().hex[:12]}"
        diag_record = DebuggingDiagnosisRecord(
            diagnosis_id=diag_id,
            run_id=last_run.run_id,
            plan_id=last_run.plan_id,
            task_id=last_run.task_id,
            test_status_investigated=last_run.status,  # type: ignore[arg-type]
            test_exit_code=last_run.exit_code,
            test_command_display=last_run.command_display,
            test_output_excerpt=excerpt,
            problem_summary=validated.problem_summary,
            observed_evidence=validated.observed_evidence,
            likely_cause_hypotheses=validated.likely_cause_hypotheses,
            affected_files=validated.affected_files,
            linked_requirement_refs=validated.linked_requirement_refs,
            linked_task_ids=validated.linked_task_ids,
            linked_test_case_ids=validated.linked_test_case_ids,
            recommended_repair=validated.recommended_repair,
            verification_steps=validated.verification_steps,
            confidence_notes=validated.confidence_notes,
            context_files_read=list(context_files_read),
            created_at=now,
            based_on_requirements_approved_at=project.approved_at,
            based_on_design_approved_at=project.design_approved_at,
            workspace_fingerprint=all_fp,
            stale=False,
            stale_reason=None,
        )

        pending_repair: Optional[DebuggingRepairProposalRecord] = None
        if validated.repair_files:
            task_ref = last_run.task_id or (validated.linked_task_ids[0] if validated.linked_task_ids else "DEBUG")
            prop_hash = _compute_proposal_hash(task_ref, validated.repair_files)
            pending_repair = DebuggingRepairProposalRecord(
                proposal_id=f"rep_{uuid.uuid4().hex[:12]}",
                proposal_hash=prop_hash,
                diagnosis_id=diag_id,
                run_id=last_run.run_id,
                task_id=last_run.task_id,
                approach_summary=validated.recommended_repair,
                files=validated.repair_files,
                notes=validated.confidence_notes,
                context_files_read=list(context_files_read),
                created_at=now,
                updated_at=now,
                based_on_requirements_approved_at=project.approved_at,
                based_on_design_approved_at=project.design_approved_at,
                workspace_fingerprint=all_fp,
                status="pending_review",
                stale=False,
                stale_reason=None,
            )

        existing_ds = project.debugging_state or DebuggingState()
        new_history = (existing_ds.history + [diag_record])[-MAX_DEBUGGING_HISTORY_ITEMS:]
        new_status: Literal[
            "diagnosis_ready",
            "repair_awaiting_approval",
        ] = "repair_awaiting_approval" if pending_repair is not None else "diagnosis_ready"

        project.debugging_state = DebuggingState(
            role="Debugging Agent",
            status=new_status,
            current_diagnosis=diag_record,
            pending_repair_proposal=pending_repair,
            history=new_history,
            applied_repairs_history=existing_ds.applied_repairs_history,
            applied_repair_files=[],
            failed_repair_files=[],
            skipped_repair_files=[],
            last_error=None,
            stale=False,
            stale_reason=None,
        )
        project.current_stage = "debugging"
        project.next_stage = "documentation"
        project.next_stage_status = "ready"
        project.next_stage_note = (
            "Repair proposal awaiting review. Inspect all changes before approving."
            if pending_repair is not None
            else "Diagnosis saved cleanly. You can review Stage 6 Documentation whenever ready."
        )
        _mark_documentation_stale_if_present(
            project,
            f"A new debugging diagnosis ('{diag_id}') was recorded after documentation was generated.",
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def cancel_repair_proposal(
    project_id: str,
    proposal_id: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Cancel the current pending repair proposal without altering any workspace files."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        ds = project.debugging_state
        if ds is None or ds.pending_repair_proposal is None:
            raise ValueError("There is no pending repair proposal to cancel.")

        pending = ds.pending_repair_proposal
        if proposal_id is not None and pending.proposal_id != proposal_id:
            raise DebuggingBlockedError(
                "Proposal ID does not match the active pending repair proposal.",
                status_code=409,
            )
        if pending.status == "applied":
            raise DebuggingBlockedError(
                "Cannot cancel a repair proposal that has already been applied.",
                status_code=409,
            )

        now = _utc_now_iso()
        pending.status = "cancelled"
        pending.updated_at = now
        ds.status = "repair_cancelled"
        _mark_documentation_stale_if_present(
            project,
            "A pending debugging repair proposal was cancelled after documentation was generated.",
        )
        project.current_stage = "debugging"
        project.next_stage_note = "Repair proposal cancelled cleanly. No workspace files were modified."
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def apply_repair_proposal(
    project_id: str,
    proposal_id: str,
    approved: bool = True,
    confirmed_overwrite_paths: Optional[List[str]] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> ApplyCodingProposalResponse:
    """
    Explicitly approve and apply the exact displayed repair proposal to the workspace.
    Reuses app.workspace safety checks + overwrite confirmation, marks prior test results stale,
    and requires separate Phase 4 user approval before running any tests.
    """
    if not approved:
        raise ValueError(
            "Explicit approval (approved=true) is required before applying proposed repairs."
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

        _refresh_live_testing_staleness(project, workspace_root=ws_root)
        _refresh_live_debugging_staleness(project, workspace_root=ws_root)

        _require_approved_requirements(project)
        if (
            not project.design_approved
            or project.design_status != "approved"
            or project.design_stale
            or project.design is None
        ):
            raise StageNotApprovedError(
                "Requirements and Design must remain approved and non-stale to apply a repair."
            )

        ds = project.debugging_state
        if ds is None or ds.pending_repair_proposal is None:
            raise ValueError("There is no pending repair proposal to apply.")

        pending = ds.pending_repair_proposal
        if pending.proposal_id != clean_proposal_id:
            raise DebuggingBlockedError(
                "Repair proposal ID does not match the active pending proposal.",
                status_code=409,
            )

        if ds.stale or pending.stale or pending.status == "stale":
            raise DebuggingBlockedError(
                pending.stale_reason
                or ds.stale_reason
                or "This repair proposal is stale because project inputs or workspace files changed.",
                status_code=409,
            )

        if pending.status in ("applied", "cancelled"):
            raise DebuggingBlockedError(
                f"This repair proposal has already been {pending.status}.",
                status_code=409,
            )

        if (
            pending.based_on_requirements_approved_at != project.approved_at
            or pending.based_on_design_approved_at != project.design_approved_at
        ):
            reason = "Requirements or design changed after this repair proposal was generated."
            _mark_debugging_stale_if_present(project, reason)
            _mark_documentation_stale_if_present(project, reason)
            _write_project_atomic(project, factory_root)
            raise DebuggingBlockedError(reason, status_code=409)

        current_all_fp, _ = compute_workspace_fingerprints(ws_root)
        if pending.workspace_fingerprint is not None and pending.workspace_fingerprint != current_all_fp:
            reason = "Workspace files changed after this repair proposal was created. Re-run tests and re-investigate."
            _mark_debugging_stale_if_present(project, reason)
            _mark_documentation_stale_if_present(project, reason)
            _write_project_atomic(project, factory_root)
            raise DebuggingBlockedError(reason, status_code=409)

        applied_results, failed_results, skipped_paths, failure_exc = _execute_workspace_file_writes(
            files=pending.files,
            confirmed_overwrite_set=confirmed_overwrite_set,
            ws_root=ws_root,
            project=project,
        )

        now = _utc_now_iso()
        ts = project.testing_state

        if applied_results and ts is not None:
            new_all_fp, new_code_fp = compute_workspace_fingerprints(ws_root)
            if ts.last_run is not None:
                ts.last_run.stale = True
                ts.last_run.stale_reason = (
                    "Approved debugging repair changed workspace files after this test run. Run tests again to verify."
                )
            if ts.pending_test_file_proposal is not None and ts.pending_test_file_proposal.status not in (
                "applied",
                "cancelled",
            ):
                ts.pending_test_file_proposal.stale = True
                ts.pending_test_file_proposal.status = "stale"
                ts.pending_test_file_proposal.stale_reason = (
                    "Approved debugging repair modified workspace files."
                )
            if ts.current_plan is not None and not ts.current_plan.stale:
                ts.current_plan.code_fingerprint = new_code_fp
                ts.current_plan.updated_at = now
            ts.stale = False
            ts.stale_reason = None
            ts.status = _derive_testing_state_status(ts)  # type: ignore[assignment]

        if applied_results:
            _mark_documentation_stale_if_present(
                project,
                "Approved debugging repair changed workspace files after documentation was generated.",
            )

        if failure_exc is not None:
            apply_status = "partial_failure" if applied_results else "failed"
            pending.status = apply_status
            pending.updated_at = now
            pending.applied_files = applied_results
            pending.failed_files = failed_results
            pending.skipped_files = skipped_paths

            ds.status = apply_status  # type: ignore[assignment]
            ds.applied_repair_files = applied_results
            ds.failed_repair_files = failed_results
            ds.skipped_repair_files = skipped_paths
            ds.last_error = str(failure_exc)
            project.updated_at = now
            _write_project_atomic(project, factory_root)

            summary_msg = (
                f"Partially applied repair: wrote {len(applied_results)} file(s), "
                f"failed on '{failed_results[0].path}' ({failed_results[0].error})."
                if applied_results
                else f"Failed applying repair '{failed_results[0].path}': {failed_results[0].error}"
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

        pending.status = "applied"
        pending.applied_at = now
        pending.updated_at = now
        pending.applied_files = applied_results

        ds.applied_repair_files = applied_results
        ds.failed_repair_files = []
        ds.skipped_repair_files = []
        ds.last_error = None
        ds.applied_repairs_history = (
            ds.applied_repairs_history + [pending]
        )[-MAX_DEBUGGING_HISTORY_ITEMS:]
        ds.pending_repair_proposal = None
        ds.stale = False
        ds.stale_reason = None
        ds.status = "repair_applied"

        project.current_stage = "debugging"
        project.next_stage = "documentation"
        project.next_stage_status = "ready"
        project.next_stage_note = (
            "Repair applied safely. Old test results are marked stale — go to Stage 4 to review and approve a fresh test run."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)

        return ApplyCodingProposalResponse(
            status="applied",
            detail=(
                f"Applied {len(applied_results)} approved repair file(s). "
                "Old test results are now stale — run an approved Stage 4 test suite to verify the fix."
            ),
            proposal_id=clean_proposal_id,
            task_id=pending.task_id or "DEBUG",
            applied_files=applied_results,
            failed_files=[],
            skipped_files=[],
            project=project,
        )


DEBUGGING_AGENT_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Debugging Agent role, a specialist root-cause analysis and repair role operating "
    "on the configured Gemini model.\n"
    "Your task is to inspect an unsuccessful saved test run (failed or timed out), approved requirements, "
    "approved design, the related implementation task, and safely read workspace files, then return a structured "
    "diagnosis and optional minimal repair proposal.\n\n"
    "Strict Rules:\n"
    "1. Ground EVERY statement strictly in the saved test output and readable workspace files provided. NEVER fabricate test results, stack traces, file contents, or unobserved evidence.\n"
    "2. Strictly separate factual observations (`observed_evidence`) from interpretations (`likely_cause_hypotheses`).\n"
    "   - Set `is_proven=true` ONLY when the inspected code + test output conclusively prove the exact bug.\n"
    "   - Set `is_proven=false` whenever a cause is inferred, suspected, or uncertain (e.g. timeouts, external state, missing files).\n"
    "3. If evidence is insufficient, say what information is missing in `confidence_notes`, leave `repair_files: []`, and explain safe diagnostic next steps in `recommended_repair` rather than guessing.\n"
    "4. Link `affected_files`, `linked_requirement_refs`, `linked_task_ids`, and `linked_test_case_ids` accurately using IDs from the provided artifacts.\n"
    "5. If proposing fixes in `repair_files` (max 8 files, max 100 KB/file, valid workspace-relative paths, `change_type` 'create' or 'update'), provide COMPLETE file contents representing the smallest focused change needed. Never claim tests passed or automatically rerun tests.\n"
    "6. Return ONLY valid JSON matching the requested DebuggingDiagnosisDraft schema."
)


def parse_and_validate_debugging_output(response: Any) -> DebuggingDiagnosisDraft:
    """Parse and strictly validate Gemini's Debugging Agent structured output."""
    return _parse_structured_output(
        response=response,
        model_cls=DebuggingDiagnosisDraft,
        completeness_fn=validate_debugging_draft_completeness,
        role_label="Debugging Agent",
    )


def _format_debugging_prompt(
    project: FactoryProject,
    plan: Optional[TestPlanRecord],
    last_run: TestRunRecord,
    related_task: Optional[ImplementationTask],
    all_workspace_files: List[str],
    context_files: Dict[str, str],
    focus_test_case_ids: Optional[List[str]] = None,
) -> str:
    """Assemble exact saved failure evidence and approved project context for Debugging Agent."""
    reqs = project.requirements
    design = project.design
    assert reqs is not None and design is not None

    def fmt_list(items: List[str]) -> str:
        return "\n".join(f"- {item}" for item in items) if items else "- (None)"

    task_section = "(No matching implementation task record)"
    if related_task is not None:
        task_state = project.coding_task_states.get(related_task.id)
        changed_str = (
            ", ".join(task_state.files_changed) if task_state and task_state.files_changed else "None recorded"
        )
        task_section = (
            f"Task ID: {related_task.id}\n"
            f"Description: {related_task.description}\n"
            f"Files changed by task: {changed_str}\n"
            f"Acceptance Criteria:\n{fmt_list(related_task.acceptance_criteria)}"
        )

    test_plan_section = "(No saved test plan linked)"
    if plan is not None:
        focus_set = set(focus_test_case_ids or [])
        cases_lines: List[str] = []
        for tc in plan.test_cases:
            marker = " [USER-SELECTED FAILING CASE]" if tc.id in focus_set else ""
            cases_lines.append(
                f"- {tc.id} ({tc.test_type}, priority={tc.priority}){marker}: {tc.title} "
                f"| Ref: {tc.requirement_or_task_ref} | Expected: {tc.expected_result}"
            )
        test_plan_section = (
            f"Plan ID: {plan.plan_id}\n"
            f"Objective: {plan.test_objective}\n"
            f"Summary: {plan.summary}\n"
            f"Test Cases:\n" + "\n".join(cases_lines)
        )

    workspace_listing = (
        "\n".join(f"- {p}" for p in all_workspace_files[:50])
        if all_workspace_files
        else "- (Workspace empty)"
    )

    if context_files:
        context_text = "\n\n".join(
            f"--- BEGIN WORKSPACE FILE: {path} ---\n{content}\n--- END WORKSPACE FILE: {path} ---"
            for path, content in context_files.items()
        )
    else:
        context_text = "(No readable workspace files found.)"

    stdout_block = last_run.stdout or "(empty)"
    stderr_block = last_run.stderr or "(empty)"

    return (
        f"Project Name: {project.name}\n\n"
        "=== APPROVED REQUIREMENTS ===\n"
        f"Problem Statement: {reqs.problem_statement}\n"
        f"Functional Requirements:\n{fmt_list(reqs.functional_requirements)}\n"
        f"Non-Functional Requirements:\n{fmt_list(reqs.non_functional_requirements)}\n\n"
        "=== APPROVED DESIGN ===\n"
        f"Summary: {design.design_summary}\n"
        + "\n".join(f"- {c.name}: {c.responsibility}" for c in design.components)
        + "\n\n"
        "=== RELATED IMPLEMENTATION TASK ===\n"
        f"{task_section}\n\n"
        "=== SAVED TEST PLAN ===\n"
        f"{test_plan_section}\n\n"
        "=== EXACT SAVED TEST RUN RESULT (DO NOT EXTRAPOLATE) ===\n"
        f"Run ID: {last_run.run_id}\n"
        f"Status: {last_run.status}\n"
        f"Exit Code: {last_run.exit_code}\n"
        f"Timed Out: {last_run.timed_out}\n"
        f"Output Truncated: {last_run.output_truncated}\n"
        f"Executed Command: {last_run.command_display} (working_dir='{last_run.working_dir}')\n"
        f"Runner Detail: {last_run.detail}\n"
        f"--- SAVED STDOUT ---\n{stdout_block}\n"
        f"--- SAVED STDERR ---\n{stderr_block}\n\n"
        "=== WORKSPACE FILE LIST ===\n"
        f"{workspace_listing}\n\n"
        "=== SAFELY READ WORKSPACE FILE CONTENTS ===\n"
        f"{context_text}\n\n"
        "Investigate this exact test run failure, separate factual evidence from hypotheses, and propose a minimal repair ONLY if supported by the evidence."
    )


async def generate_debugging_diagnosis_draft(
    project: FactoryProject,
    plan: Optional[TestPlanRecord],
    last_run: TestRunRecord,
    related_task: Optional[ImplementationTask],
    all_workspace_files: List[str],
    context_files: Dict[str, str],
    focus_test_case_ids: Optional[List[str]] = None,
) -> DebuggingDiagnosisDraft:
    """Invoke the Debugging Agent specialist role on saved failure evidence and safe file reads."""
    prompt = _format_debugging_prompt(
        project=project,
        plan=plan,
        last_run=last_run,
        related_task=related_task,
        all_workspace_files=all_workspace_files,
        context_files=context_files,
        focus_test_case_ids=focus_test_case_ids,
    )
    return await _invoke_structured_gemini_role(
        role_label="Debugging Agent",
        system_instruction=DEBUGGING_AGENT_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=DebuggingDiagnosisDraft,
        parser_fn=parse_and_validate_debugging_output,
    )


# ---------------------------------------------------------------------------
# Phase 6: Documentation Agent Specialist Role & End-to-End Save Workflow
# ---------------------------------------------------------------------------

_DOC_MANIFEST_FILENAMES = {
    "requirements.txt",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "pipfile",
    "package.json",
    "tsconfig.json",
    "makefile",
    "procfile",
    "dockerfile",
    "readme.md",
    "env.example",
    "app/main.py",
    "main.py",
    "app.py",
}


def gather_documentation_context(
    project: FactoryProject,
    workspace_root: Optional[Path] = None,
) -> tuple[List[str], Dict[str, str]]:
    """
    Safely discover and read manifests, entrypoints, implemented files, and test files
    via app.workspace without accessing hidden, excluded, sensitive, or escaping paths.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    all_files = list_workspace_files(workspace_root=ws_root)
    if not all_files:
        return [], {}

    coding_files: set[str] = set()
    for state in project.coding_task_states.values():
        coding_files.update(state.files_changed)

    repair_files: set[str] = set()
    if project.debugging_state is not None:
        for res in project.debugging_state.applied_repair_files:
            repair_files.add(res.path)

    test_files: set[str] = set()
    if project.testing_state is not None:
        for res in project.testing_state.applied_test_files:
            test_files.add(res.path)

    doc_saved = (
        project.documentation_state.saved_document_path
        if project.documentation_state
        else None
    )

    def _score_doc_path(rel_path: str) -> tuple[int, str]:
        lower = rel_path.replace("\\", "/").lower()
        base = lower.rsplit("/", 1)[-1]
        score = 0
        if lower in _DOC_MANIFEST_FILENAMES or base in _DOC_MANIFEST_FILENAMES:
            score += 12
        if rel_path in repair_files:
            score += 9
        if rel_path in coding_files:
            score += 8
        if doc_saved and rel_path == doc_saved:
            score += 5
        if rel_path in test_files or _is_test_file_path(rel_path):
            score += 4
        if lower.endswith((".py", ".js", ".ts", ".html", ".json", ".toml", ".yaml", ".yml", ".md")):
            score += 2
        return (-score, rel_path)

    ranked = sorted(all_files, key=_score_doc_path)
    read_contents: Dict[str, str] = {}
    cumulative_bytes = 0

    for rel_path in ranked:
        if len(read_contents) >= MAX_DOC_CONTEXT_FILES:
            break
        try:
            clean_rel, text_content, file_size = read_workspace_file(
                rel_path,
                workspace_root=ws_root,
            )
        except Exception as exc:
            logger.debug(f"Skipping unreadable workspace file '{rel_path}' during documentation: {exc}")
            continue

        if cumulative_bytes + file_size > MAX_DOC_CONTEXT_BYTES:
            if not read_contents:
                snippet = text_content.encode("utf-8")[:MAX_DOC_CONTEXT_BYTES].decode(
                    "utf-8", errors="ignore"
                )
                read_contents[clean_rel] = _scrub_secrets_and_machine_paths(
                    snippet + "\n... [truncated for context budget]",
                    workspace_root=ws_root,
                )
            break

        read_contents[clean_rel] = _scrub_secrets_and_machine_paths(
            text_content,
            workspace_root=ws_root,
        )
        cumulative_bytes += file_size

    return all_files, read_contents


def prepare_documentation_context(
    project_id: str,
    preferred_target_path: Optional[str] = DEFAULT_DOC_TARGET_PATH,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> tuple[FactoryProject, str, List[str], Dict[str, str], Dict[str, Any]]:
    """
    Verify current approved requirements & design, validate target path via app.workspace,
    and read relevant workspace files read-only for the Documentation Agent.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    project = get_project(project_id, factory_root=factory_root, workspace_root=ws_root)

    eligible, reason = _check_documentation_eligibility(project)
    if not eligible:
        raise DocumentationBlockedError(reason, status_code=409)

    clean_target = validate_coding_file_path(
        preferred_target_path or DEFAULT_DOC_TARGET_PATH,
        workspace_root=ws_root,
    )
    all_files, context_files = gather_documentation_context(project, workspace_root=ws_root)
    snapshot = _capture_doc_baseline_snapshot(project, workspace_root=ws_root)
    return project, clean_target, all_files, context_files, snapshot


def validate_documentation_draft_completeness(
    draft: DocumentationDraft,
    workspace_root: Optional[Path] = None,
) -> DocumentationDraft:
    """Validate structured Documentation output, path safety, and secret/path scrubbing."""
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    try:
        clean_target = validate_coding_file_path(draft.target_path, workspace_root=ws_root)
    except Exception as exc:
        raise FactoryOutputError(
            f"Documentation Agent returned unsafe target path '{draft.target_path}': {exc}"
        ) from exc
    draft.target_path = clean_target

    validated_verified: List[str] = []
    for raw_p in draft.setup_verified_from_files:
        try:
            cp = validate_coding_file_path(raw_p, workspace_root=ws_root)
            if cp not in validated_verified:
                validated_verified.append(cp)
        except Exception as exc:
            raise FactoryOutputError(
                f"Documentation Agent referenced invalid workspace file path '{raw_p}': {exc}"
            ) from exc
    draft.setup_verified_from_files = validated_verified

    for label, text_val in (
        ("title", draft.title),
        ("summary", draft.summary),
        ("markdown_content", draft.markdown_content),
        ("unconfirmed_commands_notes", "\n".join(draft.unconfirmed_commands_notes)),
    ):
        issue = _find_secret_or_machine_path_issue(text_val, workspace_root=ws_root)
        if issue:
            raise FactoryOutputError(f"Unsafe content in Documentation '{label}': {issue}")

    return draft


def save_generated_documentation_draft(
    project_id: str,
    draft: DocumentationDraft,
    context_files_read: List[str],
    preferred_target_path: Optional[str] = None,
    expected_requirements_approved_at: Optional[str] = None,
    expected_design_approved_at: Optional[str] = None,
    expected_workspace_fingerprint: Optional[str] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Save validated Documentation draft inside project JSON as pending_review
    WITHOUT modifying any workspace files.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    validated = validate_documentation_draft_completeness(draft, workspace_root=ws_root)

    if preferred_target_path and preferred_target_path.strip():
        validated.target_path = validate_coding_file_path(
            preferred_target_path, workspace_root=ws_root
        )

    snap = None
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(
                f"Factory project '{validate_project_id(project_id)}' was not found."
            )
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)
        _refresh_live_debugging_staleness(project, workspace_root=ws_root)

        eligible, elig_reason = _check_documentation_eligibility(project)
        if not eligible:
            raise DocumentationBlockedError(elig_reason, status_code=409)

        if (
            expected_requirements_approved_at != project.approved_at
            or expected_design_approved_at != project.design_approved_at
        ):
            raise DocumentationBlockedError(
                "Requirements or design changed while Documentation was being generated.",
                status_code=409,
            )

        snap = _capture_doc_baseline_snapshot(project, workspace_root=ws_root)
        if (
            expected_workspace_fingerprint is not None
            and snap["workspace_fingerprint"] != expected_workspace_fingerprint
        ):
            raise DocumentationBlockedError(
                "Workspace files changed while Documentation was being generated. Regenerate to reflect current files.",
                status_code=409,
            )

        resolved_target = validate_and_resolve_path(
            validated.target_path,
            workspace_root=ws_root,
            for_write=True,
        )
        change_type: Literal["create", "update"] = (
            "update" if resolved_target.exists() else "create"
        )
        prop_change = ProposedFileChange(
            path=validated.target_path,
            change_type=change_type,
            content=validated.markdown_content,
            reason=validated.summary,
        )
        now = _utc_now_iso()
        pending_record = DocumentationProposalRecord(
            proposal_id=f"doc_{uuid.uuid4().hex[:12]}",
            proposal_hash=_compute_proposal_hash("DOCS", [prop_change]),
            target_path=validated.target_path,
            change_type=change_type,
            title=validated.title,
            summary=validated.summary,
            markdown_content=validated.markdown_content,
            setup_verified_from_files=validated.setup_verified_from_files,
            unconfirmed_commands_notes=validated.unconfirmed_commands_notes,
            referenced_requirements=validated.referenced_requirements,
            referenced_task_ids=validated.referenced_task_ids,
            referenced_test_run_id=validated.referenced_test_run_id,
            referenced_debugging_diagnosis_id=validated.referenced_debugging_diagnosis_id,
            context_files_read=list(context_files_read),
            created_at=now,
            updated_at=now,
            based_on_requirements_approved_at=snap["req_approved_at"],
            based_on_design_approved_at=snap["design_approved_at"],
            based_on_coding_status=snap["coding_status"],
            based_on_coding_applied_count=snap["coding_applied_count"],
            based_on_last_test_run_id=snap["last_test_run_id"],
            based_on_last_test_status=snap["last_test_status"],
            based_on_last_diagnosis_id=snap["last_diagnosis_id"],
            based_on_debugging_status=snap["debugging_status"],
            workspace_fingerprint=snap["workspace_fingerprint"],
            status="pending_review",
            stale=False,
            stale_reason=None,
        )

        existing = project.documentation_state or DocumentationState()
        project.documentation_state = DocumentationState(
            role="Documentation Agent",
            status="awaiting_approval",
            pending_proposal=pending_record,
            saved_document_path=existing.saved_document_path,
            saved_at=existing.saved_at,
            applied_files=existing.applied_files,
            failed_files=[],
            skipped_files=[],
            history=existing.history,
            last_error=None,
            stale=False,
            stale_reason=None,
        )
        project.current_stage = "documentation"
        project.next_stage = "documentation"
        project.next_stage_status = "awaiting_review"
        project.next_stage_note = (
            f"Documentation draft for '{validated.target_path}' ready. Review or edit, then approve saving to workspace."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def update_documentation_draft(
    project_id: str,
    proposal_id: str,
    target_path: str,
    markdown_content: str,
    title: Optional[str] = None,
    summary: Optional[str] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> FactoryProject:
    """
    Update the pending documentation draft's target path or markdown content for review
    WITHOUT writing anything to workspace files.
    """
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()
    clean_pid = _clean_text_value(proposal_id, "proposal_id", 64, allow_empty=False)
    clean_target = validate_coding_file_path(target_path, workspace_root=ws_root)

    for label, text_val in (("target_path", clean_target), ("markdown_content", markdown_content)):
        issue = _find_secret_or_machine_path_issue(text_val, workspace_root=ws_root)
        if issue:
            raise ValueError(f"Invalid documentation {label}: {issue}")
    if title is not None:
        issue = _find_secret_or_machine_path_issue(title, workspace_root=ws_root)
        if issue:
            raise ValueError(f"Invalid documentation title: {issue}")
    if summary is not None:
        issue = _find_secret_or_machine_path_issue(summary, workspace_root=ws_root)
        if issue:
            raise ValueError(f"Invalid documentation summary: {issue}")

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(
                f"Factory project '{validate_project_id(project_id)}' was not found."
            )
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)
        _refresh_live_debugging_staleness(project, workspace_root=ws_root)
        _refresh_live_documentation_staleness(project, workspace_root=ws_root)

        eligible, reason = _check_documentation_eligibility(project)
        if not eligible:
            raise DocumentationBlockedError(reason, status_code=409)

        doc_state = project.documentation_state
        if doc_state is None or doc_state.pending_proposal is None:
            raise ValueError("There is no pending documentation draft to edit.")
        pending = doc_state.pending_proposal
        if pending.proposal_id != clean_pid:
            raise DocumentationBlockedError(
                "Proposal ID does not match the active pending documentation draft.",
                status_code=409,
            )
        if doc_state.stale or pending.stale or pending.status == "stale":
            raw_reason = (
                pending.stale_reason
                or doc_state.stale_reason
                or "Upstream artifacts or workspace files changed."
            )
            msg = raw_reason if "stale" in raw_reason.lower() else f"Documentation draft is stale: {raw_reason} Regenerate first."
            raise DocumentationBlockedError(msg, status_code=409)
        if pending.status in ("applied", "cancelled"):
            raise DocumentationBlockedError(
                f"Cannot edit a documentation proposal that has already been {pending.status}.",
                status_code=409,
            )

        resolved_target = validate_and_resolve_path(
            clean_target,
            workspace_root=ws_root,
            for_write=True,
        )
        change_type: Literal["create", "update"] = (
            "update" if resolved_target.exists() else "create"
        )
        new_title = title.strip() if title else pending.title
        new_summary = summary.strip() if summary else pending.summary
        prop_change = ProposedFileChange(
            path=clean_target,
            change_type=change_type,
            content=markdown_content,
            reason=new_summary,
        )

        now = _utc_now_iso()
        pending.target_path = clean_target
        pending.change_type = change_type
        pending.title = new_title
        pending.summary = new_summary
        pending.markdown_content = markdown_content
        pending.proposal_hash = _compute_proposal_hash("DOCS", [prop_change])
        pending.updated_at = now
        pending.status = "pending_review"
        pending.stale = False
        pending.stale_reason = None

        doc_state.status = "awaiting_approval"
        doc_state.last_error = None
        project.current_stage = "documentation"
        project.next_stage = "documentation"
        project.next_stage_note = (
            f"Documentation draft edited for '{clean_target}'. Approve saving when ready."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def cancel_documentation_proposal(
    project_id: str,
    proposal_id: Optional[str] = None,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Cancel the pending documentation proposal without touching any workspace files."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(
                f"Factory project '{validate_project_id(project_id)}' was not found."
            )
        project = _load_project_from_file(target)

        doc_state = project.documentation_state
        if doc_state is None or doc_state.pending_proposal is None:
            raise ValueError("There is no pending documentation proposal to cancel.")

        pending = doc_state.pending_proposal
        if proposal_id is not None and proposal_id.strip() and pending.proposal_id != proposal_id.strip():
            raise DocumentationBlockedError(
                "Proposal ID does not match the active pending documentation proposal.",
                status_code=409,
            )
        if pending.status == "applied":
            raise DocumentationBlockedError(
                "Cannot cancel a documentation proposal that has already been applied.",
                status_code=409,
            )

        now = _utc_now_iso()
        cancelled = pending.model_copy(deep=True)
        cancelled.status = "cancelled"
        cancelled.updated_at = now
        doc_state.history = (doc_state.history + [cancelled])[-MAX_DOC_HISTORY_ITEMS:]
        doc_state.pending_proposal = None
        doc_state.status = "cancelled"
        doc_state.stale = False
        doc_state.stale_reason = None
        doc_state.last_error = None

        project.current_stage = "documentation"
        project.next_stage = "documentation"
        project.next_stage_status = "cancelled"
        project.next_stage_note = "Documentation save cancelled cleanly. No workspace files were modified."
        project.updated_at = now
        _write_project_atomic(project, factory_root)
        return project


def apply_documentation_proposal(
    project_id: str,
    proposal_id: str,
    approved: bool = True,
    expected_proposal_hash: Optional[str] = None,
    confirmed_overwrite_paths: Optional[List[str]] = None,
    factory_root: Optional[Path] = None,
    workspace_root: Optional[Path] = None,
) -> ApplyCodingProposalResponse:
    """
    Explicitly approve and write the exact reviewed documentation draft into the workspace
    using app.workspace boundary checks, exclusion filters, size limits, and overwrite confirmation.
    Never automatically commits or pushes anything.
    """
    if not approved:
        raise ValueError(
            "Explicit approval (approved=true) is required before saving documentation to workspace."
        )

    clean_pid = _clean_text_value(proposal_id, "proposal_id", 64, allow_empty=False)
    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    confirmed_overwrite_set: set[str] = set()
    for raw_confirm in (confirmed_overwrite_paths or []):
        confirmed_overwrite_set.add(validate_coding_file_path(raw_confirm, workspace_root=ws_root))

    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(
                f"Factory project '{validate_project_id(project_id)}' was not found."
            )
        project = _load_project_from_file(target)

        _refresh_live_testing_staleness(project, workspace_root=ws_root)
        _refresh_live_debugging_staleness(project, workspace_root=ws_root)
        _refresh_live_documentation_staleness(project, workspace_root=ws_root)

        eligible, elig_reason = _check_documentation_eligibility(project)
        if not eligible:
            raise DocumentationBlockedError(elig_reason, status_code=409)

        doc_state = project.documentation_state
        if doc_state is None or doc_state.pending_proposal is None:
            raise ValueError("There is no pending documentation draft to save.")

        pending = doc_state.pending_proposal
        if pending.proposal_id != clean_pid:
            raise DocumentationBlockedError(
                "Proposal ID does not match the active pending documentation draft.",
                status_code=409,
            )

        if doc_state.stale or pending.stale or pending.status == "stale":
            raw_reason = (
                pending.stale_reason
                or doc_state.stale_reason
                or "Upstream artifacts or workspace files changed."
            )
            msg = raw_reason if "stale" in raw_reason.lower() else f"Documentation draft is stale: {raw_reason} Regenerate before saving."
            raise DocumentationBlockedError(msg, status_code=409)

        if pending.status in ("applied", "cancelled"):
            raise DocumentationBlockedError(
                f"This documentation proposal has already been {pending.status}.",
                status_code=409,
            )

        if (
            expected_proposal_hash is not None
            and expected_proposal_hash.strip()
            and pending.proposal_hash != expected_proposal_hash.strip()
        ):
            raise DocumentationBlockedError(
                "Documentation content changed after your last review. Refresh and review the latest draft before approving.",
                status_code=409,
            )

        clean_target = validate_coding_file_path(pending.target_path, workspace_root=ws_root)
        secret_issue = _find_secret_or_machine_path_issue(
            f"{pending.title}\n{pending.summary}\n{pending.markdown_content}",
            workspace_root=ws_root,
        )
        if secret_issue:
            raise ValueError(secret_issue)

        resolved_target = validate_and_resolve_path(clean_target, workspace_root=ws_root, for_write=True)
        write_change_type: Literal["create", "update"] = (
            "update" if resolved_target.exists() else "create"
        )
        file_item = ProposedFileChange(
            path=clean_target,
            change_type=write_change_type,
            content=pending.markdown_content,
            reason=pending.summary,
        )

        # Track whether Testing/Debugging were clean BEFORE saving a Markdown document so saving
        # README.md doesn't falsely mark verified code tests stale.
        ts = project.testing_state
        ts_was_clean = bool(ts is not None and not ts.stale and (ts.last_run is None or not ts.last_run.stale))
        plan_was_clean = bool(ts is not None and ts.current_plan is not None and not ts.current_plan.stale)
        ds_pending_repair = (
            project.debugging_state.pending_repair_proposal
            if project.debugging_state is not None
            else None
        )
        repair_was_clean = bool(
            ds_pending_repair is not None
            and ds_pending_repair.status == "pending_review"
            and not ds_pending_repair.stale
        )

        applied_results, failed_results, skipped_paths, failure_exc = _execute_workspace_file_writes(
            files=[file_item],
            confirmed_overwrite_set=confirmed_overwrite_set,
            ws_root=ws_root,
            project=project,
        )

        now = _utc_now_iso()
        if failure_exc is not None:
            apply_status = "partial_failure" if applied_results else "failed"
            pending.status = apply_status
            pending.updated_at = now
            pending.applied_files = applied_results
            pending.failed_files = failed_results
            pending.skipped_files = skipped_paths

            doc_state.status = apply_status  # type: ignore[assignment]
            doc_state.applied_files = applied_results
            doc_state.failed_files = failed_results
            doc_state.skipped_files = skipped_paths
            doc_state.last_error = str(failure_exc)
            project.updated_at = now
            _write_project_atomic(project, factory_root)

            summary_msg = (
                f"Failed to save documentation '{failed_results[0].path}': {failed_results[0].error}"
                if failed_results
                else str(failure_exc)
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

        post_all_fp, post_code_fp = compute_workspace_fingerprints(ws_root)
        if clean_target.lower().endswith(".md"):
            if ts is not None:
                if plan_was_clean and ts.current_plan is not None:
                    ts.current_plan.code_fingerprint = post_code_fp
                if ts_was_clean and ts.last_run is not None:
                    ts.last_run.workspace_fingerprint = post_all_fp
            if repair_was_clean and ds_pending_repair is not None:
                ds_pending_repair.workspace_fingerprint = post_all_fp
        else:
            _mark_testing_stale_if_present(
                project,
                f"Non-markdown file '{clean_target}' was written by Documentation stage.",
                stale_plan=True,
                stale_files=True,
                stale_run=True,
            )

        pending.target_path = clean_target
        pending.workspace_fingerprint = post_all_fp
        pending.status = "applied"
        pending.applied_at = now
        pending.updated_at = now
        pending.applied_files = applied_results
        pending.failed_files = []
        pending.skipped_files = []

        doc_state.history = (doc_state.history + [pending.model_copy(deep=True)])[
            -MAX_DOC_HISTORY_ITEMS:
        ]
        doc_state.pending_proposal = None
        doc_state.saved_document_path = clean_target
        doc_state.saved_at = now
        doc_state.applied_files = applied_results
        doc_state.failed_files = []
        doc_state.skipped_files = []
        doc_state.last_error = None
        doc_state.stale = False
        doc_state.stale_reason = None
        doc_state.status = "applied"

        project.current_stage = "documentation"
        project.next_stage = "completed"
        project.next_stage_status = "completed"
        project.next_stage_note = (
            f"Documentation saved cleanly to '{clean_target}'. End-to-end Software Factory workflow complete."
        )
        project.updated_at = now
        _write_project_atomic(project, factory_root)

        return ApplyCodingProposalResponse(
            status="applied",
            detail=f"Saved approved documentation to '{clean_target}'.",
            proposal_id=clean_pid,
            task_id="DOCS",
            applied_files=applied_results,
            failed_files=[],
            skipped_files=[],
            project=project,
        )


DOCUMENTATION_AGENT_SYSTEM_INSTRUCTION = (
    "You are PyCraft's Documentation Agent role, a specialist software documentation role operating "
    "on the configured Gemini model.\n"
    "Your task is to create clear, accurate, end-to-end project documentation grounded strictly in "
    "the project's approved requirements, approved design, implemented tasks, safely read workspace files, "
    "saved test results, and saved debugging outcomes.\n\n"
    "Strict Rules:\n"
    "1. NEVER invent features, architecture components, dependencies, setup commands, URLs, or test results.\n"
    "2. Base setup and run instructions ONLY on files actually inspected in the workspace (such as requirements.txt, "
    "package.json, pyproject.toml, Makefile, or main modules). If a command or step cannot be confirmed from the files, "
    "state that explicitly in `unconfirmed_commands_notes` and mark it as unconfirmed inside the Markdown.\n"
    "3. Report tests accurately from the saved Test Run record:\n"
    "   - Claim tests passed ONLY when a current saved test run recorded `status == 'passed'`.\n"
    "   - If tests failed, timed out, were not_run, are stale, or were never executed, report that honestly.\n"
    "4. Cover all 7 required Markdown sections clearly:\n"
    "   - Project Overview & Purpose\n"
    "   - Main Features (from approved requirements and implemented work)\n"
    "   - Architecture & Component Responsibilities (from approved design)\n"
    "   - Setup & Run Instructions (grounded in inspected manifests/files)\n"
    "   - How to Use Implemented Features\n"
    "   - Tests & Results (truthful status from saved test runs and debugging outcomes)\n"
    "   - Possible Future Improvements (explicitly labeled as suggestions)\n"
    "5. NEVER include API key values, tokens, passwords, credentials, or machine-specific absolute paths "
    "(no C:\\Users\\..., /Users/..., /home/... paths). Use generic placeholders like `YOUR_GEMINI_API_KEY` and workspace-relative paths.\n"
    "6. Return ONLY valid JSON matching the DocumentationDraft schema."
)


def parse_and_validate_documentation_output(response: Any) -> DocumentationDraft:
    """Parse and strictly validate Gemini's Documentation Agent structured output."""
    return _parse_structured_output(
        response=response,
        model_cls=DocumentationDraft,
        completeness_fn=validate_documentation_draft_completeness,
        role_label="Documentation Agent",
    )


def _format_documentation_prompt(
    project: FactoryProject,
    preferred_target_path: str,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
    focus_notes: Optional[str] = None,
    workspace_root: Optional[Path] = None,
) -> str:
    """Assemble sanitized project evidence across Stages 1-5 for Documentation Agent."""
    reqs = project.requirements
    design = project.design
    assert reqs is not None and design is not None

    ws_root = workspace_root if workspace_root is not None else get_workspace_root()

    def scrub(val: str) -> str:
        return _scrub_secrets_and_machine_paths(val, workspace_root=ws_root)

    def fmt_list(items: List[str]) -> str:
        return "\n".join(f"- {scrub(item)}" for item in items) if items else "- (None)"

    tasks_lines: List[str] = []
    for task in design.implementation_tasks:
        t_state = project.coding_task_states.get(task.id)
        t_status = t_state.status if t_state else "not_started"
        changed = ", ".join(t_state.files_changed) if t_state and t_state.files_changed else "None"
        tasks_lines.append(
            f"- {task.id}: {scrub(task.description)} | Coding status: {t_status} | Files: {changed}"
        )

    ts = project.testing_state
    if ts is None:
        testing_section = "No test plan or test runs have been recorded yet."
    else:
        plan_info = "No test plan generated yet."
        if ts.current_plan is not None:
            plan_info = (
                f"Plan {ts.current_plan.plan_id} (approved={ts.current_plan.approved}, stale={ts.current_plan.stale}): "
                f"{scrub(ts.current_plan.test_objective)} ({len(ts.current_plan.test_cases)} cases)"
            )
        run_info = "No test run executed yet."
        if ts.last_run is not None:
            lr = ts.last_run
            excerpt = scrub((lr.stdout or "") + "\n" + (lr.stderr or ""))[:1500].strip()
            run_info = (
                f"Run ID: {lr.run_id} | Status: {lr.status} | Stale: {lr.stale} | Exit Code: {lr.exit_code} | "
                f"Command: {scrub(lr.command_display)} | Working Dir: {lr.working_dir}\n"
                f"Detail: {scrub(lr.detail)}\n"
                f"Sanitized Output Excerpt:\n{excerpt or '(empty)'}"
            )
        applied_tests = (
            ", ".join(r.path for r in ts.applied_test_files) if ts.applied_test_files else "None saved"
        )
        testing_section = f"{plan_info}\nSaved Test Files: {applied_tests}\nLatest Test Run:\n{run_info}"

    ds = project.debugging_state
    if ds is None or ds.current_diagnosis is None:
        debugging_section = "No debugging diagnosis recorded."
    else:
        diag = ds.current_diagnosis
        repair_note = "No repair applied."
        if ds.status == "repair_applied" and ds.applied_repair_files:
            repair_note = "Repair applied to: " + ", ".join(r.path for r in ds.applied_repair_files)
        elif ds.pending_repair_proposal is not None:
            repair_note = (
                f"Pending repair proposal {ds.pending_repair_proposal.proposal_id} "
                f"(status={ds.pending_repair_proposal.status})"
            )
        debugging_section = (
            f"Diagnosis {diag.diagnosis_id} (run={diag.run_id}, stale={diag.stale}): "
            f"{scrub(diag.problem_summary)}\n"
            f"Recommended Fix: {scrub(diag.recommended_repair)}\n"
            f"Repair Outcome: {repair_note}"
        )

    workspace_listing = (
        "\n".join(f"- {p}" for p in all_workspace_files[:80])
        if all_workspace_files
        else "- (Workspace has no files yet)"
    )

    if context_files:
        context_block = "\n\n".join(
            f"--- BEGIN WORKSPACE FILE: {path} ---\n{content}\n--- END WORKSPACE FILE: {path} ---"
            for path, content in context_files.items()
        )
    else:
        context_block = "(No workspace files were available to read.)"

    focus_block = f"\nUser Documentation Focus Notes: {scrub(focus_notes)}\n" if focus_notes else ""

    return (
        f"Project Name: {scrub(project.name)}\n"
        f"Preferred Target File Path: {preferred_target_path}\n"
        f"Project Idea: {scrub(project.idea)}\n"
        f"{focus_block}\n"
        "=== STAGE 1: APPROVED REQUIREMENTS ===\n"
        f"Problem Statement: {scrub(reqs.problem_statement)}\n"
        f"Intended Users:\n{fmt_list(reqs.intended_users)}\n"
        f"Functional Requirements:\n{fmt_list(reqs.functional_requirements)}\n"
        f"Non-Functional Requirements:\n{fmt_list(reqs.non_functional_requirements)}\n"
        f"Assumptions:\n{fmt_list(reqs.assumptions)}\n\n"
        "=== STAGE 2: APPROVED ARCHITECTURE & DESIGN ===\n"
        f"Summary: {scrub(design.design_summary)}\n"
        f"Data Flow:\n{fmt_list(design.data_flow)}\n"
        "Components:\n"
        + "\n".join(f"- {scrub(c.name)}: {scrub(c.responsibility)}" for c in design.components)
        + "\n\n"
        "=== STAGE 3: IMPLEMENTATION TASKS & CODING STATUS ===\n"
        + ("\n".join(tasks_lines) if tasks_lines else "- (No design tasks)")
        + "\n\n"
        "=== STAGE 4: TESTING PLANS & SAVED TEST RUNS ===\n"
        f"{testing_section}\n\n"
        "=== STAGE 5: DEBUGGING OUTCOMES ===\n"
        f"{debugging_section}\n\n"
        "=== WORKSPACE FILE INVENTORY ===\n"
        f"{workspace_listing}\n\n"
        "=== SAFELY READ WORKSPACE FILES ===\n"
        f"{context_block}\n\n"
        "Produce accurate project documentation following all 7 required sections. Only mark tests passed if Stage 4 explicitly shows status 'passed' and not stale."
    )


async def generate_documentation_draft(
    project: FactoryProject,
    preferred_target_path: str,
    all_workspace_files: List[str],
    context_files: Dict[str, str],
    focus_notes: Optional[str] = None,
    workspace_root: Optional[Path] = None,
) -> DocumentationDraft:
    """Invoke the Documentation Agent specialist role on approved project artifacts and workspace files."""
    prompt = _format_documentation_prompt(
        project=project,
        preferred_target_path=preferred_target_path,
        all_workspace_files=all_workspace_files,
        context_files=context_files,
        focus_notes=focus_notes,
        workspace_root=workspace_root,
    )
    return await _invoke_structured_gemini_role(
        role_label="Documentation Agent",
        system_instruction=DOCUMENTATION_AGENT_SYSTEM_INSTRUCTION,
        prompt=prompt,
        response_schema=DocumentationDraft,
        parser_fn=parse_and_validate_documentation_output,
    )
