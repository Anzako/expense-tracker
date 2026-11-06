from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from expense_tracker.api import router
from expense_tracker.auth_api import router as auth_router
from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine
from expense_tracker.rate_limit import AuthRateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.settings = Settings()
    app.state.auth_limiter = AuthRateLimiter()
    engine = create_database_engine(app.state.settings)

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()

        app.state.db_engine = engine
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="Expense Tracker API",
    version="0.1.0",
    description="API wspólnych wydatków.",
    lifespan=lifespan,
)
app.include_router(router)
app.include_router(auth_router)


@app.middleware("http")
async def prevent_api_caching(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def safe_validation_error(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {key: item[key] for key in ("loc", "msg", "type")}
                for item in error.errors()
            ]
        },
    )


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Sprawdza, czy API działa."""
    return {"status": "ok"}
