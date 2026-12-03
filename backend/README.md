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

Logowanie z telefonu wymaga osobnej [konfiguracji HTTPS w sieci domowej](#dostęp-z-telefonu-przez-https-windows).

#### Lista i podsumowanie wydatków

`GET /api/groups/{group_id}/expenses` zwraca tablicę potwierdzonych wydatków od najnowszej daty i identyfikatora. Aktywne członkostwo jest wymagane. Podaj `month=YYYY-MM` lub `year=YYYY`. Bez parametrów okresu lista obejmuje pełną historię. Podanie obu zwraca 400. Opcjonalne `q` wyszukuje fragment tytułu lub nazwy płatnika bez rozróżniania wielkości liter.

`limit` od 1 do 500 oraz `offset` sterują stronicowaniem. Domyślny limit dla roku i pełnej historii to 200. Widok miesiąca bez `limit` zwraca wszystkie dopasowania. Nagłówki `X-Total-Count` i `X-Total-Minor` obejmują wszystkie dopasowania przed stronicowaniem.

`GET /api/groups/{group_id}/expenses/summary` przyjmuje ten sam wybór okresu. Zwraca liczbę wydatków oraz kwotę łączną, płatności zalogowanej osoby i sumy kategorii dla całego okresu. Agregaty kwot są przekazywane jako tekst z całkowitą liczbą groszy.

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

## Dostęp z telefonu przez HTTPS (Windows)

**Tylko na komputerze.** Standardowe uruchomienie na `127.0.0.1` nie wymaga reguły przychodzącej w Zaporze Windows. Otwórz `http://127.0.0.1:5173` na komputerze, na którym działa aplikacja.

**Z telefonu w tej samej sieci Wi-Fi.** Na każdym komputerze osobno skonfiguruj HTTPS i sprawdź reguły jego zapory. Telefon musi ufać certyfikatowi użytemu przez ten komputer. Dostęp skonfiguruj w następującej kolejności.

1. Uruchom aplikację na istniejącej skonfigurowanej bazie. W PowerShell wykonaj `ipconfig` i odczytaj adres IPv4 aktywnej karty Wi-Fi. Przykładowy adres aplikacji to `https://192.168.1.20:8443`. Podstaw rzeczywisty adres komputera. Po zmianie IP sprawdź adres nasłuchu, certyfikat i dozwolone źródło żądań.
2. Skonfiguruj serwer HTTPS na adresie Wi-Fi komputera, np. na porcie `8443`. Serwer powinien podawać zbudowany frontend (`npm run build` tworzy `frontend/dist`) i przekazywać żądania `/api` do backendu. Telefon korzysta z tego samego adresu HTTPS dla frontendu i API. Przy osobnym proxy backend może nasłuchiwać na `127.0.0.1:8444`. Dla backendu obsługującego ten dostęp ustaw `SESSION_COOKIE_SECURE=true` oraz dodaj dokładny adres HTTPS do `AUTH_ALLOWED_ORIGINS`, np. `AUTH_ALLOWED_ORIGINS=["https://192.168.1.20:8443"]`. Backend musi widzieć żądania jako HTTPS. Możesz użyć HTTPS również między proxy a backendem, z weryfikacją certyfikatu backendu przez proxy.
3. Użyj certyfikatu obejmującego adres, który wpisujesz na telefonie. Dla lokalnego urzędu certyfikacji przenieś na telefon jego publiczny certyfikat z zaufanego źródła i zainstaluj go. Klucze prywatne przechowuj poza repozytorium, z dostępem tylko dla uprawnionego użytkownika i usługi. Na iPhonie ręcznie zainstalowany certyfikat główny wymaga dodatkowego włączenia zaufania do SSL/TLS. [Instrukcja Apple](https://support.apple.com/pl-pl/102390)
4. Jeśli zapora blokuje połączenia z telefonu, sprawdź profil sieci w Windows i reguły dla programu obsługującego HTTPS. Odpowiednia istniejąca reguła wystarczy. Jeśli potrzebujesz nowej, ogranicz ją do przychodzącego TCP `8443`, programu obsługującego HTTPS, właściwego profilu sieci i adresów z domowej podsieci. Wyraźna reguła blokująca dany program ma pierwszeństwo przed regułą zezwalającą. Node.js może pełnić rolę proxy HTTPS, jeśli ma odpowiednie zezwolenie. [Dokumentacja Zapory Windows](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/rules)
5. Otwórz adres HTTPS na telefonie i sprawdź logowanie. Przy przekroczeniu czasu połączenia sprawdź nasłuch na adresie Wi-Fi, zaporę i to, czy telefon jest w tej samej sieci. Przy ostrzeżeniu o certyfikacie sprawdź zgodność adresu z certyfikatem i zaufanie do certyfikatu na telefonie.

Do sieci domowej udostępnij tylko port HTTPS. Vite (`5173`), bezpośredni dostęp do backendu (`8000` lub `8444`) i PostgreSQL (`5432`) pozostaw na `127.0.0.1`. Do pracy z kontami używaj `npm run dev` na komputerze. `npm run dev:lan` wystawia Vite i jego proxy API przez HTTP, co przy lokalnym wyjątku HTTP pozwala obejść wymóg HTTPS za pomocą zmienionego nagłówka `Host`. Aplikacja jest przeznaczona do sieci domowej. Port HTTPS pozostaw bez przekierowania z internetu.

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

## Podział według pozycji

Gdy wydatek ma pozycje paragonu, `split_mode` może być `items`. Żądanie niesie `item_assignments`: lista zgodna z kolejnością pozycji, a w niej `participant_ids` osób z `participant_ids` wydatku. Serwer dzieli każdą pozycję równo. Resztę groszy dostają pierwsze osoby według kolejności uczestników. Różnicę między kwotą wydatku a sumą pozycji rozdziela proporcjonalnie do sumy pozycji każdej osoby, metodą największej reszty; remis wygrywa wcześniejsza osoba. Końcowe grosze zapisuje w `equal_shares`, więc rozliczenia korzystają z nich bez osobnego odczytu. `GET` zwraca też `item_assignments`. Migracja `9f2c6b18e4a7` nie zmienia istniejących wydatków `equal` i nie cofa się, gdy podział według pozycji jest już zapisany. Przed jej uruchomieniem na używanej bazie zrób kopię.

Długi i spłaty są w tabeli `balance_entries` (migracja `e6a1c9d84f20`, po `d4b7e2a91c58`). `GET` i `POST /api/groups/{group_id}/balance-entries` oraz `POST .../balance-entries/{id}/cancel` wymagają członkostwa. Treść żądania ma `kind` (`debt` albo `settlement`), `from_participant_id`, `to_participant_id`, `amount_minor`, `settled_on` i opcjonalne `note`. Stronami są uczestnicy grupy, także bez konta. `GET` przyjmuje `limit` od 1 do 100 i domyślnie zwraca 50 najnowszych wierszy. Kwota jest całkowitą liczbą groszy; zero, liczba ujemna, ułamek i wartość logiczna dostają polski komunikat. Data mieści się między 2000-01-01 a rokiem od dzisiaj. Nieanulowany dług obniża saldo strony „od” i podnosi saldo strony „do”. Nieanulowana spłata robi odwrotnie. Spłata nie może przekroczyć bieżącej propozycji przelewu. Przed `uv run alembic upgrade head` na używanej bazie zrób kopię. Na Renderze ta sama migracja odpala się przy starcie usługi. Podniesienie mapuje istniejące spłaty z kont na uczestników i wycofuje się, gdy strony nie da się zmapować. Cofnięcie odmawia pracy, gdy jest dług albo strona bez konta.

## Zdjęcia paragonów

Po aktualizacji zależności wykonaj kopię skonfigurowanej bazy i zastosuj migrację `7f3e0b92a6c4` poleceniem `uv run alembic upgrade head` z katalogu backend. Zdjęcia wchodzą w skład kopii PostgreSQL. Migracja odmawia cofnięcia, jeśli tabela zawiera paragony.

`POST /api/groups/{group_id}/expenses/with-receipt` przyjmuje wydatek, obraz w Base64 i opcjonalną listę `items` z zatwierdzonymi nazwami, groszami i kategoriami. Wydatek, obraz i pozycje zapisują się atomowo. `PUT` wydatku przyjmuje pozycje razem z aktualną wersją, a jawne `items: []` wybiera jedną kategorię całego paragonu. Właściciel zmienia domyślną kategoryzację nowych paragonów polem `receipt_item_categories_enabled` w ustawieniach grupy. `GET /api/groups/{group_id}/expenses/{expense_id}/receipt` udostępnia obraz aktywnym członkom właściwej grupy. Odczyt dostępny w interfejsie odbywa się w przeglądarce.


## Opcjonalny adapter Anthropic (etap 1)

Backend zawiera kontrakt `ReceiptAnalyzer`, schemat `ReceiptAnalysis` i asynchroniczny
`AnthropicReceiptAnalyzer.analyze(image_base64)`. Domyślnie `RECEIPT_AI_PROVIDER=disabled`.
Analiza w aplikacji jest opisana niżej i też nic nie zapisuje, dopóki użytkownik nie zatwierdzi formularza.

Po `uv sync --locked` ustawienia backendu można skonfigurować w lokalnym `.env`:
`RECEIPT_AI_PROVIDER=anthropic`, `ANTHROPIC_API_KEY` i `ANTHROPIC_MODEL`.
Klucz pozostaje wyłącznie w backendzie. Nie umieszczaj go w zmiennych Vite ani w Git.
Domyślnie adapter używa `claude-haiku-5-5`. Zmienna `ANTHROPIC_MODEL` pozwala
wybrać inny model obsługujący obraz i wymuszone wywołanie narzędzia.
[Dokumentacja Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview).

Adapter używa Messages API z obrazem i wymuszonym narzędziem `receipt_draft`.
Zanim Pydantic sprawdzi argumenty, `normalize_raw_draft` poprawia typowe odchylenia:
przecinek i jednostki w ilości, napis w groszach, kwotę zapisaną jako złote
(`12,0`, `12 zł` i `12,99` liczone przez `Decimal` na grosze) oraz daty
`D.M.YYYY` i `D-M-YYYY`. Sam napis `1299` i `1299.0` zostają groszami. Całkowity
float zostaje groszami i dostaje ostrzeżenie; ułamkowy float nie jest mnożony.
Osobna ujemna linia rabatu obniża `amount_minor` poprzedniego produktu i dopisuje
rabat. Gdy suma pozycji już równa się sumie paragonu, cena się nie zmienia.
Ścisły schemat zostaje bramką. Nie wykonuje narzędzi z odpowiedzi modelu.
Niepewne dane pozostają `null`, kwoty w szkicu są całkowitymi groszami, ilości
są tekstem dziesiętnym. Kwota pozycji jest ceną po rabacie; pola `discount_minor`
nie odejmuje się od niej drugi raz.
Suma znanych kwot ponad sumą paragonu oraz każda różnica przy komplecie kwot dają
ostrzeżenie. Jeśli brakuje danych do rozstrzygnięcia, szkic zawiera ostrzeżenie o brakach.
Wynik wymaga sprawdzenia i potwierdzenia.

Przed wysłaniem adapter sprawdza limit Claude API wynoszący 10 MB po zakodowaniu
obrazu w Base64. Stosuje też wspólną walidację obrazu, w tym limit 25 MP i formaty
JPG, PNG i WebP. [Limity obrazów Claude API](https://platform.claude.com/docs/en/build-with-claude/vision).
`RECEIPT_AI_TIMEOUT_SECONDS` domyślnie wynosi 30 (1–120), a
`RECEIPT_AI_MAX_TOKENS` 4096 (256–8192). SDK ma wyłączone automatyczne retry.
Limit tokenów ogranicza generowanie; przerwana odpowiedź jest odrzucana. Adapter nie
loguje zdjęcia, treści paragonu ani błędów dostawcy. Przy poprawce szkicu log ma
tylko nazwy pól i liczniki (`receipt_ai_normalized`). Gdy szkic po normalizacji
nadal odpada, komunikat to „AI zwróciło niepoprawny szkic paragonu.”, a log ma
lokalizację i typ błędu (`receipt_ai_invalid`), bez wartości. Nie włączaj logowania debug SDK
na prywatnych paragonach: przy poziomie DEBUG SDK wypisuje treść żądania, w tym obraz
w Base64. Klucz API nie wchodzi do tego wpisu. Rate limiting i metryki należą do
kolejnego etapu endpointu.

Adapter zamienia błędy dostawcy na `ReceiptAnalysisError` z kodem i krótkim polskim
komunikatem. Kody rozróżniają autoryzację (`provider_auth`), odrzucone żądanie
(`provider_bad_request`), zbyt duży obraz (`image_too_large`), limit zapytań
(`provider_rate_limit`), chwilową niedostępność (`provider_unavailable`) i uszkodzoną
odpowiedź (`provider_invalid_response`). Uszkodzona odpowiedź HTTP 200 jest odrzucana
bez dołączania jej treści do wyjątku.

### Analiza w API i formularzu

`GET /api/capabilities` zwraca `{"receipt_ai_enabled": true}` tylko wtedy, gdy
`RECEIPT_AI_PROVIDER=anthropic` i `ANTHROPIC_API_KEY` jest ustawiony. W przeciwnym razie
pole ma wartość `false`, a przycisk „Odczytaj przez AI” w formularzu „Dodaj z paragonu”
jest wyłączony. Lokalny odczyt w przeglądarce działa niezależnie.

`POST /api/groups/{group_id}/receipts/analyze` przyjmuje zalogowanego członka grupy
(osoba spoza grupy dostaje 404, jak przy innych ścieżkach grupy) oraz plik `image`
w formularzu multipart. Wymaga nagłówka `X-CSRF-Protection: 1`. Sesja, CSRF i członkostwo
są sprawdzane, zanim serwer czyta treść. `Content-Length` większy niż 10 MB obrazu plus
64 KB nagłówków dostaje 413 bez wczytywania pliku. Strumień urywa się na tym samym limicie,
a parser multipart trzyma obraz w pamięci i nie zapisuje go na dysk tymczasowy. Uszkodzony
formularz zwraca polski komunikat HTTP 400. Odpowiedź to szkic:
`title`, `merchant`, `purchase_date`, `total_minor`, `items` (`name`, `amount_minor`,
`suggested_category`) i `warnings`. Kwoty są całkowitymi groszami. Ta ścieżka nie wywołuje
`commit` i nie tworzy wydatku, paragonu ani pozycji. Zapis nadal odbywa się przez
`POST .../expenses/with-receipt` po zatwierdzeniu formularza.

Przed wywołaniem modelu serwer zmniejsza duży obraz biblioteką Pillow, której i tak używa
do sprawdzenia formatu, 10 MB i 25 MP. Najpierw stosuje orientację EXIF, potem skaluje
kopię do dłuższego boku 1600 px, tak aby mieściła się w limicie 10 MB Base64. Oryginał nie
jest zapisywany przez ten endpoint. Po sprawdzeniu członkostwa połączenie z bazą jest
zwalniane, a skalowanie i wywołanie analizatora nie blokują pętli zdarzeń. Plik większy
niż 10 MB przeglądarka zmniejsza, zanim wstawi go do formularza. Do rozpoznania pola pliku
używamy `python-multipart` w wersji co najmniej 0.0.31. Nie dodawano innej biblioteki graficznej.

Każdy członek grupy ma limit 8 prób na minutę (429, „Zbyt wiele analiz paragonów…”).
Licznik rośnie także przy złym i za dużym pliku, zanim obraz zostanie odczytany. Po
przekroczeniu limitu model nie startuje.
Osobno mapowane są komunikaty dostawcy: wyłączenie i niedostępność 503, limit dostawcy 429,
za duży obraz 413, niepoprawny obraz 422, niepoprawny szkic 502. Prompt i filtr po odpowiedzi
usuwają z pozycji nagłówek w rodzaju „PARAGON FISKALNY”, NIP oraz nazwę sklepu, gdy stanowi
całą pozycję. Brakujące kwoty zostają puste. Różnica sum jest ostrzeżeniem, nie poprawką.

Log informacji może zawierać liczby tokenów (`receipt_ai_tokens`). Nie zawiera obrazu,
treści paragonu ani klucza. SDK nadal nie ponawia żądań (`max_retries=0`).

Aby włączyć odczyt na swoim komputerze, dopisz do lokalnego `.env` (plik jest w
`.gitignore`; nie commituj go):

```text
RECEIPT_AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=wk-wlasny-klucz
ANTHROPIC_MODEL=claude-haiku-5-5
```

Uruchom backend ponownie. Puste `ANTHROPIC_API_KEY` przy włączonym dostawcy zatrzymuje
start aplikacji. Na Renderze te same zmienne ustawia się w panelu hostingu, nie w Git.

Testy `tests/test_receipt_analysis.py` używają syntetycznego obrazu i mocków API/HTTP.
`tests/test_anthropic_transport.py` puszcza prawdziwe SDK przez `httpx.MockTransport`.
Żaden z tych testów nie potrzebuje klucza, bazy ani płatnych wywołań.

### Sprawdzenie własnych zdjęć (płatne, domyślnie wyłączone)

Katalog `local_receipts/` w głównym katalogu repozytorium jest w `.gitignore`. Włóż tam
własne pliki JPG, PNG lub WebP i nie commituj ich. Skrypt tylko drukuje szkic (pozycje,
grosze, sumę, ostrzeżenia). Nic nie zapisuje.

Z głównego katalogu repozytorium, w PowerShell, utwórz `.env` tylko wtedy, gdy go nie ma.
Ustaw w nim `RECEIPT_AI_PROVIDER=anthropic` i własny `ANTHROPIC_API_KEY`.

```powershell
New-Item -ItemType Directory -Force -Path local_receipts | Out-Null
Set-Location backend
uv sync --locked --python 3.14
uv run --locked --python 3.14 python scripts/live_anthropic_receipts.py ..\local_receipts
```

Ten sam przebieg jako test z markerem. Bez `RUN_LIVE_ANTHROPIC=1` pytest go pomija,
także przy `-m live_anthropic`.

```powershell
$env:RUN_LIVE_ANTHROPIC = "1"
$env:RECEIPT_AI_PROVIDER = "anthropic"
$env:ANTHROPIC_API_KEY = "wk-wlasny-klucz"
$env:LIVE_RECEIPTS_DIR = "..\local_receipts"
uv run --locked --python 3.14 pytest -q -m live_anthropic -s
```

Po sprawdzeniu usuń `$env:ANTHROPIC_API_KEY` z sesji, jeśli klucz ma zostać tylko w `.env`.

Źródła: [modele](https://platform.claude.com/docs/en/about-claude/models/overview),
[odpowiedzi strukturalne](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

## Wdrożenie testowe na Renderze z Neonem

1. W [Neon Console](https://console.neon.tech/) wybierz projekt Free. W **Connect** skopiuj oba adresy dla tej samej gałęzi, bazy i roli. Użyj adresu z włączonym **Connection pooling** dla aplikacji i adresu bez puli dla migracji. Lokalny `.env` jest przeznaczony dla lokalnej bazy. Adresy Neon można pobrać do ignorowanego przez Git pliku `.env.render` poleceniem `neon env pull --service postgres --file .env.render` po połączeniu CLI z projektem.
2. Opublikuj na GitHubie gałąź zawierającą `backend/src/expense_tracker/render_app.py`. W [Render Dashboard](https://dashboard.render.com/) wybierz **New → Web Service**, połącz repozytorium i wybierz tę gałąź. Ustaw **Runtime** na **Python 3**, **Region** na **Frankfurt**, **Instance Type** na **Free**, a **Health Check Path** na `/health`. Pole **Root Directory** zostaw puste, ponieważ kompilacja korzysta z `frontend` i `backend`.
3. Ustaw **Build Command** i **Start Command** zgodnie z poniższymi poleceniami.

**Build Command**

```bash
python -m pip install uv==0.13.1 && npm --prefix frontend ci --include=dev && npm --prefix frontend run build && cd backend && uv sync --locked
```

**Start Command**

```bash
cd backend && export AUTH_ALLOWED_ORIGINS="[\"${RENDER_EXTERNAL_URL:?}\"]" && uv run --locked --no-sync alembic upgrade head && exec uv run --locked --no-sync uvicorn expense_tracker.render_app:app --host 0.0.0.0 --port "$PORT" --workers 1 --proxy-headers
```

4. W **Environment Variables** ustaw poniższe wartości. Adresy zawierają hasło, więc wklej je bezpośrednio do panelu Render.

| Zmienna | Wartość |
| --- | --- |
| `PYTHON_VERSION` | `3.13.15` |
| `NODE_VERSION` | `24.20.0` |
| `DATABASE_URL` | Adres połączenia z pulą z Neon |
| `DATABASE_URL_UNPOOLED` | Bezpośredni adres połączenia z Neon używany przez Alembic |
| `PGSSLROOTCERT` | `/etc/ssl/certs/ca-certificates.crt` |
| `SESSION_COOKIE_SECURE` | `true` |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16` |

Przy tworzeniu usługi z Render CLI można przekazać `.env.render` jako plik sekretów przez `--secret-file expense-db.env:.env.render`. Wtedy w **Start Command** dodaj `--env-file /etc/secrets/expense-db.env` po każdym `uv run --locked --no-sync`. Pozostałe zmienne ustaw jak w tabeli.

Backend wymusza weryfikację certyfikatu i nazwy hosta Neon (`sslmode=verify-full`). Render udostępnia `RENDER_EXTERNAL_URL` i `PORT`. Nazwa hosta usługi nie jest zapisana w kodzie. Dozwolone źródło ustawiasz istniejącą zmienną `AUTH_ALLOWED_ORIGINS` — listą JSON dokładnych adresów, tak samo jak przy dostępie z telefonu. Polecenie startowe podstawia pod nią `RENDER_EXTERNAL_URL`, więc przeglądarka otwarta pod adresem usługi może wysyłać żądania zmieniające dane. To samo polecenie uruchamia migracje przed aplikacją, ponieważ Free nie oferuje osobnego polecenia pre-deploy. Po pierwszym uruchomieniu Alembic sprawdza aktualną rewizję przy kolejnych startach. Przed wdrożeniem przyszłych zmian schematu na bazę z danymi sprawdź jej kopię zapasową. Domyślnie działa OCR w przeglądarce.

5. Kliknij **Deploy Web Service**. Po wdrożeniu otwórz `/health` pod adresem usługi. Oczekiwany wynik to `{"status":"ok"}`. Otwórz stronę główną na telefonie, załóż konto testowe, zaloguj się i zapisz wydatek z przykładowym paragonem. Otwórz zdjęcie przy wydatku po odświeżeniu strony. Jeśli `/health` działa, a logowanie zwraca błąd wymagający HTTPS, sprawdź adres proxy z logów Rendera i ustaw `FORWARDED_ALLOW_IPS` dla rzeczywistej sieci proxy.

[Wdrożenie na Renderze](https://render.com/docs/your-first-deploy) · [TLS w PostgreSQL](https://www.postgresql.org/docs/current/libpq-ssl.html) · [Nagłówki proxy w Uvicorn](https://uvicorn.dev/deployment/#proxies-and-forwarded-headers)
