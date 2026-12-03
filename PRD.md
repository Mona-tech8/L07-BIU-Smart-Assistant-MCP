# Product Requirements Document (PRD): BIU Smart Assistant – MCP

| Field | Details |
| :--- | :--- |
| **Project Name** | BIU Smart Assistant – MCP |
| **Course** | Generative AI — Assignment 03, Bar-Ilan University |
| **Version** | 1.0.0 |
| **Runtime & Stack** | Python 3.13, FastMCP (`mcp`), stdio transport, Google API Client, `uv` |
| **Target Integrations** | Gmail API (Drafts only), Google Calendar API (Primary calendar event creation only) |
| **Default Timezone** | `Asia/Jerusalem` |

---

## 1. Executive Summary

**BIU Smart Assistant – MCP** is a local, security-first Model Context Protocol (MCP) server built in Python 3.13 using FastMCP and `uv`. It bridges an AI Host application (such as Antigravity CLI, Claude Desktop, or another MCP-compatible client) with a user's personal Gmail and Google Calendar accounts via Google OAuth 2.0.

Unlike unconstrained personal-assistant integrations that can send irreversible emails or modify/delete schedules autonomously, this server is designed around **least privilege** and **Human-in-the-Loop (HITL)** safety. It exposes exactly **two** deterministic, strictly validated MCP tools:

1. `create_email_draft` — creates a UTF-8 email draft in Gmail (never sends messages).
2. `create_calendar_event` — creates a personal event on the user's `primary` Google Calendar in the `Asia/Jerusalem` timezone without sending external invitations or notifications.

All OAuth credentials and refresh tokens remain strictly outside the project repository in a configurable private directory, never committed, logged, or exposed to the AI context.

---

## 2. Project Objectives

1. **Demonstrate Standards-Compliant MCP Architecture:** Implement a clean local MCP server communicating over `stdio` transport using the official Python `mcp` SDK (`FastMCP`).
2. **Enforce Safe Human-in-the-Loop Automation:** Allow AI agents to prepare communications and schedule personal calendar entries while retaining explicit human review before any external communication is dispatched.
3. **Apply Defense-in-Depth Security:** Combine narrowly scoped Google OAuth 2.0 permissions, out-of-repo secret storage, strict server-side input validation, and an intentionally minimal MCP tool surface.
4. **Support Multilingual Academic & Personal Workflows:** Provide first-class UTF-8 support for **Hebrew**, **Arabic**, and **English** (including mixed right-to-left and left-to-right content) in email subjects, bodies, event summaries, locations, and descriptions.
5. **Ensure Reproducibility & Testability:** Manage dependencies deterministically with `uv` (`pyproject.toml` + `uv.lock`), externalize file paths through environment variables, and verify behavior via comprehensive automated tests with mocked Google APIs.

---

## 3. Functional and Non-Functional Requirements

### 3.1 Functional Requirements

