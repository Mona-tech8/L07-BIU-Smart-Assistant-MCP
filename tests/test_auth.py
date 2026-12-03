"""Tests for configurable OAuth paths, .env loading, token lifecycle, and auth_setup."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from google.auth.exceptions import RefreshError

import auth_setup
import google_auth


class TestOAuthPathConfiguration:
    """Verify OAuth paths are configurable and reproducible across machines."""

    def test_default_paths_use_user_home_my_private(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        monkeypatch.delenv(google_auth.ENV_PRIVATE_DIR, raising=False)
        monkeypatch.delenv(google_auth.ENV_CREDENTIALS_PATH, raising=False)
        monkeypatch.delenv(google_auth.ENV_TOKEN_PATH, raising=False)
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))

        paths = google_auth.get_oauth_paths(use_dotenv=False)
        expected_dir = (tmp_path / "my_private").resolve()

        assert paths.private_dir == expected_dir
        assert paths.credentials_path == expected_dir / "credentials.json"
        assert paths.token_path == expected_dir / "token.json"

    def test_environment_variable_overrides(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        custom_dir = tmp_path / "custom_private"
        custom_token = tmp_path / "other" / "my_token.json"

        monkeypatch.setenv(google_auth.ENV_PRIVATE_DIR, str(custom_dir))
        monkeypatch.delenv(google_auth.ENV_CREDENTIALS_PATH, raising=False)
        monkeypatch.setenv(google_auth.ENV_TOKEN_PATH, str(custom_token))

        paths = google_auth.get_oauth_paths(use_dotenv=False)
        assert paths.private_dir == custom_dir.resolve()
        assert paths.credentials_path == (custom_dir / "credentials.json").resolve()
        assert paths.token_path == custom_token.resolve()

    def test_dotenv_file_loads_custom_paths_when_env_unset(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        monkeypatch.delenv(google_auth.ENV_PRIVATE_DIR, raising=False)
        monkeypatch.delenv(google_auth.ENV_CREDENTIALS_PATH, raising=False)
        monkeypatch.delenv(google_auth.ENV_TOKEN_PATH, raising=False)

        dotenv_dir = tmp_path / "from_dotenv"
        dotenv_file = tmp_path / ".env"
        dotenv_file.write_text(
            f"{google_auth.ENV_PRIVATE_DIR}={dotenv_dir}\n",
            encoding="utf-8",
        )

        paths = google_auth.get_oauth_paths(use_dotenv=True, dotenv_path=dotenv_file)
        assert paths.private_dir == dotenv_dir.resolve()
        assert paths.credentials_path == (dotenv_dir / "credentials.json").resolve()
        assert paths.token_path == (dotenv_dir / "token.json").resolve()

    def test_os_environment_takes_precedence_over_dotenv(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        os_dir = tmp_path / "from_os_env"
        dotenv_dir = tmp_path / "from_dotenv"
        dotenv_file = tmp_path / ".env"
        dotenv_file.write_text(
            f"{google_auth.ENV_PRIVATE_DIR}={dotenv_dir}\n",
            encoding="utf-8",
        )

        monkeypatch.setenv(google_auth.ENV_PRIVATE_DIR, str(os_dir))
        monkeypatch.delenv(google_auth.ENV_CREDENTIALS_PATH, raising=False)
        monkeypatch.delenv(google_auth.ENV_TOKEN_PATH, raising=False)

        paths = google_auth.get_oauth_paths(use_dotenv=True, dotenv_path=dotenv_file)
        assert paths.private_dir == os_dir.resolve()


class TestCredentialLoading:
    """Verify fail-closed scope verification, atomic writes, and silent refresh."""

    def test_missing_token_raises_actionable_authentication_error(
        self,
        tmp_path: Path,
    ) -> None:
        missing_token = tmp_path / "token.json"
        with pytest.raises(google_auth.AuthenticationError, match="auth_setup.py"):
            google_auth.load_credentials(token_path=missing_token)

    def test_malformed_token_raises_authentication_error(self, tmp_path: Path) -> None:
        bad_token = tmp_path / "token.json"
        bad_token.write_text("{not valid json", encoding="utf-8")

        with pytest.raises(google_auth.AuthenticationError, match="malformed"):
            google_auth.load_credentials(token_path=bad_token)

    @pytest.mark.parametrize("stored_scopes", [None, []])
    def test_missing_or_empty_granted_scopes_rejected_fail_closed(
        self,
        tmp_path: Path,
        stored_scopes: list[str] | None,
    ) -> None:
        """Verify real google-auth loading fails closed when token.json lacks granted scopes."""
        token_file = tmp_path / "token.json"
        payload: dict[str, object] = {
            "token": "fake-access-token",
            "refresh_token": "fake-refresh-token",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "fake-client-id",
            "client_secret": "fake-client-secret",
        }
        if stored_scopes is not None:
            payload["scopes"] = stored_scopes
        token_file.write_text(json.dumps(payload), encoding="utf-8")

        with pytest.raises(google_auth.AuthenticationError, match="missing verified granted scope"):
            google_auth.load_credentials(token_path=token_file)

    def test_insufficient_scopes_rejected(self, tmp_path: Path) -> None:
        token_file = tmp_path / "token.json"
        token_file.write_text("{}", encoding="utf-8")

        fake_creds = MagicMock()
        fake_creds.scopes = ["https://www.googleapis.com/auth/gmail.compose"]
        fake_creds.has_scopes.return_value = False

        with patch(
            "google_auth.Credentials.from_authorized_user_file",
            return_value=fake_creds,
        ):
            with pytest.raises(google_auth.AuthenticationError, match="granted scopes"):
                google_auth.load_credentials(token_path=token_file)

    def test_expired_token_refreshes_silently_and_persists_atomically(
        self,
        tmp_path: Path,
    ) -> None:
        token_file = tmp_path / "token.json"
        token_file.write_text('{"old": true}', encoding="utf-8")

        fake_creds = MagicMock()
        fake_creds.scopes = list(google_auth.SCOPES)
        fake_creds.has_scopes.return_value = True
        fake_creds.expired = True
        fake_creds.refresh_token = "mock-refresh-token"
        fake_creds.valid = True
        fake_creds.to_json.return_value = '{"refreshed": true}'

        with patch(
            "google_auth.Credentials.from_authorized_user_file",
            return_value=fake_creds,
        ):
            loaded = google_auth.load_credentials(token_path=token_file)

        assert loaded is fake_creds
        fake_creds.refresh.assert_called_once()
        assert token_file.read_text(encoding="utf-8") == '{"refreshed": true}'
        # Ensure atomic write left no stray temp files behind.
        assert list(tmp_path.glob(".token.*.tmp")) == []

    def test_refresh_error_raises_safe_authentication_error(self, tmp_path: Path) -> None:
        token_file = tmp_path / "token.json"
        token_file.write_text("{}", encoding="utf-8")

        fake_creds = MagicMock()
        fake_creds.scopes = list(google_auth.SCOPES)
        fake_creds.has_scopes.return_value = True
        fake_creds.expired = True
        fake_creds.refresh_token = "mock-refresh-token"
        fake_creds.refresh.side_effect = RefreshError("invalid_grant: token expired or revoked")

        with patch(
            "google_auth.Credentials.from_authorized_user_file",
            return_value=fake_creds,
        ):
            with pytest.raises(google_auth.AuthenticationError, match="Failed to refresh"):
                google_auth.load_credentials(token_path=token_file)

    def test_expired_token_without_refresh_token_raises_error(self, tmp_path: Path) -> None:
        token_file = tmp_path / "token.json"
        token_file.write_text("{}", encoding="utf-8")

        fake_creds = MagicMock()
        fake_creds.scopes = list(google_auth.SCOPES)
        fake_creds.has_scopes.return_value = True
        fake_creds.expired = True
        fake_creds.refresh_token = None

        with patch(
            "google_auth.Credentials.from_authorized_user_file",
            return_value=fake_creds,
        ):
            with pytest.raises(google_auth.AuthenticationError, match="no refresh token"):
                google_auth.load_credentials(token_path=token_file)


class TestAuthSetupScript:
    """Verify standalone manual auth_setup.py behavior with mocked OAuth flow."""

    def test_auth_setup_missing_credentials_raises_file_not_found(
        self,
        tmp_path: Path,
    ) -> None:
        with pytest.raises(FileNotFoundError, match="credentials.json"):
            auth_setup.run_auth_setup(private_dir=tmp_path)

    def test_auth_setup_saves_token_without_printing_secrets(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        creds_file = tmp_path / "credentials.json"
        creds_file.write_text('{"installed": {"client_secret": "DO_NOT_PRINT"}}', encoding="utf-8")

        mock_creds = MagicMock()
        mock_creds.scopes = list(google_auth.SCOPES)
        mock_creds.has_scopes.return_value = True
        mock_creds.to_json.return_value = '{"token": "SECRET_ACCESS_TOKEN_123"}'

        mock_flow = MagicMock()
        mock_flow.run_local_server.return_value = mock_creds

        with patch(
            "auth_setup.InstalledAppFlow.from_client_secrets_file",
            return_value=mock_flow,
        ) as mock_from_file:
            output_path = auth_setup.run_auth_setup(private_dir=tmp_path, port=0)

        mock_from_file.assert_called_once_with(
            str(creds_file.resolve()),
            list(google_auth.SCOPES),
        )
        mock_flow.run_local_server.assert_called_once_with(
            port=0,
            access_type="offline",
            prompt="consent",
        )
        assert output_path == (tmp_path / "token.json").resolve()
        assert output_path.read_text(encoding="utf-8") == '{"token": "SECRET_ACCESS_TOKEN_123"}'
        assert list(tmp_path.glob(".token.*.tmp")) == []

        captured = capsys.readouterr()
        assert "DO_NOT_PRINT" not in captured.out
        assert "SECRET_ACCESS_TOKEN_123" not in captured.out
        assert "DO_NOT_PRINT" not in captured.err
        assert "SECRET_ACCESS_TOKEN_123" not in captured.err

    def test_auth_setup_rejects_partial_consent_scopes(self, tmp_path: Path) -> None:
        creds_file = tmp_path / "credentials.json"
        creds_file.write_text("{}", encoding="utf-8")

        mock_creds = MagicMock()
        mock_creds.scopes = ["https://www.googleapis.com/auth/gmail.compose"]
        mock_creds.has_scopes.return_value = False

        mock_flow = MagicMock()
        mock_flow.run_local_server.return_value = mock_creds

        with patch(
            "auth_setup.InstalledAppFlow.from_client_secrets_file",
            return_value=mock_flow,
        ):
            with pytest.raises(google_auth.AuthenticationError, match="required minimal scopes"):
                auth_setup.run_auth_setup(private_dir=tmp_path, port=0)

        assert not (tmp_path / "token.json").exists()

    def test_auth_setup_main_cli_exit_codes(self, tmp_path: Path) -> None:
        # Missing credentials -> exit code 1
        assert auth_setup.main(["--private-dir", str(tmp_path)]) == 1

        # Successful run -> exit code 0
        with patch("auth_setup.run_auth_setup", return_value=tmp_path / "token.json"):
            assert auth_setup.main(["--private-dir", str(tmp_path)]) == 0

        # KeyboardInterrupt -> exit code 130
        with patch("auth_setup.run_auth_setup", side_effect=KeyboardInterrupt):
            assert auth_setup.main(["--private-dir", str(tmp_path)]) == 130
