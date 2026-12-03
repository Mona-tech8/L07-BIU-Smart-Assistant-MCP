# BIU Smart Assistant – MCP

> **Assignment 03 — Generative AI Course, Bar-Ilan University**  
> A local, security-first **Model Context Protocol (MCP)** server connecting an AI agent to **Gmail** and **Google Calendar** using **Python 3.13**, **FastMCP**, **stdio transport**, **Google OAuth 2.0**, and **uv**.

---

## 1. Project Overview & Academic Use Case

**BIU Smart Assistant – MCP** enables an AI host application (such as Antigravity CLI, Claude Desktop, or another MCP-compatible client) to assist students and researchers with multilingual academic coordination while maintaining strict **Human-in-the-Loop (HITL)** safety.

### Academic Use Case
Students and faculty at Bar-Ilan University frequently coordinate project reviews, study sessions, and assignment submissions across **Hebrew**, **Arabic**, and **English**. Allowing an unconstrained AI agent direct write/send access to personal email and calendar accounts creates unacceptable risks (accidental emails, unsolicited calendar invitations, or destructive deletions).

This project solves that problem by exposing a deliberately minimal, strictly validated local MCP server with **exactly two safe tools**:
1. **`create_email_draft`** — prepares a UTF-8 email draft in Gmail **without sending it**, so the user reviews and sends it manually.
2. **`create_calendar_event`** — schedules a personal event in the user's `primary` Google Calendar using the **`Asia/Jerusalem`** timezone **without adding external guests or sending notifications**.

For full specifications, threat modeling, and acceptance criteria, see [PRD.md](PRD.md).

---

## 2. Project Objectives

1. **Standards-Compliant MCP Implementation:** Build a local MCP server using Python 3.13, `FastMCP` (`mcp>=1.2.0,<2.0.0`), `stdio` transport, and deterministic dependency management via `uv` (`pyproject.toml` + `uv.lock`).
2. **Human-in-the-Loop Safety:** Enforce draft-only email creation and personal non-inviting calendar scheduling so irreversible external actions always require explicit human approval.
3. **Least-Privilege Security Architecture:** Combine narrow Google OAuth 2.0 scopes, out-of-repository secret isolation, input/time-range validation, and an intentionally restricted two-tool MCP surface.
4. **Multilingual Reliability:** Preserve **Hebrew**, **Arabic**, and **English** (including mixed RTL/LTR text) losslessly across RFC 2047/UTF-8 MIME drafts and Google Calendar JSON payloads.
5. **Reproducibility & Verifiable Quality:** Use configurable environment paths so the project runs cleanly on any machine, validated by both offline mocked automated tests and verified live integration runs.

---

## 3. MCP Architecture

```mermaid
flowchart LR
    User["User (Human-in-the-Loop)"]
    Host["AI Host Application (Antigravity CLI / LLM)"]
    Client["MCP Client"]
    Server["Local MCP Server (server.py / FastMCP)"]
    Validator["Validation & Safety Layer"]
    Auth["OAuth Manager (google_auth.py)"]
    PrivateDir["Private Directory Outside Repo (credentials.json & token.json)"]
    AuthSetup["Manual CLI Setup (auth_setup.py)"]
    Gmail["Google Gmail API v1 (users.drafts.create only)"]
    Calendar["Google Calendar API v3 (events.insert, primary, sendUpdates=none)"]

    User <-->|"Natural Language & Approval"| Host
    Host <--> Client
    Client <-->|"JSON-RPC 2.0 over stdio"| Server
    Server --> Validator
    Validator --> Auth
    Auth <-->|"Load & Silent Refresh"| PrivateDir
    AuthSetup <-->|"One-time Browser OAuth"| PrivateDir
    User -.->|"Manual Terminal Run"| AuthSetup
    Validator -->|"UTF-8 MIME Draft"| Gmail
    Validator -->|"Asia/Jerusalem Event"| Calendar
```

---

## 4. Architecture Components Explained

