# Expense Tracker — project rules

## Zanim zaczniesz pracę

Przed jakąkolwiek pracą każdy agent (Cursor, Codex/ChatGPT i inni) ma:

- Przeczytać przypięte issue [Decyzje i ustalenia](https://github.com/Anzako/expense-tracker/issues/17). To wspólne, niezależne od gałęzi źródło prawdy dla decyzji. Ma pierwszeństwo przed nieaktualnymi zapisami w dokumentacji.
- Sprawdzić otwarte issues i otwarte pull requesty: co już jest robione i gdzie (która gałąź, który PR). Nie dublować tej pracy. Gdy zadanie pokrywa się z otwartym PR, przerwać i zgłosić to zamiast zaczynać równoległą pracę.
- W treści PR podać powiązane issue (`Closes #N`, gdy PR je kończy). Nową decyzję zgłaszać komentarzem pod #17. Agent sam jej nie podejmuje.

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

## Shared AI instructions (ChatGPT and Grok)
- Treat this file as the canonical engineering policy for all AI agents; do not assume automatic discovery. Read it explicitly when accessible.
- Read `PROJECT_STATUS.md`, `PRODUCT_SPEC.md` and relevant `DATABASE_DESIGN.md` sections before planning work. Existing code and migrations are the authority for implemented behavior; product spec describes desired behavior.
- Do not suggest GitHub Copilot by default. Keep tool-specific instructions secondary to this shared file.
- Task procedures are in `.agents/skills/project-context/SKILL.md`, `.agents/skills/safe-start/SKILL.md` and `.agents/skills/change-and-commit/SKILL.md`. Read the relevant file explicitly; ChatGPT and Grok may not discover skills automatically.

## Agent workflow routing
- At the start of a task, read `.agents/skills/project-context/SKILL.md`.
- For requests to start the app, follow `.agents/skills/safe-start/SKILL.md`.
- For changes, PRs and commits, follow `.agents/skills/change-and-commit/SKILL.md`.
- `AGENTS.md` is authoritative when skill instructions conflict.

## Local startup and data preservation
- When asked to start the application, ALWAYS use the existing, current local working copy, never a newly cloned copy, temporary checkout or PR-specific directory.
- Preferred known location on the main computer: `D:\\Antek\\Repos` (find the `expense-tracker` Git worktree within it). Another computer's path is uncertain: inspect `C:\\Repos` and `C:\\repos\\expense-tracker`; an older observed path was `C:\\repos\\expense-tracker`. Never treat these as verified current paths.
- Before starting: locate the repo, verify its remote and branch, inspect `git status`, check existing `.env` without exposing secrets, `docker compose ps`, and the existing PostgreSQL volume/connection. Do not overwrite local changes or automatically pull when that risks conflicts.
- ALWAYS use the currently configured existing database and its persisted data. Never create a new application database, substitute a test database, reinitialize a Docker volume, or use a fresh database just to implement/test a PR.
- CI's isolated disposable PostgreSQL test service is an existing exception for CI only; do not connect tests to or mutate the user's real database. For local tests, prefer mocks or explicitly approved isolated tests; ask before anything requiring a separate DB.
- Do not run `docker compose down -v`, `docker volume rm`, `DROP DATABASE`, `alembic downgrade`, destructive migrations or data reset without explicit approval. Before a schema migration on the real DB, verify target, review migration and take/confirm a backup.
- `compose.yaml` currently defines PostgreSQL only; backend and frontend run separately according to the README files. Never claim they are containerized unless configuration changes.

## Engineering workflow
- Inspect existing code before editing.
- Propose a plan before multi-file changes.
- Make small, reviewable changes.
- Write tests for business logic and authorization.
- Run formatting, linting, and tests after changes.
- Report limitations and tests that could not run.
- Do not rewrite unrelated files.
- Explain why new dependencies are needed before adding them.
- **Every commit**: review and, where affected, update `PROJECT_STATUS.md`, `AGENTS.md`, `PRODUCT_SPEC.md`, `DATABASE_DESIGN.md`, and relevant README/skill files in the SAME commit. State in the commit summary which documentation changed, or why no document change was needed. Never leave known stale documentation behind.
- Keep `PROJECT_STATUS.md` current with implemented behavior, last verification, outstanding risks and next step; never mark tests as passing unless run. If you cannot edit files, report the needed updates rather than claiming they were made.