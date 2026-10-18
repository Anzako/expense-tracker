from fastapi import FastAPI

app = FastAPI(
    title="Expense Tracker API",
    version="0.1.0",
    description="API do zarządzania wspólnymi wydatkami domowymi.",
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Sprawdza, czy API działa."""
    return {"status": "ok"}
