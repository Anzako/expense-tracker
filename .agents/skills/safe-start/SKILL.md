---
name: safe-start
description: Start Expense Tracker on Windows for local use or phone access over HTTPS while preserving the existing PostgreSQL data.
---
# Safe start (Windows / PowerShell)
1. Locate the EXISTING working copy: check `D:\Antek\Repos` first on the main PC; on the other PC inspect `C:\Repos` and historical `C:\repos\expense-tracker`. Confirm `git remote -v`, `git status` and `compose.yaml`; do not guess a path.
2. Read `backend/README.md` and `frontend/README.md`. Inspect the current `.env` without printing secrets. Do not replace it.
3. Start Docker Desktop if necessary. From the verified repo root run `docker compose ps`, inspect existing volume and configuration, then `docker compose up -d db`. Never use `down -v` or recreate/reset the volume.
4. Check `docker compose exec db pg_isready -U expense_tracker -d expense_tracker`. Verify backend connection settings target this existing DB.
5. Before migrations inspect `alembic current` and pending revisions; back up the real DB and review migration safety before `upgrade head`. Do not auto-run migrations blindly.
6. For local use, start the backend and frontend using their README commands. Bind Vite (`npm run dev`), the backend and PostgreSQL to loopback. `compose.yaml` starts only PostgreSQL.
7. Verify `/health`, login and a read-only request. Report the repo, branch, database, services and address you verified.

## Phone access over home Wi-Fi

When phone access is requested, follow the [Windows HTTPS instructions](../../../backend/README.md#dostęp-z-telefonu-przez-https-windows).

1. Verify the host's current Wi-Fi IPv4 address, the matching certificate and the phone's trust in that certificate. Use the same configured database. Set `SESSION_COOKIE_SECURE=true` for the HTTPS backend and allow the exact HTTPS origin in `AUTH_ALLOWED_ORIGINS`.
2. Expose only the HTTPS entry point on the Wi-Fi interface, typically TCP `8443`. Keep Vite (`5173`), the internal backend and PostgreSQL on loopback. Avoid `npm run dev:lan` for account access because it exposes the HTTP API proxy. Check the active Windows Firewall profile and reuse a suitable existing rule. Scope any needed rule to the HTTPS program, port, profile and home subnet.
3. Verify HTTPS and the login endpoint through the Wi-Fi address. Give the phone the HTTPS URL and say whether it was tested on the phone or only from the host. If certificate trust or LAN access is blocked, report the missing prerequisite.
