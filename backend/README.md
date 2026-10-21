# Expense Tracker — backend

Backend aplikacji do zarządzania wspólnymi wydatkami domowymi, napisany w Pythonie z użyciem FastAPI.

## Aktualny stan

Dostępne są endpoint kontrolny `GET /health`, automatyczna dokumentacja API i test odpowiedzi endpointu. Baza danych, konta użytkowników oraz obsługa wydatków nie są jeszcze zaimplementowane.

## Wymagania

- Zainstalowany `uv` i dostęp do internetu podczas pierwszej instalacji zależności.
- Python 3.13 wskazany w `.python-version` (uv może pobrać go automatycznie).

Na obecnym etapie PostgreSQL i Docker nie są wymagane.

## Przygotowanie środowiska

W PowerShell przejdź do folderu backendu:

```powershell
cd C:\repos\expense-tracker\backend
uv sync --locked
```

Jeśli repozytorium znajduje się w innym miejscu, dostosuj ścieżkę. Polecenie tworzy lokalne środowisko `.venv` i instaluje zależności aplikacji oraz narzędzia deweloperskie zgodnie z `uv.lock`. Nie trzeba ręcznie aktywować środowiska — poniższe polecenia korzystają z `uv run`.

Wszystkie kolejne polecenia wykonuj z folderu `backend`.

## Uruchomienie API

```powershell
uv run --locked uvicorn expense_tracker.main:app --reload
```

Serwer działa pod adresem <http://127.0.0.1:8000>. Opcja `--reload` automatycznie przeładowuje aplikację po zmianach kodu i służy do pracy lokalnej.

- Stan API: <http://127.0.0.1:8000/health>
- Interaktywna dokumentacja Swagger UI: <http://127.0.0.1:8000/docs>
- Specyfikacja OpenAPI: <http://127.0.0.1:8000/openapi.json>

Endpoint `/health` powinien zwrócić kod HTTP `200` i odpowiedź:

```json
{"status": "ok"}
```

Zatrzymanie serwera: `Ctrl+C` w oknie terminala, w którym został uruchomiony.

## Testy i kontrola kodu

Uruchomienie testów:

```powershell
uv run --locked pytest -q
```

Obecnie dostępny jest jeden test sprawdzający kod odpowiedzi i zawartość `/health`.

Sprawdzenie jakości kodu i formatowania bez zmiany plików:

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Poprawienie formatowania, jeśli kontrola wykaże różnice:

```powershell
uv run --locked ruff format .
```

Po poprawkach ponownie uruchom testy i obie kontrole Ruff.

## Struktura

```text
backend/
├── .python-version             # Wersja Pythona dla uv
├── pyproject.toml              # Konfiguracja projektu i zależności
├── uv.lock                     # Zablokowane wersje zależności
├── src/expense_tracker/
│   ├── __init__.py
│   └── main.py                 # Aplikacja FastAPI i endpoint /health
└── tests/
    └── test_health.py          # Test endpointu /health
```

## Kolejny etap

Uruchomienie PostgreSQL w Docker Compose, dodanie połączenia przez SQLAlchemy i przygotowanie migracji Alembic. Zasady architektury, bezpieczeństwa i pracy z kwotami znajdują się w [AGENTS.md](../AGENTS.md).
