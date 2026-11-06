from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from expense_tracker.auth_dependencies import CurrentUser
from expense_tracker.errors import Forbidden, NotFound
from expense_tracker.models import Group, GroupMembership, GroupParticipant, User


@dataclass(frozen=True)
class AccessContext:
    user_id: UUID


def get_access_context(user: CurrentUser) -> AccessContext:
    return AccessContext(user.id)


def active_memberships(user_id: UUID):
    return (
        select(GroupMembership)
        .join(User, User.id == GroupMembership.user_id)
        .join(GroupParticipant, GroupParticipant.id == GroupMembership.participant_id)
        .where(
            GroupMembership.user_id == user_id,
            GroupMembership.status == "active",
            User.is_active.is_(True),
            GroupParticipant.retired_at.is_(None),
        )
    )


def require_membership(
    session: Session, group_id: UUID, access: AccessContext
) -> GroupMembership:
    membership = session.scalar(
        active_memberships(access.user_id).where(GroupMembership.group_id == group_id)
    )
    if membership is None:
        raise NotFound("Nie znaleziono grupy.")
    return membership


def require_group(
    session: Session, group_id: UUID, access: AccessContext, *, owner: bool = False
) -> Group:
    membership = require_membership(session, group_id, access)
    if owner and not membership.is_owner:
        raise Forbidden("Ta operacja wymaga uprawnień właściciela grupy.")
    group = session.get(Group, group_id)
    if group is None:
        raise NotFound("Nie znaleziono grupy.")
    return group
