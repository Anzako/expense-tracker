import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from expense_tracker.config import Settings
from expense_tracker.database import database_url


@pytest.fixture(autouse=True)
def isolate_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.lower().startswith("postgres_") or name.lower() in {
            "database_url",
            "database_url_unpooled",
            "auth_allowed_origins",
        }:
            monkeypatch.delenv(name)


def test_password_is_required() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert "Ustaw DATABASE_URL lub POSTGRES_PASSWORD." in str(exc_info.value)


def test_neon_urls_select_runtime_and_migration_connections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test:p%40ss@ep-test-pooler.neon.tech/app?sslmode=require",
    )
    monkeypatch.setenv(
        "DATABASE_URL_UNPOOLED",
        "postgresql://test:p%40ss@ep-test.neon.tech/app?channel_binding=require",
    )
    settings = Settings(_env_file=None)

    runtime_url = database_url(settings, unpooled=False)
    migration_url = database_url(settings, unpooled=True)
    assert runtime_url.host == "ep-test-pooler.neon.tech"
    assert migration_url.host == "ep-test.neon.tech"
    assert runtime_url.password == "p@ss"
    assert runtime_url.drivername == migration_url.drivername == "postgresql+psycopg"
    assert runtime_url.query == {"sslmode": "verify-full"}
    assert migration_url.query == {
        "sslmode": "verify-full",
        "channel_binding": "require",
    }


def test_render_origin_is_allowed_only_through_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")
    defaults = Settings(_env_file=None)
    assert all("onrender.com" not in origin for origin in defaults.auth_allowed_origins)

    monkeypatch.setenv(
        "AUTH_ALLOWED_ORIGINS",
        '["https://app.example.onrender.com"]',
    )
    settings = Settings(_env_file=None)

    assert settings.auth_allowed_origins == ["https://app.example.onrender.com"]


def test_invalid_connection_string_error_hides_secret() -> None:
    settings = Settings(_env_file=None, database_url="invalid-url-with-secret")

    with pytest.raises(ValueError, match="Nieprawidłowy adres") as exc_info:
        database_url(settings, unpooled=False)

    assert "invalid-url-with-secret" not in str(exc_info.value)


def test_empty_password_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, postgres_password="")

    assert any(
        error["loc"] == ("postgres_password",) for error in exc_info.value.errors()
    )


@pytest.mark.parametrize("port", [0, -1, 65536, "invalid"])
def test_invalid_port_is_rejected(port: int | str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, postgres_password="test-password", postgres_port=port)

    assert any(error["loc"] == ("postgres_port",) for error in exc_info.value.errors())


@pytest.mark.parametrize("port", [1, 5432, 65535])
def test_valid_port_is_accepted(port: int) -> None:
    settings = Settings(
        _env_file=None, postgres_password="test-password", postgres_port=port
    )

    assert settings.postgres_port == port


def test_settings_are_loaded_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_HOST", "database.example")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "test_db")
    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-password")

    settings = Settings(_env_file=None)

    assert settings.postgres_host == "database.example"
    assert settings.postgres_port == 5433
    assert settings.postgres_db == "test_db"
    assert settings.postgres_user == "test_user"
    assert settings.postgres_password.get_secret_value() == "test-password"
    assert "test-password" not in repr(settings)
    local_url = database_url(settings, unpooled=True)
    assert (local_url.host, local_url.port, local_url.database) == (
        "database.example",
        5433,
        "test_db",
    )


def test_environment_overrides_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "POSTGRES_PASSWORD=file-password\nPOSTGRES_PORT=5433\n", encoding="utf-8"
    )
    monkeypatch.setenv("POSTGRES_PORT", "5434")

    settings = Settings(_env_file=env_file)

    assert settings.postgres_port == 5434
    assert settings.postgres_password.get_secret_value() == "file-password"


def test_validation_message_hides_input() -> None:
    sensitive_value = "sensitive-invalid-port"

    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            postgres_password="test-password",
            postgres_port=sensitive_value,
        )

    assert sensitive_value not in str(exc_info.value)