| ID | Requirement | Details |
| :--- | :--- | :--- |
| **FR-01** | **Exact Two-Tool Surface** | The MCP server must register and expose **exactly two tools**: `create_email_draft` and `create_calendar_event`. No tools for sending emails, deleting emails, updating/deleting calendar events, or listing sensitive data may exist. |
| **FR-02** | **Gmail Draft Creation (`create_email_draft`)** | Accepts `to` (recipient email address), `subject`, and `body` (optional `cc` omitted intentionally or disallowed to keep surface minimal; strictly validated single recipient). Constructs a proper UTF-8 MIME message and calls `users().drafts().create(userId="me", ...)`. Never invokes `messages().send()` or `drafts().send()`. |
| **FR-03** | **Calendar Event Creation (`create_calendar_event`)** | Accepts `summary`, `start_time`, `end_time`, and optional `description` and `location`. Creates the event on `calendarId="primary"` using the `Asia/Jerusalem` timezone. |
| **FR-04** | **Strict Input & Time Range Validation** | Validate recipient email syntax, reject header injection (`\r`, `\n`), unsafe control characters, ANSI escape sequences, and misleading Unicode Bidi overrides, reject empty/whitespace-only required fields, enforce reasonable length limits, parse ISO-8601 datetimes accurately, reject nonexistent DST spring-forward local times in `Asia/Jerusalem`, require `end_time > start_time`, and enforce valid duration bounds (`1 minute` to `30 days`). |
| **FR-05** | **Prevent Accidental Invitations & Notifications** | The calendar tool must **not** accept external attendees and must explicitly pass `sendUpdates="none"` when calling the Google Calendar API so no external invite emails or invitation notifications are triggered (note: personal default reminders configured in the user's own Google Calendar still apply per user settings). |
| **FR-06** | **Multilingual Text Support** | Correctly preserve and encode Hebrew (`עברית`), Arabic (`العربية`), and English characters in Gmail MIME headers/bodies (RFC 2047 / UTF-8 base64url) and Google Calendar JSON payloads without corruption or mojibake. |
| **FR-07** | **Actionable Structured Responses** | Return clear, structured, human-readable responses containing the real Gmail `draft_id` (and underlying `message_id`) or Google Calendar `event_id` (and `html_link`) upon success, and safe, informative error messages (without leaking secrets or raw stack traces) on failure. |
| **FR-08** | **Manual OAuth Setup Utility** | Provide a standalone `auth_setup.py` CLI script that the user runs manually to complete the interactive browser OAuth 2.0 flow and store `token.json` inside the private directory alongside `credentials.json`. |
| **FR-09** | **Configurable Private Paths** | Support overriding credential and token locations via CLI flags, process/MCP host environment variables (`BIU_MCP_PRIVATE_DIR`, `BIU_MCP_CREDENTIALS_PATH`, `BIU_MCP_TOKEN_PATH`), or an optional gitignored `.env` file (loaded with `override=False`), while defaulting cleanly to `~/my_private/credentials.json` and `~/my_private/token.json`. |

### 3.2 Non-Functional Requirements

| ID | Category | Requirement |
| :--- | :--- | :--- |
| **NFR-01** | **Runtime & Packaging** | Python 3.13+, managed exclusively with `uv` (`pyproject.toml` and `uv.lock`). |
| **NFR-02** | **Transport Protocol** | Local `stdio` transport. All diagnostic logs must go to `stderr` (never `stdout`) to avoid corrupting MCP JSON-RPC frames. |
| **NFR-03** | **Security & Privacy** | Zero credentials, tokens, or PII stored in the repository; strict `.gitignore` rules; safe error sanitization. |
| **NFR-04** | **Portability** | Cross-platform path handling via `pathlib.Path` and environment configuration so any grader or developer can run the project on another Windows, macOS, or Linux machine. |
| **NFR-05** | **Reliability** | Automatic silent refresh of expired access tokens when a valid refresh token exists; clear guidance to re-run `auth_setup.py` if authorization is missing or revoked. |
| **NFR-06** | **Maintainability & Testing** | Modular architecture separating configuration/auth (`google_auth.py`), validation/tool logic (`server.py`), and manual OAuth bootstrap (`auth_setup.py`), backed by fast offline unit/security tests using mocks. |

---

## 4. System Architecture

### 4.1 Architectural Overview

The system follows the standard Model Context Protocol local-server architecture:

1. **AI Host Application** (e.g., Antigravity CLI, Claude Desktop, or another MCP-compatible host): Hosts the LLM, manages user conversations, requests user confirmation before invoking tools, and orchestrates the MCP Client.
2. **MCP Client**: Runs inside the Host, spawns the local MCP server subprocess (`uv run python server.py`), discovers the two registered tools via `tools/list`, and sends `tools/call` JSON-RPC requests over `stdin`/`stdout`.
3. **Local MCP Server (`server.py`)**: Implemented with `FastMCP`. Receives tool calls (with parameter schemas generated by FastMCP/Pydantic), runs strict pure-Python validation (email, header/ANSI/Bidi injection, multilingual UTF-8, ISO-8601 & DST gap time-range checks, timezone normalization to `Asia/Jerusalem`), applies best-effort per-session duplicate suppression, invokes `google_auth.py` to obtain an authenticated Google API client, and returns structured JSON responses.
4. **OAuth & Credential Layer (`google_auth.py` & `auth_setup.py`)**:
   - `auth_setup.py` is run **manually** by the user once (outside the MCP server lifecycle) to perform the interactive OAuth 2.0 localhost consent flow, verify granted scopes, and atomically save `token.json` in the private directory.
   - `google_auth.py` loads `token.json` at runtime, fails closed if verified granted scopes are missing/insufficient, silently refreshes expired tokens atomically if a refresh token is available, and never triggers an interactive browser prompt inside the `stdio` MCP server.
5. **Google Cloud APIs**:
   - **Gmail API v1**: Only `users.drafts.create` is called.
   - **Google Calendar API v3**: Only `events.insert` on `calendarId="primary"` with `sendUpdates="none"` is called.

### 4.2 Component Diagram

```mermaid
flowchart LR
    User["User (Human-in-the-Loop)"]
    Host["AI Host Application (LLM + UI)"]
    Client["MCP Client"]
    Server["Local MCP Server (server.py / FastMCP)"]
    Validator["Validation & Safety Layer"]
    Auth["OAuth Manager (google_auth.py)"]
    PrivateDir["Private Dir Outside Repo (credentials.json & token.json)"]
    AuthSetup["Manual CLI (auth_setup.py)"]
    Gmail["Google Gmail API (drafts.create only)"]
    Calendar["Google Calendar API (events.insert, primary, sendUpdates=none)"]

    User <-->|"Natural Language & Approval"| Host
    Host <--> Client
    Client <-->|"JSON-RPC over stdio"| Server
    Server --> Validator
    Validator --> Auth
    Auth <-->|"Read/Refresh Token"| PrivateDir
    AuthSetup <-->|"One-time Interactive OAuth"| PrivateDir
    User -.->|"Manual Run"| AuthSetup
    Validator -->|"MIME UTF-8 Draft"| Gmail
    Validator -->|"Asia/Jerusalem Event"| Calendar
```

---

## 5. Security Requirements

### 5.1 Credential & Token Isolation
- `credentials.json` and `token.json` **must never** reside inside the repository directory (`<PROJECT_DIR>`), **must never** be copied into the project, **must never** be logged or printed to stdout/stderr, and **must never** be read into AI agent context.
- Default private directory resolves via `Path.home() / "my_private"` (e.g., `<USER_HOME>/my_private` on macOS/Linux or `C:\Users\<YOUR_USER>\my_private` on Windows), overridable via CLI flags, environment variables (`BIU_MCP_PRIVATE_DIR`, `BIU_MCP_CREDENTIALS_PATH`, `BIU_MCP_TOKEN_PATH`), or an optional gitignored `.env` file.
- `.gitignore` explicitly blocks `credentials.json`, `token.json`, `*token*.json`, `*secret*.json`, `.env`, `.venv/`, `__pycache__/`, and cache artifacts.
- When `token.json` is written by `auth_setup.py` or refreshed by `google_auth.py`, it is written atomically via temporary file + `os.replace()`. On POSIX systems, `0600` file permissions are applied automatically; on Windows, file confidentiality relies on user-profile NTFS directory ACLs (POSIX `chmod` mode bits are not enforced by NTFS).

### 5.2 Least-Privilege OAuth Scopes vs. Restricted MCP Tool Capabilities

A critical security distinction in MCP design is the gap between **OAuth 2.0 scopes granted by Google** and the **actual capabilities exposed by the MCP server**:

| Google Service | OAuth 2.0 Scope Requested | What the OAuth Scope Technically Permits at Google's API Level | What Our MCP Server Actually Exposes |
| :--- | :--- | :--- | :--- |
| **Gmail** | `https://www.googleapis.com/auth/gmail.compose` | Creating drafts, modifying drafts, **and sending emails** via Gmail API (Google does not offer a narrower draft-only scope). | **Only `create_email_draft`** (`users.drafts.create`). Sending emails, reading inbox messages, modifying existing drafts, and deleting messages/drafts are **not implemented and unreachable** via MCP. |
| **Google Calendar** | `https://www.googleapis.com/auth/calendar.events.owned` | Creating, reading, updating, and deleting events across **all calendars owned by the user** (and inviting attendees). | **Only `create_calendar_event`** (`events.insert` on `primary` with `sendUpdates="none"` and no attendee field). Reading, modifying, deleting events, accessing secondary calendars, and inviting external guests are **not implemented and unreachable** via MCP. |

**Why this distinction matters:**
1. **Least-privilege OAuth** minimizes blast radius if the local `token.json` were ever compromised (for example, `gmail.compose` cannot read the user's inbox or delete arbitrary mail; `calendar.events.owned` cannot modify calendar ACLs or third-party calendars).
2. **MCP tool restriction** acts as an application-layer guardrail against LLM hallucinations, prompt injection, or unintended autonomous actions: even though the token carries `gmail.compose`, the AI model has **no tool** to invoke `send` or `delete`.

### 5.3 Input Sanitization & Prompt-Injection Resilience
- Strict validation of email addresses (single valid RFC-compliant address; rejects CRLF `\r`/`\n` header injection, multiple comma/semicolon-separated addresses, or empty strings).
- Explicit length limits on subjects, bodies, summaries, descriptions, and locations to prevent resource abuse.
- No dynamic `eval`, shell execution, or arbitrary API pass-through parameters.
- All Google API errors are caught and translated into safe, concise messages without dumping tokens, file contents, or internal credentials.

---

## 6. Human-in-the-Loop (HITL) Principles

1. **Draft-Only Communication:** `create_email_draft` places the message into Gmail Drafts. A human must explicitly open Gmail, inspect the recipient, tone, and factual accuracy, and manually click **Send**.
2. **Non-Intrusive Scheduling:** `create_calendar_event` creates private events on the user's own `primary` calendar with `sendUpdates="none"` and zero attendees. No third party is emailed or invited without explicit human follow-up in Google Calendar.
3. **No Destructive Operations:** Neither Gmail nor Calendar exposes delete, overwrite, or bulk-mutation capabilities. Mistakes are trivially reversible by the user.
4. **Explicit OAuth Consent:** Authorization occurs only when the user manually runs `auth_setup.py` and approves the consent screen in their own browser; the MCP server itself never initiates interactive browser flows.
5. **Traceability:** Every successful tool call returns the exact Google-issued `draft_id` or `event_id` (and calendar event link where available) so the user can immediately locate and verify the created artifact.

---

## 7. Acceptance Criteria

- [x] **AC-01:** `PRD.md` is authored before implementation and covers all required architectural, functional, security, HITL, testing, and risk sections.
- [x] **AC-02:** Project runs on Python 3.13+ with `uv`, including `pyproject.toml`, `.python-version` (`3.13`), and verified `uv.lock`.
- [x] **AC-03:** `server.py` uses `FastMCP` with `stdio` transport and exposes **exactly two tools**: `create_email_draft` and `create_calendar_event` (verified via automated MCP protocol discovery and live Antigravity CLI connection).
- [x] **AC-04:** `create_email_draft` creates a Gmail draft only, preserves Hebrew/Arabic/English UTF-8 text, validates inputs, rejects CRLF/ANSI/Bidi/invalid emails, and returns the actual Gmail `draft_id` (verified offline and live: `r3405766765189624749`).
- [x] **AC-05:** `create_calendar_event` creates an event in the `primary` calendar with `Asia/Jerusalem` timezone, rejects invalid/nonexistent DST time ranges (`end <= start`, spring-forward gaps, invalid formats), blocks attendee invitations (`sendUpdates="none"`), preserves Hebrew/Arabic/English text, and returns the actual Calendar `event_id` (verified offline and live: `dao1i8ecmq8s2t26r5lpjf0rro`).
- [x] **AC-06:** `google_auth.py` and `auth_setup.py` use only `gmail.compose` and `calendar.events.owned`, verify granted scopes fail-closed, store/read credentials from configurable paths outside the repository, write tokens atomically, and never log or commit secrets.
- [x] **AC-07:** Automated pytest suite (using mocked Google APIs) covers happy paths, multilingual payloads, validation failures, DST/time-range edge cases, duplicate suppression, OAuth/path/`.env` configuration, and security invariants — and passes 100%.
- [x] **AC-08:** Independent private GitHub repository (`https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP`, branch `main`, initial commit `8b59fdf`) initialized and published containing all required files (`PRD.md`, `server.py`, `google_auth.py`, `auth_setup.py`, `pyproject.toml`, `uv.lock`, `.gitignore`, `README.md`, `tests/`, `screenshots/`) with privacy-reviewed screenshots, zero leaked credentials, and zero fabricated evidence. *(Note: Lecturer collaborator access remains marked as pending until the GitHub invitation is accepted.)*

---

## 8. Testing Strategy

Testing is structured in layers to guarantee correctness without sending real emails or polluting the user's Google Calendar during automated QA:

1. **Tool Surface & Security Invariant Tests (`tests/test_security.py`):**
   - Verify the FastMCP server registers **exact tool names**: `{"create_email_draft", "create_calendar_event"}`.
   - Verify OAuth scopes match the exact allowed minimal set (`gmail.compose`, `calendar.events.owned`).
   - Verify Gmail API is never called with `send` or `delete`, and Calendar API is always called with `calendarId="primary"`, `sendUpdates="none"`, and no `attendees` payload.
   - Verify error messages do not leak credential/token file contents.
   - Verify CRLF email header injection and multi-recipient smuggling are blocked.
2. **Input Validation & Edge-Case Tests (`tests/test_validation.py`):**
   - Invalid emails, empty subjects/bodies, oversized inputs.
   - Invalid ISO-8601 datetimes, `end_time == start_time`, `end_time < start_time`, excessive duration, naive vs. timezone-aware datetimes normalized to `Asia/Jerusalem`.
3. **Functional & Multilingual Mocked Integration Tests (`tests/test_tools.py`):**
   - Mock Google Gmail and Calendar API clients (`unittest.mock`).
   - Test English, Hebrew (`שלום, פגישה באוניברסיטת בר-אילן`), Arabic (`مرحباً، اجتماع في جامعة بار إيلان`), and mixed RTL/LTR strings.
   - Decode the base64url MIME payload produced by `create_email_draft` to verify lossless UTF-8 round-trip decoding.
   - Verify actual mocked Gmail `draft_id` and Calendar `event_id` are returned in tool outputs.
4. **OAuth Path & Auth Lifecycle Tests (`tests/test_auth.py`):**
   - Verify configurable path resolution via environment variables vs. defaults (`~/my_private`).
   - Verify missing `token.json` raises a clear, actionable error instructing the user to run `auth_setup.py`.
   - Verify expired tokens with refresh tokens trigger silent refresh and persist updated tokens cleanly.
5. **Manual End-to-End Verification (User-Executed After Review):**
   - User manually runs `uv run python auth_setup.py` to generate `token.json`.
   - User connects an MCP host (e.g., Claude Desktop / MCP Inspector) and captures authentic screenshots in `screenshots/`.

---

## 9. Potential Risks and Limitations

| Risk / Limitation | Impact | Mitigation |
| :--- | :--- | :--- |
| **Google OAuth `gmail.compose` scope breadth** | Google API does not provide a draft-only scope; `gmail.compose` technically permits sending if misused outside our server. | MCP server strictly exposes `create_email_draft` only; `token.json` is kept outside the repo in a user-private directory. |
| **Local Token Compromise** | Any local process running as the same OS user could potentially read `token.json`. | Store outside project workspace, apply restrictive file permissions, keep OAuth scopes minimal, and allow instant revocation in Google Account Security settings. |
| **Unverified Google OAuth App ("Testing" mode)** | In Google Cloud Testing mode, refresh tokens expire after 7 days and only explicitly added Test Users can authorize. | Document the 7-day refresh limitation and Test User setup in `README.md`; `auth_setup.py` can be re-run easily to refresh authorization. |
| **Prompt Injection via LLM Context** | Malicious external text read by the AI Host could try to trick the LLM into drafting spam or fake calendar entries. | Draft-only email (human must send), no external calendar invites (`sendUpdates="none"`), single validated recipient, and Host-level tool approval prompts. |
| **Timezone & DST Transitions (`Asia/Jerusalem`)** | Israel Daylight Time (IDT, UTC+3) and Standard Time (IST, UTC+2) transitions create nonexistent spring-forward times and ambiguous fall-back hours. | Use `zoneinfo.ZoneInfo("Asia/Jerusalem")` with `tzdata`; reject nonexistent spring-forward naive local times via UTC round-trip verification; recommend explicit UTC offsets (`+02:00`/`+03:00`) during DST transitions. |
| **Duplicate Creation on Retries** | If an AI agent retries a call after a timeout or server restart, duplicate drafts or calendar events could be created and cannot be deleted by the agent. | Best-effort per-session in-memory duplicate suppression (`300s` window) blocks identical retries within a running server process, without claiming global exactly-once execution across restarts or mid-flight network failures. |
| **No Event Modification / Conflict Detection** | Because the server intentionally omits read/update/delete tools, it cannot check for overlapping meetings or edit previously created events. | Intentional design trade-off to minimize OAuth/MCP permissions and preserve HITL control; users resolve conflicts in Google Calendar directly. |
