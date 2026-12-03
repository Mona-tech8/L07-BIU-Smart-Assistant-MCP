"""Functional and multilingual tests for MCP tools using mocked Google APIs."""

from __future__ import annotations

import base64
from email import message_from_bytes
from email.policy import default as default_email_policy
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError

import server
from google_auth import AuthenticationError


def _make_http_error(status: int = 403, reason: str = "Forbidden") -> HttpError:
    resp = MagicMock()
    resp.status = status
    resp.reason = reason
    return HttpError(resp=resp, content=b'{"error": {"message": "forbidden"}}')


class TestCreateEmailDraft:
    """Mocked tests for create_email_draft."""

    @pytest.mark.parametrize(
        ("lang", "subject", "body"),
        [
            (
                "english",
                "Assignment 03 Progress Update",
                "Hello Professor,\n\nHere is my update for Assignment 03 at Bar-Ilan University.",
            ),
            (
                "hebrew",
                "עדכון על מטלה 3 – אוניברסיטת בר-אילן",
                "שלום רב,\n\nמצורף סיכום קצר לגבי שרת ה-MCP שבניתי לקורס בינה מלאכותית יוצרת.",
            ),
            (
                "arabic",
                "تحديث حول الواجب الثالث - جامعة بار إيلان",
                "مرحباً،\n\nأرسل لكم ملخصاً قصيراً عن خادم MCP لمساق الذكاء الاصطناعي التوليدي.",
            ),
            (
                "mixed",
                "BIU / בר-אילן / بار إيلان — Meeting Draft",
                "English line\nשורה בעברית\nسطر باللغة العربية",
            ),
        ],
    )
    def test_create_email_draft_multilingual_success(
        self,
        lang: str,
        subject: str,
        body: str,
    ) -> None:
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.return_value = {
            "id": f"r-draft-{lang}-123",
            "message": {"id": f"msg-{lang}-456"},
        }

        with patch("server.get_gmail_service", return_value=mock_gmail):
            result = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject=subject,
                body=body,
            )

        assert result["status"] == "success"
        assert result["action"] == "draft_created"
        assert result["sent"] is False
        assert result["draft_id"] == f"r-draft-{lang}-123"
        assert result["message_id"] == f"msg-{lang}-456"
        assert "NOT sent" in result["message"]

        # Verify Gmail API call used drafts().create() only (never send or delete).
        create_call = mock_gmail.users.return_value.drafts.return_value.create
        create_call.assert_called_once()
        kwargs = create_call.call_args.kwargs
        assert kwargs["userId"] == "me"

        mock_gmail.users.return_value.messages.return_value.send.assert_not_called()
        mock_gmail.users.return_value.drafts.return_value.send.assert_not_called()
        mock_gmail.users.return_value.drafts.return_value.delete.assert_not_called()

        # Decode base64url MIME payload to confirm lossless UTF-8 encoding.
        raw_b64 = kwargs["body"]["message"]["raw"]
        decoded_bytes = base64.urlsafe_b64decode(raw_b64.encode("ascii"))
        parsed = message_from_bytes(decoded_bytes, policy=default_email_policy)

        assert parsed["To"] == "advisor@biu.ac.il"
        assert parsed["Subject"] == subject
        assert parsed.get_content().strip() == body.strip()

    def test_create_email_draft_handles_authentication_error(self) -> None:
        with patch(
            "server.get_gmail_service",
            side_effect=AuthenticationError("Run 'uv run python auth_setup.py' first."),
        ):
            result = server.create_email_draft(
                to="student@biu.ac.il",
                subject="Test",
                body="Body",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "authentication_error"
        assert "auth_setup.py" in result["message"]

    def test_create_email_draft_handles_http_error(self) -> None:
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.side_effect = (
            _make_http_error(403, "Insufficient Permission")
        )

        with patch("server.get_gmail_service", return_value=mock_gmail):
            result = server.create_email_draft(
                to="student@biu.ac.il",
                subject="Test",
                body="Body",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "google_api_error"
        assert result["http_status"] == 403

    def test_create_email_draft_handles_missing_draft_id(self) -> None:
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.return_value = {}

        with patch("server.get_gmail_service", return_value=mock_gmail):
            result = server.create_email_draft(
                to="student@biu.ac.il",
                subject="Test",
                body="Body",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "unexpected_api_response"

    def test_create_email_draft_prevents_duplicate_within_session(self) -> None:
        mock_gmail = MagicMock()
        mock_gmail.users.return_value.drafts.return_value.create.return_value.execute.return_value = {
            "id": "r-dup-001",
            "message": {"id": "msg-dup-001"},
        }

        with patch("server.get_gmail_service", return_value=mock_gmail):
            first = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Same Subject",
                body="Same Body",
            )
            second = server.create_email_draft(
                to="ADVISOR@biu.ac.il",
                subject="Same Subject",
                body="Same Body",
            )
            distinct = server.create_email_draft(
                to="advisor@biu.ac.il",
                subject="Different Subject",
                body="Same Body",
            )

        assert first["status"] == "success"
        assert first["draft_id"] == "r-dup-001"

        assert second["status"] == "error"
        assert second["error_type"] == "duplicate_operation"
        assert second["sent"] is False
        assert second["existing_draft_id"] == "r-dup-001"

        assert distinct["status"] == "success"
        assert mock_gmail.users.return_value.drafts.return_value.create.call_count == 2


class TestCreateCalendarEvent:
    """Mocked tests for create_calendar_event."""

    @pytest.mark.parametrize(
        ("lang", "summary", "description", "location"),
        [
            (
                "english",
                "Generative AI Study Session",
                "Review MCP architecture and OAuth scopes.",
                "Building 505, Bar-Ilan University",
            ),
            (
                "hebrew",
                "פגישת עבודה – קורס בינה מלאכותית",
                "מעבר על מסמך הדרישות והבדיקות האוטומטיות.",
                "בניין 505, אוניברסיטת בר-אילן",
            ),
            (
                "arabic",
                "اجتماع مشروع الذكاء الاصطناعي التوليدي",
                "مراجعة معمارية خادم MCP واختبارات الأمان.",
                "مبنى 505، جامعة بار إيلان",
            ),
        ],
    )
    def test_create_calendar_event_multilingual_success(
        self,
        lang: str,
        summary: str,
        description: str,
        location: str,
    ) -> None:
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.return_value = {
            "id": f"evt-{lang}-789",
            "htmlLink": f"https://calendar.google.com/event?eid=evt-{lang}-789",
        }

        with patch("server.get_calendar_service", return_value=mock_calendar):
            result = server.create_calendar_event(
                summary=summary,
                start_time="2026-12-10T14:00:00",
                end_time="2026-12-10T15:30:00",
                description=description,
                location=location,
            )

        assert result["status"] == "success"
        assert result["action"] == "calendar_event_created"
        assert result["calendar_id"] == "primary"
        assert result["timezone"] == "Asia/Jerusalem"
        assert result["notifications_sent"] is False
        assert result["event_id"] == f"evt-{lang}-789"
        assert result["start_time"] == "2026-12-10T14:00:00+02:00"
        assert result["end_time"] == "2026-12-10T15:30:00+02:00"

        insert_call = mock_calendar.events.return_value.insert
        insert_call.assert_called_once()
        kwargs = insert_call.call_args.kwargs
        assert kwargs["calendarId"] == "primary"
        assert kwargs["sendUpdates"] == "none"

        body = kwargs["body"]
        assert body["summary"] == summary
        assert body["description"] == description
        assert body["location"] == location
        assert body["start"]["timeZone"] == "Asia/Jerusalem"
        assert body["end"]["timeZone"] == "Asia/Jerusalem"
        assert "attendees" not in body

    def test_create_calendar_event_summer_dst_and_utc_conversion(self) -> None:
        """Verify Asia/Jerusalem DST (+03:00 in summer) and UTC 'Z' conversion."""
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.return_value = {
            "id": "evt-summer-001",
            "htmlLink": "https://calendar.google.com/event?eid=evt-summer-001",
        }

        with patch("server.get_calendar_service", return_value=mock_calendar):
            result = server.create_calendar_event(
                summary="Summer Seminar",
                start_time="2026-07-15T10:00:00Z",
                end_time="2026-07-15T11:00:00Z",
            )

        assert result["status"] == "success"
        # 10:00Z in July is 13:00+03:00 in Asia/Jerusalem (IDT).
        assert result["start_time"] == "2026-07-15T13:00:00+03:00"
        assert result["end_time"] == "2026-07-15T14:00:00+03:00"

        # Optional description/location should be omitted when empty.
        body = mock_calendar.events.return_value.insert.call_args.kwargs["body"]
        assert "description" not in body
        assert "location" not in body

    def test_create_calendar_event_handles_http_error(self) -> None:
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.side_effect = (
            _make_http_error(500, "Backend Error")
        )

        with patch("server.get_calendar_service", return_value=mock_calendar):
            result = server.create_calendar_event(
                summary="Test Event",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "google_api_error"
        assert result["http_status"] == 500

    def test_create_calendar_event_handles_authentication_error(self) -> None:
        with patch(
            "server.get_calendar_service",
            side_effect=AuthenticationError("Run 'uv run python auth_setup.py' first."),
        ):
            result = server.create_calendar_event(
                summary="Test Event",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "authentication_error"
        assert "auth_setup.py" in result["message"]

    def test_create_calendar_event_handles_missing_event_id(self) -> None:
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.return_value = {}

        with patch("server.get_calendar_service", return_value=mock_calendar):
            result = server.create_calendar_event(
                summary="Test Event",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "unexpected_api_response"

    def test_create_calendar_event_prevents_duplicate_within_session(self) -> None:
        mock_calendar = MagicMock()
        mock_calendar.events.return_value.insert.return_value.execute.return_value = {
            "id": "evt-dup-001",
            "htmlLink": "https://calendar.google.com/event?eid=evt-dup-001",
        }

        with patch("server.get_calendar_service", return_value=mock_calendar):
            first = server.create_calendar_event(
                summary="Project Sync",
                start_time="2026-12-10T14:00:00",
                end_time="2026-12-10T15:00:00",
            )
            second = server.create_calendar_event(
                summary="Project Sync",
                start_time="2026-12-10T14:00:00+02:00",
                end_time="2026-12-10T15:00:00+02:00",
            )
            distinct = server.create_calendar_event(
                summary="Project Sync",
                start_time="2026-12-10T15:00:00",
                end_time="2026-12-10T16:00:00",
            )

        assert first["status"] == "success"
        assert first["event_id"] == "evt-dup-001"

        assert second["status"] == "error"
        assert second["error_type"] == "duplicate_operation"
        assert second["notifications_sent"] is False
        assert second["existing_event_id"] == "evt-dup-001"

        assert distinct["status"] == "success"
        assert mock_calendar.events.return_value.insert.call_count == 2
