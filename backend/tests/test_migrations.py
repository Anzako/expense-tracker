from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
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
            text(
                "SELECT name, kind, currency, receipt_item_categories_enabled "
                "FROM groups WHERE id = :id"
            ),
            {"id": household_id},
        ).one()
        assert tuple(row) == ("Stare gospodarstwo", "home", "PLN", True)
        categories = connection.execute(
            text("SELECT count(*) FROM categories")
        ).scalar_one()
        assert categories == 6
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
    expense_id = uuid4()
    with migration_engine.connect() as connection:
        payer_id = connection.execute(
            text(
                "SELECT id FROM group_participants "
                "WHERE group_id = :group_id AND display_name = 'Ja'"
            ),
            {"group_id": household_id},
        ).scalar_one()
    with migration_engine.begin() as connection:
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
            == 6
        )


def test_name_key_migration_keeps_colliding_people_and_their_expenses(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "f3a8c1d4e6b2")
    home_id = uuid4()
    trip_id = uuid4()
    first_id = uuid4()
    second_id = uuid4()
    trip_payer_id = uuid4()
    expense_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO groups (id, name) VALUES (:home, 'Dom'), (:trip, 'Wyjazd')"
            ),
            {"home": home_id, "trip": trip_id},
        )
        connection.execute(
            text(
                "INSERT INTO group_participants "
                "(id, group_id, display_name, created_at) VALUES "
                "(:first, :home, 'Hania', '2024-01-01T00:00:00Z'), "
                "(:second, :home, ' hania ', '2024-06-01T00:00:00Z'), "
                "(:trip_payer, :trip, 'Hania', '2024-01-01T00:00:00Z')"
            ),
            {
                "first": first_id,
                "second": second_id,
                "trip_payer": trip_payer_id,
                "home": home_id,
                "trip": trip_id,
            },
        )
        category_id = connection.execute(
            text("SELECT id FROM categories WHERE name = 'Pozostałe'")
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO expenses ("
                "id, group_id, payer_participant_id, category_id, title, "
                "purchase_date, total_minor"
                ") VALUES ("
                ":id, :group_id, :payer_id, :category_id, 'Bilet', "
                "'2024-06-02', 2500)"
            ),
            {
                "id": expense_id,
                "group_id": home_id,
                "payer_id": second_id,
                "category_id": category_id,
            },
        )

    command.upgrade(config, "head")
    with migration_engine.connect() as connection:
        rows = (
            connection.execute(
                text(
                    "SELECT id, display_name, name_key, retired_at IS NULL AS active "
                    "FROM group_participants WHERE group_id = :group_id "
                    "ORDER BY created_at, id"
                ),
                {"group_id": home_id},
            )
            .mappings()
            .all()
        )
        assert [row["id"] for row in rows] == [first_id, second_id]
        assert rows[0]["display_name"] == "Hania"
        assert rows[0]["name_key"] == "hania"
        assert rows[0]["active"] is True
        assert rows[1]["display_name"] == " hania  (2)"
        assert rows[1]["active"] is True
        assert rows[1]["name_key"] == "hania (2)"
        trip_key = connection.execute(
            text("SELECT name_key FROM group_participants WHERE id = :id"),
            {"id": trip_payer_id},
        ).scalar_one()
        assert trip_key == "hania"
        payer_name = connection.execute(
            text(
                "SELECT p.display_name FROM expenses AS e "
                "JOIN group_participants AS p ON p.id = e.payer_participant_id "
                "WHERE e.id = :id"
            ),
            {"id": expense_id},
        ).scalar_one()
        assert payer_name == " hania  (2)"
        indexdef = connection.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE indexname = 'uq_group_participants_active_name'"
            )
        ).scalar_one()
        assert "UNIQUE" in indexdef
        assert "retired_at IS NULL" in indexdef

    with pytest.raises(IntegrityError), migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO group_participants "
                "(id, group_id, display_name, name_key) "
                "VALUES (:id, :group_id, 'Hania', 'hania')"
            ),
            {"id": uuid4(), "group_id": home_id},
        )

    command.downgrade(config, "f3a8c1d4e6b2")
    with migration_engine.connect() as connection:
        kept = (
            connection.execute(
                text(
                    "SELECT display_name FROM group_participants "
                    "WHERE group_id = :group_id ORDER BY created_at, id"
                ),
                {"group_id": home_id},
            )
            .scalars()
            .all()
        )
        assert kept == ["Hania", " hania  (2)"]
        assert (
            connection.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'group_participants' AND column_name = 'name_key'"
                )
            ).first()
            is None
        )


