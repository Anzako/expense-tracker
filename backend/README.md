# Expense Tracker — backend

Backend wspólnych wydatków: FastAPI, SQLAlchemy i PostgreSQL. Działają `/health`, grupy, uczestnicy i proste wydatki w groszach. Kont nie ma — patrz ryzyko w sekcji o telefonie.

## Pierwsze uruchomienie na nowym komputerze

Instrukcja dla Windows i PowerShell. W poleceniach dostosuj katalog repozytorium do swojego komputera.

### 1. Narzędzia

Zainstaluj:

- Git — pobieranie i aktualizacja kodu.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) — zarządzanie Pythonem i zależnościami.
- [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) z kontenerami Linux i Docker Compose. Wykonaj wymagane przez instalator kroki WSL 2 i ewentualny restart Windows.
- Opcjonalnie VS Code do edycji plików.

Nie trzeba osobno instalować PostgreSQL ani klienta `psql` w Windows. Python może zostać pobrany przez uv. Uruchom Docker Desktop, poczekaj na start silnika i w nowym terminalu sprawdź:

```powershell
git --version
uv --version
docker version
docker compose version
docker run --rm hello-world
```

`docker version` powinno pokazać sekcje `Client` i `Server`; ostatnie polecenie — `Hello from Docker!`.

### 2. Pobranie kodu

Z katalogu, w którym chcesz przechowywać projekt:

```powershell
git clone https://github.com/Anzako/expense-tracker.git
cd expense-tracker
```

Jeżeli repozytorium już istnieje, przejdź do niego, sprawdź `git status`, zapisz własne zmiany i wykonaj `git pull --ff-only`. W razie braku dostępu zaloguj Git do konta z uprawnieniami do repozytorium.

### 3. Lokalny plik .env

Z głównego katalogu projektu, obok `compose.yaml`, wykonaj **tylko jeśli `.env` jeszcze nie istnieje**:

```powershell
Copy-Item .env.example .env
```

Otwórz `.env` w edytorze i uzupełnij `POSTGRES_PASSWORD` własnym, niepustym hasłem. Na początek użyj długiego hasła z liter i cyfr. Prawdziwe hasło przechowuj wyłącznie lokalnie; nie wpisuj go do `.env.example`, kodu ani `alembic.ini`.

`.env` jest ignorowany przez Git. Aplikacja i Compose używają tego samego pliku w głównym katalogu. Ustawienia domyślne:

| Ustawienie | Wartość |
| --- | --- |
| Host | `127.0.0.1` |
| Port | `5432` |
| Baza i użytkownik | `expense_tracker` |
| Obraz PostgreSQL | `postgres:18` |

Tag `18` wskazuje wersję główną; dokładna wersja poprawkowa zależy od pobranego obrazu. Port bazy jest dostępny tylko lokalnie.

### 4. PostgreSQL w Dockerze

Z głównego katalogu projektu:

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
docker compose exec db pg_isready -U expense_tracker -d expense_tracker
```

Pierwsze polecenie sprawdza konfigurację bez wypisywania hasła; brak komunikatu oznacza sukces. Usługa `db` powinna mieć status `Up`, a sprawdzenie gotowości zwrócić `accepting connections`. Pierwsza inicjalizacja może potrwać kilka sekund — jeśli baza nie jest gotowa, odczekaj i ponów ostatnie polecenie.

Dane są przechowywane w nazwanym wolumenie Docker, niezależnie od kontenera.

### 5. Środowisko Pythona

```powershell
cd backend
uv sync --locked --python 3.14
```

Polecenie tworzy `.venv` i odtwarza zależności z `uv.lock`, w tym narzędzia testowe. Nie kopiuj `.venv` z innego komputera i nie odtwarzaj zależności przez `uv add`.

Projekt dopuszcza Python `>=3.13`, a `.python-version` wskazuje `3.13`. Dotychczasowe sprawdzenia wykonywano na Pythonie 3.14.2, dlatego ta instrukcja jawnie używa `--python 3.14`. Zachowaj spójny wybór interpretera we wszystkich poleceniach uv; jego zmiana może odtworzyć `.venv`. Nie trzeba aktywować środowiska przy używaniu `uv run`.

### 6. Istniejące migracje

Z katalogu `backend`:

```powershell
uv run --locked --python 3.14 alembic upgrade head
uv run --locked --python 3.14 alembic current
uv run --locked --python 3.14 alembic check
```

`upgrade head` tworzy lub aktualizuje strukturę bazy według migracji pobranych z Git. `current` powinno wskazywać najnowszą rewizję z `(head)`, a `check` — `No new upgrade operations detected.`

Na nowym komputerze **nie wykonuj `alembic init` ani `alembic revision --autogenerate`**. Używaj istniejących migracji; nowe generuje się dopiero przy zmianach modeli i przegląda przed zastosowaniem.

### 7. Uruchomienie API

Z katalogu `backend`:

```powershell
uv run --locked --python 3.14 uvicorn expense_tracker.main:app --reload
```

Oczekiwany komunikat: `Application startup complete.` Aplikacja sprawdza połączenie z bazą przy starcie, więc PostgreSQL musi działać.

- API: <http://127.0.0.1:8000/health> — oczekiwane `{"status":"ok"}`.
- Dokumentacja Swagger UI: <http://127.0.0.1:8000/docs>.
- OpenAPI: <http://127.0.0.1:8000/openapi.json>.

`/health` sprawdza samo API; nie odpytuje bazy przy każdym żądaniu. `--reload` służy do pracy lokalnej. Zatrzymanie API: `Ctrl+C`.

Po migracji utwórz grupę startową. Polecenie jest idempotentne i nie dopisuje drugiej grupy, gdy jakakolwiek już istnieje. Świadomie nie robi tego sam start API, żeby proces serwera nie zmieniał danych przy każdym uruchomieniu testów i healthchecku.

```powershell
uv run --locked --python 3.14 python -m expense_tracker.bootstrap
```

Oczekiwany komunikat: `Utworzono grupę „Nasze gospodarstwo” i uczestnika „Ja”.` Przy powtórzeniu: `Grupa już istnieje — nic nie zmieniono.`

## Uruchomienie i dostęp z telefonu

Telefon i komputer są w tej samej sieci Wi-Fi. Publicznego hostingu nie ma. Konta są odłożone: [PRODUCT_SPEC.md](../PRODUCT_SPEC.md) przewiduje je wcześniej, a ten etap jest do testów jednej osoby w domu. Funkcje usług dostają identyfikator grupy i `AccessContext`. Sprawdzenie członkostwa ma trafić do `require_group`, gdy pojawi się zalogowany użytkownik. Dziś każdy w sieci lokalnej, kto zna adres, może czytać i zapisywać wydatki. Nie trzymaj tu danych, których nie powinny widzieć inne urządzenia w domu.

Zostaw działające PostgreSQL, migracje i `bootstrap`. API słucha tylko lokalnie, a telefon rozmawia z Vite:

```powershell
uv run --locked --python 3.14 uvicorn expense_tracker.main:app --host 127.0.0.1 --port 8000
```

W drugim oknie:

```powershell
cd ..\frontend
npm ci
npm run dev:lan
```

`npm run dev:lan` binduje Vite do `0.0.0.0:5173` i przekazuje `/api` do `127.0.0.1:8000`. Gdy Windows zapyta o zaporę, zezwól na sieć prywatną.

```powershell
ipconfig
```

Weź `Adres IPv4` karty Wi-Fi i na telefonie otwórz `http://<ten-adres>:5173`. `127.0.0.1` na telefonie nie wskazuje komputera.

