"""Allow a personal group and an optional monthly budget.

Revision ID: c1d8e4a7b903
Revises: a91c4e7b2d58
Create Date: 2026-11-04 19:10:00.000000

``kind`` gains ``personal`` (home, personal, trip, other). Existing rows stay
as they are. ``monthly_budget_minor`` is a nullable grosze amount. NULL means
the group has no budget. A set budget must be greater than zero. The API cap
matches expenses; this check only rejects zero and negative values.

Downgrade drops the budget (the amount is not kept) and rewrites ``personal``
groups to ``other`` so the previous check can be restored. Do not downgrade a
database that still needs those values.

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c1d8e4a7b903"
down_revision: str | Sequence[str] | None = "a91c4e7b2d58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Widen the kind check and add the optional budget column."""
    op.drop_constraint("ck_groups_kind", "groups", type_="check")
    op.create_check_constraint(
        "ck_groups_kind",
        "groups",
        "kind IN ('home', 'personal', 'trip', 'other')",
    )
    op.add_column(
        "groups",
        sa.Column("monthly_budget_minor", sa.BigInteger(), nullable=True),
    )
    op.create_check_constraint(
        "ck_groups_monthly_budget_positive",
        "groups",
        "monthly_budget_minor IS NULL OR monthly_budget_minor > 0",
    )


def downgrade() -> None:
    """Drop the budget and map personal groups back to other."""
    op.execute("UPDATE groups SET kind = 'other' WHERE kind = 'personal'")
    op.drop_constraint("ck_groups_monthly_budget_positive", "groups", type_="check")
    op.drop_column("groups", "monthly_budget_minor")
    op.drop_constraint("ck_groups_kind", "groups", type_="check")
    op.create_check_constraint(
        "ck_groups_kind",
        "groups",
        "kind IN ('home', 'trip', 'other')",
    )
