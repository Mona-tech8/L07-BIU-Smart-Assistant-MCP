"""BIU Smart Assistant – Local MCP Server.

Exposes EXACTLY TWO Human-in-the-Loop (HITL) tools over stdio transport:
1. create_email_draft    — creates a Gmail draft only (never sends emails).
2. create_calendar_event — creates an event in the user's primary Google Calendar
                           using Asia/Jerusalem timezone without external invites.

No tools exist for sending emails, deleting emails, or deleting calendar events.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import default as default_email_policy
from typing import Any
from zoneinfo import ZoneInfo

from googleapiclient.errors import HttpError
from mcp.server.fastmcp import FastMCP

from google_auth import AuthenticationError, get_calendar_service, get_gmail_service

# MCP stdio servers MUST log exclusively to stderr (never stdout).
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("biu_smart_assistant_mcp")

DEFAULT_TIMEZONE = "Asia/Jerusalem"
PRIMARY_CALENDAR_ID = "primary"

MAX_EMAIL_LENGTH = 254
MAX_SUBJECT_LENGTH = 255
MAX_BODY_LENGTH = 50_000
MAX_SUMMARY_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 8_000
MAX_LOCATION_LENGTH = 500

MIN_EVENT_DURATION = timedelta(minutes=1)
MAX_EVENT_DURATION = timedelta(days=30)

# Best-effort per-session duplicate suppression window (in seconds).
# Prevents accidental identical retries within a single running server process;
# does NOT guarantee global exactly-once delivery across process restarts or
# partial network failures after Google commits a request.
DUPLICATE_WINDOW_SECONDS = 300.0
_MAX_TRACKED_OPERATIONS = 256
_RECENT_OPERATIONS: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}

# Dangerous Unicode bidirectional override/embedding/isolate spoofing controls.
# Legitimate Hebrew/Arabic directional marks (U+200E LRM, U+200F RLM, U+061C ALM)
# and diacritics (niqqud, tashkeel) are intentionally preserved.
_FORBIDDEN_BIDI_OVERRIDES = frozenset(
    {
        "\u202a",  # LEFT-TO-RIGHT EMBEDDING
        "\u202b",  # RIGHT-TO-LEFT EMBEDDING
        "\u202c",  # POP DIRECTIONAL FORMATTING
        "\u202d",  # LEFT-TO-RIGHT OVERRIDE
        "\u202e",  # RIGHT-TO-LEFT OVERRIDE
        "\u2066",  # LEFT-TO-RIGHT ISOLATE
        "\u2067",  # RIGHT-TO-LEFT ISOLATE
        "\u2068",  # FIRST STRONG ISOLATE
        "\u2069",  # POP DIRECTIONAL ISOLATE
    }
)

# Strict single-recipient email pattern (rejects display names, commas, spaces, CRLF).
_EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

# Require an explicit time component (YYYY-MM-DDTHH:MM... or YYYY-MM-DD HH:MM...).
_ISO_DATETIME_WITH_TIME_REGEX = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?$"
)

mcp = FastMCP("BIU Smart Assistant")


def clear_recent_operations() -> None:
    """Clear the in-memory per-session duplicate suppression cache (for tests)."""
    _RECENT_OPERATIONS.clear()


def _prune_expired_operations(now: float) -> None:
    """Remove expired entries from the in-memory deduplication cache."""
    expired_keys = [
        key
        for key, (recorded_at, _) in _RECENT_OPERATIONS.items()
        if (now - recorded_at) >= DUPLICATE_WINDOW_SECONDS
    ]
    for key in expired_keys:
        _RECENT_OPERATIONS.pop(key, None)


def _make_operation_fingerprint(operation: str, payload: tuple[str, ...]) -> tuple[str, str]:
    """Build a deterministic SHA-256 fingerprint for an operation payload."""
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(serialized).hexdigest()
    return (operation, digest)


def _find_recent_duplicate(key: tuple[str, str]) -> dict[str, Any] | None:
    """Return metadata of a recent identical operation within the active session, if any."""
    now = time.monotonic()
    _prune_expired_operations(now)
    entry = _RECENT_OPERATIONS.get(key)
    if entry is None:
        return None
    recorded_at, metadata = entry
    if (now - recorded_at) < DUPLICATE_WINDOW_SECONDS:
        return metadata
    _RECENT_OPERATIONS.pop(key, None)
    return None


def _record_recent_operation(key: tuple[str, str], metadata: dict[str, Any]) -> None:
    """Store a successful operation fingerprint for per-session duplicate suppression."""
    now = time.monotonic()
    _prune_expired_operations(now)
    if len(_RECENT_OPERATIONS) >= _MAX_TRACKED_OPERATIONS:
        oldest_key = min(_RECENT_OPERATIONS, key=lambda k: _RECENT_OPERATIONS[k][0])
        _RECENT_OPERATIONS.pop(oldest_key, None)
    _RECENT_OPERATIONS[key] = (now, metadata)


def _reject_control_chars(value: str, field_name: str, *, allow_newlines: bool) -> None:
    """Reject unsafe control chars, ANSI escape sequences, and Bidi override controls.

    Preserves legitimate Hebrew, Arabic, and English Unicode text including
    niqqud, tashkeel, and standard LRM/RLM/ALM marks.
    """
    if "\x00" in value:
        raise ValueError(f"{field_name} must not contain null bytes.")
    if "\x1b" in value:
        raise ValueError(f"{field_name} must not contain ANSI escape sequences.")
    if not allow_newlines and ("\r" in value or "\n" in value):
        raise ValueError(
            f"{field_name} must be a single line and cannot contain newline characters."
        )

    allowed_multiline_controls = {"\n", "\r", "\t"} if allow_newlines else set()
    for ch in value:
        if ch in _FORBIDDEN_BIDI_OVERRIDES:
            raise ValueError(
                f"{field_name} must not contain misleading Unicode bidirectional override characters."
            )
        codepoint = ord(ch)
        if (codepoint < 0x20 or 0x7F <= codepoint <= 0x9F) and ch not in allowed_multiline_controls:
            raise ValueError(f"{field_name} contains disallowed control characters.")


def validate_email_address(email: str) -> str:
    """Validate a single recipient email address and prevent header/recipient injection."""
    if not isinstance(email, str):
        raise ValueError("Recipient email address ('to') must be a string.")

    _reject_control_chars(email, "Recipient email ('to')", allow_newlines=False)
    cleaned = email.strip()

    if not cleaned:
        raise ValueError("Recipient email address ('to') is required.")
    if len(cleaned) > MAX_EMAIL_LENGTH:
        raise ValueError(
            f"Recipient email address ('to') exceeds maximum length of {MAX_EMAIL_LENGTH} characters."
        )
    if "," in cleaned or ";" in cleaned or "<" in cleaned or ">" in cleaned:
        raise ValueError(
            "Recipient email ('to') must contain a single plain email address "
            "(multiple recipients and angle-bracket display names are not allowed)."
        )
    if not _EMAIL_REGEX.match(cleaned):
        raise ValueError(f"Invalid recipient email address format: '{cleaned}'.")

    local_part = cleaned.split("@", 1)[0]
    if local_part.startswith(".") or local_part.endswith(".") or ".." in local_part:
        raise ValueError(f"Invalid recipient email address format: '{cleaned}'.")

    return cleaned


def validate_text_field(
    value: str,
    field_name: str,
    *,
    required: bool,
    max_length: int,
    allow_newlines: bool,
) -> str:
    """Validate multilingual UTF-8 text fields with length and safety checks."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string.")

    _reject_control_chars(value, field_name, allow_newlines=allow_newlines)
    cleaned = value.strip()

    if required and not cleaned:
        raise ValueError(f"{field_name} is required and cannot be empty.")
    if len(cleaned) > max_length:
        raise ValueError(
            f"{field_name} exceeds maximum length of {max_length} characters."
        )

    return cleaned


