"""Shared pytest fixtures for test isolation."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import server


@pytest.fixture(autouse=True)
def _reset_session_dedup_cache() -> Iterator[None]:
    """Ensure per-session duplicate suppression does not leak across tests."""
    server.clear_recent_operations()
    yield
    server.clear_recent_operations()
