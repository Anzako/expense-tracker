---
name: change-and-commit
description: Make small safe changes, verify tests and synchronize documentation in every commit.
---
# Change and commit
1. Read `AGENTS.md` and `PROJECT_STATUS.md`. Inspect code and migrations first; keep the diff scoped.
2. Preserve real data: do not create a PR database, reset volumes, run destructive SQL or downgrade. CI's existing isolated PostgreSQL service is for CI only.
3. Add/update tests for changed behavior, permissions and monetary calculations; use integer grosze.
4. Run relevant backend `ruff check .`, `ruff format --check .`, `pytest -q`; frontend `npm test`, `npm run lint`, `npm run format:check`, `npm run build` as appropriate. Never claim a check passed unless run.
5. BEFORE EVERY COMMIT review `PROJECT_STATUS.md`, `AGENTS.md`, `PRODUCT_SPEC.md`, `DATABASE_DESIGN.md`, affected READMEs and relevant skills. Update affected documents in the SAME commit; when no update is needed, explain why in the commit/PR summary.
6. Review `git diff`, stage only intended files, commit and report changes, checks and remaining risks. Do not commit secrets.
