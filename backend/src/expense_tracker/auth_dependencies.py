from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session

from expense_tracker.auth_service import InvalidCredentials, resolve_session
from expense_tracker.config import Settings
from expense_tracker.dependencies import get_session
from expense_tracker.models import User

SESSION_COOKIE = "expense_session"
cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False)


def settings_from_request(request: Request) -> Settings:
    return request.app.state.settings


DatabaseSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(settings_from_request)]
SessionToken = Annotated[str | None, Depends(cookie)]


def require_transport(request: Request, settings: AppSettings) -> None:
    if request.url.scheme == "https":
        return
    loopbacks = {"127.0.0.1", "::1", "localhost"}
    if (
        settings.session_cookie_secure
        or request.url.hostname not in loopbacks
        or request.client is None
        or request.client.host not in loopbacks
    ):
        raise HTTPException(
            400, "Logowanie wymaga HTTPS. Tryb HTTP jest tylko dla lokalnego komputera."
        )


def protect_mutation(
    request: Request,
    settings: AppSettings,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Protection")] = None,
) -> None:
    # Fixed custom header + exact Origin allowlist; no permissive credentialed CORS.
    if csrf_header != "1":
        raise HTTPException(403, "Wymagany nagłówek X-CSRF-Protection: 1.")
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.auth_allowed_origins:
        raise HTTPException(403, "Niedozwolone źródło żądania.")
    if origin is None and request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Niedozwolone źródło żądania.")


def current_user(
    db: DatabaseSession,
    token: SessionToken,
    transport: Annotated[None, Depends(require_transport)],
) -> User:
    try:
        _, user = resolve_session(db, token)
        return user
    except InvalidCredentials:
        raise HTTPException(401, "Zaloguj się ponownie.") from None


CurrentUser = Annotated[User, Depends(current_user)]