| Component | Role in BIU Smart Assistant – MCP |
| :--- | :--- |
| **Host** | The user-facing AI application (e.g., **Antigravity CLI**, Claude Desktop, or an IDE) that manages the LLM conversation, decides when a tool is relevant, requests user confirmation, and renders tool outputs. |
| **MCP Client** | Embedded inside the Host. Spawns the local server command (`uv --directory <PROJECT> run python server.py`), performs the JSON-RPC 2.0 `initialize` handshake over `stdin`/`stdout`, discovers exposed tools via `tools/list`, and dispatches `tools/call` requests. |
| **MCP Server (`server.py`)** | Local Python 3.13 `FastMCP` server communicating over `stdio` (all diagnostic logs go strictly to `stderr` so `stdout` stays clean for JSON-RPC frames). Validates all inputs, enforces HITL/security guardrails, calls `google_auth.py`, and returns structured JSON responses with real Google resource IDs. |
| **OAuth Layer (`auth_setup.py` & `google_auth.py`)** | Separates one-time interactive browser consent (`auth_setup.py`) from runtime headless token loading (`google_auth.py`). Reads credentials/tokens exclusively from a private directory outside the repository, checks minimal scopes, and silently refreshes expired access tokens. |
| **Google APIs** | External cloud services accessed via `google-api-python-client`: **Gmail API v1** (restricted in code to `users().drafts().create(userId="me", ...)`) and **Google Calendar API v3** (restricted in code to `events().insert(calendarId="primary", sendUpdates="none", ...)`). |

---

## 5. Direct API Integration vs. MCP Integration

| Dimension | Direct Google API Integration (Custom Scripts / Function Calling) | MCP Integration (BIU Smart Assistant – MCP) |
| :--- | :--- | :--- |
| **Interoperability** | Tightly coupled to a single LLM provider, SDK, or application codebase. | Standardized JSON-RPC protocol; the same local server works across Antigravity CLI, Claude Desktop, IDEs, and any MCP-compliant host without code changes. |
| **Tool Discovery** | Tool schemas must be manually duplicated and kept in sync inside every host app. | Dynamic runtime discovery (`tools/list`) automatically publishes schemas, parameter types, and docstrings directly from `server.py`. |
| **Security & Credential Isolation** | Often requires embedding OAuth libraries and token paths directly into the host application process. | Credentials and Google API clients are isolated inside a dedicated local subprocess; the LLM never sees `credentials.json`, `token.json`, or raw OAuth tokens. |
| **Capability Boundary** | Easy for ad-hoc scripts to grow broad read/send/delete endpoints over time. | Enforces an explicit, auditable capability contract (here, strictly 2 safe HITL tools) independent of the underlying OAuth scope breadth. |
| **Testability & Maintenance** | Upgrades or validation fixes require redeploying every client app. | Validation, timezone handling, and Google API logic live in one modular, unit-tested server (`server.py` + `google_auth.py`). |

---

## 6. Project Directory Structure

```text
L07-BIU-Smart-Assistant-MCP/
├── PRD.md                       # Phase 1 Product Requirements Document
├── README.md                    # Complete project, architecture, QA & setup guide
├── RED_TEAM_REVIEW.md           # Independent academic Red Team audit & resolution log
├── server.py                    # Local FastMCP server (stdio) exposing exactly 2 tools
├── google_auth.py               # Minimal-scope OAuth loader, .env & atomic token refresher
├── auth_setup.py                # Standalone manual OAuth 2.0 browser setup CLI
├── pyproject.toml               # Project metadata, Python 3.13+ & dependency constraints
├── uv.lock                      # Deterministic uv dependency lockfile
├── .python-version              # Pinned Python 3.13 baseline
├── .env.example                 # Template for configurable private OAuth paths
├── .gitignore                   # Blocks credentials, tokens, .env, .venv, and caches
├── tests/                       # Offline automated pytest suite (mocked Google APIs)
│   ├── __init__.py
│   ├── conftest.py              # Shared fixture resetting session duplicate cache
│   ├── test_auth.py             # Path config, .env loading, fail-closed scopes & atomic refresh
│   ├── test_security.py         # Tool surface, ANSI/Bidi guards, MCP protocol handshake & secret scan
│   ├── test_tools.py            # Multilingual draft/event creation, duplicate guard & API errors
│   └── test_validation.py       # Email syntax, length limits, DST gap & calendar time-range checks
└── screenshots/                 # Verified live integration & test evidence
    ├── README.md
    ├── gmail_draft.png          # Gmail Drafts list showing created draft (not sent)
    ├── gmail_draft_2.png        # Opened Gmail draft (unsent, ready for human review)
    ├── calendar_event.png       # Opened Google Calendar event card (07.12.2026, trilingual, 0 guests)
    ├── mcp_connection.png       # Antigravity CLI /mcp showing biu-smart-assistant & exact 2 tools
    ├── test_results.png         # Initial PowerShell test run (55 passed in 0.96s, pre-hardening)
    └── test_results_final.png   # Final PowerShell verification (uv lock --check & 76 passed in 0.43s)
```

