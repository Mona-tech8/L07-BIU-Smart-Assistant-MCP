"""Input validation and calendar time-range safety tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest

import server


class TestEmailValidation:
    """Validation tests for create_email_draft inputs."""

    @pytest.mark.parametrize(
        "bad_email",
        [
            "",
            "   ",
            "plainaddress",
            "@biu.ac.il",
            "user@",
            "user@localhost",
            "user..name@biu.ac.il",
            ".user@biu.ac.il",
            "user.@biu.ac.il",
            "a@biu.ac.il, b@biu.ac.il",
            "a@biu.ac.il; b@biu.ac.il",
            "Alice <alice@biu.ac.il>",
            "user@biu.ac.il\r\nBcc: evil@example.com",
            "user@biu.ac.il\nCc: evil@example.com",
            "a" * 250 + "@biu.ac.il",
        ],
    )
    def test_rejects_invalid_recipient_email(self, bad_email: str) -> None:
        with patch("server.get_gmail_service") as mock_service:
            result = server.create_email_draft(
                to=bad_email,
                subject="Valid Subject",
                body="Valid Body",
            )

        assert result["status"] == "error"
        assert result["error_type"] == "validation_error"
        mock_service.assert_not_called()

    def test_rejects_empty_subject_and_body(self) -> None:
        with patch("server.get_gmail_service") as mock_service:
            res_subject = server.create_email_draft(
                to="student@biu.ac.il",
                subject="   ",
                body="Hello",
            )
            res_body = server.create_email_draft(
                to="student@biu.ac.il",
                subject="Hello",
                body="   \n  ",
            )

        assert res_subject["status"] == "error"
        assert res_subject["error_type"] == "validation_error"
        assert res_body["status"] == "error"
        assert res_body["error_type"] == "validation_error"
        mock_service.assert_not_called()

    def test_rejects_oversized_subject_and_body(self) -> None:
        with patch("server.get_gmail_service") as mock_service:
            res_subject = server.create_email_draft(
                to="student@biu.ac.il",
                subject="A" * (server.MAX_SUBJECT_LENGTH + 1),
                body="Valid body",
            )
            res_body = server.create_email_draft(
                to="student@biu.ac.il",
                subject="Valid subject",
                body="B" * (server.MAX_BODY_LENGTH + 1),
            )

        assert res_subject["status"] == "error"
        assert res_subject["error_type"] == "validation_error"
        assert res_body["status"] == "error"
        assert res_body["error_type"] == "validation_error"
        mock_service.assert_not_called()


class TestCalendarValidation:
    """Validation tests for create_calendar_event inputs and time ranges."""

    @pytest.mark.parametrize(
        ("start_time", "end_time", "expected_snippet"),
        [
            # Equal start and end
            ("2026-12-10T14:00:00", "2026-12-10T14:00:00", "strictly after"),
            # End before start
            ("2026-12-10T15:00:00", "2026-12-10T14:00:00", "strictly after"),
            # Cross-timezone reversed range (12:00+03:00 == 09:00Z > 10:30+02:00 == 08:30Z)
            ("2026-12-10T12:00:00+03:00", "2026-12-10T10:30:00+02:00", "strictly after"),
            # Duration shorter than 1 minute
            ("2026-12-10T14:00:00", "2026-12-10T14:00:30", "at least 1 minute"),
            # Duration longer than 30 days
            ("2026-12-10T14:00:00", "2027-02-15T14:00:00", "cannot exceed 30 days"),
            # Date-only (missing time component)
            ("2026-12-10", "2026-12-11", "ISO-8601"),
            # Non-existent calendar date
            ("2026-02-30T10:00:00", "2026-02-30T11:00:00", "Invalid start_time"),
            # Non-ISO natural language
            ("tomorrow 10am", "tomorrow 11am", "ISO-8601"),
            # Empty values
            ("", "2026-12-10T11:00:00", "required"),
        ],
    )
    def test_rejects_invalid_time_ranges(
        self,
        start_time: str,
        end_time: str,
        expected_snippet: str,
    ) -> None:
        with patch("server.get_calendar_service") as mock_service:
            result = server.create_calendar_event(
                summary="Project Review",
                start_time=start_time,
                end_time=end_time,
            )

        assert result["status"] == "error"
        assert result["error_type"] == "validation_error"
        assert expected_snippet in result["message"]
        mock_service.assert_not_called()

    def test_rejects_empty_summary_and_oversized_fields(self) -> None:
        with patch("server.get_calendar_service") as mock_service:
            res_empty = server.create_calendar_event(
                summary="   ",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )
            res_long_summary = server.create_calendar_event(
                summary="S" * (server.MAX_SUMMARY_LENGTH + 1),
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
            )
            res_long_desc = server.create_calendar_event(
                summary="Valid",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
                description="D" * (server.MAX_DESCRIPTION_LENGTH + 1),
            )
            res_long_loc = server.create_calendar_event(
                summary="Valid",
                start_time="2026-12-10T10:00:00",
                end_time="2026-12-10T11:00:00",
                location="L" * (server.MAX_LOCATION_LENGTH + 1),
            )

        for res in (res_empty, res_long_summary, res_long_desc, res_long_loc):
            assert res["status"] == "error"
            assert res["error_type"] == "validation_error"

        mock_service.assert_not_called()

    @pytest.mark.parametrize(
        ("start_time", "end_time"),
        [
            # 2026-03-27 02:00 -> 03:00 is the Israel spring-forward DST gap.
            ("2026-03-27T02:30:00", "2026-03-27T03:30:00"),
            ("2026-03-27T01:30:00", "2026-03-27T02:30:00"),
        ],
    )
    def test_rejects_nonexistent_dst_spring_forward_local_times(
        self,
        start_time: str,
        end_time: str,
    ) -> None:
        with patch("server.get_calendar_service") as mock_service:
            result = server.create_calendar_event(
                summary="DST Gap Test",
                start_time=start_time,
                end_time=end_time,
            )

        assert result["status"] == "error"
        assert result["error_type"] == "validation_error"
        assert "nonexistent local time" in result["message"]
        mock_service.assert_not_called()
