from sqlalchemy import URL, Engine, create_engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import DeclarativeBase

from expense_tracker.config import Settings


class Base(DeclarativeBase):
    pass


def database_url(settings: Settings, *, unpooled: bool) -> URL:
    connection_string = settings.database_url
    if unpooled and settings.database_url_unpooled is not None:
        connection_string = settings.database_url_unpooled

    if connection_string is not None:
        try:
            url = make_url(connection_string.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("Nieprawidłowy adres połączenia PostgreSQL.") from None
        if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError("Adres połączenia musi wskazywać bazę PostgreSQL.")
        if url.host and url.host.endswith(".neon.tech"):
            url = url.update_query_dict({"sslmode": "verify-full"})
        return url.set(drivername="postgresql+psycopg")

    assert settings.postgres_password is not None
    return URL.create(
        "postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


def create_database_engine(settings: Settings, *, unpooled: bool = False) -> Engine:
    return create_engine(
        database_url(settings, unpooled=unpooled),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