> **Note:** `credentials.json` and `token.json` are intentionally stored **outside** this directory and are blocked by `.gitignore`.

---

## 7. Reproducible Installation & OAuth Configuration

### 7.1 Prerequisites

- **Python 3.13+** (`.python-version` is pinned to `3.13` as the verified assignment baseline; `pyproject.toml` declares `requires-python = ">=3.13"` for forward compatibility on newer Python releases while `uv` automatically selects 3.13 when available)
- **[uv](https://docs.astral.sh/uv/)** package and project manager
- A **Google Cloud** project with:
  1. **Gmail API** enabled
  2. **Google Calendar API** enabled
  3. **OAuth consent screen** configured (if in *Testing* mode, add your Google account under *Test users*)
  4. **OAuth 2.0 Client ID** of type **Desktop app**, downloaded as `credentials.json`

### 7.2 Install Dependencies

```bash
git clone https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP.git
cd L07-BIU-Smart-Assistant-MCP
uv sync --python 3.13
```

*(Repository: private GitHub repository `https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP`, branch `main`.)*

### 7.3 Place OAuth Credentials Outside the Repository

Store `credentials.json` in a private directory **outside** the project repository:

- **Default private directory:** `<USER_HOME>/my_private/credentials.json`
  - Windows example: `C:\Users\<YOUR_USER>\my_private\credentials.json`
  - macOS / Linux example: `~/my_private/credentials.json`
- **Custom paths (portable across any computer):** Configure path overrides via any of the following (in precedence order from highest to lowest):
  1. Explicit CLI flags in `auth_setup.py` (`--private-dir`, `--credentials`, `--token`)
  2. Process or MCP host environment variables (`BIU_MCP_CREDENTIALS_PATH`, `BIU_MCP_TOKEN_PATH`, `BIU_MCP_PRIVATE_DIR`)
  3. An optional gitignored `.env` file in the project root (copy [.env.example](.env.example) to `.env`; auto-loaded via `python-dotenv` with `override=False` so OS/MCP host env vars always win)
  4. Default directory: `<USER_HOME>/my_private`

### 7.4 Run Manual Google OAuth 2.0 Authorization

Run `auth_setup.py` manually once from the project root to authorize only the two required minimal scopes and generate `token.json` in your private directory:

```bash
uv run python auth_setup.py
```

Optional path overrides via CLI flags:

```bash
uv run python auth_setup.py --private-dir "<PATH_TO_PRIVATE_DIR>"
# or explicitly:
uv run python auth_setup.py --credentials "<PATH_TO_CREDENTIALS_JSON>" --token "<PATH_TO_TOKEN_JSON>"
```

### 7.5 Connect to Antigravity CLI (`agy`) or Any MCP Host

Antigravity CLI stores global MCP configurations in `~/.gemini/config/mcp_config.json` (Windows: `%USERPROFILE%\.gemini\config\mcp_config.json`).

#### Option A — Register with Antigravity CLI (Preserves Existing Servers)

Replace `<PATH_TO_PROJECT>` and `<PATH_TO_PRIVATE_DIR>` with your local paths:

```bash
agy mcp add --type stdio \
  --env BIU_MCP_PRIVATE_DIR=<PATH_TO_PRIVATE_DIR> \
  biu-smart-assistant -- uv --directory <PATH_TO_PROJECT> run python server.py
```

Windows PowerShell (single line):

```powershell
agy mcp add --type stdio --env BIU_MCP_PRIVATE_DIR="<PATH_TO_PRIVATE_DIR>" biu-smart-assistant -- uv --directory "<PATH_TO_PROJECT>" run python server.py
```

Verify registration:

```bash
agy mcp list
```

#### Option B — Manual `mcp_config.json` Entry (Antigravity CLI / Claude Desktop / Generic MCP Host)

Merge the following block into `mcpServers`, preserving any existing unrelated entries:

```json
{
  "mcpServers": {
    "biu-smart-assistant": {
      "command": "uv",
      "args": [
        "--directory",
        "<PATH_TO_PROJECT>",
        "run",
        "python",
        "server.py"
      ],
      "disabled": false,
      "env": {
        "BIU_MCP_PRIVATE_DIR": "<PATH_TO_PRIVATE_DIR>"
      }
    }
  }
}
```

> If you added the server during an active `agy` session, exit (`/exit` or `Ctrl+D` twice) and start a fresh `agy` session, then run `/mcp` to verify `biu-smart-assistant` is connected and exposes only `create_email_draft` and `create_calendar_event`.

---

## 8. Documentation of Both MCP Tools

The server exposes **exactly two tools**. No tools exist for sending emails, reading inbox content, deleting messages/drafts, modifying events, or deleting events.

### 8.1 `create_email_draft`

Creates a UTF-8 plain-text draft in the user's Gmail Drafts folder (`users().drafts().create(userId="me", ...)`). **Never sends emails.**

| Parameter | Type | Required | Constraints & Validation |
| :--- | :--- | :--- | :--- |
| `to` | `string` | Yes | Single plain RFC-valid email address (`<= 254` chars). Rejects multiple recipients (`,`, `;`), angle-bracket display names, unsafe control chars, ANSI escapes, Unicode Bidi overrides, and `\r`/`\n` header injection. |
| `subject` | `string` | Yes | Single-line non-empty UTF-8 string (`<= 255` chars). Rejects `\r`, `\n`, unsafe control chars, ANSI escapes, and Unicode Bidi overrides. Supports Hebrew, Arabic, and English via RFC 2047 UTF-8 MIME encoding. |
| `body` | `string` | Yes | Non-empty multi-line UTF-8 text (`<= 50,000` chars). Rejects unsafe control chars (preserving `\n`, `\r`, `\t`), ANSI escapes, and Unicode Bidi overrides. Preserves Hebrew/Arabic diacritics and LRM/RLM marks. |

**Example Success Response:**

```json
{
  "status": "success",
  "action": "draft_created",
  "sent": false,
  "draft_id": "r3405766765189624749",
  "message_id": "1a23d0cf7f4f038c",
  "to": "recipient@example.com",
  "subject": "מטלה 03 – פגישת הכנה ובקרת איכות",
  "message": "Email draft created successfully (Draft ID: r3405766765189624749). The email was NOT sent. Please review and send it manually in Gmail."
}
```

### 8.2 `create_calendar_event`

Creates a personal event in the user's `primary` Google Calendar (`calendarId="primary"`) using `Asia/Jerusalem` timezone and `sendUpdates="none"`. **Never adds attendees or sends external invitation notifications.** *(Note: `sendUpdates="none"` suppresses attendee invitation/update notifications; the user's own default personal calendar reminders configured in Google Calendar still apply according to their personal settings.)*

