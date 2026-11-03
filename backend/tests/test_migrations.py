from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    return config


def test_upgrade_preserves_household_and_downgrade_restores_it(
    migration_engine: Engine,
) -> None:
    household_id = uuid4()
    config = alembic_config()
    command.upgrade(config, "c47dca04048e")
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO households (id, name) VALUES (:id, :name)"),
            {"id": household_id, "name": "Stare gospodarstwo"},
        )
    command.upgrade(config, "head")
    with migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO group_participants (id, group_id, display_name) "
                "VALUES (:id, :group_id, 'Ja')"
            ),
            {"id": uuid4(), "group_id": household_id},
        )
    command.downgrade(config, "c47dca04048e")
    with migration_engine.connect() as connection:
        name = connection.execute(
            text("SELECT name FROM households WHERE id = :id"),
            {"id": household_id},
        ).scalar_one()
        assert name == "Stare gospodarstwo"
        assert (
            connection.execute(
                text("SELECT to_regclass('public.expenses')")
            ).scalar_one()
            is None
        )
        assert (
            connection.execute(
                text("SELECT to_regclass('public.group_participants')")
            ).scalar_one()
            is None
        )
    command.upgrade(config, "head")
    with migration_engine.connect() as connection:
        row = connection.execute(
            text("SELECT name, kind, currency FROM groups WHERE id = :id"),
            {"id": household_id},
        ).one()
        assert tuple(row) == ("Stare gospodarstwo", "home", "PLN")
        categories = connection.execute(
            text("SELECT count(*) FROM categories")
        ).scalar_one()
        assert categories == 5
    command.downgrade(config, "base")
    command.upgrade(config, "head")
