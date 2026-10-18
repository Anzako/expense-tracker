# Expense Tracker — project rules

## Architecture
- Backend: Python, FastAPI, Pydantic, SQLAlchemy.
- Database: PostgreSQL; schema changes must use Alembic migrations.
- Frontend: React, TypeScript, Vite.
- Keep business logic in services, not API route handlers.
- Keep API schemas separate from database models.

## Financial correctness
- Never use `float` for monetary calculations.
- Store persisted monetary amounts as integer minor units, such as grosze.
- Validate receipt totals and line items.
- Never silently invent missing receipt data.
- Require user confirmation before saving OCR results.

## Security and privacy
- Never commit secrets or `.env` files.
- Keep `.env.example` free of real credentials.
- Enforce household authorization on the server.
- Never trust a `household_id` supplied by the client as proof of access.
- Validate uploads and restrict receipt file access.
- Never log passwords, tokens, secrets, or receipt contents.

## Engineering workflow
- Inspect existing code before editing.
- Propose a plan before multi-file changes.
- Make small, reviewable changes.
- Write tests for business logic and authorization.
- Run formatting, linting, and tests after changes.
- Report limitations and tests that could not run.
- Do not rewrite unrelated files.
- Explain why new dependencies are needed before adding them.