| Parameter | Type | Required | Constraints & Validation |
| :--- | :--- | :--- | :--- |
| `summary` | `string` | Yes | Single-line non-empty UTF-8 title (`<= 255` chars). Rejects `\r`, `\n`, unsafe control chars, ANSI escapes, and Unicode Bidi overrides. |
| `start_time` | `string` | Yes | ISO-8601 datetime with explicit time component (e.g., `2026-12-07T16:00:00+02:00` or `2026-12-07T16:00:00`). Naive timestamps are localized to `Asia/Jerusalem` (nonexistent DST spring-forward local times are rejected); aware timestamps are converted to `Asia/Jerusalem`. |
| `end_time` | `string` | Yes | ISO-8601 datetime strictly after `start_time`. Duration must be between **1 minute** and **30 days**. |
| `description` | `string` | No | Optional multi-line UTF-8 notes (`<= 8,000` chars). Rejects unsafe control chars, ANSI escapes, and Unicode Bidi overrides. |
| `location` | `string` | No | Optional single-line UTF-8 location (`<= 500` chars). Rejects `\r`, `\n`, unsafe control chars, ANSI escapes, and Unicode Bidi overrides. |

**Example Success Response:**

```json
{
  "status": "success",
  "action": "calendar_event_created",
  "calendar_id": "primary",
  "timezone": "Asia/Jerusalem",
  "notifications_sent": false,
  "event_id": "dao1i8ecmq8s2t26r5lpjf0rro",
  "html_link": "https://www.google.com/calendar/event?eid=...",
  "summary": "מטלה 03 – פגישת הכנה ובקרת איכות",
  "start_time": "2026-12-07T16:00:00+02:00",
  "end_time": "2026-12-07T17:00:00+02:00",
  "message": "Calendar event 'מטלה 03 – פגישת הכנה ובקרת איכות' created in primary calendar (Event ID: dao1i8ecmq8s2t26r5lpjf0rro, timezone: Asia/Jerusalem). No external invitations or notifications were sent."
}
```