### 8. Testy i jakość kodu

W drugim terminalu, z katalogu `backend`:

```powershell
uv run --locked --python 3.14 pytest -q
uv run --locked --python 3.14 ruff check .
uv run --locked --python 3.14 ruff format --check .
```

Testy konfiguracji i cyklu życia API używają fikcyjnych danych i atrap połączenia; nie wymagają działającej bazy. Nie zastępują sprawdzenia migracji na PostgreSQL. Może pojawić się znane ostrzeżenie Starlette dotyczące `httpx` w `TestClient`.

## Kolejne uruchomienia i aktualizacje

Uruchom Docker Desktop. Z głównego katalogu projektu, po sprawdzeniu i zapisaniu własnych zmian:

```powershell
git pull --ff-only
docker compose up -d
cd backend
uv sync --locked --python 3.14
uv run --locked --python 3.14 alembic upgrade head
uv run --locked --python 3.14 python -m expense_tracker.bootstrap
uv run --locked --python 3.14 uvicorn expense_tracker.main:app --reload
```

Przed zmianą struktury bazy zatrzymaj działające API. Gdy baza dopiero się inicjalizuje, sprawdź jej gotowość jak w kroku 4 przed wykonaniem migracji.

Po pracy zatrzymaj API przez `Ctrl+C`, a z głównego katalogu projektu:

```powershell
docker compose stop
```

Dane pozostają w wolumenie. Również `docker compose down` domyślnie zachowuje nazwany wolumen. **`docker compose down -v` usuwa wolumen wraz z lokalnymi danymi bazy.**

## Praca na kilku komputerach

- Git przenosi kod, `compose.yaml`, `.env.example`, `uv.lock` i migracje. Zmiany muszą być zapisane przez commit i wysłane przez push.
- Każdy komputer ma własne `.env`, `.venv`, kontenery i dane bazy. Konto Docker nie synchronizuje tych danych.
- Migracje odtwarzają strukturę, nie rekordy. Dane przenosi się kopią i odtworzeniem bazy albo korzysta z osobno skonfigurowanej wspólnej bazy sieciowej.
- Zmiana głównej wersji PostgreSQL przy istniejącym wolumenie wymaga zaplanowanej aktualizacji lub przeniesienia danych; nie wystarczy podmienić tagu obrazu.

## Typowe problemy

- **Brak `Server` w `docker version`** — uruchom Docker Desktop i poczekaj na silnik Linux.
- **Port `5432` zajęty** — sprawdź inny PostgreSQL lub kontener. Jeśli zmieniasz port hosta w `compose.yaml`, ustaw odpowiadający mu `POSTGRES_PORT` w `.env` dla aplikacji i Alembica.
- **Brak hasła** — sprawdź lokalizację `.env` w głównym katalogu i niepuste `POSTGRES_PASSWORD`.
- **Błąd logowania po edycji `.env`** — hasło obrazu jest ustawiane przy inicjalizacji pustej bazy. Edycja pliku nie zmienia hasła w już istniejącej bazie. Przywróć zgodne ustawienie lub świadomie zmień hasło w PostgreSQL. Nie usuwaj wolumenu, jeśli zawiera potrzebne dane.
- **Odmowa połączenia** — sprawdź `docker compose ps` i `pg_isready`; samo `Up` nie gwarantuje gotowości bazy.
- **Brak `alembic.ini`** — wykonuj polecenia Alembica z katalogu `backend`.

Zasady architektury, autoryzacji i pracy z kwotami: [AGENTS.md](../AGENTS.md).


## Przeglądanie bazy danych
 - docker compose exec db psql -U expense_tracker -d expense_tracker -otwiera terminal bazy danych