def test_budget_migration_keeps_groups_and_widens_kind(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "a91c4e7b2d58")
    group_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name, kind) VALUES (:id, 'Dom', 'home')"),
            {"id": group_id},
        )
    with pytest.raises(IntegrityError), migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name, kind) VALUES (:id, 'Ja', 'personal')"),
            {"id": uuid4()},
        )
    command.upgrade(config, "head")
    with migration_engine.begin() as connection:
        row = connection.execute(
            text("SELECT name, kind, monthly_budget_minor FROM groups WHERE id = :id"),
            {"id": group_id},
        ).one()
        assert tuple(row) == ("Dom", "home", None)
        connection.execute(
            text(
                "UPDATE groups SET kind = 'personal', monthly_budget_minor = 1500 "
                "WHERE id = :id"
            ),
            {"id": group_id},
        )
    with pytest.raises(IntegrityError), migration_engine.begin() as connection:
        connection.execute(
            text("UPDATE groups SET monthly_budget_minor = 0 WHERE id = :id"),
            {"id": group_id},
        )
    command.downgrade(config, "a91c4e7b2d58")
    with migration_engine.connect() as connection:
        row = connection.execute(
            text("SELECT kind FROM groups WHERE id = :id"),
            {"id": group_id},
        ).one()
        assert row.kind == "other"
        assert (
            connection.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'groups' "
                    "AND column_name = 'monthly_budget_minor'"
                )
            ).first()
            is None
        )
    with pytest.raises(IntegrityError), migration_engine.begin() as connection:
        connection.execute(
            text("UPDATE groups SET kind = 'personal' WHERE id = :id"),
            {"id": group_id},
        )


def test_equal_split_backfills_existing_expense(migration_engine: Engine) -> None:
    config = alembic_config()
    command.upgrade(config, "c1d8e4a7b903")
    group_id, payer_id, expense_id = uuid4(), uuid4(), uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, 'Dom')"), {"id": group_id}
        )
        connection.execute(
            text("""
                INSERT INTO group_participants (id, group_id, display_name, name_key)
                VALUES (:payer, :group, 'Ja', 'ja'), (:other, :group, 'Ala', 'ala')
            """),
            {"payer": payer_id, "group": group_id, "other": uuid4()},
        )
        connection.execute(
            text("""
                INSERT INTO expenses (id, group_id, payer_participant_id, category_id,
                                      title, purchase_date, total_minor)
                SELECT :id, :group, :payer, id, 'Zakupy', CURRENT_DATE, 101
                FROM categories WHERE name = 'Pozostałe'
            """),
            {"id": expense_id, "group": group_id, "payer": payer_id},
        )
    command.upgrade(config, "head")
    with migration_engine.connect() as connection:
        row = connection.execute(
            text("""
                SELECT e.split_mode, p.participant_id, p.allocation_order, s.amount_minor
                FROM expenses e
                JOIN expense_participants p ON p.expense_id = e.id
                JOIN equal_shares s USING (expense_id, participant_id)
                WHERE e.id = :id
            """),
            {"id": expense_id},
        ).one()
        assert tuple(row) == ("equal", payer_id, 0, 101)
    command.downgrade(config, "c1d8e4a7b903")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT total_minor FROM expenses WHERE id = :id"),
                {"id": expense_id},
            ).scalar_one()
            == 101
        )