---

## 9. Multilingual Academic Meeting Scenario

To validate an authentic end-to-end Bar-Ilan University workflow connecting both tools, we executed a coordinated **Assignment 03 Preparation & Quality Review** scenario combining **Hebrew**, **English**, and **Arabic**:

- **Meeting Title / Email Subject:** `מטלה 03 – פגישת הכנה ובקרת איכות`
- **Date & Time:** Monday, `07.12.2026`, `16:00–17:00` (`Asia/Jerusalem`, `GMT+2` winter standard time)
- **Shared Multilingual Agenda:**
  1. MCP server health & tool-surface check (`בדיקת תקינות שרת ה-MCP`)
  2. Gmail & Google Calendar integration verification (`אימות החיבור ל-Gmail ול-Google Calendar`)
  3. Self-audit & information-security review (`ביצוע ביקורת עצמית ובדיקת אבטחת מידע`)
  4. Documentation & GitHub submission readiness (`בדיקת התיעוד והכנת הפרויקט להגשה ב-GitHub`)
  5. Multilingual notes in English (`BIU Smart Assistant – MCP`) and Arabic (`بالتوفيق في تسليم المهمة!` / `الهدف: مراجعة جودة المشروع قبل التسليم.`)

**Workflow Cohesion:**
1. **`create_email_draft`** prepared the multilingual meeting summary and checklist in Gmail Drafts (`sent: false`), allowing the student to review wording and manually click **Send** when ready.
2. **`create_calendar_event`** reserved the matching `16:00–17:00` slot on `07.12.2026` in the `primary` calendar (`Asia/Jerusalem`) with the full multilingual agenda and `notifications_sent: false`.

---

## 10. Actual Automated & Integration Test Results

### 10.1 Automated Offline Test Suite (`uv run pytest`)

All automated tests run offline with mocked Google API responses (`unittest.mock`) and zero external network calls:

```bash
uv lock --check
uv run pytest -v
```

| Test Module | Scope Covered | Actual Result |
| :--- | :--- | :--- |
| [tests/test_auth.py](tests/test_auth.py) | Default `~/my_private` resolution, OS env & `.env` loading/precedence, fail-closed missing/empty/insufficient granted scopes, atomic refresh, `RefreshError`, `auth_setup.py` consent check & CLI exit codes | **16 passed** |
| [tests/test_security.py](tests/test_security.py) | Exact two-tool surface, minimal OAuth scopes, CRLF/ANSI/C0-C1/Unicode Bidi override blocking while preserving Hebrew/Arabic/English diacritics & LRM/RLM, `sendUpdates="none"` & no-attendees check, secret-safe error boundary, recursive workspace secret scan, connected MCP JSON-RPC protocol handshake & tool discovery | **15 passed** |
| [tests/test_tools.py](tests/test_tools.py) | English/Hebrew/Arabic/mixed UTF-8 MIME round-trip decoding, Calendar multilingual payloads, `Asia/Jerusalem` winter (`+02:00`) & summer DST (`+03:00`) / UTC conversion, per-session duplicate suppression for both tools, `AuthenticationError`/`HttpError`/missing-ID handling | **16 passed** |
| [tests/test_validation.py](tests/test_validation.py) | 15 invalid/multi-recipient/injected emails, empty & oversized fields, 9 invalid calendar time ranges, and 2 nonexistent `Asia/Jerusalem` DST spring-forward local-time cases | **29 passed** |
| **Total** | **Python 3.13.2, pytest 9.2.0 (`uv lock --check` passed; PowerShell verification: `76 passed in 0.43s`)** | **76 passed, 0 failed, 0 warnings** |

