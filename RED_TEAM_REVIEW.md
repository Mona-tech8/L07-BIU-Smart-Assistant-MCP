# Independent Academic Red Team Review & Remediation Log: BIU Smart Assistant – MCP

| Field | Details |
| :--- | :--- |
| **Reviewed Project** | BIU Smart Assistant – MCP (Assignment 03, Generative AI Course, Bar-Ilan University) |
| **Review Role** | Independent Academic Red Team Reviewer |
| **Review Scope** | Full file-level audit of `PRD.md`, `README.md`, `server.py`, `google_auth.py`, `auth_setup.py`, `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example`, `.python-version`, `tests/*`, `screenshots/*`, and repository state |
| **Latest Independent PowerShell Verification** | `uv lock --check` passed (`Resolved 58 packages in 1ms`); `uv run pytest -q` → **76 passed, 0 failed, 0 warnings in 0.43s** (`screenshots/test_results_final.png`) |
| **Live Integration Evidence** | OAuth credential validation completed; Antigravity CLI `/mcp` verified (`screenshots/mcp_connection.png`); Gmail Draft ID `r3405766765189624749` (`screenshots/gmail_draft.png`, `screenshots/gmail_draft_2.png`); Calendar Event ID `dao1i8ecmq8s2t26r5lpjf0rro` (`screenshots/calendar_event.png`) |
| **Initial Self-Grade (Pre-Remediation)** | **86 / 100** |
| **Revised Self-Grade (Current Verified State)** | **94 / 100** *(projected **97–98 / 100** after user completes the two remaining manual pre-publication steps: `RT-02` screenshot privacy cropping/redaction and `RT-01` Git/GitHub creation)* |

---

## 1. Completed vs. Pending Tasks Summary

### Completed Verification & Remediation Tasks
- **Code, Security & Validation Hardening (`RT-03`, `RT-04`, `RT-05`, `RT-08`, `RT-10`, `RT-11`):**
  - Per-session duplicate suppression (`300s` window) added to `server.py` with honest non-exactly-once limitation disclosures.
  - Fail-closed verified granted-scope check (`google_auth.py` & `auth_setup.py`), atomic `save_token()` (`tempfile` + `fsync` + `os.replace`), and accurate Windows NTFS ACL documentation.
  - Working `.env` auto-loading via `python-dotenv` (`override=False`) with explicit configuration precedence and tests.
  - Input validation hardened against ANSI escape sequences, disallowed C0/C1 control characters, and Unicode Bidi overrides while preserving legitimate Hebrew, Arabic, English, diacritics, and LRM/RLM marks.
  - Nonexistent `Asia/Jerusalem` DST spring-forward local times rejected via UTC round-trip check; `requires-python = ">=3.13"` with `.python-version = 3.13` justified.
  - OAuth permission boundaries (`gmail.compose`, `calendar.events.owned` across all owned calendars) and invitation notifications (`sendUpdates="none"`) vs. personal calendar reminders clearly documented.
- **Independent Verification & Visual Evidence (`RT-06`, `RT-07`, `RT-09`):**
  - Independent PowerShell run verified `uv lock --check` (`Resolved 58 packages in 1ms`) and `uv run pytest -q` (**76 passed in 0.43s**), captured in `screenshots/test_results_final.png` alongside the pre-hardening baseline `screenshots/test_results.png` (`55 passed in 0.96s`).
  - OAuth credential validation completed cleanly without exposing secrets.
  - Live Antigravity CLI `/mcp` panel captured in `screenshots/mcp_connection.png`, visibly confirming `biu-smart-assistant` connected (`✓`) with **exact 2 tools**: `create_email_draft`, `create_calendar_event`.
  - Updated `screenshots/calendar_event.png` now shows the opened Google Calendar event details card visibly proving the Hebrew title, full Hebrew/English/Arabic agenda, zero invited guests, `GMT+2` timezone, and Google Calendar's personal default 30-minute reminder.
  - `PRD.md`, `README.md`, and `screenshots/README.md` are aligned, portable, and free of raw secrets or personal email addresses.

