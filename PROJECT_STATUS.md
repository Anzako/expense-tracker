# Expense Tracker — stan projektu

Aktualizacja: 2026-11-04.

## Co jest w repozytorium

- Repozytorium: https://github.com/Anzako/expense-tracker
- PostgreSQL przez Docker Compose (`compose.yaml`, obraz `postgres:18`). Backend łączy się z bazą (`expense_tracker.database`, hasło tylko w lokalnym `.env`).
- Alembic: `c47dca04048e` tworzy `households`. `f3a8c1d4e6b2` zmienia tę tabelę w `groups` (bez kasowania wierszy) i dodaje `group_participants`, `categories` oraz `expenses`. Kwota wydatku to `total_minor` w groszach (`BIGINT`). `a91c4e7b2d58` dopisuje `group_participants.name_key` i częściowy indeks unikalny aktywnych nazw. Nie kasuje osób. Gdy w jednej grupie aktywne imiona po normalizacji się pokrywają, najstarszy wiersz zostaje przy swoim imieniu, a kolejne dostają widoczny sufiks „ (2)”, „ (3)” i tak dalej. `c1d8e4a7b903` dopuszcza rodzaj `personal` i dodaje opcjonalny `groups.monthly_budget_minor` (grosze, `NULL` = brak budżetu). Nie kasuje grup.
- API: `GET /health` oraz `/api` — tworzenie i lista grup, zmiana nazwy, rodzaju i budżetu (z polem `version`). Nowa grupa dostaje uczestnika „Ja”. Lista aktywnych uczestników, dodanie (albo wznowienie wycofanej osoby), zmiana nazwy i wycofanie. Wydatek przyjmuje płatnika jako id albo nowe imię; istniejące imię nie tworzy drugiej osoby. Jest też lista, filtr miesiąca, zmiana i usunięcie wydatków. Wydatki, osoby i sumy kategorii są liczone tylko w wybranej grupie.
- Pusta baza dostaje grupę „Nasze gospodarstwo” i uczestnika „Ja” poleceniem `python -m expense_tracker.bootstrap`. Polecenie można powtórzyć; nie dokłada drugiej grupy.
- Frontend (React, TypeScript, Vite) czyta i zapisuje te dane. Adresy są względne (`/api`). `npm run dev:lan` nasłuchuje na `0.0.0.0:5173` i przekazuje `/api` do backendu na `127.0.0.1:8000`.
- CI w `.github/workflows/ci.yml`: ruff, pytest na PostgreSQL 18 (osobna baza testowa), lint, format, testy i build frontendu. Hasło w workflow jest fikcyjne (`ci-test-password`).

## Odchylenie od specyfikacji

[PRODUCT_SPEC.md](PRODUCT_SPEC.md) zakłada osobne konta już na tym etapie. Ich nie ma. Aplikacja jest do testów jednej osoby w domowym Wi-Fi. Usługi dostają identyfikator grupy i `AccessContext`; członkostwo ma być sprawdzane w `require_group`, gdy dojdzie logowanie. Do tego czasu każdy w sieci lokalnej może odczytać i zmienić dane. To jest opisane w [README](.README.md#uruchomienie-i-dostęp-z-telefonu).

Poza zakresem zostają paragony, OCR, podział kosztów, salda, spłaty, role i hosting publiczny.

## Uruchomienie

Instrukcja Windows/PowerShell, w tym telefon: [README](.README.md#uruchomienie-i-dostęp-z-telefonu) oraz [backend/README.md](backend/README.md).

## Historia środowiska (2026-10-27)

Zapis z tamtej daty, bez ponownej weryfikacji na komputerze właściciela:

- Gałąź main była na commicie `2b2395385699f50d89c95e6d63ec1ffad070c40d`. Środowisko `backend\.venv` powstawało z Pythona 3.14.2 przy `.python-version` wskazującym 3.13.
- Zależności: `uv sync --locked`. Wtedy testy konfiguracji przechodziły, ruff był czysty. Pojawiało się ostrzeżenie Starlette o przyszłej zmianie `httpx` w `TestClient` — nadal może wystąpić.
- Docker Desktop 4.97.0 / Engine 29.2.1 wg ówczesnego zapisu użytkownika; później w statusie podano Engine 29.9.2 i Compose v5.6.1 oraz PostgreSQL 18.6 w kontenerze. Wolumen danych nazywa się `expense-tracker_postgres_data` tylko po `docker compose`; `docker compose down -v` usuwa dane.
- VS Code: interpreter `backend/.venv/Scripts/python.exe` w ignorowanym `.vscode/settings.json`.
- uv 0.13.6 był używany na tamtym komputerze. W CI wersja uv pochodzi z `astral-sh/setup-uv`.