def test_item_assignment_migration_keeps_equal_split_and_is_reversible(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "15ab3ed915d0")
    group_id, payer_id, expense_id = uuid4(), uuid4(), uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, 'Dom')"),
            {"id": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO group_participants (id, group_id, display_name, name_key)
                VALUES (:payer, :group, 'Ja', 'ja')
            """),
            {"payer": payer_id, "group": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO expenses (
                    id, group_id, payer_participant_id, category_id,
                    title, purchase_date, total_minor
                )
                SELECT :id, :group, :payer, id, 'Zakupy', CURRENT_DATE, 100
                FROM categories WHERE name = 'Pozostałe'
            """),
            {"id": expense_id, "group": group_id, "payer": payer_id},
        )
        connection.execute(
            text("""
                INSERT INTO expense_participants (
                    expense_id, participant_id, group_id, allocation_order, name_snapshot
                )
                VALUES (:expense, :payer, :group, 0, 'Ja')
            """),
            {"expense": expense_id, "payer": payer_id, "group": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO equal_shares (expense_id, participant_id, amount_minor)
                VALUES (:expense, :payer, 100)
            """),
            {"expense": expense_id, "payer": payer_id},
        )
    command.upgrade(config, "head")
    with migration_engine.connect() as connection:
        mode = connection.execute(
            text("SELECT split_mode FROM expenses WHERE id = :id"),
            {"id": expense_id},
        ).scalar_one()
        assert mode == "equal"
        assert (
            connection.execute(
                text("SELECT count(*) FROM receipt_item_assignments")
            ).scalar_one()
            == 0
        )
        check = connection.execute(
            text("""
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'ck_expenses_split_mode'
            """)
        ).scalar_one()
        assert "items" in check
    with migration_engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO receipts (expense_id, group_id, mime_type, content)
                VALUES (:expense, :group, 'image/png', decode('01', 'hex'))
            """),
            {"expense": expense_id, "group": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO receipt_items (
                    expense_id, position, name, amount_minor, category_id
                )
                SELECT :expense, 0, 'Chleb', 100, id
                FROM categories WHERE name = 'Pozostałe'
            """),
            {"expense": expense_id},
        )
        connection.execute(
            text("""
                INSERT INTO receipt_item_assignments (
                    expense_id, position, participant_id
                )
                VALUES (:expense, 0, :payer)
            """),
            {"expense": expense_id, "payer": payer_id},
        )
    with pytest.raises(Exception, match="item splits"):
        command.downgrade(config, "15ab3ed915d0")
    with migration_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM receipt_item_assignments WHERE expense_id = :id"),
            {"id": expense_id},
        )
        connection.execute(
            text("UPDATE expenses SET split_mode = 'items' WHERE id = :id"),
            {"id": expense_id},
        )
    with pytest.raises(Exception, match="item splits"):
        command.downgrade(config, "15ab3ed915d0")
    with migration_engine.begin() as connection:
        connection.execute(
            text("UPDATE expenses SET split_mode = 'equal' WHERE id = :id"),
            {"id": expense_id},
        )
    command.downgrade(config, "15ab3ed915d0")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT to_regclass('public.receipt_item_assignments')")
            ).scalar_one()
            is None
        )
        assert (
            connection.execute(
                text("SELECT split_mode, total_minor FROM expenses WHERE id = :id"),
                {"id": expense_id},
            ).one()
        ) == ("equal", 100)
        check = connection.execute(
            text("""
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'ck_expenses_split_mode'
            """)
        ).scalar_one()
        assert "items" not in check


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (1, 1)).save(output, format="PNG")
    return output.getvalue()


def test_item_split_migration_keeps_receipt_items_and_blocks_on_assignment_rows(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "15ab3ed915d0")
    group_id, payer_id, other_id, expense_id = uuid4(), uuid4(), uuid4(), uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO groups (id, name, kind, currency) VALUES (:id, 'Dom', 'home', 'PLN')"
            ),
            {"id": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO group_participants (id, group_id, display_name, name_key)
                VALUES (:payer, :group, 'Ja', 'ja'), (:other, :group, 'Ala', 'ala')
            """),
            {"payer": payer_id, "group": group_id, "other": other_id},
        )
        connection.execute(
            text("""
                INSERT INTO expenses (
                    id, group_id, payer_participant_id, category_id,
                    title, purchase_date, total_minor, status
                )
                SELECT :id, :group, :payer, id, 'Zakupy sprzed migracji', CURRENT_DATE, 300,
                       'confirmed'
                FROM categories WHERE name = 'Pozostałe'
            """),
            {"id": expense_id, "group": group_id, "payer": payer_id},
        )
        connection.execute(
            text("""
                INSERT INTO expense_participants (
                    expense_id, participant_id, group_id, allocation_order, name_snapshot
                )
                VALUES
                    (:expense, :payer, :group, 0, 'Ja'),
                    (:expense, :other, :group, 1, 'Ala')
            """),
            {
                "expense": expense_id,
                "payer": payer_id,
                "other": other_id,
                "group": group_id,
            },
        )
        connection.execute(
            text("""
                INSERT INTO equal_shares (expense_id, participant_id, amount_minor)
                VALUES (:expense, :payer, 150), (:expense, :other, 150)
            """),
            {"expense": expense_id, "payer": payer_id, "other": other_id},
        )
        food = connection.execute(
            text("SELECT id FROM categories WHERE name = 'Zakupy spożywcze'")
        ).scalar_one()
        connection.execute(
            text("""
                INSERT INTO receipts (expense_id, group_id, mime_type, content)
                VALUES (:expense, :group, 'image/png', :content)
            """),
            {"expense": expense_id, "group": group_id, "content": _png_bytes()},
        )
        connection.execute(
            text("""
                INSERT INTO receipt_items
                    (expense_id, position, name, amount_minor, category_id)
                VALUES
                    (:expense, 0, 'Chleb', 100, :food),
                    (:expense, 1, 'Mleko', 200, :food)
            """),
            {"expense": expense_id, "food": food},
        )

    def snapshot() -> tuple[object, ...]:
        with migration_engine.connect() as connection:
            expense = connection.execute(
                text("""
                    SELECT split_mode, total_minor, title,
                           (SELECT count(*) FROM receipt_items WHERE expense_id = :id),
                           (SELECT coalesce(sum(amount_minor), 0)
                            FROM equal_shares WHERE expense_id = :id)
                    FROM expenses WHERE id = :id
                """),
                {"id": expense_id},
            ).one()
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            mode, total, title, items, share_sum = expense
            return (mode, int(total), title, int(items), int(share_sum), revision)

    command.upgrade(config, "head")
    assert snapshot() == (
        "equal",
        300,
        "Zakupy sprzed migracji",
        2,
        300,
        "e6a1c9d84f20",
    )
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM receipt_item_assignments")
            ).scalar_one()
            == 0
        )
    command.downgrade(config, "15ab3ed915d0")
    assert snapshot() == (
        "equal",
        300,
        "Zakupy sprzed migracji",
        2,
        300,
        "15ab3ed915d0",
    )
    command.upgrade(config, "head")
    assert snapshot()[:5] == ("equal", 300, "Zakupy sprzed migracji", 2, 300)
    with migration_engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO receipt_item_assignments
                    (expense_id, position, participant_id)
                VALUES (:expense, 0, :payer)
            """),
            {"expense": expense_id, "payer": payer_id},
        )
    with pytest.raises(Exception, match="item splits"):
        command.downgrade(config, "15ab3ed915d0")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            == "e6a1c9d84f20"
        )
        assert (
            connection.execute(
                text("SELECT count(*) FROM receipt_item_assignments")
            ).scalar_one()
            == 1
        )
        assert snapshot()[:5] == ("equal", 300, "Zakupy sprzed migracji", 2, 300)
    with migration_engine.begin() as connection:
        connection.execute(text("DELETE FROM receipt_item_assignments"))
    command.downgrade(config, "15ab3ed915d0")
    command.upgrade(config, "head")
    assert snapshot() == (
        "equal",
        300,
        "Zakupy sprzed migracji",
        2,
        300,
        "e6a1c9d84f20",
    )


def test_settlement_migration_keeps_existing_group_and_blocks_on_rows(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "9f2c6b18e4a7")
    group_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, 'Dom przed spłatami')"),
            {"id": group_id},
        )
    command.upgrade(config, "d4b7e2a91c58")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            == "d4b7e2a91c58"
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed spłatami"
        )
        assert (
            connection.execute(text("SELECT count(*) FROM settlements")).scalar_one()
            == 0
        )
        amount_check = connection.execute(
            text("""
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'ck_settlements_amount_positive'
            """)
        ).scalar_one()
        assert "amount_minor > 0" in amount_check

    payer_id, receiver_id = uuid4(), uuid4()
    payer_participant, receiver_participant = uuid4(), uuid4()
    settlement_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO users (id, email, display_name, password_hash)
                VALUES
                    (:payer, 'payer@example.org', 'Ala', 'hash'),
                    (:receiver, 'receiver@example.org', 'Bartek', 'hash')
            """),
            {"payer": payer_id, "receiver": receiver_id},
        )
        connection.execute(
            text("""
                INSERT INTO group_participants
                    (id, group_id, display_name, name_key)
                VALUES
                    (:payer, :group, 'Ala', 'ala'),
                    (:receiver, :group, 'Bartek', 'bartek')
            """),
            {
                "payer": payer_participant,
                "receiver": receiver_participant,
                "group": group_id,
            },
        )
        connection.execute(
            text("""
                INSERT INTO group_memberships
                    (id, group_id, user_id, participant_id)
                VALUES
                    (:payer_member, :group, :payer, :payer_participant),
                    (:receiver_member, :group, :receiver, :receiver_participant)
            """),
            {
                "payer_member": uuid4(),
                "receiver_member": uuid4(),
                "group": group_id,
                "payer": payer_id,
                "receiver": receiver_id,
                "payer_participant": payer_participant,
                "receiver_participant": receiver_participant,
            },
        )

    def insert_settlement(**extra: object) -> None:
        payload = {
            "id": settlement_id,
            "group": group_id,
            "payer": payer_id,
            "receiver": receiver_id,
            "amount": 50,
            "note": None,
            "canceled_at": None,
            "canceled_by": None,
        }
        payload.update(extra)
        with migration_engine.begin() as connection:
            connection.execute(
                text("""
                    INSERT INTO settlements (
                        id, group_id, payer_user_id, receiver_user_id,
                        amount_minor, settled_on, note, created_by_user_id,
                        canceled_at, canceled_by_user_id
                    ) VALUES (
                        :id, :group, :payer, :receiver, :amount, DATE '2026-11-01',
                        :note, :payer, :canceled_at, :canceled_by
                    )
                """),
                payload,
            )

    with pytest.raises(IntegrityError):
        insert_settlement(amount=0)
    with pytest.raises(IntegrityError):
        insert_settlement(receiver=payer_id)
    with pytest.raises(IntegrityError):
        insert_settlement(canceled_at=datetime.now(UTC), canceled_by=None)
    insert_settlement(amount=250, note="zwrot za chleb")
    with migration_engine.connect() as connection:
        stored = connection.execute(
            text("""
                SELECT amount_minor, note, group_id
                FROM settlements WHERE id = :id
            """),
            {"id": settlement_id},
        ).one()
        assert tuple(stored) == (250, "zwrot za chleb", group_id)
    with pytest.raises(Exception, match="settlements are stored"):
        command.downgrade(config, "9f2c6b18e4a7")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
            == "d4b7e2a91c58"
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed spłatami"
        )
    with migration_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM settlements WHERE id = :id"), {"id": settlement_id}
        )
    command.downgrade(config, "9f2c6b18e4a7")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT to_regclass('public.settlements')")
            ).scalar_one()
            is None
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed spłatami"
        )
    command.upgrade(config, "d4b7e2a91c58")
    with migration_engine.connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM settlements")).scalar_one()
            == 0
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed spłatami"
        )