### Pending Manual Tasks (Submission Blockers Before Public GitHub Push)
1. **`RT-02` — Manual Screenshot Redaction & Cropping (Required Before Public Upload):**
   - `screenshots/mcp_connection.png` **(Priority):** The terminal scrollback *above* the `/mcp` panel visibly contains the author's personal Gmail address. **Fix:** Crop cleanly to the bottom `MCP Servers` panel (removing both the upper scrollback email and the Windows taskbar).
   - `screenshots/gmail_draft_2.png` **(Priority):** Displays the author's personal Gmail address and full name in the `To:` line (plus Windows activation watermark). **Fix:** Blur/redact the email address before publishing publicly.
   - `screenshots/test_results_final.png` and `screenshots/test_results.png`: Display the full Windows taskbar, local Windows username path, and Windows activation watermark. **Fix:** Crop both to the PowerShell terminal content area.
   - `screenshots/calendar_event.png`: Displays the author's name under calendar owner / "My calendars" and the Windows activation watermark (no email address, no unrelated events). **Optional:** Blur name/watermark if maximum anonymity is desired.
   - `screenshots/gmail_draft.png`: Clean — no redaction needed.
2. **`RT-01` — Initialize Git & Publish Independent GitHub Repository (Required Deliverable):**
   - Initialize Git in the project root, verify `git status --ignored` excludes `.venv/`, `.pytest_cache/`, `__pycache__/`, `.env`, and any secret patterns, commit cleanly, push to a new independent GitHub repository, replace `<YOUR_REPOSITORY_URL>` in `README.md`, and mark `PRD.md` `AC-08` complete.

---

## 2. Finding-by-Finding Status & Verification Evidence

| ID | Original Severity | Status | Evidence of Resolution / Remaining Action |
| :--- | :---: | :---: | :--- |
| **RT-01** | High | **OPEN (Manual)** | Git initialization and GitHub push intentionally deferred until user approval. `PRD.md` `AC-08` remains unchecked `[ ]` and `README.md` retains `<YOUR_REPOSITORY_URL>` until push. |
| **RT-02** | High | **OPEN (Manual)** | Exact per-screenshot privacy audit completed above. Notably, `screenshots/mcp_connection.png` (scrollback above `/mcp`) and `screenshots/gmail_draft_2.png` (`To:` field) expose the author's personal email address and must be cropped/redacted before public GitHub upload; `test_results.png` and `test_results_final.png` should be cropped to remove the Windows taskbar. |
| **RT-03** | Medium | **RESOLVED** | Bounded per-session duplicate suppression (`300s`) added in `server.py`; non-exactly-once limits documented in `PRD.md` §9 and `README.md` §11.3 & §12; verified in `tests/test_tools.py`. |
| **RT-04** | Medium | **RESOLVED** | Fail-closed granted-scope verification in `google_auth.py` and `auth_setup.py`; atomic `save_token()` via sibling temp file + `fsync` + `os.replace`; Windows NTFS ACL limitations documented; verified by `tests/test_auth.py` and independent OAuth validation. |
| **RT-05** | Medium | **RESOLVED** | Direct `python-dotenv>=1.0.0` dependency in `pyproject.toml`; `load_project_env(override=False)` in `google_auth.py`; `.env.example`, `PRD.md`, and `README.md` aligned; verified in `tests/test_auth.py`. |
| **RT-06** | Medium | **RESOLVED** | Author-specific local paths removed from `PRD.md`; Antigravity CLI and pure-Python + FastMCP validation reflected accurately; `AC-01`–`AC-07` verified `[x]`, `AC-08` accurately `[ ]`. |
| **RT-07** | Medium | **RESOLVED** | All 6 screenshots exist, are embedded in `README.md` with strictly accurate captions, and visually prove live `/mcp` two-tool discovery (`mcp_connection.png`), opened trilingual Calendar event with 0 guests (`calendar_event.png`), unsent Gmail draft (`gmail_draft.png`, `gmail_draft_2.png`), and PowerShell test runs (`test_results.png`, `test_results_final.png`). |
| **RT-08** | Low | **RESOLVED** | `_reject_control_chars()` in `server.py` blocks ANSI escapes, disallowed C0/C1 controls, and Unicode Bidi overrides while preserving Hebrew, Arabic, English, niqqud, tashkeel, and LRM/RLM marks; verified in `tests/test_security.py`. |
| **RT-09** | Low | **RESOLVED (With Documented Limitation)** | **76 passed in 0.43s** verified independently in PowerShell (`test_results_final.png`), including connected MCP JSON-RPC protocol handshake/discovery/mocked-call test, recursive secret scan, `RefreshError`, CLI exit codes, duplicate guards, and DST gap tests. Windows sandbox nested-`stdio` subprocess limitation documented honestly alongside live `/mcp` proof. |
| **RT-10** | Low | **RESOLVED** | Nonexistent `Asia/Jerusalem` DST spring-forward local times rejected in `server.py` (tested in `tests/test_validation.py`); `requires-python = ">=3.13"` with `.python-version = 3.13` documented in `README.md`. |
| **RT-11** | Info | **RESOLVED** | `PRD.md`, `README.md`, and `server.py` explicitly distinguish Google's OAuth boundaries (`gmail.compose`; `calendar.events.owned` across all owned calendars) from MCP tool capabilities, and distinguish suppressed invitation notifications (`sendUpdates="none"`) from default personal calendar reminders (corroborated visually by `30 דקות לפני` in `calendar_event.png`). |

