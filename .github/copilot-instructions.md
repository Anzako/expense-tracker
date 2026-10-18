# GitHub Copilot instructions

Follow `AGENTS.md` and any relevant instructions scoped to the files being changed.

## Python backend
- Use Python type hints and explicit return types.
- Use FastAPI and Pydantic at API boundaries.
- Keep SQLAlchemy models separate from Pydantic API schemas.
- Use dependency injection for database sessions.
- Keep business logic in service functions.
- Handle errors explicitly; never silently swallow exceptions.
- Add pytest tests for new backend behavior.

## Database
- Use PostgreSQL for the application database.
- Change the schema only through Alembic migrations.
- Consider transaction boundaries and data integrity.
- Never use floating-point values for persisted monetary amounts.

## Frontend
- Use React with TypeScript and Vite.
- Prefer small, reusable components.
- Keep API calls separate from presentation components.
- Handle loading, empty, success, and error states.
- Add tests for important user interactions.

## Security and correctness
- Enforce household permissions on the backend for every protected resource.
- Never trust client-provided household identifiers without authorization checks.
- Never log secrets, passwords, tokens, or receipt images.
- OCR output is untrusted input and must be reviewed by the user before saving.

## Workflow
- Inspect relevant files before making changes.
- Explain the plan before multi-file changes.
- Keep changes focused and review the diff.
- Do not add dependencies without explaining their purpose.
- Run relevant tests and linting after changes.
- Summarize changed files, test results, and remaining risks.