HEAD_REVISION = "e6a1c9d84f20"


def _revision(engine: Engine) -> str:
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()


def test_balance_entry_migration_maps_accounts_and_refuses_unmappable_rows(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "d4b7e2a91c58")
    group_id = uuid4()
    payer_id, receiver_id = uuid4(), uuid4()
    payer_participant, receiver_participant = uuid4(), uuid4()
    settlement_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, 'Dom przed długami')"),
            {"id": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO users (id, email, display_name, password_hash)
                VALUES
                    (:payer, 'payer-debt@example.org', 'Ala', 'hash'),
                    (:receiver, 'receiver-debt@example.org', 'Bartek', 'hash')
            """),
            {"payer": payer_id, "receiver": receiver_id},
        )
        connection.execute(
            text("""
                INSERT INTO group_participants
                    (id, group_id, display_name, name_key)
                VALUES
                    (:payer, :group, 'Ala', 'ala'),
                    (:receiver, :group, 'Bartek', 'bartek')
            """),
            {
                "payer": payer_participant,
                "receiver": receiver_participant,
                "group": group_id,
            },
        )
        connection.execute(
            text("""
                INSERT INTO group_memberships
                    (id, group_id, user_id, participant_id)
                VALUES
                    (:payer_member, :group, :payer, :payer_participant),
                    (:receiver_member, :group, :receiver, :receiver_participant)
            """),
            {
                "payer_member": uuid4(),
                "receiver_member": uuid4(),
                "group": group_id,
                "payer": payer_id,
                "receiver": receiver_id,
                "payer_participant": payer_participant,
                "receiver_participant": receiver_participant,
            },
        )
        connection.execute(
            text("""
                INSERT INTO settlements (
                    id, group_id, payer_user_id, receiver_user_id,
                    amount_minor, settled_on, note, created_by_user_id
                ) VALUES (
                    :id, :group, :payer, :receiver, 250, DATE '2026-11-01',
                    'zwrot za chleb', :payer
                )
            """),
            {
                "id": settlement_id,
                "group": group_id,
                "payer": payer_id,
                "receiver": receiver_id,
            },
        )

    command.upgrade(config, "head")
    assert _revision(migration_engine) == HEAD_REVISION
    with migration_engine.connect() as connection:
        stored = connection.execute(
            text("""
                SELECT kind, from_participant_id, to_participant_id,
                       amount_minor, note, settled_on, created_by_user_id, group_id
                FROM balance_entries WHERE id = :id
            """),
            {"id": settlement_id},
        ).one()
        assert tuple(stored) == (
            "settlement",
            payer_participant,
            receiver_participant,
            250,
            "zwrot za chleb",
            date(2026, 11, 1),
            payer_id,
            group_id,
        )
        assert (
            connection.execute(
                text("SELECT to_regclass('public.settlements')")
            ).scalar_one()
            is None
        )
        kind_check = connection.execute(
            text("""
                SELECT pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'ck_balance_entries_kind'
            """)
        ).scalar_one()
        assert "debt" in kind_check and "settlement" in kind_check
        constraint_names = set(
            connection.execute(
                text("""
                    SELECT conname FROM pg_constraint
                    WHERE conrelid = 'public.balance_entries'::regclass
                """)
            ).scalars()
        )
        # PostgreSQL 18 also stores NOT NULL as constraints. Those extra
        # names are not part of this migration, so the check requires the
        # named objects and allows the engine's own not-null entries.
        assert {
            "pk_balance_entries",
            "ck_balance_entries_amount_positive",
            "ck_balance_entries_kind",
            "ck_balance_entries_distinct_parties",
            "ck_balance_entries_note",
            "ck_balance_entries_cancel_state",
            "fk_balance_entries_group",
            "fk_balance_entries_from_participant",
            "fk_balance_entries_to_participant",
            "fk_balance_entries_creator",
            "fk_balance_entries_canceler",
        } <= constraint_names
        index_names = set(
            connection.execute(
                text("""
                    SELECT indexname FROM pg_indexes
                    WHERE schemaname = 'public' AND tablename = 'balance_entries'
                """)
            ).scalars()
        )
        assert index_names == {
            "pk_balance_entries",
            "ix_balance_entries_group_created",
            "ix_balance_entries_from_participant",
            "ix_balance_entries_to_participant",
        }

    command.downgrade(config, "d4b7e2a91c58")
    with migration_engine.connect() as connection:
        restored = connection.execute(
            text("""
                SELECT payer_user_id, receiver_user_id, amount_minor, note
                FROM settlements WHERE id = :id
            """),
            {"id": settlement_id},
        ).one()
        assert tuple(restored) == (payer_id, receiver_id, 250, "zwrot za chleb")
        assert (
            connection.execute(
                text("SELECT to_regclass('public.balance_entries')")
            ).scalar_one()
            is None
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed długami"
        )

    command.upgrade(config, "head")
    debt_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO balance_entries (
                    id, group_id, kind, from_participant_id, to_participant_id,
                    amount_minor, settled_on, created_by_user_id
                ) VALUES (
                    :id, :group, 'debt', :payer_participant, :receiver_participant,
                    40, DATE '2026-11-02', :payer
                )
            """),
            {
                "id": debt_id,
                "group": group_id,
                "payer_participant": payer_participant,
                "receiver_participant": receiver_participant,
                "payer": payer_id,
            },
        )
    with pytest.raises(Exception, match="debts or have a party without an account"):
        command.downgrade(config, "d4b7e2a91c58")
    assert _revision(migration_engine) == HEAD_REVISION
    with migration_engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT kind FROM balance_entries WHERE id = :id"),
                {"id": debt_id},
            ).scalar_one()
            == "debt"
        )
        assert (
            connection.execute(
                text("SELECT amount_minor FROM balance_entries WHERE id = :id"),
                {"id": settlement_id},
            ).scalar_one()
            == 250
        )
    with migration_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM balance_entries WHERE id = :id"), {"id": debt_id}
        )

    guest_id = uuid4()
    guest_entry = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO group_participants
                    (id, group_id, display_name, name_key)
                VALUES (:id, :group, 'Gabi', 'gabi')
            """),
            {"id": guest_id, "group": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO balance_entries (
                    id, group_id, kind, from_participant_id, to_participant_id,
                    amount_minor, settled_on, created_by_user_id
                ) VALUES (
                    :id, :group, 'settlement', :payer_participant, :guest,
                    15, DATE '2026-11-03', :payer
                )
            """),
            {
                "id": guest_entry,
                "group": group_id,
                "payer_participant": payer_participant,
                "guest": guest_id,
                "payer": payer_id,
            },
        )
    with pytest.raises(Exception, match="party without an account"):
        command.downgrade(config, "d4b7e2a91c58")
    assert _revision(migration_engine) == HEAD_REVISION
    with migration_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM balance_entries WHERE id = :id"), {"id": guest_entry}
        )
    command.downgrade(config, "d4b7e2a91c58")
    with migration_engine.connect() as connection:
        restored = connection.execute(
            text("""
                SELECT payer_user_id, receiver_user_id, amount_minor
                FROM settlements WHERE id = :id
            """),
            {"id": settlement_id},
        ).one()
        assert tuple(restored) == (payer_id, receiver_id, 250)
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom przed długami"
        )