def _localize_to_timezone(dt: datetime, tz: ZoneInfo, field_name: str) -> datetime:
    """Attach or convert to target timezone and reject nonexistent DST spring-gap times."""
    if dt.tzinfo is not None:
        return dt.astimezone(tz)

    localized = dt.replace(tzinfo=tz)
    # Round-trip through UTC: if the local wall-clock representation shifts,
    # the naive timestamp falls in a nonexistent DST spring-forward gap.
    round_tripped = localized.astimezone(timezone.utc).astimezone(tz)
    if round_tripped.replace(tzinfo=None) != dt:
        raise ValueError(
            f"Invalid {field_name}: '{dt.isoformat()}' is a nonexistent local time "
            f"during a daylight-saving transition in {tz.key}. "
            "Provide a valid local time or an explicit UTC offset."
        )
    return localized


def parse_and_validate_time_range(
    start_time: str,
    end_time: str,
    tz_name: str = DEFAULT_TIMEZONE,
) -> tuple[datetime, datetime]:
    """Parse ISO-8601 timestamps, normalize to Asia/Jerusalem, and validate range."""
    if not isinstance(start_time, str) or not isinstance(end_time, str):
        raise ValueError("start_time and end_time must be ISO-8601 strings.")

    _reject_control_chars(start_time, "start_time", allow_newlines=False)
    _reject_control_chars(end_time, "end_time", allow_newlines=False)

    start_raw = start_time.strip()
    end_raw = end_time.strip()

    if not start_raw or not end_raw:
        raise ValueError("Both start_time and end_time are required.")

    if not _ISO_DATETIME_WITH_TIME_REGEX.match(start_raw):
        raise ValueError(
            "Invalid start_time format. Use ISO-8601 with date and time, "
            "e.g. '2026-12-10T14:00:00' or '2026-12-10T14:00:00+02:00'."
        )
    if not _ISO_DATETIME_WITH_TIME_REGEX.match(end_raw):
        raise ValueError(
            "Invalid end_time format. Use ISO-8601 with date and time, "
            "e.g. '2026-12-10T15:00:00' or '2026-12-10T15:00:00+02:00'."
        )

    try:
        parsed_start = datetime.fromisoformat(start_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid start_time calendar value: '{start_raw}'.") from exc

    try:
        parsed_end = datetime.fromisoformat(end_raw)
    except ValueError as exc:
        raise ValueError(f"Invalid end_time calendar value: '{end_raw}'.") from exc

    tz = ZoneInfo(tz_name)
    start_dt = _localize_to_timezone(parsed_start, tz, "start_time")
    end_dt = _localize_to_timezone(parsed_end, tz, "end_time")

    if end_dt <= start_dt:
        raise ValueError(
            "Invalid calendar time range: end_time must be strictly after start_time."
        )

    duration = end_dt - start_dt
    if duration < MIN_EVENT_DURATION:
        raise ValueError(
            "Invalid calendar time range: event duration must be at least 1 minute."
        )
    if duration > MAX_EVENT_DURATION:
        raise ValueError(
            f"Invalid calendar time range: event duration cannot exceed {MAX_EVENT_DURATION.days} days."
        )

    return start_dt, end_dt


def build_mime_draft_payload(to: str, subject: str, body: str) -> dict[str, dict[str, str]]:
    """Construct a UTF-8 Gmail draft payload supporting Hebrew, Arabic, and English."""
    message = EmailMessage(policy=default_email_policy)
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body, subtype="plain", charset="utf-8")

    raw_bytes = message.as_bytes()
    raw_encoded = base64.urlsafe_b64encode(raw_bytes).decode("ascii")
    return {"message": {"raw": raw_encoded}}