#### Final Automated Test Suite & Lockfile Verification (PowerShell — 76 Tests)
![PowerShell output showing uv lock --check passing and uv run pytest -q with 76 passed in 0.43s](screenshots/test_results_final.png)

#### Initial Pre-Hardening Test Suite Baseline (PowerShell — 55 Tests)
![PowerShell terminal showing initial pre-hardening pytest verification: 55 passed in 0.96s](screenshots/test_results.png)

### 10.2 Live MCP Integration & Post-Hardening Verification (Antigravity CLI)

To avoid creating unnecessary duplicate emails or calendar events, verification distinguishes cleanly between the **original live integration run** and **post-hardening verification**:

1. **Original Live Integration Run (Pre-Hardening):** After manual OAuth authorization via `uv run python auth_setup.py` and registering `biu-smart-assistant` in Antigravity CLI (`~/.gemini/config/mcp_config.json`), both tools were executed live once through MCP tool calls to create the real Gmail draft and real Google Calendar event.
2. **Post-Hardening Verification (After Red Team Fixes `RT-03`–`RT-11`, No Additional Google Writes):** Independently verified `uv lock --check` (`Resolved 58 packages in 1ms`), `uv run pytest -q` (**76 passed in 0.43s**), read-only OAuth credential validation confirming fail-closed granted-scope verification against the private `token.json`, and live Antigravity CLI `/mcp` tool discovery (`screenshots/mcp_connection.png`).

| Verification Stage | Check / MCP Tool | Actual Execution Status | Real Google Resource ID | Safety Verification |
| :--- | :--- | :--- | :--- | :--- |
| **Post-Hardening Live Discovery** | Antigravity `/mcp` (`tools/list`) | Connected (`✓ biu-smart-assistant`) | — | Confirmed **exact 2 tools**: `create_email_draft`, `create_calendar_event` |
| **Post-Hardening OAuth Validation** | `google_auth.load_credentials()` | Validated (read-only) | — | Verified private `token.json` passes fail-closed granted-scope checks without exposing secrets |
| **Original Live Gmail Integration** | `create_email_draft` | `success` (`draft_created`) | Draft ID: `r3405766765189624749` (Message ID: `1a23d0cf7f4f038c`) | `sent: false`; saved only in Gmail Drafts (not re-run post-hardening) |
| **Original Live Calendar Integration** | `create_calendar_event` | `success` (`calendar_event_created`) | Event ID: `dao1i8ecmq8s2t26r5lpjf0rro` | `calendar_id: primary`, `Asia/Jerusalem`, `notifications_sent: false`, 0 guests (not re-run post-hardening) |

### 10.3 Verified Integration Screenshots

#### Antigravity CLI `/mcp` Connection & Two-Tool Discovery
![Antigravity CLI /mcp panel showing biu-smart-assistant connected with exactly two tools: create_email_draft and create_calendar_event](screenshots/mcp_connection.png)

#### Gmail Drafts Folder (`in:draft`, Saved as Draft Only)
![Gmail Drafts folder in Arabic UI showing the created Hebrew meeting draft marked as Draft and not sent](screenshots/gmail_draft.png)

#### Opened Gmail Draft Ready for Human Review
![Opened Gmail draft showing the Hebrew and English meeting preparation content with the Send button unclicked; the Arabic closing line is below the compose scroll fold](screenshots/gmail_draft_2.png)

