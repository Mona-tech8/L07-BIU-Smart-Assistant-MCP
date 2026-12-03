"""Manual Google OAuth 2.0 authorization setup for BIU Smart Assistant – MCP.

Run this script manually from the terminal to authorize the application in your
browser and save token.json in your private directory (outside this repository):

    uv run python auth_setup.py

Custom paths can be supplied via environment variables:
    BIU_MCP_PRIVATE_DIR, BIU_MCP_CREDENTIALS_PATH, BIU_MCP_TOKEN_PATH
or via CLI flags (--private-dir, --credentials, --token).

Security note:
This script NEVER prints, logs, or copies the contents of credentials.json
or token.json.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

from google_auth import AuthenticationError, SCOPES, get_oauth_paths, save_token


def build_arg_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for manual OAuth setup."""
    parser = argparse.ArgumentParser(
        description=(
            "Authorize BIU Smart Assistant – MCP with Google OAuth 2.0 and "
            "generate token.json in your private directory."
        )
    )
    parser.add_argument(
        "--private-dir",
        type=Path,
        default=None,
        help="Private directory containing credentials.json (default: ~/my_private).",
    )
    parser.add_argument(
        "--credentials",
        type=Path,
        default=None,
        help="Explicit path to Google OAuth client credentials.json.",
    )
    parser.add_argument(
        "--token",
        type=Path,
        default=None,
        help="Explicit output path for token.json (default: same private directory).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Localhost callback port for OAuth redirect (default: 0 = random free port).",
    )
    return parser


def run_auth_setup(
    *,
    private_dir: Path | None = None,
    credentials_path: Path | None = None,
    token_path: Path | None = None,
    port: int = 0,
) -> Path:
    """Execute the interactive OAuth 2.0 consent flow and save token.json."""
    paths = get_oauth_paths(
        private_dir=private_dir,
        credentials_path=credentials_path,
        token_path=token_path,
    )

    if not paths.credentials_path.is_file():
        raise FileNotFoundError(
            f"Google OAuth credentials file not found at: {paths.credentials_path}\n"
            "Place your OAuth Desktop client JSON there or configure "
            "BIU_MCP_CREDENTIALS_PATH / BIU_MCP_PRIVATE_DIR."
        )

    print("BIU Smart Assistant – MCP: Google OAuth 2.0 Setup")
    print("-" * 52)
    print(f"Credentials file : {paths.credentials_path}")
    print(f"Token output     : {paths.token_path}")
    print("Requested scopes :")
    for scope in SCOPES:
        print(f"  - {scope}")
    print("\nOpening browser for Google OAuth consent...")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(paths.credentials_path),
        list(SCOPES),
    )
    creds = flow.run_local_server(
        port=port,
        access_type="offline",
        prompt="consent",
    )

    if not creds.scopes or not creds.has_scopes(SCOPES):
        raise AuthenticationError(
            "Google OAuth authorization did not grant all required minimal scopes. "
            "Please approve both Gmail compose and Calendar owned-events permissions."
        )

    save_token(creds, paths.token_path)

    print("\nAuthorization succeeded!")
    print(f"Token saved to: {paths.token_path}")
    print(
        "Security reminder: Keep credentials.json and token.json outside this "
        "repository and never share or commit them."
    )
    return paths.token_path


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        run_auth_setup(
            private_dir=args.private_dir,
            credentials_path=args.credentials,
            token_path=args.token,
            port=args.port,
        )
        return 0
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAuthorization cancelled by user.", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - safe CLI error boundary
        print(
            f"OAuth authorization failed ({type(exc).__name__}). "
            "Check your Google Cloud OAuth client configuration and test-user settings.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
