from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from expense_tracker import auth_service as auth
from expense_tracker.auth_dependencies import (
    SESSION_COOKIE,
    AppSettings,
    CurrentUser,
    DatabaseSession,
    SessionToken,
    protect_mutation,
    require_transport,
)
from expense_tracker.dependencies import commit_session
from expense_tracker.rate_limit import RateLimitExceeded
from expense_tracker.schemas import (
    LoginRequest,
    RegisterRequest,
    SessionResponse,
    UserResponse,
)

router = APIRouter(
    prefix="/api/auth", tags=["Konta"], dependencies=[Depends(require_transport)]
)
Mutation = Annotated[None, Depends(protect_mutation)]


def throttle(request: Request, *, action: str, email: str) -> None:
    limiter = request.app.state.auth_limiter
    address = request.client.host if request.client else "unknown"
    try:
        limiter.check(
            namespace=f"{action}-ip", key=address, limit=10 if action == "login" else 5
        )
        limiter.check(namespace=f"{action}-account", key=email.lower(), limit=5)
    except RateLimitExceeded:
        raise HTTPException(
            429, "Zbyt wiele prób. Spróbuj za minutę.", headers={"Retry-After": "60"}
        ) from None


@router.post("/register", response_model=UserResponse, status_code=201)
def register(
    body: RegisterRequest, request: Request, db: DatabaseSession, protection: Mutation
) -> UserResponse:
    throttle(request, action="register", email=body.email)
    try:
        user = auth.register_user(
            db,
            email=body.email,
            display_name=body.display_name,
            password=body.password.get_secret_value(),
        )
    except auth.EmailUnavailable:
        raise HTTPException(409, "Ten adres e-mail jest już używany.") from None
    commit_session(db)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=SessionResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DatabaseSession,
    settings: AppSettings,
    token: SessionToken,
    protection: Mutation,
) -> SessionResponse:
    throttle(request, action="login", email=body.email)
    try:
        user, record, raw_token = auth.login(
            db,
            email=body.email,
            password=body.password.get_secret_value(),
            lifetime_hours=settings.session_lifetime_hours,
            previous_token=token,
        )
    except auth.InvalidCredentials:
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło.") from None
    commit_session(db)
    response.set_cookie(
        SESSION_COOKIE,
        raw_token,
        max_age=settings.session_lifetime_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )
    return SessionResponse(
        user=UserResponse.model_validate(user), expires_at=record.expires_at
    )


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: DatabaseSession,
    user: CurrentUser,
    token: SessionToken,
    settings: AppSettings,
    protection: Mutation,
) -> None:
    auth.logout(db, token=token or "")
    commit_session(db)
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
    )
