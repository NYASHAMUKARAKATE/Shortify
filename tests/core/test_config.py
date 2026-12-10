from pathlib import Path

import pytest
from pydantic import ValidationError

from shortify.core.config import Settings


def test_settings_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    cfg = Settings()
    assert cfg.environment == "development"
    assert cfg.project_name == "Shortify"


def test_settings_loaded_from_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PROJECT_NAME", "ShortifyProd")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "7200")
    cfg = Settings()
    assert cfg.project_name == "ShortifyProd"
    assert cfg.cache_ttl_seconds == 7200


def test_production_rejects_default_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings()


def test_production_accepts_custom_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "a-strong-random-production-secret")
    cfg = Settings()
    assert cfg.environment == "production"
    assert cfg.secret_key == "a-strong-random-production-secret"
