# Expense Tracker

Expense Tracker is a self-hosted app for sharing household, trip, and other group expenses. The interface is currently in Polish.

- Track expenses, categories, and optional monthly budgets by group.
- Include participants who do not have an account. Split expenses equally or assign receipt items and quantities to specific people.
- Review group balances, see suggested transfers, and record debts and repayments.
- Read Polish receipts with browser-based OCR. Optional Anthropic analysis sends the receipt image to Anthropic. Review and confirm the draft before saving.

Amounts are stored as integer Polish grosz (PLN minor units). The server checks group membership before granting access to group data.

## Local setup

You need Git, Docker with Compose, [uv](https://docs.astral.sh/uv/), Python 3.13 (which uv can install), and Node.js 24 with npm. Docker Compose runs PostgreSQL. Start the API and frontend in separate terminals.

1. From the repository root, copy `.env.example` to `.env` if you do not already have one. Set a local `POSTGRES_PASSWORD` and set `SESSION_COOKIE_SECURE=false` for localhost HTTP development. Keep secure cookies enabled for HTTPS deployments.
2. Start PostgreSQL and wait for it to accept connections.

   ```sh
   docker compose up -d
   docker compose exec db pg_isready -U expense_tracker -d expense_tracker
   ```

3. Prepare the API from the repository root. Back up any database containing data before applying migrations.

   ```sh
   cd backend
   uv sync --locked --python 3.13
   uv run --locked alembic upgrade head
   uv run --locked uvicorn expense_tracker.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
   ```

4. Start the frontend from the repository root in a second terminal.

   ```sh
   cd frontend
   npm ci
   npm run dev
   ```

5. Open <http://127.0.0.1:5173>, register an account, and create a group.

## Documentation

- [Backend guide](backend/README.md) covers database setup, HTTPS, and optional receipt analysis.
- [Frontend guide](frontend/README.md) covers development and testing.
- [Product specification](PRODUCT_SPEC.md), [database design](DATABASE_DESIGN.md), and [project status](PROJECT_STATUS.md) describe the application in Polish.

## License

Released under the [MIT License](LICENSE).
