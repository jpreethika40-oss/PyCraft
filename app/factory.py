"""Factory Foundation and Requirements Analyst service for PyCraft (Phase 1).

Provides:
- Persistent project storage separate from the user's code workspace (atomic JSON files).
- Structured RequirementsDraft validation and project stage state management.
- Requirements Analyst role backed by the configured Google Gemini model via `google-genai`.
- Strict stage gating preventing any post-requirements stage from running before approval.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Literal, Optional
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError, field_validator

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
FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]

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
MAX_ITEM_LEN = 1000
MAX_LIST_ITEMS = 50
MAX_JSON_FILE_BYTES = 256 * 1024  # 256 KB guard per project record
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
    """Raised when a later planned stage (such as Design) is requested in Phase 1."""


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
            "The Gemini API key is not configured. Please set GEMINI_API_KEY in your .env file or environment before generating requirements."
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


class FactoryProject(BaseModel):
    """Complete persisted Factory project record (Phase 1)."""

    id: str = Field(..., description="Unique safe project identifier.")
    name: str = Field(..., description="Human-readable project name.")
    idea: str = Field(..., description="User's software idea description.")
    created_at: str = Field(..., description="UTC ISO-8601 creation timestamp.")
    updated_at: str = Field(..., description="UTC ISO-8601 last modified timestamp.")
    current_stage: Literal["requirements"] = Field(default="requirements")
    next_stage: Literal["design"] = Field(default="design")
    next_stage_status: str = Field(default="not_implemented_in_phase_1")
    next_stage_note: str = Field(
        default="Design is the next planned stage and is not implemented in Phase 1."
    )
    requirements_status: Literal["not_generated", "draft", "approved"] = Field(default="not_generated")
    requirements_approved: bool = Field(default=False)
    approved_at: Optional[str] = Field(default=None)
    analyst_role: str = Field(default="Requirements Analyst")
    requirements: Optional[RequirementsDraft] = Field(default=None)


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
    return FactoryProject.model_validate(data)


def to_project_summary(project: FactoryProject) -> FactoryProjectSummary:
    """Build a concise summary model for listing projects without leaking any internal paths."""
    preview = project.idea if len(project.idea) <= 120 else project.idea[:117] + "..."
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


def create_project(
    name: str,
    idea: str,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Create and persist a new Phase 1 Factory project."""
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
        next_stage_status="not_implemented_in_phase_1",
        requirements_status="not_generated",
        requirements_approved=False,
        approved_at=None,
        analyst_role="Requirements Analyst",
        requirements=None,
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
    """Update a project's name and/or idea. Changing the idea invalidates prior approval."""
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
                # Modifying the core idea requires re-approval of requirements if present
                if project.requirements is not None:
                    project.requirements_status = "draft"
                project.requirements_approved = False
                project.approved_at = None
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
    """Persist an AI-generated requirements draft and reset any prior approval."""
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
        project.updated_at = _utc_now_iso()
        _write_project_atomic(project, factory_root)
        return project


