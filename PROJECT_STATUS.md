# Expense Tracker — stan projektu

Aktualizacja: 2026-10-27.

- Repozytorium: https://github.com/Anzako/expense-tracker
- Lokalizacja: C:\repos\expense-tracker
- Gałąź main; commit 2b2395385699f50d89c95e6d63ec1ffad070c40d.
- Środowisko backend\.venv przygotowane z istniejącym Pythonem 3.14.2.
- Zależności odtworzone przez uv sync --locked --python ze wskazaniem interpretera Python314. uv.lock pozostaje bez zmian.
- Testy: 1 passed. Ostrzeżenie biblioteki Starlette o przyszłej zmianie httpx w TestClient.
- Ruff check: poprawny. Ruff format --check: 4 pliki poprawnie sformatowane.
- Istnieją FastAPI, GET /health i dokumentacja API. PostgreSQL działa lokalnie w Dockerze; backend nie jest jeszcze połączony z bazą. Brak frontendu i CI.
- VS Code: lokalne ustawienie interpretera backend/.venv/Scripts/python.exe w ignorowanym .vscode/settings.json.
- Zainstalowano uv 0.13.6, Docker Desktop 4.97.0 i rozszerzenie Ruff. Logowanie Copilota pozostaje niezweryfikowane.
- Docker zweryfikowany 2026-10-27 na podstawie wyników użytkownika: klient i Engine 29.9.2, Docker Compose v5.6.1. Serwer odpowiada; kontekst desktop-linux, silnik linux/amd64. Test `docker run --rm hello-world` zakończony poprawnie: pobrano obraz z Docker Hub i uruchomiono kontener.
- PostgreSQL zweryfikowany 2026-10-27 na podstawie wyników użytkownika: obraz postgres:18, uruchomiona wersja 18.6 (Debian 18.6-1.pgdg13+2). `docker compose config --quiet` bez błędów, usługa db ma status Up, `SELECT version();` zakończone poprawnie.
- Konfiguracja: compose.yaml; baza i użytkownik expense_tracker, port 127.0.0.1:5432, wolumen expense-tracker_postgres_data montowany w /var/lib/postgresql. Hasło w lokalnym .env ignorowanym przez Git. Nie sprawdzono jeszcze trwałości danych po odtworzeniu kontenera.

## Uruchomienie w terminalu PowerShell

Z katalogu C:\repos\expense-tracker:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn expense_tracker.main:app --reload
```

API: http://127.0.0.1:8000/health
Dokumentacja: http://127.0.0.1:8000/docs

Przy ponownej synchronizacji przez uv wskazać Python 3.14 jawnie (`uv sync --locked --python 3.14`), ponieważ .python-version w repozytorium wskazuje 3.13. Nie zmieniano kodu aplikacji ani wymagań repozytorium.