def _format_http_error(exc: HttpError, action_label: str) -> dict[str, Any]:
    """Convert Google API HttpError into a safe, concise error response."""
    status_code = getattr(exc.resp, "status", None)
    reason = getattr(exc.resp, "reason", "API error")
    return {
        "status": "error",
        "error_type": "google_api_error",
        "http_status": status_code,
        "message": (
            f"Google API failed while {action_label} "
            f"(HTTP {status_code or 'unknown'}: {reason})."
        ),
    }


@mcp.tool()
def create_email_draft(to: str, subject: str, body: str) -> dict[str, Any]:
    """Create a Gmail draft WITHOUT sending it (Human-in-the-Loop).

    Supports Hebrew, Arabic, and English UTF-8 content. This tool only saves a
    draft in the user's Gmail Drafts folder and NEVER sends or deletes emails.
    Includes best-effort per-session duplicate suppression to reduce accidental
    duplicate drafts on retries.

    Args:
        to: Single valid recipient email address (e.g. 'advisor@biu.ac.il').
        subject: Single-line email subject (Hebrew, Arabic, or English supported).
        body: Plain-text email body (Hebrew, Arabic, or English supported).

    Returns:
        A structured result containing status, draft_id, message_id, and confirmation text.
    """
    try:
        clean_to = validate_email_address(to)
        clean_subject = validate_text_field(
            subject,
            "Email subject",
            required=True,
            max_length=MAX_SUBJECT_LENGTH,
            allow_newlines=False,
        )
        clean_body = validate_text_field(
            body,
            "Email body",
            required=True,
            max_length=MAX_BODY_LENGTH,
            allow_newlines=True,
        )

        op_key = _make_operation_fingerprint(
            "create_email_draft",
            (clean_to.lower(), clean_subject, clean_body),
        )
        previous = _find_recent_duplicate(op_key)
        if previous is not None:
            logger.info(
                "Suppressed duplicate Gmail draft creation (existing draft_id=%s).",
                previous["draft_id"],
            )
            return {
                "status": "error",
                "error_type": "duplicate_operation",
                "sent": False,
                "existing_draft_id": previous["draft_id"],
                "existing_message_id": previous.get("message_id"),
                "message": (
                    "Duplicate email draft prevented within the active server session "
                    f"(already created with Draft ID: {previous['draft_id']}). "
                    "No second Gmail draft was created."
                ),
            }

        draft_payload = build_mime_draft_payload(
            to=clean_to,
            subject=clean_subject,
            body=clean_body,
        )

        gmail_service = get_gmail_service()
        response = (
            gmail_service.users()
            .drafts()
            .create(userId="me", body=draft_payload)
            .execute()
        )

        draft_id = response.get("id")
        message_id = (
            response.get("message", {}).get("id")
            if isinstance(response.get("message"), dict)
            else None
        )
        if not draft_id:
            return {
                "status": "error",
                "error_type": "unexpected_api_response",
                "message": "Gmail API did not return a draft ID.",
            }

        _record_recent_operation(
            op_key,
            {"draft_id": draft_id, "message_id": message_id},
        )
        logger.info("Created Gmail draft_id=%s (not sent).", draft_id)
        return {
            "status": "success",
            "action": "draft_created",
            "sent": False,
            "draft_id": draft_id,
            "message_id": message_id,
            "to": clean_to,
            "subject": clean_subject,
            "message": (
                f"Email draft created successfully (Draft ID: {draft_id}). "
                "The email was NOT sent. Please review and send it manually in Gmail."
            ),
        }

    except ValueError as exc:
        return {
            "status": "error",
            "error_type": "validation_error",
            "message": str(exc),
        }
    except AuthenticationError as exc:
        return {
            "status": "error",
            "error_type": "authentication_error",
            "message": str(exc),
        }
    except HttpError as exc:
        logger.warning("Gmail API HttpError while creating draft.")
        return _format_http_error(exc, "creating Gmail draft")
    except Exception as exc:  # noqa: BLE001 - safe MCP tool error boundary
        logger.error("Unexpected error in create_email_draft: %s", type(exc).__name__)
        return {
            "status": "error",
            "error_type": "internal_error",
            "message": "An unexpected error occurred while creating the Gmail draft.",
        }


