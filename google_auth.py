"""Google OAuth 2.0 credential management for BIU Smart Assistant – MCP.

Security design:
- Requests strictly minimal OAuth 2.0 scopes:
  - https://www.googleapis.com/auth/gmail.compose
  - https://www.googleapis.com/auth/calendar.events.owned
- Distinguishes requested scopes from verified granted scopes stored in token.json
  and fails closed when granted scope metadata is missing, empty, or insufficient.
- Keeps credentials.json and token.json outside the project repository in a
  configurable private directory (default: ~/my_private).
- Loads optional project-root .env variables via python-dotenv (override=False)
  so OS / MCP host environment variables always take precedence.
- Saves token.json atomically (temp file + fsync + os.replace) with POSIX 0600
  permissions on Linux/macOS. On Windows, relies on user-profile NTFS directory
  ACLs rather than POSIX chmod.
- Never logs, prints, or returns raw credential or token contents.
- Never triggers an interactive browser flow inside the stdio MCP server;
  authorization must be performed explicitly via auth_setup.py.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.auth.exceptions import GoogleAuthError, RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

# Minimal required Google OAuth 2.0 scopes.
# Note: Google does not provide a draft-only Gmail scope or insert-only primary
# Calendar scope. Our MCP server enforces stricter application-layer guardrails
# by exposing ONLY create_email_draft (never send/delete) and
# create_calendar_event (primary calendar only, sendUpdates="none", no attendees).
SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events.owned",
)

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_DOTENV_PATH = PROJECT_ROOT / ".env"

ENV_PRIVATE_DIR = "BIU_MCP_PRIVATE_DIR"
ENV_CREDENTIALS_PATH = "BIU_MCP_CREDENTIALS_PATH"
ENV_TOKEN_PATH = "BIU_MCP_TOKEN_PATH"

DEFAULT_PRIVATE_DIR_NAME = "my_private"
DEFAULT_CREDENTIALS_FILENAME = "credentials.json"
DEFAULT_TOKEN_FILENAME = "token.json"


class AuthenticationError(RuntimeError):
    """Raised when Google OAuth credentials are missing, invalid, or expired."""


@dataclass(frozen=True)
class OAuthPaths:
    """Resolved filesystem paths for OAuth credentials and token files."""

    private_dir: Path
    credentials_path: Path
    token_path: Path


def load_project_env(dotenv_path: str | Path | None = None) -> bool:
    """Load optional .env configuration without overriding existing OS env vars."""
    candidate = Path(dotenv_path).expanduser() if dotenv_path is not None else DEFAULT_DOTENV_PATH
    if not candidate.is_file():
        return False
    return bool(load_dotenv(dotenv_path=candidate, override=False))


def get_oauth_paths(
    *,
    private_dir: str | Path | None = None,
    credentials_path: str | Path | None = None,
    token_path: str | Path | None = None,
    use_dotenv: bool = True,
    dotenv_path: str | Path | None = None,
) -> OAuthPaths:
    """Resolve configurable OAuth paths without hardcoding machine-specific users.

    Resolution priority:
    1. Explicit function arguments (e.g., from CLI flags or tests)
    2. Process / MCP host environment variables:
       - BIU_MCP_CREDENTIALS_PATH
       - BIU_MCP_TOKEN_PATH
       - BIU_MCP_PRIVATE_DIR
    3. Optional project-root .env file (loaded with override=False)
    4. Default private directory: <USER_HOME>/my_private
    """
    if use_dotenv:
        load_project_env(dotenv_path=dotenv_path)

    env_private_dir = os.environ.get(ENV_PRIVATE_DIR)
    if private_dir is not None:
        resolved_private_dir = Path(private_dir).expanduser()
    elif env_private_dir:
        resolved_private_dir = Path(env_private_dir).expanduser()
    else:
        resolved_private_dir = Path.home() / DEFAULT_PRIVATE_DIR_NAME

    env_creds = os.environ.get(ENV_CREDENTIALS_PATH)
    if credentials_path is not None:
        resolved_creds = Path(credentials_path).expanduser()
    elif env_creds:
        resolved_creds = Path(env_creds).expanduser()
    else:
        resolved_creds = resolved_private_dir / DEFAULT_CREDENTIALS_FILENAME

    env_token = os.environ.get(ENV_TOKEN_PATH)
    if token_path is not None:
        resolved_token = Path(token_path).expanduser()
    elif env_token:
        resolved_token = Path(env_token).expanduser()
    else:
        resolved_token = resolved_private_dir / DEFAULT_TOKEN_FILENAME

    return OAuthPaths(
        private_dir=resolved_private_dir.resolve(),
        credentials_path=resolved_creds.resolve(),
        token_path=resolved_token.resolve(),
    )


def save_token(creds: Credentials, token_path: Path) -> None:
    """Persist OAuth token JSON atomically outside the repository.

    Writes to a sibling temporary file, flushes and fsyncs, applies POSIX 0600
    permissions where supported, and atomically replaces token_path via
    os.replace(). On Windows, file confidentiality relies on user-profile NTFS
    directory ACLs because POSIX chmod mode bits are not enforced by NTFS.
    """
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_json = creds.to_json()

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(token_path.parent),
            prefix=".token.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(token_json)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())

        if os.name == "posix":
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                logger.debug("Could not apply 0600 permissions to temporary token file.")

        os.replace(tmp_path, token_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                logger.debug("Could not remove temporary token file after write failure.")
        raise


def load_credentials(
    *,
    token_path: str | Path | None = None,
    scopes: Sequence[str] = SCOPES,
) -> Credentials:
    """Load, verify granted scopes, and silently refresh OAuth credentials.

    Important security behavior:
    - Loads token.json WITHOUT passing requested scopes into
      Credentials.from_authorized_user_file() so google-auth preserves the
      actual granted scopes recorded in token.json rather than masking missing
      scope metadata with requested scopes.
    - Fails closed if granted scopes are missing, empty, or do not satisfy all
      requested scopes.
    - Never launches an interactive browser OAuth flow inside the stdio server.
    """
    paths = get_oauth_paths(token_path=token_path)
    resolved_token_path = paths.token_path

    if not resolved_token_path.is_file():
        raise AuthenticationError(
            "Google OAuth token file was not found. "
            "Run 'uv run python auth_setup.py' manually to authorize the application."
        )

    try:
        # Omit the scopes argument intentionally so creds.scopes reflects the
        # verified granted scopes persisted in token.json, not requested scopes.
        creds = Credentials.from_authorized_user_file(str(resolved_token_path))
    except (ValueError, OSError, GoogleAuthError) as exc:
        raise AuthenticationError(
            "Stored OAuth token file could not be loaded or is malformed. "
            "Re-run 'uv run python auth_setup.py' to regenerate it."
        ) from exc

    granted_scopes = creds.scopes
    if not granted_scopes:
        raise AuthenticationError(
            "Stored OAuth token is missing verified granted scope metadata. "
            "Re-run 'uv run python auth_setup.py' to authorize the required minimal scopes."
        )

    if not creds.has_scopes(scopes):
        raise AuthenticationError(
            "Stored OAuth token granted scopes do not cover the required minimal scopes. "
            "Re-run 'uv run python auth_setup.py' to authorize the required scopes."
        )

    if creds.expired:
        if not creds.refresh_token:
            raise AuthenticationError(
                "Google OAuth token has expired and has no refresh token. "
                "Re-run 'uv run python auth_setup.py' to re-authorize."
            )
        try:
            creds.refresh(Request())
            save_token(creds, resolved_token_path)
            logger.info("Refreshed expired Google OAuth access token.")
        except (RefreshError, GoogleAuthError, OSError) as exc:
            raise AuthenticationError(
                "Failed to refresh expired Google OAuth token. "
                "Re-run 'uv run python auth_setup.py' to re-authorize."
            ) from exc

    if not creds.valid:
        raise AuthenticationError(
            "Google OAuth credentials are not valid. "
            "Re-run 'uv run python auth_setup.py' to authorize the application."
        )

    return creds


def get_gmail_service(token_path: str | Path | None = None) -> Any:
    """Return an authenticated Google Gmail API v1 service client."""
    creds = load_credentials(token_path=token_path)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def get_calendar_service(token_path: str | Path | None = None) -> Any:
    """Return an authenticated Google Calendar API v3 service client."""
    creds = load_credentials(token_path=token_path)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)