#### Opened Google Calendar Event Details (`07.12.2026`, `16:00–17:00 GMT+2`, Trilingual & 0 Guests)
![Opened Google Calendar event card for December 7, 2026 from 4 PM to 5 PM GMT+2 displaying the Hebrew title, full Hebrew/English/Arabic agenda, zero invited guests, and personal default 30-minute reminder](screenshots/calendar_event.png)

---

## 11. Security, Least Privilege, Prompt Injection & Human-in-the-Loop

### 11.1 OAuth 2.0 Scopes vs. Restricted MCP Tool Capabilities

A core security principle of this architecture is separating **Google OAuth scope permissions** from **MCP server capabilities**:

| Service | Minimal OAuth Scope Requested | What Google's OAuth Scope Technically Permits | What Our MCP Server Actually Exposes |
| :--- | :--- | :--- | :--- |
| **Gmail** | `https://www.googleapis.com/auth/gmail.compose` | Creating drafts, modifying drafts, **and sending emails** (Google does not offer a narrower draft-only scope). | **Only `create_email_draft`** (`users.drafts.create`). Sending, reading inbox mail, modifying drafts, and deleting messages are **unimplemented and unreachable**. |
| **Google Calendar** | `https://www.googleapis.com/auth/calendar.events.owned` | Creating, reading, updating, and deleting events across **all calendars owned by the user** (not only `primary`), and inviting attendees. | **Only `create_calendar_event`** (`events.insert` on `primary`, `sendUpdates="none"`, no `attendees`). Reading, updating, deleting events, accessing secondary owned calendars, and sending external invitations are **unimplemented and unreachable**. |

> **Invitation Notifications vs. Personal Calendar Reminders:** Passing `sendUpdates="none"` and omitting `attendees` guarantees Google Calendar will not email or notify external guests. However, Google Calendar still applies the user's own default personal calendar reminders (pop-up/mobile reminders) according to their personal calendar settings.

### 11.2 Credential & Secret Hygiene
- `credentials.json` and `token.json` live strictly outside the repository (`~/my_private` by default) and are excluded in [.gitignore](.gitignore).
- `google_auth.py` loads `token.json` without masking missing scopes with requested scopes and **fails closed** if verified granted scope metadata is missing, empty, or insufficient.
- `save_token()` persists `token.json` **atomically** via a sibling temporary file + `fsync` + `os.replace()`.
- **OS File Permission Note:** On POSIX systems (Linux/macOS), `save_token()` applies `0600` permissions automatically. On Windows, POSIX `chmod` mode bits are not enforced by NTFS; confidentiality therefore relies on storing `my_private` inside the user's own Windows user-profile directory (protected by Windows NTFS user ACLs) rather than a shared folder.
- Neither `auth_setup.py`, `google_auth.py`, nor `server.py` ever prints, logs, or returns raw token/credential contents.
- Runtime errors are sanitized through explicit error boundaries so unexpected exceptions cannot leak sensitive internals.

### 11.3 Prompt Injection & Input Abuse Mitigations
- **Blast-Radius Reduction:** Even if untrusted external text attempts indirect prompt injection against the AI Host, the agent cannot exfiltrate inbox contents (no read tools), cannot send spam or phishing messages (draft-only), cannot delete data (no delete tools), and cannot spam external guests via calendar invites (`sendUpdates="none"`, no `attendees`).
- **Strict Server-Side Validation:** Blocks CRLF (`\r`, `\n`) email header injection, unsafe C0/C1 control characters, ANSI escape sequences (`\x1b`), misleading Unicode bidirectional override/isolate controls (`U+202A`–`U+202E`, `U+2066`–`U+2069`), multi-recipient smuggling (`,`, `;`), malformed addresses, nonexistent DST spring-forward local times, and invalid/absurd calendar ranges (`end <= start`, `<1m`, `>30d`), while preserving legitimate Hebrew, Arabic, and English text (including niqqud, tashkeel, and LRM/RLM marks).
- **Best-Effort Per-Session Duplicate Suppression:** Both tools maintain a bounded in-memory deduplication window (`300s`) inside the active server process to prevent accidental duplicate drafts or calendar events from immediate retries. This does **not** guarantee global exactly-once delivery across server restarts or partial network failures after Google commits an API call.

