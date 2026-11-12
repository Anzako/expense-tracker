from pathlib import Path

from fastapi.staticfiles import StaticFiles

from expense_tracker.main import app

frontend_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"

# Register the frontend after the API routes and health check.
app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
