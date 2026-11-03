from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from expense_tracker.services import seed_default_group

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


def test_upgrade_keeps_household_identity_and_bootstrap_adds_ja(
    migration_engine: Engine,
) -> None:
    household_id = uuid4()
    created_at = datetime(2020, 1, 15, 8, 30, tzinfo=UTC)
    config = alembic_config()
    command.upgrade(config, "c47dca04048e")
    with migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO households (id, name, created_at) "
                "VALUES (:id, :name, :created_at)"
            ),
            {
                "id": household_id,
                "name": "Gospodarstwo Żółte",
                "created_at": created_at,
            },
        )
    command.upgrade(config, "head")

    with migration_engine.connect() as connection:
        row = connection.execute(
            text("SELECT name, kind, currency, created_at FROM groups WHERE id = :id"),
            {"id": household_id},
        ).one()
        assert row.name == "Gospodarstwo Żółte"
        assert row.kind == "home"
        assert row.currency == "PLN"
        assert row.created_at == created_at

    with Session(migration_engine) as session:
        assert seed_default_group(session) is True
        session.commit()
    with migration_engine.connect() as connection:
        names = (
            connection.execute(
                text(
                    "SELECT display_name FROM group_participants ORDER BY display_name"
                )
            )
            .scalars()
            .all()
        )
        assert names == ["Ja"]
        category_id = connection.execute(
            text("SELECT id FROM categories WHERE name = 'Zakupy spożywcze'")
        ).scalar_one()
    payer_id = uuid4()
    expense_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO group_participants (id, group_id, display_name) "
                "VALUES (:id, :group_id, 'Ja')"
            ),
            {"id": payer_id, "group_id": household_id},
        )
        connection.execute(
            text(
                "INSERT INTO expenses ("
                "id, group_id, payer_participant_id, category_id, title, "
                "purchase_date, total_minor"
                ") VALUES ("
                ":id, :group_id, :payer_id, :category_id, 'Stary chleb', "
                ":day, 450)"
            ),
            {
                "id": expense_id,
                "group_id": household_id,
                "payer_id": payer_id,
                "category_id": category_id,
                "day": created_at.date(),
            },
        )

    command.downgrade(config, "c47dca04048e")
    with migration_engine.connect() as connection:
        name = connection.execute(
            text("SELECT name FROM households WHERE id = :id"),
            {"id": household_id},
        ).scalar_one()
        assert name == "Gospodarstwo Żółte"
        assert (
            connection.execute(
                text("SELECT to_regclass('public.expenses')")
            ).scalar_one()
            is None
        )
    command.upgrade(config, "head")
    with migration_engine.connect() as connection:
        kept = connection.execute(
            text("SELECT name, kind FROM groups WHERE id = :id"),
            {"id": household_id},
        ).one()
        assert tuple(kept) == ("Gospodarstwo Żółte", "home")
        assert (
            connection.execute(text("SELECT count(*) FROM expenses")).scalar_one() == 0
        )
        assert (
            connection.execute(
                text("SELECT count(*) FROM group_participants")
            ).scalar_one()
            == 0
        )
        assert (
            connection.execute(text("SELECT count(*) FROM categories")).scalar_one()
            == 5
        )
