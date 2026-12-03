# Independent Academic Red Team Review & Remediation Log: BIU Smart Assistant – MCP

| Field | Details |
| :--- | :--- |
| **Reviewed Project** | BIU Smart Assistant – MCP (Assignment 03, Generative AI Course, Bar-Ilan University) |
| **GitHub Repository** | `https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP` (Private, branch `main`, initial commit `8b59fdf`) |
| **Lecturer Access Status** | **Pending** *(waiting for lecturer to accept the private repository collaborator invitation)* |
| **Review Role** | Independent Academic Red Team Reviewer |
| **Review Scope** | Full file-level audit of `PRD.md`, `README.md`, `server.py`, `google_auth.py`, `auth_setup.py`, `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example`, `.python-version`, `tests/*`, `screenshots/*`, and repository state |
| **Original Live Integration Evidence (Pre-Hardening)** | Gmail Draft ID `r3405766765189624749` (`screenshots/gmail_draft.png`, `screenshots/gmail_draft_2.png`); Google Calendar Event ID `dao1i8ecmq8s2t26r5lpjf0rro` (`screenshots/calendar_event.png`) — executed once via connected `biu-smart-assistant` MCP server (not re-run post-hardening to avoid creating duplicate records) |
| **Post-Hardening Verification Evidence** | Independent PowerShell `uv lock --check` (`Resolved 58 packages in 1ms`); `uv run pytest -q` → **76 passed, 0 failed, 0 warnings in 0.43s** (`screenshots/test_results_final.png`); read-only OAuth credential validation passed; live Antigravity CLI `/mcp` verified (`screenshots/mcp_connection.png`, cropped) |
| **Initial Self-Grade (Pre-Remediation)** | **86 / 100** |
| **Final Recommended Self-Grade** | **96 / 100** |

---

## 1. Completed vs. Pending Tasks Summary

### Completed Verification, Hardening & Publication Tasks
- **Code, Security & Validation Hardening (`RT-03`, `RT-04`, `RT-05`, `RT-08`, `RT-10`, `RT-11`):**
  - Per-session duplicate suppression (`300s` window) added to `server.py` with honest non-exactly-once limitation disclosures.
  - Fail-closed verified granted-scope check (`google_auth.py` & `auth_setup.py`), atomic `save_token()` (`tempfile` + `fsync` + `os.replace`), and accurate Windows NTFS ACL documentation.
  - Working `.env` auto-loading via `python-dotenv` (`override=False`) with explicit configuration precedence and tests.
  - Input validation hardened against ANSI escape sequences, disallowed C0/C1 control characters, and Unicode Bidi overrides while preserving legitimate Hebrew, Arabic, English, diacritics, and LRM/RLM marks.
  - Nonexistent `Asia/Jerusalem` DST spring-forward local times rejected via UTC round-trip check; `requires-python = ">=3.13"` with `.python-version = 3.13` justified.
  - OAuth permission boundaries (`gmail.compose`, `calendar.events.owned` across all owned calendars) and invitation notifications (`sendUpdates="none"`) vs. personal calendar reminders clearly documented.
- **Verification Split & Visual Evidence (`RT-06`, `RT-07`, `RT-09`):**
  - **Original live integration run (pre-hardening):** Created real Gmail draft (`r3405766765189624749`) and real Google Calendar event (`dao1i8ecmq8s2t26r5lpjf0rro`) via `biu-smart-assistant` MCP tools. Updated `screenshots/calendar_event.png` displays the opened event card visibly proving the Hebrew title, full Hebrew/English/Arabic agenda, zero invited guests, `GMT+2` timezone, and default 30-minute personal reminder.
  - **Post-hardening verification (no additional Google writes):** Independent PowerShell run verified `uv lock --check` (`Resolved 58 packages in 1ms`) and `uv run pytest -q` (**76 passed in 0.43s**, `screenshots/test_results_final.png`, compared against initial baseline `55 passed in 0.96s` in `screenshots/test_results.png`), read-only OAuth credential validation passed, and live Antigravity CLI `/mcp` panel confirmed `✓ biu-smart-assistant` exposing exact 2 tools (`screenshots/mcp_connection.png`).
- **Screenshot Privacy Review (`RT-02`) & Private GitHub Publication (`RT-01`):**
  - `screenshots/mcp_connection.png` has been cleanly cropped to the bottom `MCP Servers` panel (removing both the upper terminal scrollback and the Windows taskbar).
  - Because the repository (`https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP`) is **private**, the student explicitly reviewed and approved keeping the assignment-specific email address and name visible in `screenshots/gmail_draft_2.png` and `screenshots/calendar_event.png` (no third-party PII, unrelated emails/events, or OAuth secrets appear in any screenshot).
  - Project committed and pushed to `https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP` (branch `main`, initial commit `8b59fdf`).
  - `README.md`, `PRD.md`, `screenshots/README.md`, and `RED_TEAM_REVIEW.md` updated with the live repository URL, consistent `git clone`/`cd L07-BIU-Smart-Assistant-MCP` commands, and ChatGPT + Antigravity CLI AI-assistance disclosure.

