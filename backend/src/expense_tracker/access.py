from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from expense_tracker.errors import NotFound
from expense_tracker.models import Group


@dataclass(frozen=True)
class AccessContext:
    """Caller identity passed into services.

    Accounts are not part of this stage. ``user_id`` is always ``None``,
    which means the anonymous person on the local network. A future
    current-user dependency should build this object from the session
    and ``require_group`` should reject callers without a membership.
    Until then, knowing a group id is enough to read and write it.
    """

    user_id: UUID | None = None


def get_access_context() -> AccessContext:
    """Seam for the future current-user dependency. No credentials are read."""
    return AccessContext()


def require_group(session: Session, group_id: UUID, access: AccessContext) -> Group:
    group = session.get(Group, group_id)
    if group is None:
        raise NotFound("Nie znaleziono grupy.")
    # Membership will key off access.user_id. It is intentionally unused now.
    _ = access.user_id
    return group
