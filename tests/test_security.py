"""Security invariants, input hardening, and MCP protocol discovery tests."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

import google_auth
import server


class TestSecurityInvariants:
    """Verify least-privilege MCP surface, scopes, injection protection, and secret hygiene."""

    @pytest.mark.asyncio
    async def test_mcp_exposes_exact_two_allowed_tools_only(self) -> None:
        tools = await server.mcp.list_tools()
        tool_names = [tool.name for tool in tools]

        assert len(tool_names) == 2
        assert set(tool_names) == {"create_email_draft", "create_calendar_event"}

        # Ensure no dangerous tools or attendee parameters exist.
        forbidden_keywords = ("send", "delete", "remove", "trash", "update", "modify")
        for name in tool_names:
            for keyword in forbidden_keywords:
                assert keyword not in name.lower()

        calendar_tool = next(t for t in tools if t.name == "create_calendar_event")
        calendar_props = set(calendar_tool.inputSchema.get("properties", {}).keys())
        assert "attendees" not in calendar_props
        assert "send_updates" not in calendar_props
        assert "sendUpdates" not in calendar_props

    def test_oauth_scopes_are_strictly_minimal(self) -> None:
        assert google_auth.SCOPES == (
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/calendar.events.owned",
        )
        # Ensure broad or read/delete scopes are never requested.
        forbidden_scopes = {
            "https://mail.google.com/",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/calendar",
        }
        assert forbidden_scopes.isdisjoint(set(google_auth.SCOPES))

    def test_prevents_crlf_header_and_control_char_injection(self) -> None:
        with patch("server.get_gmail_service") as mock_gmail:
            res_subject_crlf = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Hello\r\nBcc: attacker@evil.com",
                body="Normal body",
            )
            res_null_byte = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Normal",
                body="Body with \x00 null byte",
            )

        assert res_subject_crlf["status"] == "error"
        assert res_subject_crlf["error_type"] == "validation_error"
        assert res_null_byte["status"] == "error"
        assert res_null_byte["error_type"] == "validation_error"
        mock_gmail.assert_not_called()

        with patch("server.get_calendar_service") as mock_cal:
            res_summary_newline = server.create_calendar_event(
                summary="Meeting\nInjected",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )
            res_location_newline = server.create_calendar_event(
                summary="Meeting",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
                location="Room 101\r\nInjected",
            )

        assert res_summary_newline["status"] == "error"
        assert res_location_newline["status"] == "error"
        mock_cal.assert_not_called()

    @pytest.mark.parametrize(
        "unsafe_text",
        [
            "Red \x1b[31mANSI escape\x1b[0m",
            "Vertical tab\x0binjection",
            "Form feed\x0cinjection",
            "DEL\x7fchar",
            "C1 control\x85char",
            "Spoofed \u202efdp.exe",
            "Isolate \u2066override\u2069",
        ],
    )
    def test_rejects_ansi_escapes_control_chars_and_bidi_overrides(
        self,
        unsafe_text: str,
    ) -> None:
        with patch("server.get_gmail_service") as mock_gmail:
            res_email = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject=unsafe_text,
                body="Valid body",
            )
            res_body = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Valid subject",
                body=unsafe_text,
            )

        assert res_email["status"] == "error"
        assert res_email["error_type"] == "validation_error"
        assert res_body["status"] == "error"
        assert res_body["error_type"] == "validation_error"
        mock_gmail.assert_not_called()

        with patch("server.get_calendar_service") as mock_cal:
            res_cal = server.create_calendar_event(
                summary=unsafe_text,
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )

        assert res_cal["status"] == "error"
        assert res_cal["error_type"] == "validation_error"
        mock_cal.assert_not_called()

    def test_preserves_legitimate_hebrew_arabic_english_diacritics_and_lrm_rlm(self) -> None:
        """Legitimate Hebrew/Arabic text, diacritics, and LRM/RLM marks must pass."""
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.return_value = {
            "id": "r-multilingual-ok",
            "message": {"id": "msg-multilingual-ok"},
        }

        subject = "שָׁלוֹם \u200f— מַרְחַבָּן / مَرْحَباً \u200eBIU MCP"
        body = "English line\n\tשורה בעברית עם ניקוד וגרש (פרופ׳)\n\tسَطْرٌ بِاللُّغَةِ العَرَبِيَّةِ"

        with patch("server.get_gmail_service", return_value=mock_gmail):
            result = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject=subject,
                body=body,
            )

        assert result["status"] == "success"
        assert result["draft_id"] == "r-multilingual-ok"

    def test_calendar_tool_always_prevents_invitations_and_notifications(self) -> None:
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.return_value = {
            "id": "evt-safe-1",
            "htmlLink": "https://calendar.google.com/event?eid=evt-safe-1",
        }

        with patch("server.get_calendar_service", return_value=mock_calendar):
            result = server.create_calendar_event(
                summary="Solo Focus Time",
                start_time="2026-12-10T09:00:00",
                end_time="2026-12-10T10:00:00",
            )

        assert result["status"] == "success"
        kwargs = mock_calendar.events.return_value.insert.call_args.kwargs
        assert kwargs["calendarId"] == "primary"
        assert kwargs["sendUpdates"] == "none"

        body = kwargs["body"]
        assert "attendees" not in body
        assert body["guestsCanInviteOthers"] is False
        assert body["guestsCanModify"] is False
        assert body["guestsCanSeeOtherGuests"] is False

    def test_unexpected_internal_errors_do_not_leak_secrets(self) -> None:
        secret_canary = "SUPER_SECRET_OAUTH_TOKEN_VALUE_999"
        with patch(
            "server.get_gmail_service",
            side_effect=RuntimeError(f"Low-level crash containing {secret_canary}"),
        ):
            res_email = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Subject",
                body="Body",
            )

        assert res_email["status"] == "error"
        assert res_email["error_type"] == "internal_error"
        assert secret_canary not in res_email["message"]

        with patch(
            "server.get_calendar_service",
            side_effect=RuntimeError(f"Low-level crash containing {secret_canary}"),
        ):
            res_cal = server.create_calendar_event(
                summary="Event",
                start_time="2026-12-10T09:00:00",
                end_time="2026-12-10T10:00:00",
            )

        assert res_cal["status"] == "error"
        assert res_cal["error_type"] == "internal_error"
        assert secret_canary not in res_cal["message"]

    def test_no_credentials_or_tokens_anywhere_in_project_tree(self) -> None:
        project_root = Path(__file__).resolve().parent.parent
        excluded_dirs = {".venv", ".git", ".pytest_cache", "__pycache__"}
        forbidden_names = {"credentials.json", "token.json"}

        for root, dirnames, filenames in os.walk(project_root):
            dirnames[:] = [d for d in dirnames if d not in excluded_dirs]
            for filename in filenames:
                lower = filename.lower()
                if not lower.endswith(".json"):
                    continue
                full_path = Path(root) / filename
                assert lower not in forbidden_names, f"Secret file found in repo: {full_path}"
                assert not lower.startswith("client_secret"), (
                    f"Client secret file found in repo: {full_path}"
                )

    @pytest.mark.asyncio
    async def test_mcp_protocol_handshake_discovery_and_mocked_call(self) -> None:
        """Verify full MCP JSON-RPC initialize, tools/list, and tools/call over connected streams."""
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.return_value = {
            "id": "r-protocol-001",
            "message": {"id": "msg-protocol-001"},
        }

        async with create_connected_server_and_client_session(server.mcp._mcp_server) as client:
            tools_result = await client.list_tools()
            tool_names = [t.name for t in tools_result.tools]
            assert len(tool_names) == 2
            assert set(tool_names) == {"create_email_draft", "create_calendar_event"}

            with patch("server.get_gmail_service", return_value=mock_gmail):
                call_result = await client.call_tool(
                    "create_email_draft",
                    {
                        "to": "advisor@biu.ac.il",
                        "subject": "MCP Protocol Handshake Check",
                        "body": "Testing connected JSON-RPC MCP client-server session.",
                    },
                )

        assert not call_result.isError
        rendered = str(call_result.content)
        assert "r-protocol-001" in rendered
        assert "draft_created" in rendered
