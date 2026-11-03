import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine
from expense_tracker.main import app

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE = "expense_tracker_test"
MIGRATION_DATABASE = "expense_tracker_migration_test"


def alembic_config() -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    return config


def _connect(settings: Settings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        dbname=settings.postgres_db,
        autocommit=True,
    )


def ensure_database(settings: Settings, name: str) -> None:
    with _connect(settings) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
        ).fetchone()
        if exists is None:
            connection.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
            )


def drop_database(settings: Settings, name: str) -> None:
    with _connect(settings) as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name))
        )


def truncate_expenses(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE expenses, group_participants, groups RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture(scope="session")
def database_ready() -> Iterator[Settings]:
    admin = Settings()
    ensure_database(admin, TEST_DATABASE)
    keys = {
        "POSTGRES_HOST": admin.postgres_host,
        "POSTGRES_PORT": str(admin.postgres_port),
        "POSTGRES_USER": admin.postgres_user,
        "POSTGRES_PASSWORD": admin.postgres_password.get_secret_value(),
        "POSTGRES_DB": TEST_DATABASE,
    }
    previous = {key: os.environ.get(key) for key in keys}
    os.environ.update(keys)
    try:
        command.upgrade(alembic_config(), "head")
        yield admin
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@pytest.fixture(scope="session")
def engine(database_ready: Settings) -> Iterator[Engine]:
    del database_ready
    database = create_database_engine(Settings())
    try:
        yield database
    finally:
        database.dispose()


@pytest.fixture
def clean_database(engine: Engine) -> Iterator[None]:
    truncate_expenses(engine)
    yield
    truncate_expenses(engine)


@pytest.fixture
def db_session(clean_database: None, engine: Engine) -> Iterator[Session]:
    del clean_database
    session = Session(engine)
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(clean_database: None) -> Iterator[TestClient]:
    del clean_database
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def migration_engine(database_ready: Settings) -> Iterator[Engine]:
    drop_database(database_ready, MIGRATION_DATABASE)
    ensure_database(database_ready, MIGRATION_DATABASE)
    previous = os.environ["POSTGRES_DB"]
    os.environ["POSTGRES_DB"] = MIGRATION_DATABASE
    database = create_database_engine(Settings())
    try:
        yield database
    finally:
        database.dispose()
        os.environ["POSTGRES_DB"] = previous
        drop_database(database_ready, MIGRATION_DATABASE)
