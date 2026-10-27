from importlib import import_module
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

main = import_module("expense_tracker.main")


@pytest.fixture
def database_engine(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    settings = object()
    engine = MagicMock(spec=Engine)
    engine.connect.return_value.__enter__.return_value.execute.return_value.scalar_one.return_value = 1
    monkeypatch.setattr(main, "Settings", lambda: settings)

    def create_engine(received_settings):
        assert received_settings is settings
        return engine

    monkeypatch.setattr(main, "create_database_engine", create_engine)
    return engine


def test_health_returns_ok_and_releases_database(database_engine: MagicMock) -> None:
    app = main.app

    with TestClient(app) as client:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert app.state.db_engine is database_engine
        connection = database_engine.connect.return_value.__enter__.return_value
        connection.execute.assert_called_once()
        assert str(connection.execute.call_args.args[0]) == "SELECT 1"
        connection.execute.return_value.scalar_one.assert_called_once_with()
        database_engine.connect.return_value.__exit__.assert_called_once()
        database_engine.dispose.assert_not_called()

    database_engine.dispose.assert_called_once_with()


@pytest.mark.parametrize("failure_stage", ["connect", "execute", "result"])
def test_database_failure_prevents_startup_and_releases_connections(
    database_engine: MagicMock, failure_stage: str
) -> None:
    error = RuntimeError("Database unavailable")
    connection = database_engine.connect.return_value.__enter__.return_value
    if failure_stage == "connect":
        database_engine.connect.side_effect = error
    elif failure_stage == "execute":
        connection.execute.side_effect = error
    else:
        connection.execute.return_value.scalar_one.side_effect = error

    app = FastAPI(lifespan=main.lifespan)
    with pytest.raises(RuntimeError, match="Database unavailable"), TestClient(app):
        pytest.fail("Application must not start without a working database")

    assert not hasattr(app.state, "db_engine")
    database_engine.dispose.assert_called_once_with()