### Pending Administrative / Post-Edit Tasks
1. **Lecturer Repository Access (Pending Acceptance):** Collaborator invitation to the private GitHub repository remains marked as **pending** until accepted by the lecturer.
2. **Commit & Push Final Documentation Update:** Commit and push this final documentation sync (`README.md`, `PRD.md`, `RED_TEAM_REVIEW.md`, and cropped `screenshots/mcp_connection.png`) to `main` when ready.

---

## 2. Finding-by-Finding Status & Verification Evidence

| ID | Original Severity | Status | Evidence of Resolution / Disposition |
| :--- | :---: | :---: | :--- |
| **RT-01** | High | **RESOLVED (Lecturer Access Pending)** | Committed and pushed to new independent private GitHub repository `https://github.com/Mona-tech8/L07-BIU-Smart-Assistant-MCP` (`main`, initial commit `8b59fdf`). `README.md` URL and `cd` directory name updated; `PRD.md` `AC-08` marked `[x]`. Lecturer collaborator access remains marked pending until invitation acceptance. |
| **RT-02** | High | **RESOLVED (Reviewed for Private Repo)** | `screenshots/mcp_connection.png` cropped strictly to the `/mcp` panel (verified visually — zero email address or taskbar). Student explicitly approved keeping the assignment-specific email address and name in `gmail_draft_2.png` and `calendar_event.png` because the repository is private. Zero unrelated emails/events or OAuth secrets appear anywhere. *(Cosmetic note: PowerShell test screenshots still show Windows taskbar; acceptable for private academic submission.)* |
| **RT-03** | Medium | **RESOLVED** | Bounded per-session duplicate suppression (`300s`) implemented in `server.py`; non-exactly-once limits documented in `PRD.md` §9 and `README.md` §11.3 & §12; verified in `tests/test_tools.py`. |
| **RT-04** | Medium | **RESOLVED** | Fail-closed granted-scope verification in `google_auth.py` and `auth_setup.py`; atomic `save_token()` (`tempfile` + `fsync` + `os.replace`); Windows NTFS ACL limitations documented; verified by `tests/test_auth.py` and post-hardening read-only OAuth credential validation. |
| **RT-05** | Medium | **RESOLVED** | Direct `python-dotenv>=1.0.0` dependency in `pyproject.toml`; `load_project_env(override=False)` in `google_auth.py`; `.env.example`, `PRD.md`, and `README.md` aligned; verified in `tests/test_auth.py`. |
| **RT-06** | Medium | **RESOLVED** | Portable paths across `PRD.md`; Antigravity CLI and pure-Python + FastMCP schema validation reflected accurately; `AC-01`–`AC-08` updated with verified evidence. |
| **RT-07** | Medium | **RESOLVED** | All 6 screenshots exist, are embedded in `README.md` with accurate captions, and clearly distinguish pre-hardening live integration evidence (`gmail_draft.png`, `gmail_draft_2.png`, `calendar_event.png`, `test_results.png`) from post-hardening verification (`test_results_final.png`, cropped `mcp_connection.png`). |
| **RT-08** | Low | **RESOLVED** | `_reject_control_chars()` in `server.py` blocks ANSI escapes, disallowed C0/C1 controls, and Unicode Bidi overrides while preserving Hebrew, Arabic, English, niqqud, tashkeel, and LRM/RLM marks; verified in `tests/test_security.py`. |
| **RT-09** | Low | **RESOLVED (With Documented Limitation)** | **76 passed in 0.43s** verified independently in PowerShell (`test_results_final.png`), including connected MCP JSON-RPC handshake/discovery/mocked-call test, recursive secret scan, `RefreshError`, CLI exit codes, duplicate guards, and DST gap tests. Windows sandbox nested-`stdio` subprocess limitation documented honestly alongside live `/mcp` proof. |
| **RT-10** | Low | **RESOLVED** | Nonexistent `Asia/Jerusalem` DST spring-forward local times rejected in `server.py` (`tests/test_validation.py`); `requires-python = ">=3.13"` with `.python-version = 3.13` documented in `README.md`. |
| **RT-11** | Info | **RESOLVED** | `PRD.md`, `README.md`, and `server.py` distinguish Google's OAuth boundaries (`gmail.compose`; `calendar.events.owned` across all owned calendars) from MCP tool capabilities, and distinguish suppressed invitation notifications (`sendUpdates="none"`) from default personal calendar reminders (visibly corroborated by `30 דקות לפני` in `calendar_event.png`). |

