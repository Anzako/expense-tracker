"""Password/session business logic; callers own the transaction."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from expense_tracker.models import AuthSession, User

PASSWORD_HASH = PasswordHash.recommended()
# Make unknown users perform password verification too, reducing timing disclosure.
DUMMY_HASH = PASSWORD_HASH.hash(secrets.token_urlsafe(32))


class InvalidCredentials(Exception):
    pass


class EmailUnavailable(Exception):
    pass


def register_user(
    session: Session, *, email: str, display_name: str, password: str
) -> User:
    # Validation is repeated at this boundary for non-HTTP callers.
    if not 15 <= len(password) <= 128 or not 1 <= len(display_name.strip()) <= 100:
        raise ValueError("Nieprawidłowe dane konta.")
    user = User(
        email=email.strip().lower(),
        display_name=display_name.strip(),
        password_hash=PASSWORD_HASH.hash(password),
    )
    try:
        with session.begin_nested():
            session.add(user)
            session.flush()
    except IntegrityError as error:
        if (
            getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            == "uq_users_email"
        ):
            raise EmailUnavailable("Ten adres e-mail jest już używany.") from None
        raise
    return user


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def resolve_session(session: Session, token: str | None) -> tuple[AuthSession, User]:
    if token is None or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise InvalidCredentials()
    found = session.execute(
        select(AuthSession, User)
        .join(User, User.id == AuthSession.user_id)
        .where(
            AuthSession.token_hash == token_digest(token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > func.now(),
            User.is_active.is_(True),
        )
    ).one_or_none()
    if found is None:
        raise InvalidCredentials()
    return found[0], found[1]


def login(
    session: Session,
    *,
    email: str,
    password: str,
    lifetime_hours: int,
    previous_token: str | None = None,
) -> tuple[User, AuthSession, str]:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    try:
        valid = PASSWORD_HASH.verify(
            password, user.password_hash if user else DUMMY_HASH
        )
    except UnknownHashError:
        valid = False
    if not valid or user is None or not user.is_active:
        raise InvalidCredentials()
    if previous_token:
        try:
            old_session, _ = resolve_session(session, previous_token)
            old_session.revoked_at = datetime.now(UTC)
        except InvalidCredentials:
            pass
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    record = AuthSession(
        user_id=user.id,
        token_hash=token_digest(token),
        created_at=now,
        expires_at=now + timedelta(hours=lifetime_hours),
    )
    session.add(record)
    session.flush()
    return user, record, token


def logout(session: Session, *, token: str) -> None:
    record, _ = resolve_session(session, token)
    record.revoked_at = datetime.now(UTC)
    session.flush()
