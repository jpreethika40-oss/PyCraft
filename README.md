# PyCraft: My Personal AI Coding Agent

PyCraft is an AI coding agent running in a clean browser-based chat interface backed by Python. PyCraft autonomously inspects, reads, creates, and updates project files within a restricted workspace to help developers write, understand, and debug code.

This project is built and documented incrementally across phases:
- **Phase 1:** Project Foundation, Web Chat Interface & FastAPI Server *(Complete)*
- **Phase 2:** Google Gemini AI Model Integration (`google-genai` SDK) & Multi-Turn Chat *(Complete)*
- **Phase 3:** Restricted Workspace Tools: Safe File Listing & Text File Reading *(Complete)*
- **Phase 4:** Restricted Workspace Tools: Safe File Creation & Atomic Updates *(Complete)*
- **Phase 5:** Autonomous Coding Agent Loop, Function Calling & Workspace Tools *(Complete)*

---

## Architecture & Technology Choices

- **Language:** Python 3.10+
- **Backend Framework:** [FastAPI](https://fastapi.tiangolo.com/) for high performance, automatic request validation, and lightweight routing.
- **ASGI Server:** [Uvicorn](https://www.uvicorn.org/) to run the FastAPI application.
- **AI SDK (Phase 2 & 5):** [google-genai](https://github.com/googleapis/python-genai) official Google GenAI Python SDK.
- **AI Model:** Google Gemini (`gemini-3.5-flash-lite` by default, configurable via `GEMINI_MODEL`, with automatic fallback support).
- **Workspace Security (Phases 3 & 4):** Sandboxed path containment module in `app/workspace.py` providing strict directory jail, size caps, UTF-8 encoding validation, and atomic writes.
- **Agent Orchestrator (Phase 5):** Multi-turn tool execution loop in `app/agent.py` with strict tool allowlist, accidental overwrite safeguards, and Server-Sent Events (SSE) activity streaming.
- **Frontend:** Clean, responsive HTML5, CSS3, and modern JavaScript with collapsible Workspace panel, file previewer, and real-time tool activity indicators.
- **Communication:** HTTP JSON endpoints and Server-Sent Events (`GET /` to serve UI, `POST /chat` for conversational AI & SSE streaming, `GET /workspace/files`, `GET /workspace/file`, `POST /workspace/read`, and `POST /workspace/write` for workspace operations).

---

## Project Structure

```text
PyCraft/
├── app/
│   ├── __init__.py           # Package marker for the app module
│   ├── main.py               # FastAPI routes, input validation & API endpoints
│   ├── workspace.py          # Workspace isolation, path containment & safe read/write/delete tools
│   ├── factory.py            # Factory project persistence, Requirements/Design/Coding/Testing/Debugging/Documentation roles & gates
│   ├── agent.py              # Autonomous agent loop, function calling & strict tool allowlist
│   └── static/
│       ├── index.html        # Clean, responsive chat, workspace & Software Factory interface
│       ├── styles.css        # Modern responsive dark/light styles & activity indicators
│       └── app.js            # Client-side chat, workspace & Factory logic with safe DOM rendering
├── workspace/                # Default isolated workspace directory for file operations
├── factory_data/             # Persistent Factory project metadata (separate from workspace/)
│   └── projects/             # One atomically written JSON file per Factory project
├── tests/
│   ├── test_workspace.py     # Automated test suite for workspace safeguards & endpoints
│   ├── test_agent.py         # Automated test suite for agent loop & tool orchestration
│   ├── test_delete_tool.py   # Automated test suite for safe file deletion & confirmation
│   ├── test_interface_and_fix.py # UI contracts & workspace preview tests
│   ├── test_factory_phase1.py    # Automated test suite for Factory Phase 1 & Requirements Analyst
│   ├── test_factory_phase2.py    # Automated test suite for Factory Phase 2 & Design Agent
│   ├── test_factory_phase3.py    # Automated test suite for Factory Phase 3 & Coding Agent
│   ├── test_factory_phase4.py    # Automated test suite for Factory Phase 4 & Testing Agent
│   ├── test_factory_phase5.py    # Automated test suite for Factory Phase 5 & Debugging Agent
│   └── test_factory_phase6.py    # Automated test suite for Factory Phase 6 & Documentation Agent
├── .env.example              # Environment variables template (GEMINI_API_KEY, GEMINI_MODEL, PYCRAFT_WORKSPACE, PYCRAFT_FACTORY_DIR)
├── .gitignore                # Ignores venv, caches, local .env & OS files
├── requirements.txt          # Python dependencies (fastapi, uvicorn, google-genai)
└── README.md                 # Complete project documentation and run guide
```

---

## Setup & Installation

### 1. Prerequisites
- Python 3.10 or higher installed on your machine.
- A Google Gemini API Key from [Google AI Studio](https://aistudio.google.com/) (required for Phase 2 chat and Phase 5 agent).

### 2. Create and Activate Virtual Environment

Open PowerShell in the `C:\PyCraft` directory:

```powershell
# Create virtual environment (if not already created)
python -m venv .venv

# Activate on Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
```

*(If PowerShell restricts scripts, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or activate via Command Prompt with `.venv\Scripts\activate.bat`).*

### 3. Install Dependencies

Install all dependencies (FastAPI, Uvicorn, and Google GenAI SDK):
```powershell
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root:
```env
GEMINI_API_KEY=your_actual_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
PYCRAFT_WORKSPACE=workspace
```

---

## Phase 1: Project Foundation & Architecture

In **Phase 1**, the core client-server architecture was built and verified:
1. **Frontend Chat Interface:**
   - Single-page application with clean PyCraft branding, message history container, visible loading state (animated typing dots), and error handling.
   - Fully responsive design supporting desktop and mobile screens.
   - Strict XSS protection using DOM `textContent` rendering (never raw `innerHTML`).
2. **FastAPI Backend:**
   - Static asset serving for CSS and JavaScript.
   - Input validation rejecting empty or whitespace-only messages with HTTP 400.
   - Initial temporary stub response confirming client-server connectivity before adding external AI models.

---

## Phase 2: Google Gemini AI Model Integration

In **Phase 2**, the temporary response stub was replaced with live calls to the **Google Gemini AI model** using the official `google-genai` Python SDK.

### Architecture & Communication Flow:
```text
┌─────────────────┐       JSON POST /chat       ┌──────────────────────┐      google-genai SDK      ┌─────────────────────┐
│                 │ ──────────────────────────► │                      │ ─────────────────────────► │                     │
│  Browser Client │                             │   FastAPI Backend    │                            │  Google Gemini API  │
│ (HTML/CSS/JS)   │ ◄────────────────────────── │   (app/main.py)      │ ◄───────────────────────── │  (Cloud AI Model)   │
└─────────────────┘       JSON { reply }        └──────────────────────┘       Generated Text       └─────────────────────┘
```

1. **Security Isolation:** The browser **never** communicates with Gemini directly. The API key resides strictly in the Python backend environment, keeping credentials secure.
2. **Multi-Turn Context:** The backend accepts recent session conversation history and forwards it to Gemini so users can ask contextual follow-up questions.
3. **General Intelligence:** PyCraft answers both programming questions (Python, JavaScript, Go, Rust, C++, SQL, etc.) and general questions.
4. **Resilience & Fallbacks:** Built-in retry with fallback models (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-3.1-flash-lite`) and clear error handling for rate limits or network timeouts.
5. **Credential Sanitization:** If upstream errors occur, the backend redacts any accidental key leakage before returning error details.

---

## Phase 3 & 4: Restricted Workspace Tools

In **Phases 3 and 4**, PyCraft provides a sandboxed workspace service (`app/workspace.py`) and dedicated REST endpoints for safely listing, reading, creating, and updating text files inside the workspace.

### 1. Workspace Configuration
The workspace root directory is determined as follows:
- Configured via the `PYCRAFT_WORKSPACE` environment variable (e.g. `PYCRAFT_WORKSPACE=workspace` or `PYCRAFT_WORKSPACE=C:\custom\path`).
- If unset, it defaults to the `workspace/` folder inside the project root.
- The directory is automatically created at initialization if it does not already exist.
- Paths are always canonicalized and resolved to absolute paths internally, while all API responses return workspace-relative paths with forward slashes (`/`).

### 2. File Creation & Update Behavior (Phase 4)
- **New File Creation:** If the target path does not exist, PyCraft creates the file and any necessary parent directories inside the workspace.
- **Accidental Overwrite Protection:** If the file already exists and `overwrite` is `false` (the default), the request is rejected with **HTTP 409 Conflict**. Existing files are never silently replaced.
- **Explicit Content Updates:** If the file exists and `overwrite` is `true`, its contents are safely replaced.
- **Atomic Writes:** All writes are performed atomically. Content is written to a temporary file (`.tmp_*`) in the target's parent directory, flushed and synced to disk, and then swapped using `os.replace`. An interrupted write will never corrupt or leave a partially written file.

### 3. File Access Safeguards & Security Model
All read and write operations in `app/workspace.py` strictly enforce defense-in-depth protections:

- **Strict Containment (Jail):** All target paths are resolved canonical paths validated against `resolved_path.relative_to(workspace_root)`. Any path attempting to resolve outside the workspace root raises `PermissionError` (mapped to **HTTP 403 Forbidden**).
- **Symlink Protection:** Directory symlinks are never descended into during listing. Symlinks pointing outside the workspace boundary are rejected (HTTP 403).
- **Directory Traversal Blocking:** Any path containing `..` or relative parent navigation is rejected immediately (mapped to **HTTP 400 Bad Request**).
- **Absolute Path Rejection:** Paths beginning with `/`, `\`, or Windows drive letters (e.g., `C:`) are rejected (HTTP 400). Only workspace-relative paths are accepted.
- **Sensitive & Secret Exclusions:** Consistently across listing, reading, and writing, the following are strictly excluded:
  - Hidden files/directories (starting with `.`, such as `.git`, `.env`, `.vscode`, `.idea`)
  - Virtual environments (`.venv`, `venv`, `env`, `ENV`, `node_modules`)
  - Python caches (`__pycache__`, `*.pyc`, `*.pyo`, `.pytest_cache`)
  - Credential files and keys (`id_rsa`, `*credentials*`, `*secrets*`, `*token*`, `*.pem`, `*.key`)
  - Binary and archive extensions (`.exe`, `.dll`, `.bin`, `.zip`, `.tar`, `.pdf`, `.png`, `.jpg`, etc.)
  - On write, targeting excluded files returns **HTTP 403 Forbidden**. On read, they return **HTTP 404 Not Found**.
- **File Size Limit (100 KB):** Reading or writing files larger than 100 KB (102,400 bytes) is rejected with **HTTP 413 Content Too Large** to protect memory and token context.
- **Text & UTF-8 Encoding Validation:** Files or payloads containing binary null bytes (`\x00`) or non-UTF-8 bytes are rejected with **HTTP 415 Unsupported Media Type**.
- **Directory Access Prevention:** Requesting a directory path to read or write returns **HTTP 400 Bad Request** ("Path is a directory, not a regular file").
- **No Path Leakage:** Only relative, normalized paths (e.g. `hello.txt` or `docs/sample.txt`) are returned in API responses; host absolute paths are never leaked.

---

## Phase 5: Autonomous Coding Agent Loop & Function Calling

In **Phase 5**, PyCraft connects Google Gemini directly to its sandboxed workspace file tools via an autonomous multi-turn agent loop (`app/agent.py`).

### Agent Loop Workflow:
```text
  User Message
       │
       ▼
┌──────────────┐
│  FastAPI     │ ────► Initializes Google GenAI Client with tools & conversation
│  /chat route │
└──────────────┘
       │
       ▼
┌────────────────────────────────────────────────────────────────────────┐
│                          Agent Loop (Max 6 Iterations)                 │
│                                                                        │
│   1. Model Generation: Gemini analyzes context and tool declarations    │
│                                                                        │
│   2. Tool Call Requested?                                              │
│        ├─ NO  ──► Extract final text answer ──► Return to user         │
│        │                                                               │
│        └─ YES ──► Check tool allowlist:                                 │
│                   - list_workspace_files                               │
│                   - read_workspace_file                                │
│                   - write_workspace_file                               │
│                   Broadcast activity update (SSE)                      │
│                   Execute approved Python workspace function           │
│                   Format FunctionResponse (role="user")                │
│                   Append response to contents ──► Loop back to step 1  │
└────────────────────────────────────────────────────────────────────────┘
```

### Key Capabilities & Safeguards:

1. **Strict Tool Allowlist (`TOOL_ALLOWLIST`):**
   Only three approved Python functions are exposed to the model:
   - `list_workspace_files`: list relative paths of readable text files.
   - `read_workspace_file`: read UTF-8 content of a workspace-relative file.
   - `write_workspace_file`: create or update a UTF-8 text file.
   Any unapproved function or arbitrary code execution request is immediately rejected.

2. **Accidental Overwrite Confirmation Rule:**
   The agent will **never** silently overwrite an existing file. If the model attempts to write to a path that already exists in the workspace, `check_user_overwrite_confirmation` verifies whether the user explicitly authorized replacing that file. A tool argument alone (`overwrite: true` generated by the model) is NOT sufficient. If unconfirmed, the tool returns a conflict status, and the agent asks the user for explicit confirmation before overwriting.

3. **Real-Time Activity Indicators (SSE Streaming):**
   When the browser client connects using `Accept: text/event-stream`, the agent loop streams live activity updates (e.g. *"Listing workspace files..."*, *"Reading hello.txt..."*, *"Writing notes.txt..."*) directly into the chat bubble, replacing the generic typing dots with transparent progress.

4. **Automatic Workspace Panel Synchronization:**
   Whenever the agent loop creates or updates a file (`files_modified = True`), the chat UI automatically triggers a refresh of the Workspace file list so the user immediately sees the changes.

5. **Loop Termination Protection:**
   The agent loop enforces `MAX_TOOL_ITERATIONS = 6` to prevent runaway or looping tool calls, terminating gracefully if a model exceeds the threshold.

---

## Complete API Reference

### Frontend & Chat Endpoints

#### 1. `GET /`
- **Purpose:** Serves the PyCraft chat web application (`index.html`).
- **Response:** HTML web page (Status 200).

#### 2. `POST /chat`
- **Purpose:** Receives user chat message and prior conversation history, executes the multi-turn agent loop with Gemini and workspace tools, and returns the AI reply.
- **Headers:**
  - `Accept: text/event-stream` (optional): Stream real-time activity events and final response via Server-Sent Events.
  - `Accept: application/json` (default): Return standard JSON response.
- **Request Body (JSON):**
  ```json
  {
    "message": "List my workspace files and tell me what is inside hello.txt",
    "history": [
      {"role": "user", "content": "Hi"},
      {"role": "model", "content": "Hello! How can I help you today?"}
    ]
  }
  ```
- **Response Body (JSON - Status 200 OK):**
  ```json
  {
    "reply": "Your workspace contains hello.txt. Inside, it says: ...",
    "status": "ok",
    "tools_used": ["list_workspace_files", "read_workspace_file"],
    "files_modified": false
  }
  ```

### Workspace Tool Endpoints (Phase 3 & Phase 4)

#### 3. `GET /workspace/files`
- **Purpose:** List all readable, non-excluded text files inside the workspace.
- **Response Body (JSON - Status 200 OK):**
  ```json
  {
    "files": [
      "hello.txt",
      "docs/notes.txt"
    ],
    "count": 2
  }
  ```

#### 4. `GET /workspace/file?path={relative_path}`
- **Purpose:** Read the text content of a workspace file via query parameter.
- **Parameters:**
  - `path` (string, required): Workspace-relative path to the file (e.g. `hello.txt`).
- **Response Body (JSON - Status 200 OK):**
  ```json
  {
    "path": "hello.txt",
    "content": "Hello! This is a sample file inside the PyCraft workspace.\n...",
    "size": 137
  }
  ```

#### 5. `POST /workspace/read`
- **Purpose:** Read the text content of a workspace file via JSON request payload.
- **Request Body (JSON):**
  ```json
  {
    "path": "hello.txt"
  }
  ```

#### 6. `POST /workspace/write`
- **Purpose:** Safely create a new text file or update an existing text file inside the workspace.
- **Request Body (JSON):**
  ```json
  {
    "path": "notes.txt",
    "content": "PyCraft agent working smoothly!",
    "overwrite": false
  }
  ```
- **Response Body (JSON - Status 200 OK):**
  ```json
  {
    "path": "notes.txt",
    "operation": "created",
    "bytes_written": 32,
    "status": "ok"
  }
  ```

---

## Manual Verification Guide

### 1. Start the Server
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Open your browser to: **`http://127.0.0.1:8000/`**

### 2. Test Autonomous Tool Calling via Browser Chat

Try asking PyCraft the following prompts in the chat:
1. **List Workspace Files:**
   > *"What files do I have in my workspace?"*
   - PyCraft will display *"Listing workspace files..."* in the typing indicator, call `list_workspace_files`, and reply with the list of files (`hello.txt`).

2. **Read Workspace File:**
   > *"What is written inside hello.txt?"*
   - PyCraft will display *"Reading hello.txt..."*, call `read_workspace_file`, and explain the content.

3. **Create a New File:**
   > *"Create a file named todo.txt with a list of 3 items for a coding project."*
   - PyCraft will display *"Writing todo.txt..."*, create the file in the workspace, and automatically refresh the Workspace panel to show `todo.txt`.

4. **Accidental Overwrite Protection:**
   > *"Save the word Test into hello.txt."*
   - PyCraft will inspect the file, note that `hello.txt` already exists, and ask you for confirmation: *"The file 'hello.txt' already exists in the workspace. Would you like to overwrite it?"*
   - Replying *"Yes, overwrite it"* will proceed with the update.

### 3. Run Full Automated Test Suite
Run all 52 automated unit and integration tests across all phases:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

---

## Project Roadmap & Phase Comparison

| Capability | Phase 1 (Foundation) | Phase 2 (Gemini Chat) | Phase 3 (Read Tools) | Phase 4 (Write Tools) | Phase 5 (Agent Loop) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Web UI** | Clean chat interface | Refined product design | Unchanged (isolated) | Workspace panel & previewer | **Real-time activity & auto-refresh** |
| **Backend Server** | FastAPI foundation | FastAPI + `google-genai` | FastAPI + Workspace read | FastAPI + Workspace write | **Agent orchestrator & SSE streaming** |
| **AI Integration** | Echo stub | Live Gemini Model | Live Gemini Model | Live Gemini Model | **Autonomous tool calling** |
| **Workspace Listing**| None | None | Safe file listing | Safe file listing | **Autonomous `list_workspace_files`** |
| **Workspace Reading**| None | None | Jailed UTF-8 reader | Jailed UTF-8 reader | **Autonomous `read_workspace_file`** |
| **Workspace Writing**| None | None | None | Safe atomic write/update | **Autonomous `write_workspace_file`** |
| **Overwrite Safety** | None | None | None | HTTP 409 Conflict check | **Explicit user confirmation check** |
| **Safety Limits** | None | None | 100 KB limit | 100 KB limit | **Max 6 iterations limit + tool allowlist** |
| **Agent Loop** | None | None | None | None | **Multi-turn reasoning & tool loop** |

---

## Software Factory — Phase 1: Factory Foundation & Requirements Analyst

In **Factory Phase 1**, PyCraft adds an interactive **Software Factory** area alongside the existing Chat and Workspace browser so users can turn raw software ideas into reviewed, approved requirements before any Design or Coding stage runs.

### How Requirements Analyst Works (Specialist Role, Same Configured Model)
- The **Requirements Analyst** is a dedicated **specialist role** powered by the same configured Google Gemini model (`GEMINI_MODEL` via the backend `google-genai` SDK) — **not a separate AI model**.
- Guided by role-specific system instructions and structured JSON output validation (`RequirementsDraft`), the Analyst reads your project name and software idea, avoids inventing unprovided facts, and captures missing or uncertain details as **Assumptions** and **Open Questions**.
- The API key stays strictly on the FastAPI backend and is never sent to browser code or returned in API error payloads.

### Factory Workflow (Phase 1)
1. **Open Factory:** Click **🏭 Factory** in the top header or **Software Factory** in the sidebar.
2. **Create Project:** Enter a project name and software idea (`POST /factory/projects`).
3. **Generate Requirements Draft:** Click **Generate Requirements Draft** (`POST /factory/projects/{id}/requirements/generate`). The Requirements Analyst produces:
   - Problem statement
   - Intended users
   - Functional requirements
   - Non-functional requirements
   - Assumptions
   - Open questions
4. **Review & Edit:** Review the structured sections, edit any fields (`PUT /factory/projects/{id}/requirements`), or update the project idea (`PUT /factory/projects/{id}`). Any edit resets approval to **Draft**.
5. **Explicit Approval:** Click **Approve Requirements** (`POST /factory/projects/{id}/requirements/approve`).
6. **Stage Gate:** Later stages cannot run before explicit approval (`HTTP 409 Conflict`). Even after approval, **Design** is displayed as the next planned stage and is clearly marked **Not implemented in Phase 1** (`HTTP 501 Not Implemented`).

### Project Persistence
- Factory projects are stored as validated JSON files inside `factory_data/projects/{project_id}.json` (configurable via `PYCRAFT_FACTORY_DIR`), completely separate from user files in `workspace/`.
- Writes use the same atomic pattern (`NamedTemporaryFile` + `fsync` + `os.replace`) as the workspace service, so interrupted saves never corrupt project files and saved projects survive page refreshes and server restarts.
- Phase 1 never creates or modifies source files inside `workspace/`.

### Factory Phase 1 API Endpoints
- `GET /factory/projects` — List saved projects and status summaries.
- `POST /factory/projects` — Create a new named project with a software idea.
- `GET /factory/projects/{project_id}` — Fetch full project details, requirements draft, and approval state.
- `PUT /factory/projects/{project_id}` — Update project name or idea.
- `POST /factory/projects/{project_id}/requirements/generate` — Run the Requirements Analyst role on the project idea.
- `PUT /factory/projects/{project_id}/requirements` — Save edited requirements draft.
- `POST /factory/projects/{project_id}/requirements/approve` — Explicitly approve current requirements.
- `POST /factory/projects/{project_id}/stages/{stage_name}` — Stage gate endpoint enforcing approval before later stages (unlocks `design` after requirements approval; returns `409` if unapproved/stale, and `501` for `coding` in Phase 2).

---

## Software Factory — Phase 2: Design Agent

In **Factory Phase 2**, PyCraft extends the Software Factory workflow so any project with **explicitly approved requirements** can run a specialist **Design Agent** to propose an architecture, component breakdown, data flow, and ordered implementation task plan before any coding happens.

### How the Design Agent Works (Specialist Role, Same Configured Model)
- Like the Requirements Analyst, the **Design Agent** is a distinct **specialist role** powered by your same configured Google Gemini model (`GEMINI_MODEL` via the backend `google-genai` SDK) — **not a separate AI model**.
- The Design Agent cannot run until requirements are approved (`HTTP 409 Conflict` otherwise), and it always reads from the project's **saved, approved requirements** (never an unapproved draft).
- Outputs are strictly validated against the `DesignDraft` JSON schema (checking non-empty components, data flow, unique task IDs, non-empty acceptance criteria, and valid task dependencies) before saving.

### Design Proposal Structure
Each generated or edited Design Draft includes:
- **Design Summary:** Concise overview of the proposed technical approach.
- **Proposed Components & Responsibilities:** Structured component cards defining what each part does.
- **Data Flow Between Components:** Ordered end-to-end steps showing how requests and data travel.
- **Ordered Implementation Task List:** Step-by-step tasks, each with a stable ID (e.g. `TASK-1`), description, measurable acceptance criteria, and prerequisite task ID dependencies.
- **Risks, Assumptions & Decisions Requiring Review:** Explicit uncertainties and choices for user sign-off.
- **Optional Mermaid Diagram Source:** Rendered safely in a `<pre><code>` block using `textContent` (never executed or inserted as raw HTML).

### Stale-Data & Explicit Approval Protections
- **Editing Design:** Modifying and saving the design (`PUT /factory/projects/{project_id}/design`) clears any prior design approval (`design_approved: false`) and returns the design status to **Draft** until you approve again.
- **Changing Requirements or Idea:** Editing requirements, regenerating requirements, or changing the project's software idea clears prior design approval and marks any existing design as **Stale** (`design_stale: true`, `design_status: "stale"`). A stale design cannot be approved (`HTTP 409 Conflict`) until you regenerate Design or edit and save the design after re-approving requirements.
- **Coding Stage Remains Unavailable:** **Coding** is displayed as the next planned stage, blocked until design approval (`HTTP 409 Conflict`), and clearly marked **Not implemented in Phase 2** (`HTTP 501 Not Implemented`). Phase 2 never creates or modifies source files inside `workspace/`.

### Factory Phase 2 API Endpoints
- `POST /factory/projects/{project_id}/design/generate` — Run the Design Agent role on approved requirements and save a `draft` design.
- `PUT /factory/projects/{project_id}/design` — Validate and save edited design proposal and implementation tasks (clears design approval).
- `POST /factory/projects/{project_id}/design/approve` — Explicitly approve a current, non-stale design (`design_approved: true`, timestamped).
- `POST /factory/projects/{project_id}/stages/{stage_name}` — Returns `200` for `design` once requirements are approved; requires approved non-stale design for `coding` (`409` otherwise) and returns `501` in Phase 2.

### Manual Verification Steps (Browser)
1. Start the server (`uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`) with a valid `GEMINI_API_KEY` in `.env` and open **🏭 Factory**.
2. Open or create a project and confirm **Generate Design** stays disabled until you click **Approve Requirements**.
3. Click **Approve Requirements**, then click **Generate Design** to inspect the components, data flow, ordered tasks, risks, assumptions, decisions, and optional Mermaid source.
4. Click **Edit Design**, add or update a component or task, click **Save Design Edits**, and verify the status returns to **Draft — Pending Approval**.
5. Click **Approve Design** and refresh the page to confirm the approved design, timestamp, and unlocked **Coding Stage** persist cleanly.
6. Edit requirements again on that project and confirm the Design card immediately displays the **Stale** warning and blocks approval until updated.

---

## Software Factory — Phase 3: Task-Based Coding Agent

In **Factory Phase 3**, any project with **explicitly approved requirements and a current approved design** can run a specialist **Coding Agent** on one chosen task from the approved implementation plan, inspect every full file change before touching disk, cancel or explicitly approve applying that exact proposal, and automatically refresh the Workspace panel.

### How the Coding Agent Works (Specialist Role, Same Configured Model)
- Like the Requirements Analyst and Design Agent, the **Coding Agent** is a distinct specialist role running on your same configured Gemini model (`GEMINI_MODEL` via the backend `google-genai` SDK) — **not a separate AI model**.
- It strictly receives the project's approved requirements, approved design, ONE selected implementation task, and existing workspace files safely read via `list_workspace_files()` and `read_workspace_file()` in `app/workspace.py` (capped at `10` context files and `64 KB` cumulative text; excluded/hidden/sensitive/binary/oversized files are never read).
- Generating a proposal **never writes or edits workspace files directly**. The proposal (`CodingProposalRecord`) is stored inside the project metadata outside `workspace/` with:
  - Selected `task_id` and `task_title`
  - Short approach explanation (`approach_summary`) and reviewer notes
  - Each proposed relative `path`, `change_type` (`create` vs `update`), complete UTF-8 `content`, and `reason`
- Safety limits enforced on every proposal: maximum `8` files per proposal, maximum `100 KB` per file (matching `app/workspace.py`), maximum `256 KB` cumulative proposed content per proposal, no duplicate paths, and strict workspace containment validation.

### Approval, Overwrite & Stale-Data Protections
- **Review Before Write:** Full file contents are rendered safely in the browser via `.textContent` before you click **Approve & Apply Changes** (`POST /factory/projects/{id}/coding/apply`) or **Cancel Proposal** (`POST /factory/projects/{id}/coding/cancel`).
- **Workspace Safeguards & Overwrite Confirmation:** Every path is revalidated through `validate_and_resolve_path(..., for_write=True)` and `write_workspace_file(...)` on apply. If a proposal would overwrite an existing workspace file, the backend returns `HTTP 409 Conflict` (`overwrite_confirmation_required`) and the UI asks for explicit confirmation naming the exact file path(s) before proceeding.
- **Accurate Partial-Failure Handling:** If writing one file succeeds and a later file fails, the task records `partial_failure` (never falsely marked `applied`/complete) and reports written, failed, and skipped files clearly.
- **Stale Invalidation:** Updating the project idea, editing/regenerating requirements, or editing/regenerating design marks dependent tasks and pending proposals `stale` and blocks applying stale proposals (`HTTP 409`) until upstream stages are approved again and a fresh proposal is prepared.
- **Scope Limit:** **Testing** is displayed as the next planned stage and remains unavailable in Phase 3 (`HTTP 501 Not Implemented`). Phase 3 does not run tests or execute shell commands.

### Factory Phase 3 API Endpoints
- `POST /factory/projects/{project_id}/coding/propose` — Prepare a reviewable `CodingProposalRecord` for one approved task (`{ "task_id": "TASK-1" }`).
- `POST /factory/projects/{project_id}/coding/cancel` — Cancel the current pending proposal without touching workspace files.
- `POST /factory/projects/{project_id}/coding/apply` — Explicitly approve and apply the exact displayed proposal (`proposal_id`, `approved`, `confirmed_overwrite_paths`).
- `POST /factory/projects/{project_id}/stages/{stage_name}` — Returns `200` for `design` / `coding` once upstream stages are approved, and `501` for `testing` / later stages in Phase 3.

### Manual Verification Steps (Phase 3 Browser Walkthrough)
1. Start the server (`.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`) and open **🏭 Factory**.
2. Confirm **Task-Based Coding** stays locked until both requirements and design are explicitly approved.
3. Select a task (e.g., `TASK-1`) and click **Prepare Proposal**. Verify the proposal appears with `create`/`update` badges and complete proposed contents, while Workspace file count has NOT changed yet.
4. Click **Cancel Proposal** once to verify cancellation leaves workspace untouched, then prepare again and click **Approve & Apply Changes**.
5. Verify Workspace updates automatically, preview the newly written file, and confirm preparing an update to that existing file triggers an explicit overwrite confirmation dialog before writing.
6. Refresh the page and verify persisted task status and changed file records remain intact.

---

## Software Factory — Phase 4: Testing Agent

In **Factory Phase 4**, any project with **explicitly approved requirements and a current approved design** unlocks a specialist **Testing Agent** (`Testing Agent`) that prepares a traceable test plan, proposes optional automated test files for review before saving, and runs only allowlisted test commands after separate per-run user approval.

### Three Separate Explicit Approvals
1. **Approve Test Plan (`POST /factory/projects/{id}/testing/plan/approve`):** Reviews the structured objective, summary, traceable test cases (`TC-*` mapped to `requirement_or_task_ref`, `setup_inputs`, `steps`, `expected_result`, `priority`, and `manual`/`automated` type). Approving the plan does NOT save files or run commands.
2. **Approve & Save Test Files (`POST /factory/projects/{id}/testing/files/apply` or `.../cancel`):** Proposed test files remain pending outside `workspace/` until inspected and explicitly saved through `app/workspace.py` containment and overwrite confirmation (`HTTP 409 overwrite_confirmation_required`). Saving test files does NOT run tests automatically.
3. **Approve & Run Tests (`POST /factory/projects/{id}/testing/run`):** Before running any test, the UI shows the exact allowlisted preset command, workspace-relative working directory, and execution notice. Every execution requires a fresh explicit confirmation (`approved_execution: true` and matching `expected_command`).

### Safe Test Execution & Stack Support
- **Same Configured Model:** The Testing Agent is a distinct specialist role using your configured Gemini model (`GEMINI_MODEL`) — not a separate model.
- **No Arbitrary Shell Commands:** PyCraft never executes model-supplied strings or invokes a shell (`shell=False`). Only allowlisted runner presets are available:
  - **Python** (`*.py` / `pyproject.toml` / `requirements.txt` detected in workspace): `python_unittest` (`<venv python> -m unittest discover -v`) and, when installed in the environment, `python_pytest` (`<venv python> -m pytest`).
  - **Node** (`package.json` / `*.js` / `*.ts` with supported local Node): `node_test` (`node --test`).
  - **Static Web (`index.html` / CSS / unsupported stack):** No CLI preset is offered; the UI displays the manual/traceable Test Plan clearly and keeps test execution unavailable.
- **Execution Bounds & Environment Hygiene:** Working directory is canonicalized and verified inside `PYCRAFT_WORKSPACE`, `GEMINI_API_KEY` is stripped from the subprocess environment, runs time out after `20` seconds, captured output is capped at `16,000` characters (flagging truncation accurately), zero-test runs (`Ran 0 tests` / `collected 0 items`) are reported as `not_run` (never falsely marked `passed`), and failures never trigger automatic code edits. *(Workspace path checks are not a complete OS sandbox — always inspect code and the displayed command before approving a run.)*
- **Live Staleness Detection & Scope Limit:** Changes to requirements, design, Coding apply runs, or workspace files (tracked via content hashes) mark test plans and prior results `stale`. **Debugging** is shown as the next planned stage and remains unavailable (`HTTP 501 Not Implemented`) in Phase 4.

### Factory Phase 4 API Endpoints
- `GET /factory/projects/{project_id}/testing/presets?working_dir=.` — Inspect detected stack and supported allowlisted test presets.
- `POST /factory/projects/{project_id}/testing/plan/generate` — Generate a traceable `TestPlanRecord` (and optional pending test files) for one task (`{ "task_id": "TASK-1" }`).
- `POST /factory/projects/{project_id}/testing/plan/approve` — Explicitly approve the generated test plan (`{ "plan_id": "...", "approved": true }`).
- `POST /factory/projects/{project_id}/testing/files/cancel` — Cancel pending automated test files without modifying workspace files.
- `POST /factory/projects/{project_id}/testing/files/apply` — Explicitly approve and write proposed test files (`proposal_id`, `approved`, `confirmed_overwrite_paths`).
- `POST /factory/projects/{project_id}/testing/run` — Execute one allowlisted preset after explicit per-run approval (`plan_id`, `preset_id`, `working_dir`, `expected_command`, `approved_execution`).

### Manual Verification Steps (Phase 4 Browser Walkthrough)
1. Start the server (`.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`), open a project with approved requirements/design (and preferably an implemented Coding task), and scroll to **Testing & Safe Verification**.
2. Select a task and click **Generate Test Plan**. Verify workspace file count does NOT change while inspecting the traceable test cases and any proposed test file contents.
3. Click **Approve Test Plan**, then review any pending test files and click **Approve & Save Test Files** (confirm overwrite if replacing an existing test file).
4. Inspect the detected stack, allowlisted command preview, workspace working directory, and warning notice; tick the explicit approval box and click **Approve & Run Tests** to see real exit code and stdout/stderr output.
5. Refresh the page to confirm plan/run persistence, and edit a source file in Workspace to verify prior test plans/runs immediately switch to **Stale**.

---

## Software Factory — Phase 5: Debugging Agent

In **Factory Phase 5**, any project with approved requirements, an approved non-stale design, and a **current (non-stale) saved test run that `failed` or `timed_out`** can invoke a specialist **Debugging Agent** (`Debugging Agent`, running on the same configured Gemini model `GEMINI_MODEL`) to diagnose the failure and prepare a reviewable repair proposal.

### Strict Eligibility, Evidence vs Hypotheses & Approval Rules
- **Eligibility Enforcement:** Debugging is blocked (`HTTP 409`) when requirements or design are unapproved/stale, or when the latest test run is missing, `passed`, `not_run` (0 tests), or `stale` (after files changed).
- **Grounded Evidence vs Hypotheses:** The Debugging Agent receives the exact saved test output, saved test plan/cases, approved requirements and design, related implementation task, and workspace files safely read via `app/workspace.py` (`MAX_CODING_CONTEXT_FILES`, `MAX_CODING_CONTEXT_BYTES`, secret/binary exclusions). Its structured response strictly separates factual `observed_evidence` from `likely_cause_hypotheses` (explicitly marked `is_proven=False` unless directly demonstrated by the inspected code and output) alongside `confidence_notes`, `affected_files`, traceability links, `recommended_repair`, and `verification_steps`.
- **Review-Before-Write Repairs:** Investigating a failure never modifies workspace files or runs tests. Optional proposed repairs (`repair_files`, max `8` files / `100 KB` per file) remain pending inside project metadata until explicitly **Cancelled** (`POST /factory/projects/{id}/debugging/repair/cancel`) or **Approved & Applied** (`POST /factory/projects/{id}/debugging/repair/apply`).
- **Safeguards & Manual Re-Test Loop:** Applying a repair revalidates every path via `app/workspace.py`, enforces existing-file overwrite confirmation (`HTTP 409 overwrite_confirmation_required`), reports partial failures cleanly, marks the prior test result **`stale`**, and **never auto-runs tests or loops fixes**. To verify whether the repair worked, the user returns to Stage 4 and explicitly approves a fresh allowlisted test run.
- **Scope Note:** Now completed end-to-end across all 6 Software Factory stages via Phase 6 Documentation below.

### Factory Phase 5 API Endpoints
- `POST /factory/projects/{project_id}/debugging/investigate` — Investigate the active non-stale failed/timed_out run and persist diagnosis + optional pending repair proposal.
- `POST /factory/projects/{project_id}/debugging/repair/cancel` — Cancel the active pending repair proposal without writing to workspace.
- `POST /factory/projects/{project_id}/debugging/repair/apply` — Explicitly approve and apply the displayed repair proposal (`proposal_id`, `approved`, `confirmed_overwrite_paths`) and mark previous test results stale.

### Manual Verification Steps (Phase 5 Browser Walkthrough)
1. Approve requirements/design, implement a task via Coding, save a test file in Testing, and run tests so a real assertion failure (`failed`) is saved.
2. Confirm **5. Debugging** unlocks. Optionally select failing test cases and click **Investigate Failure**.
3. Inspect the **Saved Test Output (Observed Facts)** panel separately from the **Debugging Diagnosis** (`Observed Evidence` vs `Hypothesis (Not Proven)` / `Confirmed by Evidence` badges, affected files, and confidence notes).
4. Review the complete proposed repair file contents under **Proposed Repair Changes**. Click **Cancel Repair** once to confirm files remain untouched, or click **Approve & Apply Repair** (confirm overwrite if prompted).
5. Confirm prior test results show **Stale** and the re-test banner appears, then click **Go to Stage 4 Execution** and explicitly approve a fresh test run to confirm the fix passes.

---

## Software Factory — Phase 6: Documentation Agent & End-to-End Pipeline

In **Factory Phase 6**, any project with **current approved requirements and approved non-stale design** unlocks Stage 6 (**Documentation Agent**, running on the same configured Gemini model `GEMINI_MODEL`) and completes the 6-stage end-to-end SDLC pipeline tracker (**Requirements -> Design -> Coding -> Testing -> Debugging -> Documentation**).

### Key Workflow & Safeguards
- **Grounded Evidence:** Documentation receives approved requirements, approved design components/tasks, coding task completion status, saved test plans and exact test-run records (explicitly reporting `not_run` / `failed` / `stale` / `passed` honestly), saved debugging diagnoses/repairs, and workspace files/manifests safely read through `app/workspace.py`. Setup instructions note `setup_verified_from_files` vs `unconfirmed_commands_notes`.
- **Secret & Path Hygiene:** Both prompts and validated/edited documentation reject secret-like tokens/keys and machine-specific absolute paths (`C:\Users\...`, `/Users/...`, `/home/...`).
- **Draft -> Review/Edit -> Cancel or Approve Save:** Generated documentation stays pending inside project JSON until reviewed. Users can edit the target path and Markdown content (`PUT /factory/projects/{id}/documentation/draft`), cancel cleanly without touching workspace files (`POST .../documentation/cancel`), or explicitly approve saving (`POST .../documentation/apply`) through `app/workspace.py` path checks, `100 KB` size guard, and overwrite confirmation (`HTTP 409 overwrite_confirmation_required`). Saving never commits or pushes anything automatically.
- **Automatic Downstream Staleness:** Editing requirements or design, modifying workspace files, running Stage 4 tests, or updating Stage 5 debugging diagnoses automatically marks dependent documentation drafts or saved docs **stale** and prompts regeneration.
- **Truthful End-to-End Stage View:** Every stage card displays its real approval/save/stale/blocked status badge (`Complete`, `Awaiting Review`, `Blocked`, `Stale`, `Not Started`, `Failed`) and links directly to its saved output or review controls.

### Factory Phase 6 API Endpoints
- `POST /factory/projects/{project_id}/documentation/generate` — Generate a reviewable `DocumentationDraft` without modifying workspace files (`{ "target_path": "README.md" }`).
- `PUT /factory/projects/{project_id}/documentation/draft` — Edit the pending draft's target path, title, summary, or Markdown content in metadata only.
- `POST /factory/projects/{project_id}/documentation/cancel` — Cancel the pending documentation proposal without altering workspace files.
- `POST /factory/projects/{project_id}/documentation/apply` — Explicitly approve and write the exact reviewed documentation file to `workspace/`.
- `POST /factory/projects/{project_id}/stages/{stage_name}` — Returns `200`/`409` across all six stages (`design`, `coding`, `testing`, `debugging`, `documentation`).

---

## Security & Best Practices

- **Zero Secret Leakage:** The API key is read solely by the backend via environment variables. It is never exposed in frontend code, responses, logs, or repository files.
- **Strict Containment:** The workspace tools cannot be tricked into reading or writing files outside the designated workspace root via symlinks or directory traversal.
- **Strict Allowlist:** The agent can only execute functions registered in `TOOL_ALLOWLIST`. Unknown tool calls, shell execution, or arbitrary command execution are strictly rejected.
- **Accidental Data Loss Prevention:** Existing files cannot be replaced without explicit confirmation from the user.
- **Atomic Operations:** Interrupted writes cannot leave corrupted or empty files.
- **XSS Prevention:** All user messages, file contents, and AI responses are safely injected into the DOM using `textContent`.
- **Single-Origin:** Frontend assets and backend endpoints share the same FastAPI instance, eliminating CORS complexity.