---

## 3. Remaining Architectural Limitations (Transparently Disclosed)

1. **No Global Exactly-Once Guarantee:** Per-session deduplication (`300s`) prevents accidental identical retries within one running server process, not across server restarts or partial network failures after Google commits a write.
2. **Windows Token File Permissions:** NTFS does not enforce POSIX `chmod(0o600)`; token confidentiality on Windows relies on storing `my_private` inside the user's private Windows user-profile directory.
3. **Automated Subprocess `stdio` Testing on Windows:** Sandboxed Windows test runners exhibit pipe-blocking hangs on nested `stdio` subprocess harnesses; automated protocol testing therefore uses `mcp.shared.memory.create_connected_server_and_client_session`, complemented by live verified Antigravity CLI `/mcp` `stdio` execution (`screenshots/mcp_connection.png`).
4. **Google OAuth Testing-Mode 7-Day Refresh Expiry:** Standard Google Cloud policy for unverified apps in *Testing* mode; mitigated by re-running `uv run python auth_setup.py`.
5. **Pre- vs. Post-Hardening Live Run Distinction:** Real Gmail draft and Google Calendar event creation were intentionally executed once prior to Red Team hardening (to avoid polluting Google accounts with duplicate entries); post-hardening code changes were verified via 76 automated tests, `uv lock --check`, read-only OAuth credential validation, and live `/mcp` discovery.

---

## 4. Final Assessment Scoring Table

| # | Assessment Criterion | Weight | Initial | Pre-Push | Final Score | Evidence-Based Justification |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **1** | **Compliance with Lecturer Requirements** | **25** | 22 | 23 | **24 / 25** | Independent private GitHub repository published (`8b59fdf`), custom MCP server, live `/mcp` two-tool discovery, real Gmail draft & opened trilingual Calendar event, aligned PRD & README, private OAuth isolation, and `uv` reproducibility all verified. **Deduction (-1):** Lecturer collaborator invitation acceptance is still pending, and live Gmail/Calendar actions were executed pre-hardening rather than re-creating new live records post-hardening. |
| **2** | **MCP Architecture and Functionality** | **20** | 18 | 19 | **19 / 20** | Clean `FastMCP` `stdio` architecture, exact 2 tools verified via both automated MCP protocol test and cropped live `/mcp` screenshot, `Asia/Jerusalem` DST spring-gap rejection, and practical per-session duplicate suppression. **Deduction (-1):** In-memory deduplication cannot guarantee cross-restart exactly-once delivery (transparently disclosed). |
| **3** | **Security and Privacy** | **20** | 16 | 18 | **19 / 20** | Minimal OAuth scopes, fail-closed granted-scope checks, atomic `save_token()`, hardened ANSI/C0-C1/Bidi validation, cropped `mcp_connection.png`, private repository with student-approved screenshot privacy review, zero secrets/PII in repository text files, and clear OAuth-vs-MCP & reminder-vs-invitation docs. **Deduction (-1):** Windows NTFS ACL reliance vs. POSIX `0600` and uncropped taskbar in PowerShell test screenshots. |
| **4** | **Testing and Reliability** | **15** | 13 | 14 | **14 / 15** | Independently verified in PowerShell: `uv lock --check` passed (`1ms`), **76 passed in 0.43s** (`test_results_final.png`), plus post-hardening read-only OAuth credential validation and pre-hardening 55-test baseline (`test_results.png`). **Deduction (-1):** Automated MCP protocol test uses in-memory connected streams rather than nested Windows subprocess `stdio` (honestly documented and complemented by live `/mcp` proof). |
| **5** | **Documentation and Reproducibility** | **10** | 8 | 9 | **10 / 10** | `PRD.md`, `README.md`, `screenshots/README.md`, `.env.example`, and `RED_TEAM_REVIEW.md` are fully synchronized with the live GitHub URL, consistent `git clone`/`cd L07-BIU-Smart-Assistant-MCP` commands, all 6 verified screenshots, clear pre- vs. post-hardening verification separation, and transparent ChatGPT + Antigravity CLI AI disclosure. |
| **6** | **Creativity and Practical Value** | **10** | 9 | 10 | **10 / 10** | Cohesive trilingual BIU academic meeting scenario (Hebrew, Arabic, English) visually proven end-to-end across Gmail Drafts and Google Calendar, strengthened with practical duplicate prevention, DST gap protection, and Bidi-safe multilingual handling. |
| | **TOTAL** | **100** | **86** | **94** | **96 / 100** | **High-quality, secure, reproducible academic submission ready for final documentation commit and lecturer review once collaborator access is accepted.** |

---

## 5. Final Recommended Self-Grade

- **Final Evidence-Based Recommended Self-Grade:** **96 / 100**