def update_project_requirements(
    project_id: str,
    draft: RequirementsDraft,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Save user-edited requirements. Any edit marks requirements as draft requiring re-approval."""
    with _STORAGE_LOCK:
        target = _resolve_project_file(project_id, factory_root)
        if not target.exists():
            raise FileNotFoundError(f"Factory project '{validate_project_id(project_id)}' was not found.")
        project = _load_project_from_file(target)

        project.requirements = draft
        project.requirements_status = "draft"
        project.requirements_approved = False
        project.approved_at = None
        project.updated_at = _utc_now_iso()
        _write_project_atomic(project, factory_root)
        return project


def approve_project_requirements(
    project_id: str,
    approved: bool = True,
    factory_root: Optional[Path] = None,
) -> FactoryProject:
    """Explicitly approve validated requirements for a project."""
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
        _write_project_atomic(project, factory_root)
        return project


def check_next_stage_access(
    project_id: str,
    stage_name: str,
    factory_root: Optional[Path] = None,
) -> None:
    """
    Enforce the Phase 1 stage gate.
    - Rejects any later stage if requirements are not explicitly approved.
    - Rejects later stages as unimplemented in Phase 1 even after approval.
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
        raise StageNotImplementedError(
            "Design is the next planned stage, and it is not implemented in Phase 1."
        )
    raise StageNotImplementedError(
        f"The '{clean_stage.title()}' stage is not implemented in Phase 1. Only Requirements Analysis is available."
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


def parse_and_validate_analyst_output(response: Any) -> RequirementsDraft:
    """
    Parse and strictly validate Gemini's Requirements Analyst output.
    Raises FactoryOutputError on empty, malformed, incomplete, or invalid-type responses.
    """
    parsed_obj = getattr(response, "parsed", None)
    if isinstance(parsed_obj, RequirementsDraft):
        validate_analyst_draft_completeness(parsed_obj)
        return parsed_obj
    if isinstance(parsed_obj, dict):
        try:
            draft = RequirementsDraft.model_validate(parsed_obj)
            validate_analyst_draft_completeness(draft)
            return draft
        except (ValidationError, ValueError) as exc:
            raise FactoryOutputError(
                "The Requirements Analyst returned an incomplete or invalid requirements structure. Please try again."
            ) from exc

    raw_text = _extract_response_text(response)
    if not raw_text:
        raise FactoryOutputError(
            "The Requirements Analyst returned an empty response. Please try again."
        )

    cleaned_json = _strip_json_fences(raw_text)
    try:
        payload = json.loads(cleaned_json)
    except json.JSONDecodeError as exc:
        raise FactoryOutputError(
            "The Requirements Analyst did not return valid structured JSON. Please try again."
        ) from exc

    if not isinstance(payload, dict):
        raise FactoryOutputError(
            "The Requirements Analyst returned an unexpected response format instead of a requirements object."
        )

    try:
        draft = RequirementsDraft.model_validate(payload)
        validate_analyst_draft_completeness(draft)
        return draft
    except (ValidationError, ValueError) as exc:
        raise FactoryOutputError(
            f"The Requirements Analyst output failed validation: {exc}"
        ) from exc


async def generate_requirements_draft(
    project_name: str,
    project_idea: str,
) -> RequirementsDraft:
    """
    Run the Requirements Analyst role using PyCraft's configured Gemini integration.

    Checks configuration BEFORE creating a client or calling Gemini.
    Validates model output strictly before returning.
    """
    # 1. Pre-flight check: verify required config before creating client or calling model
    api_key, models_to_try = get_gemini_config()

    clean_name = _clean_text_value(project_name, "name", MAX_PROJECT_NAME_LEN)
    clean_idea = _clean_text_value(project_idea, "idea", MAX_IDEA_LEN)

    prompt = (
        f"Project Name: {clean_name}\n\n"
        f"Software Idea:\n{clean_idea}\n\n"
        "Please analyze this software idea and produce the structured Phase 1 requirements draft."
    )

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60000),
    )

    config = types.GenerateContentConfig(
        system_instruction=REQUIREMENTS_ANALYST_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=RequirementsDraft,
        temperature=0.2,
    )

    last_error_detail: Optional[str] = None
    last_status_code: int = 502

    for model_name in models_to_try:
        try:
            logger.info(f"Requirements Analyst invoking configured model: {model_name}")
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=model_name,
                contents=[types.Content(role="user", parts=[types.Part.from_text(text=prompt)])],
                config=config,
            )
            return parse_and_validate_analyst_output(response)

        except FactoryOutputError:
            # Propagate malformed output directly without retrying unrelated errors
            raise

        except (errors.APIError, errors.ClientError, errors.ServerError) as exc:
            raw_err = str(exc.message) if hasattr(exc, "message") and exc.message else str(exc)
            err_text = redact_secret(raw_err, api_key)
            logger.warning(f"Requirements Analyst model {model_name} API error: {err_text}")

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
                continue
            if "503" in err_text or "UNAVAILABLE" in err_text or "high demand" in err_text:
                last_status_code = 503
                last_error_detail = "The AI service is currently busy. Please try again shortly."
                continue

            raise FactoryUpstreamError(
                f"Gemini API returned an error: {err_text}",
                status_code=502,
            ) from exc

        except Exception as exc:
            err_text = redact_secret(str(exc), api_key)
            logger.error(f"Requirements Analyst error on model {model_name}: {err_text}")
            if "timed out" in err_text.lower() or "timeout" in err_text.lower():
                raise FactoryUpstreamError(
                    "The request to the Requirements Analyst timed out. Please try again.",
                    status_code=504,
                ) from exc
            raise FactoryUpstreamError(
                "An error occurred while contacting the AI service for requirements analysis. Please try again.",
                status_code=500,
            ) from exc

    raise FactoryUpstreamError(
        last_error_detail or "Unable to generate requirements with the configured AI service.",
        status_code=last_status_code,
    )