---

## 3. Remaining Architectural Limitations (Transparently Disclosed)

1. **No Global Exactly-Once Guarantee:** Per-session deduplication (`300s`) prevents accidental identical retries within one running server process, not across server restarts or partial network failures after Google commits a write.
2. **Windows Token File Permissions:** NTFS does not enforce POSIX `chmod(0o600)`; token confidentiality on Windows relies on storing `my_private` inside the user's private Windows user-profile directory.
3. **Automated Subprocess `stdio` Testing on Windows:** Sandboxed Windows test runners exhibit pipe-blocking hangs on nested `stdio` subprocess harnesses; automated protocol testing therefore uses `mcp.shared.memory.create_connected_server_and_client_session`, complemented by live verified Antigravity CLI `/mcp` `stdio` execution (`screenshots/mcp_connection.png`).
4. **Google OAuth Testing-Mode 7-Day Refresh Expiry:** Standard Google Cloud policy for unverified apps in *Testing* mode; mitigated by re-running `uv run python auth_setup.py`.

---

## 4. Revised Assessment Scoring Table

| # | Assessment Criterion | Weight | Initial | Post-Fix | Final Verified | Evidence-Based Justification |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **1** | **Compliance with Lecturer Requirements** | **25** | 22 | 23 | **23 / 25** | All technical deliverables and visual proofs (custom MCP server, `/mcp` two-tool proof, live Gmail draft, opened trilingual Calendar event, PRD, README, private OAuth, `uv` lockfile) are verified. **Remaining deduction (-2):** Git/GitHub repository not yet created/published (`RT-01`). |
| **2** | **MCP Architecture and Functionality** | **20** | 18 | 19 | **19 / 20** | Clean `FastMCP` `stdio` architecture, exact 2 tools verified both via automated MCP protocol test and live `/mcp` screenshot, `Asia/Jerusalem` DST spring-gap rejection, and practical per-session duplicate suppression. **Remaining deduction (-1):** In-memory deduplication does not cover cross-restart retries (honestly disclosed). |
| **3** | **Security and Privacy** | **20** | 16 | 18 | **18 / 20** | Fail-closed granted-scope checks, atomic `save_token()`, hardened ANSI/C0-C1/Bidi input validation, zero secrets or raw personal emails in repository text files, and clear OAuth-vs-MCP & reminder-vs-invitation docs. **Remaining deduction (-2):** Personal email & desktop taskbar remain visible in uncropped screenshots (`RT-02`) pending manual redaction/cropping. |
| **4** | **Testing and Reliability** | **15** | 13 | 14 | **14 / 15** | Independently verified in PowerShell: `uv lock --check` passed and **76 passed in 0.43s** (`test_results_final.png`), plus pre-hardening baseline (`test_results.png`). **Remaining deduction (-1):** Automated MCP protocol test uses in-memory connected streams rather than nested Windows subprocess `stdio` (transparently documented and complemented by live `/mcp` proof). |
| **5** | **Documentation and Reproducibility** | **10** | 8 | 9 | **10 / 10** | `PRD.md`, `README.md`, `screenshots/README.md`, `.env.example`, and `RED_TEAM_REVIEW.md` are completely synchronized, portable, free of leaked personal data/paths, embed all 6 verified screenshots with accurate captions, and transparently disclose AI assistance. *(Note: replace `<YOUR_REPOSITORY_URL>` after creating the GitHub repo.)* |
| **6** | **Creativity and Practical Value** | **10** | 9 | 10 | **10 / 10** | Cohesive trilingual BIU academic meeting scenario (Hebrew, Arabic, English) visually proven end-to-end across Gmail Drafts and Google Calendar, with practical duplicate prevention, DST gap protection, and Bidi-safe multilingual handling. |
| | **TOTAL** | **100** | **86** | **93** | **94 / 100** | **Ready for publication immediately after completing manual steps `RT-02` (screenshot cropping/redaction) and `RT-01` (Git/GitHub push).** |

---

## 5. Recommended Self-Grade

- **Current Verified State:** **94 / 100**
- **Projected Grade After Manual Steps (`RT-02` Screenshot Redaction/Cropping + `RT-01` GitHub Push):** **97–98 / 100**