@mcp.tool()
def create_calendar_event(
    summary: str,
    start_time: str,
    end_time: str,
    description: str = "",
    location: str = "",
) -> dict[str, Any]:
    """Create a personal event in the user's primary Google Calendar (Asia/Jerusalem).

    Supports Hebrew, Arabic, and English UTF-8 text. Never invites external
    attendees and never sends invitation notifications (sendUpdates='none').
    Note: The user's own default personal calendar reminders in Google Calendar
    still apply according to their calendar settings. Includes best-effort
    per-session duplicate suppression to reduce accidental duplicate events.

    Args:
        summary: Short single-line title of the calendar event.
        start_time: Start date/time in ISO-8601 format (e.g. '2026-12-10T10:00:00'
            or '2026-12-10T10:00:00+02:00'). Naive timestamps are interpreted in
            Asia/Jerusalem timezone.
        end_time: End date/time in ISO-8601 format, strictly after start_time.
        description: Optional detailed notes for the event.
        location: Optional single-line location (e.g. 'Building 505, Bar-Ilan University').

    Returns:
        A structured result containing status, event_id, timezone, and confirmation text.
    """
    try:
        clean_summary = validate_text_field(
            summary,
            "Event summary",
            required=True,
            max_length=MAX_SUMMARY_LENGTH,
            allow_newlines=False,
        )
        clean_description = validate_text_field(
            description,
            "Event description",
            required=False,
            max_length=MAX_DESCRIPTION_LENGTH,
            allow_newlines=True,
        )
        clean_location = validate_text_field(
            location,
            "Event location",
            required=False,
            max_length=MAX_LOCATION_LENGTH,
            allow_newlines=False,
        )
        start_dt, end_dt = parse_and_validate_time_range(
            start_time=start_time,
            end_time=end_time,
            tz_name=DEFAULT_TIMEZONE,
        )

        op_key = _make_operation_fingerprint(
            "create_calendar_event",
            (
                clean_summary,
                start_dt.isoformat(),
                end_dt.isoformat(),
                clean_description,
                clean_location,
            ),
        )
        previous = _find_recent_duplicate(op_key)
        if previous is not None:
            logger.info(
                "Suppressed duplicate Google Calendar event creation (existing event_id=%s).",
                previous["event_id"],
            )
            return {
                "status": "error",
                "error_type": "duplicate_operation",
                "calendar_id": PRIMARY_CALENDAR_ID,
                "notifications_sent": False,
                "existing_event_id": previous["event_id"],
                "existing_html_link": previous.get("html_link", ""),
                "message": (
                    "Duplicate calendar event prevented within the active server session "
                    f"(already created with Event ID: {previous['event_id']}). "
                    "No second event was created."
                ),
            }

        # Intentionally omit 'attendees' and disable guest invite permissions
        # to prevent accidental external invitations or invitation notifications.
        event_body: dict[str, Any] = {
            "summary": clean_summary,
            "start": {
                "dateTime": start_dt.isoformat(),
                "timeZone": DEFAULT_TIMEZONE,
            },
            "end": {
                "dateTime": end_dt.isoformat(),
                "timeZone": DEFAULT_TIMEZONE,
            },
            "guestsCanInviteOthers": False,
            "guestsCanModify": False,
            "guestsCanSeeOtherGuests": False,
        }
        if clean_description:
            event_body["description"] = clean_description
        if clean_location:
            event_body["location"] = clean_location

        calendar_service = get_calendar_service()
        response = (
            calendar_service.events()
            .insert(
                calendarId=PRIMARY_CALENDAR_ID,
                body=event_body,
                sendUpdates="none",
            )
            .execute()
        )

        event_id = response.get("id")
        if not event_id:
            return {
                "status": "error",
                "error_type": "unexpected_api_response",
                "message": "Google Calendar API did not return an event ID.",
            }

        html_link = response.get("htmlLink", "")
        _record_recent_operation(
            op_key,
            {"event_id": event_id, "html_link": html_link},
        )
        logger.info("Created Google Calendar event_id=%s in primary calendar.", event_id)
        return {
            "status": "success",
            "action": "calendar_event_created",
            "calendar_id": PRIMARY_CALENDAR_ID,
            "timezone": DEFAULT_TIMEZONE,
            "notifications_sent": False,
            "event_id": event_id,
            "html_link": html_link,
            "summary": clean_summary,
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "message": (
                f"Calendar event '{clean_summary}' created in primary calendar "
                f"(Event ID: {event_id}, timezone: {DEFAULT_TIMEZONE}). "
                "No external invitations or invitation notifications were sent."
            ),
        }

    except ValueError as exc:
        return {
            "status": "error",
            "error_type": "validation_error",
            "message": str(exc),
        }
    except AuthenticationError as exc:
        return {
            "status": "error",
            "error_type": "authentication_error",
            "message": str(exc),
        }
    except HttpError as exc:
        logger.warning("Google Calendar API HttpError while creating event.")
        return _format_http_error(exc, "creating Google Calendar event")
    except Exception as exc:  # noqa: BLE001 - safe MCP tool error boundary
        logger.error("Unexpected error in create_calendar_event: %s", type(exc).__name__)
        return {
            "status": "error",
            "error_type": "internal_error",
            "message": "An unexpected error occurred while creating the Google Calendar event.",
        }


def main() -> None:
    """Run the BIU Smart Assistant MCP server over stdio transport."""
    logger.info("Starting BIU Smart Assistant MCP server (stdio transport).")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
