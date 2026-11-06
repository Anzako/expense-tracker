# Expense Tracker — backend

Backend wspólnych wydatków: FastAPI, SQLAlchemy i PostgreSQL. Działają `/health`, kilka grup (dom, osobiste, wyjazd, inne) z opcjonalnym budżetem miesięcznym w groszach, uczestnicy i proste wydatki. Dostęp do grupy wymaga zalogowania i aktywnego członkostwa.

## Pierwsze uruchomienie na nowym komputerze

Instrukcja dla Windows i PowerShell. W poleceniach dostosuj katalog repozytorium do swojego komputera.

### 1. Narzędzia

Zainstaluj:

- Git — pobieranie i aktualizacja kodu.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) — zarządzanie Pythonem i zależnościami.
- [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) z kontenerami Linux i Docker Compose. Wykonaj wymagane przez instalator kroki WSL 2 i ewentualny restart Windows.
- Node.js 24 LTS (wraz z npm) — ekran w przeglądarce i na telefonie.
- Opcjonalnie VS Code do edycji plików.

Nie trzeba osobno instalować PostgreSQL ani klienta `psql` w Windows. Python może zostać pobrany przez uv. Uruchom Docker Desktop, poczekaj na start silnika i w nowym terminalu sprawdź:

```powershell
git --version
uv --version
node --version
docker version
docker compose version
docker run --rm hello-world
```

`node --version` powinno pokazać wersję 24.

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

### 7. API i konta

Uruchom API z katalogu backend. Do pracy przez HTTP na tym samym komputerze ustaw SESSION_COOKIE_SECURE=false w lokalnym pliku .env. Domyślnie aplikacja wymaga HTTPS.

```powershell
uv run --locked --python 3.14 uvicorn expense_tracker.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Po rejestracji i zalogowaniu utwórz grupę w aplikacji. Nowe konto staje się właścicielem swojej nowej grupy.

Oczekiwany komunikat uvicorn: `Application startup complete.` Połączenie z bazą jest sprawdzane przy starcie, więc wcześniej `pg_isready` z kroku 4 musi zwrócić `accepting connections`.

- API: <http://127.0.0.1:8000/health> — oczekiwane `{"status":"ok"}`.
- Dokumentacja Swagger UI: <http://127.0.0.1:8000/docs>.
- OpenAPI: <http://127.0.0.1:8000/openapi.json>.

`/health` sprawdza samo API i nie odpytuje bazy przy każdym żądaniu. Gdy PostgreSQL przestanie działać już po starcie procesu, `/health` nadal zwraca `{"status":"ok"}`. Żądania `/api` wtedy się nie udają. Zatrzymanie API: `Ctrl+C`.

### Sesje i wcześniejsze grupy

Rejestracja przyjmuje e-mail, nazwę wyświetlaną i hasło o długości 15–128 znaków. Adres e-mail jest porównywany bez rozróżniania wielkości liter. Nazwa wyświetlana może się powtarzać. Logowanie zapisuje sesję w ciasteczku HttpOnly, domyślnie na 24 godziny, a wylogowanie ją odwołuje. Każdy zapis przez API wymaga nagłówka X-CSRF-Protection o wartości 1 i dozwolonego źródła, jeśli klient wysyła Origin. AUTH_ALLOWED_ORIGINS przyjmuje listę JSON dokładnych adresów.

Przed migracją wykonaj kopię bazy. Po migracji istniejące grupy czekają na jawne przypisanie właściciela. Zarejestruj konto, ustal UUID grupy zapytaniem `SELECT id, name FROM groups;` i uruchom z katalogu backend:

~~~powershell
uv run --locked python -m expense_tracker.claim_group UUID_GRUPY adres@example.org
~~~

Przypisanie tworzy osobny rekord uczestnika dla właściciela i zachowuje dotychczasowych uczestników oraz wydatki. Właściciel może edytować i anulować wydatki historyczne. Uczestnika powiązanego z aktywnym kontem nie można wycofać.

Edycja grupy, uczestnika i wydatku przyjmuje `version` w treści żądania. Wycofanie uczestnika i anulowanie wydatku przyjmują `?version=N`. Nieaktualna wersja zwraca 409. Anulowany wydatek znika z bieżącej listy i pozostaje dostępny po identyfikatorze wraz z udziałami. Migracja blokuje cofnięcie schematu z anulowanymi wydatkami, aby nie przywrócić ich do bieżących zestawień.

Logowanie z telefonu wymaga HTTPS z zaufanym certyfikatem. Lokalny wyjątek HTTP działa tylko przy połączeniu z tego samego komputera.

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
docker compose exec db pg_isready -U expense_tracker -d expense_tracker
Set-Location backend
uv sync --locked --python 3.14
uv run --locked --python 3.14 alembic upgrade head
uv run --locked --python 3.14 uvicorn expense_tracker.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

`pg_isready` ma wypisać `accepting connections`. Uvicorn zostaje na pierwszym planie.

Drugie okno: przejdź do katalogu repozytorium (plik `.README.md` leży obok `compose.yaml`), potem:

```powershell
Set-Location frontend
npm run dev
```

Przed zmianą struktury bazy zatrzymaj działające API. Gdy baza dopiero się inicjalizuje, powtórz `pg_isready` zanim wykonasz migrację.

Po pracy zatrzymaj API i Vite przez `Ctrl+C`. Okno API jest w `backend`, więc przed zatrzymaniem bazy:

```powershell
Set-Location ..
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

Z głównego katalogu repozytorium, gdy kontener działa i `pg_isready` zwraca `accepting connections`:

```powershell
docker compose exec db psql -U expense_tracker -d expense_tracker
```

Polecenie otwiera terminal bazy. Wyjście: `\q`.

## Równy podział wydatków (PR 5)

`POST /api/groups/{group_id}/expenses` i `PUT /api/groups/{group_id}/expenses/{expense_id}` przyjmują `split_mode: "equal"` (domyślnie) i opcjonalną listę `participant_ids`. Jej kolejność wyznacza przydział reszty groszowej. Pominięcie listy przy tworzeniu wybiera wszystkich aktywnych uczestników, a przy aktualizacji zachowuje skład. Odpowiedzi zapisu oraz odczyt listy i pojedynczego wydatku zwracają `participants` i `equal_shares`. Kwoty są całkowitymi groszami.

Po wykonaniu kopii używanej bazy uruchom `uv run alembic upgrade head` z katalogu `backend` i uruchom ponownie backend. Migracja `b5e1a8d439c2` przypisuje całość historycznego wydatku jego płatnikowi. Cofnięcie migracji usuwa zapisane podziały. Szczegóły w [DATABASE_DESIGN.md](../DATABASE_DESIGN.md#6-wydatek-i-jego-uczestnicy).
