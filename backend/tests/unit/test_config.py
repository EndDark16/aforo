from __future__ import annotations

import pytest

from app.core.config import Settings


def make_settings() -> Settings:
    return Settings(
        env="test",
        database_url="postgresql://u:p@localhost/db",
        jwt_secret="j" * 48,
        jobs_secret="k" * 32,
    )


def test_commit_comes_from_render(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc1234")
    assert make_settings().git_commit == "abc1234"


def test_commit_defaults_to_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    assert make_settings().git_commit == "dev"