def test_balance_entry_migration_rolls_back_when_account_has_no_participant(
    migration_engine: Engine,
) -> None:
    config = alembic_config()
    command.upgrade(config, "d4b7e2a91c58")
    group_id = uuid4()
    payer_id, receiver_id = uuid4(), uuid4()
    settlement_id = uuid4()
    with migration_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO groups (id, name) VALUES (:id, 'Dom bez mapowania')"),
            {"id": group_id},
        )
        connection.execute(
            text("""
                INSERT INTO users (id, email, display_name, password_hash)
                VALUES
                    (:payer, 'orphan-payer@example.org', 'Ala', 'hash'),
                    (:receiver, 'orphan-receiver@example.org', 'Bartek', 'hash')
            """),
            {"payer": payer_id, "receiver": receiver_id},
        )
        connection.execute(
            text("ALTER TABLE settlements DROP CONSTRAINT fk_settlements_payer_member")
        )
        connection.execute(
            text(
                "ALTER TABLE settlements DROP CONSTRAINT fk_settlements_receiver_member"
            )
        )
        connection.execute(
            text("""
                INSERT INTO settlements (
                    id, group_id, payer_user_id, receiver_user_id,
                    amount_minor, settled_on, created_by_user_id
                ) VALUES (
                    :id, :group, :payer, :receiver, 80, DATE '2026-11-04', :payer
                )
            """),
            {
                "id": settlement_id,
                "group": group_id,
                "payer": payer_id,
                "receiver": receiver_id,
            },
        )
    with pytest.raises(Exception, match="without a participant"):
        command.upgrade(config, "head")
    assert _revision(migration_engine) == "d4b7e2a91c58"
    with migration_engine.connect() as connection:
        stored = connection.execute(
            text("""
                SELECT payer_user_id, receiver_user_id, amount_minor
                FROM settlements WHERE id = :id
            """),
            {"id": settlement_id},
        ).one()
        assert tuple(stored) == (payer_id, receiver_id, 80)
        assert (
            connection.execute(
                text("SELECT to_regclass('public.balance_entries')")
            ).scalar_one()
            is None
        )
        assert (
            connection.execute(
                text("SELECT name FROM groups WHERE id = :id"), {"id": group_id}
            ).scalar_one()
            == "Dom bez mapowania"
        )