### 11.4 Human-in-the-Loop (HITL) Principles
1. **Explicit Human Dispatch:** Every email remains an unsent draft until the human inspects it in Gmail and clicks **Send**.
2. **Non-Intrusive Personal Scheduling:** Calendar events affect only the user's own `primary` calendar with zero external notifications.
3. **Manual OAuth Consent:** Browser authorization runs only when the user explicitly executes `auth_setup.py`, never silently from inside the MCP server.
4. **Full Traceability:** Every successful action returns the real Gmail `draft_id` or Calendar `event_id` for immediate human verification.

---

## 12. Known Limitations & Future Improvements

### Known Limitations
- **Google OAuth Testing-Mode 7-Day Expiry:** When a Google Cloud OAuth consent screen remains in *Testing* mode, refresh tokens expire after 7 days and require re-running `uv run python auth_setup.py`.
- **No Global Exactly-Once Guarantee (Duplicate Retry Risk):** In-memory per-session deduplication (`300s`) prevents identical retries within a single running server process, but cannot prevent duplicates across server restarts, separate processes, or network timeouts that occur after Google has already committed the write. Because no read/delete tools exist, any such duplicate must be removed manually in Gmail or Google Calendar.
- **No Conflict Detection or Editing (Intentional Trade-Off):** Because read, update, and delete tools are intentionally omitted to minimize risk, the assistant cannot inspect existing schedule overlaps or edit created events.
- **Plain-Text Single-Recipient Drafts Only:** `create_email_draft` intentionally supports one validated recipient and plain UTF-8 text (no `CC`/`BCC`, HTML bodies, or file attachments).
- **Fixed Default Calendar & Timezone:** `create_calendar_event` targets `calendarId="primary"` and `Asia/Jerusalem` by design.
- **Automated Subprocess `stdio` Limitation on Windows:** Nested `stdio` subprocess pipes inside sandboxed Windows test runners can hang unpredictably; automated tests therefore verify the real MCP JSON-RPC `initialize`, `tools/list`, and mocked `tools/call` protocol over connected in-memory MCP streams (`create_connected_server_and_client_session`), complemented by verified live `stdio` MCP connection and execution via Antigravity CLI (`/mcp`).

### Future Improvements
- **Optional Read-Only Free/Busy Tool:** Add a strictly read-only `check_availability` tool returning busy intervals (without exposing private event titles/descriptions) to warn about scheduling conflicts.
- **Configurable Default Timezone:** Allow an environment variable (e.g., `BIU_MCP_TIMEZONE`, defaulting to `Asia/Jerusalem`) for international collaborators.
- **Local Structured Audit Trail:** Optionally write timestamped, secret-free JSONL audit records (action type + returned Gmail/Calendar IDs) to a user-chosen local log file.
- **CI Workflow:** Add a GitHub Actions workflow running `uv lock --check` and `uv run pytest` on every pull request.

---

## 13. Disclosure of AI Assistance

In the interest of academic transparency for Assignment 03 at Bar-Ilan University:

- **ChatGPT:** Used during project planning, architectural ideation, requirement refinement, prompt design, and review of academic documentation and submission readiness.
- **Antigravity CLI:** Used as an interactive AI coding and verification assistant to draft [PRD.md](PRD.md), scaffold and harden the Python modules ([server.py](server.py), [google_auth.py](google_auth.py), [auth_setup.py](auth_setup.py)), build the mocked automated pytest suite (`tests/`), configure local MCP registration, perform the Red Team audit ([RED_TEAM_REVIEW.md](RED_TEAM_REVIEW.md)), and maintain technical documentation.
- **Human Ownership & Verification:** All architectural decisions, security boundaries (minimal OAuth scopes, private out-of-repo credential storage, HITL guardrails), Google Cloud OAuth client setup, manual browser authorization (`auth_setup.py`), live Gmail/Google Calendar verification, screenshot privacy review/cropping, and private GitHub repository creation and publication were directed, executed, and verified by the student author.
