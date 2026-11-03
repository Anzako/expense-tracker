from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from expense_tracker.api import router
from expense_tracker.config import Settings
from expense_tracker.database import create_database_engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = create_database_engine(Settings())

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
    description=(
        "API wspólnych wydatków. Ten etap nie ma kont: "
        "osoba w sieci lokalnej może odczytać i zmienić dane grupy."
    ),
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Sprawdza, czy API działa."""
    return {"status": "ok"}
