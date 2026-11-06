---
name: safe-start
description: Start existing Expense Tracker services without losing local PostgreSQL data.
---
# Safe start (Windows / PowerShell)
1. Locate the EXISTING working copy: check `D:\Antek\Repos` first on the main PC; on the other PC inspect `C:\Repos` and historical `C:\repos\expense-tracker`. Confirm `git remote -v`, `git status` and `compose.yaml`; do not guess a path.
2. Read `backend/README.md` and `frontend/README.md`. Inspect the current `.env` without printing secrets. Do not replace it.
3. Start Docker Desktop if necessary. From the verified repo root run `docker compose ps`, inspect existing volume and configuration, then `docker compose up -d db`. Never use `down -v` or recreate/reset the volume.
4. Check `docker compose exec db pg_isready -U expense_tracker -d expense_tracker`. Verify backend connection settings target this existing DB.
5. Before migrations inspect `alembic current` and pending revisions; back up the real DB and review migration safety before `upgrade head`. Do not auto-run migrations blindly.
6. Start backend from `backend` using the uv commands documented there; start frontend from `frontend` using its README. `compose.yaml` starts only PostgreSQL.
7. Verify `/health`, login and a non-destructive read. Report which repo, branch, DB instance and services actually started. No PR-specific DB or fresh checkout.
