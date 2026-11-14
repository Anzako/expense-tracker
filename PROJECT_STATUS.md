# Expense Tracker — stan projektu

Aktualizacja dokumentacji: 2026-11-14. Kod testowego wdrożenia Render z Neonem z gałęzi `codex/render-neon` (commity `8440857` i `f7c9354`, oparte na `9c58e06`) jest przeniesiony na aktualny `main` (`6114638`, późniejszy `main` to `90be7eb`). Nie ruszano lokalnej bazy właściciela i nie dodawano rewizji Alembic.

Weryfikacja tego przeniesienia, na jednorazowym PostgreSQL 16.15 (Docker i obraz PostgreSQL 18 były niedostępne; to nie jest baza właściciela). Python 3.13.16 (`uv sync --locked`). Node.js 22.23.4 zamiast 24 z README.

- `uv run --locked --python 3.13 ruff check .` i `ruff format --check .`: przeszły (format: 52 pliki już zgodne).
- `uv run --locked --python 3.13 pytest -q`: **185 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było.
- Frontend: `npm test` **23 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły.

## Odczyt paragonu przez AI (2026-11-14)

Zalogowany członek grupy może wysłać zdjęcie na `POST /api/groups/{group_id}/receipts/analyze` (multipart, pole `image`). Serwer sprawdza członkostwo, format JPG/PNG/WebP, limit 10 MB i 25 MP, a następnie zwraca szkic: tytuł i sprzedawcę, datę, sumę w całkowitych groszach, pozycje (nazwa, grosze, proponowana kategoria) i ostrzeżenia. Endpoint nie zapisuje wydatku, paragonu ani pozycji. Zapis nadal idzie istniejącą ścieżką „z paragonem” dopiero po zatwierdzeniu formularza.

`GET /api/capabilities` zwraca `receipt_ai_enabled`. Przycisk „Odczytaj przez AI” w formularzu „Dodaj z paragonu” jest wyłączony, gdy dostawca to `disabled` albo brakuje klucza. Lokalny Tesseract zostaje. Zdjęcie idzie do Anthropic tylko po kliknięciu tego przycisku. Tekst przy przycisku mówi o wysyłce.

Duży obraz jest zmniejszany przed wysyłką do modelu (Pillow, już używane do walidacji zdjęć; bez nowej biblioteki do grafiki). Plik większy niż 10 MB przeglądarka zmniejsza przed wstawieniem do formularza. `python-multipart` jest potrzebne, bo FastAPI tylko z nim czyta pole pliku. Limit własny to 8 analiz na użytkownika na minutę. Błędy dostawcy mają osobne komunikaty po polsku: wyłączenie 503, limit 429, za duży obraz 413, zły obraz 422, zły szkic 502. Log może zawierać liczby tokenów, nie obraz, treść paragonu ani klucz. Nazwy pozycji gubią nagłówek w rodzaju „PARAGON FISKALNY”, NIP i nazwę sklepu, gdy jest osobną pozycją.

Włączenie lokalne: w niecommitowanym `.env` ustaw `RECEIPT_AI_PROVIDER=anthropic`, `ANTHROPIC_API_KEY` i opcjonalnie `ANTHROPIC_MODEL`, potem uruchom backend ponownie. Przykład nazw zmiennych jest w `.env.example`.

Po recenzji PR treść pliku jest odrzucana zanim serwer ją wczyta, gdy brak sesji albo `Content-Length` przekracza limit (10 MB obrazu plus 64 KB nagłówków). Dalszy odczyt strumienia urywa się na tym samym limicie. Członkostwo i licznik 8 prób na minutę są przed odczytem pliku; zły i za duży plik też zużywa próbę, a model przy przekroczonym limicie nie startuje. Po sprawdzeniu członkostwa połączenie z bazą jest zwalniane, a skalowanie i wywołanie analizatora idą przez pulę wątków. JPEG z orientacją EXIF jest obracany przed zmniejszeniem. Z pozycji wypadają także linie SUMA, RAZEM, PTU, VAT, Gotówka i Reszta; zostają produkty takie jak „Mleko 3,2%” i „Karta podarunkowa”. Uszkodzony multipart dostaje polski komunikat HTTP 400. `python-multipart` jest wymagany w wersji co najmniej 0.0.31. Przycisk AI w trakcie sprawdzania konfiguracji pokazuje „Sprawdzam dostępność AI…”.

Weryfikacja na jednorazowym PostgreSQL 16 (pakiet Ubuntu, nie baza właściciela), Python 3.13.18 (`uv`), Node.js 22.23.4:

- `uv run ruff check .` i `uv run ruff format --check .`: przeszły (54 pliki).
- `uv run pytest -q`: **211 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było.
- Frontend: `npm test` **27 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły.

Nie mierzono jakości ani kosztu na prawdziwych paragonach. Analiza na Renderze pozostaje wyłączona, dopóki klucz nie zostanie ustawiony w panelu hostingu.

## Potwierdzone w kodzie repozytorium
- Backend: FastAPI, `/health`, API grup, uczestników i wydatków, rejestracja/logowanie, sesje i kontrola członkostwa; pliki `auth_api.py`, `auth_service.py`, `auth_dependencies.py`, `access.py`.
- PostgreSQL 18 przez `compose.yaml` (tylko usługa `db`); konfiguracja z lokalnego `.env`; SQLAlchemy i Alembic.
- Migracje obejmują grupy, uczestników, wydatki, unikalność aktywnych nazw, rodzaj `personal`, budżet miesięczny, równy podział wydatku oraz konta/członkostwa. Migracje istnieją w repozytorium — ich wykonanie na bieżącej bazie wymaga osobnego sprawdzenia.
- Frontend React/TypeScript/Vite: ekrany sesji, grup, wydatków, budżetu i równego podziału; API w `frontend/src/api.ts`.
- Testy backendu w `backend/tests/`, testy frontendu w `frontend/src/*.test.ts`, CI w `.github/workflows/ci.yml`.
- Specyfikacja produktu: `PRODUCT_SPEC.md`; projekt danych: `DATABASE_DESIGN.md`; uruchamianie: `.README.md`, `backend/README.md`, `frontend/README.md`.
- Zakładka „Rozliczenia” pokazuje salda osób i proponowane przelewy na podstawie wszystkich zatwierdzonych wydatków grupy.
- „Dodaj z paragonu” odczytuje polski tekst w przeglądarce (Tesseract) albo, gdy backend ma włączone Anthropic, przyciskiem „Odczytaj przez AI”. Oba wyniki trafiają do tego samego edytowalnego formularza. Po zatwierdzeniu zapisuje zdjęcie i pozycje w PostgreSQL. Sam odczyt AI nic nie zapisuje. Raport sumuje pozycje według kategorii. Członkowie grupy mogą podejrzeć zdjęcie przy wydatku.
- Rozdzielanie kosztów produktów między osoby, automatyczne rozliczanie rabatów ogólnych, rejestrowanie spłat i synchronizacja offline pozostają do wdrożenia.
- `backend/src/expense_tracker/render_app.py` serwuje zbudowany `frontend/dist` pod tym samym adresem co API. Aplikacja może połączyć się przez `DATABASE_URL` (pula), a Alembic przez `DATABASE_URL_UNPOOLED`. Dla hostów `*.neon.tech` wymuszane jest `sslmode=verify-full`. Lokalna konfiguracja `POSTGRES_*` zostaje. Adres usługi Render wchodzi do istniejącej listy `AUTH_ALLOWED_ORIGINS` ze zmiennej środowiska; w kodzie nie ma na sztywno nazwy hosta.

## Ważne rozbieżności dokumentacji
- Poprzednia wersja tego pliku (2026-11-04) twierdziła, że konta nie istnieją; na aktualnej gałęzi są już zaimplementowane mechanizmy kont, sesji i członkostwa.
- `PRODUCT_SPEC.md` zawiera historyczne zdanie o demonstracyjnym frontendzie i tabeli `households`. To opis stanu z 2026-10-28, a nie bieżącej implementacji.
- `.README.md` jest faktyczną nazwą pliku głównego README; nie zmieniać nazwy bez sprawdzenia odwołań.

## Zasady pracy i uruchamiania
- Przed pracą odczytaj `AGENTS.md`, ten status oraz odpowiednie dokumenty. Procedury agentów są w `.agents/skills/` (project-context, safe-start, change-and-commit); stare instrukcje Copilota usunięto. **Przy każdym commicie sprawdź i uaktualnij odpowiednie pliki Markdown w tym samym commicie**, a jeśli nie wymagają zmiany — odnotuj powód.
- Uruchamiaj z **istniejącego lokalnego repozytorium**. Preferowana lokalizacja na głównym komputerze: `D:\Antek\Repos` (odszukaj katalog repo). Na drugim komputerze sprawdź `C:\Repos` oraz historyczne `C:\repos\expense-tracker`; lokalizacja niepotwierdzona.
- **Używaj bieżącej skonfigurowanej bazy danych i zachowaj jej dane.** Nie twórz nowej bazy na potrzeby PR, nie resetuj wolumenu, nie wykonuj destrukcyjnych migracji bez zgody. Testy CI mają własną izolowaną bazę testową; nie podłączaj do nich bazy użytkownika.
- Przed migracją sprawdź połączenie, aktualną rewizję i kopię zapasową. Szczegóły: `AGENTS.md` i `backend/README.md`.
- Dostęp z telefonu wymaga osobnej konfiguracji HTTPS na każdym komputerze. W sieci domowej udostępniaj tylko port HTTPS. `dev:lan` wystawia proxy Vite przez HTTP i przy lokalnym wyjątku HTTP pozwala obejść kontrolę transportu. [Instrukcja dostępu z telefonu](backend/README.md#dostęp-z-telefonu-przez-https-windows).

## Adapter Anthropic — etap 1 (2026-11-07)

- Dodano oficjalne SDK, ustawienia backendu (domyślnie wyłączone), kontrakt `ReceiptAnalyzer`,
  schemat szkicu i adapter Messages API z walidacją obrazu oraz argumentów narzędzia.
- Szkic nie zapisuje wydatków, dopuszcza brakujące pola i ostrzega o różnicach sum.
  Nie dodano endpointu, zmian React ani migracji. Lokalny Tesseract pozostaje dostępny.
- Weryfikacja: 69 testów backendu bez PostgreSQL przeszło (w tym SDK z mockowanym HTTP),
  Ruff i sprawdzenie formatowania przeszły. Testy wykonano na Pythonie 3.13.5.
- Pierwszy szerszy przebieg miał błędy dwóch testów wymagających konfiguracji PostgreSQL;
  nie uruchamiano wtedy bazy ani migracji. Pełny przebieg z PostgreSQL jest w kontroli z 2026-11-11.
- Nie wykonano płatnych wywołań, pomiarów jakości/kosztu ani weryfikacji lokalnej instalacji.

## Kontrola jakości PR #9 (2026-11-11)

Gałąź `qa/pr9-tests` powstała z `codex/anthropic-receipt-adapter` (`e34d006`). Nie wypychano jej do `main` ani do gałęzi PR. Kod produkcyjny adaptera nie był zmieniany.

Środowisko tej kontroli nie jest komputerem właściciela i nie używa jego bazy. Python 3.13.18 (`uv sync --locked`, zgodnie z `backend/.python-version`). PostgreSQL 16.15 lokalnie, bo Docker i obraz `postgres:18` były niedostępne; testy utworzyły jednorazowe bazy `expense_tracker_test` i `expense_tracker_migration_test`. Node.js 22.23.4 zamiast 24 LTS z README.

Wyniki, które faktycznie wykonano:

- Backend `uv run --locked --python 3.13 pytest -q`: **171 passed, 1 skipped, 2 xfailed**, kod wyjścia 0. Pominięty test to płatny marker `live_anthropic`. Integracyjne testy PostgreSQL weszły w ten przebieg.
- `ruff check .` i `ruff format --check .`: przeszły (`ruff format --check` zgłosił 51 plików już zgodnych).
- Frontend na Node.js 22.23.4: `npm test` **22 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły.

Błąd adaptera, pokryty przez `xfail(strict=True)` w `backend/tests/test_anthropic_transport.py`: odpowiedź HTTP 200, która nie jest poprawnym JSON-em, nie staje się `ReceiptAnalysisError`. Bez nagłówka JSON SDK zwraca surowy tekst, a adapter rzuca `AttributeError`. Przy `Content-Type: application/json` parser SDK rzuca `json.JSONDecodeError`, którego `.doc` trzyma ciało odpowiedzi. Pozostałe sprawdzone ścieżki prawdziwego SDK i `httpx.MockTransport` przeszły, w tym odrzucenie kwot `12.5` i `12,50` bez arytmetyki float, jeden request przy 429/5xx/timeout oraz brak klucza API w publicznym wyjątku i w logach DEBUG. Log DEBUG SDK zawiera natomiast Base64 obrazu; nie wolno go włączać na prywatnych paragonach.

Płatnego wywołania nie było. Właściciel może później uruchomić `backend/scripts/live_anthropic_receipts.py` albo `pytest -m live_anthropic` na własnych zdjęciach z `local_receipts/` (katalog jest w `.gitignore`). Polecenia PowerShell są w `backend/README.md`.

## Poprawki po recenzji PR #9 (2026-11-11)

- Gałąź PR zawiera commit `qa/pr9-tests`, w tym testy SDK z mockowanym HTTP i ręczny skrypt do sprawdzania zdjęć.
- Adapter odrzuca uszkodzone odpowiedzi HTTP 200 bez dołączania ciała odpowiedzi do wyjątku. Rozróżnia błędy dostawcy i sprawdza limit 10 MB Base64 przed wysyłką. Domyślny model to `claude-haiku-5-5`, z możliwością zmiany w `.env`.
- Szkic sygnalizuje różnicę sum także wtedy, gdy już suma znanych pozycji przekracza odczytaną sumę paragonu. Osobne ostrzeżenie wskazuje braki uniemożliwiające sprawdzenie. Brakujące kwoty pozostają puste.
- Lokalnie na Pythonie 3.13.15 `pytest -q` dał **130 zaliczonych, 1 pominięty** (płatny test), **52 odfiltrowane** (PostgreSQL). Oba wcześniejsze `xfail` przeszły bez tego oznaczenia. `ruff check .` przeszedł, a `ruff format --check .` potwierdził format 51 plików. Pełny przebieg PostgreSQL należy do CI. Nie wykonywano płatnych wywołań.

## Najbliższe kroki

Szczegółowa kolejność, zadania i kryteria ukończenia: [Plan: Anthropic API → Render](docs/AI_RECEIPT_AND_RENDER_PLAN.md).

11 listopada 2026 r. uruchomiono [Expense Tracker na Renderze](https://expense-tracker-anzako.onrender.com) na planie Free we Frankfurcie z gałęzi `codex/render-neon` (commit `8440857`). Frontend i API mają wspólny adres HTTPS, a baza działa w Neon. Strona główna, `/health` i model OCR odpowiedziały HTTP 200. Próba logowania z nieprawidłowymi danymi zwróciła HTTP 401. Do sprawdzenia pozostaje założenie konta i zapis przykładowego paragonu z telefonu. [Instrukcja wdrożenia](backend/README.md#wdrożenie-testowe-na-renderze-z-neonem)

Backend obsługuje `DATABASE_URL` dla aplikacji i `DATABASE_URL_UNPOOLED` dla Alembic. Dla hostów Neon sprawdza certyfikat i nazwę hosta. Konfiguracja lokalna nadal może używać `POSTGRES_*`. Przeszły build frontendu, 22 testy frontendu, 14 testów konfiguracji oraz oba sprawdzenia Ruff. Przed wdrożeniem potwierdzono oba połączenia TLS i brak tabel w schemacie `public` bazy docelowej. Po wdrożeniu Neon był na rewizji `15ab3ed915d0`. Generowanie pełnego SQL offline zatrzymało się na migracji `a91c4e7b2d58`, ponieważ odczytuje istniejące dane. Migracje online przeszły podczas uruchamiania usługi.

1. Sprawdzić istniejące lokalne repozytorium, bazę i rewizję Alembic; wykonać kopię zapasową przed migracjami `7f3e0b92a6c4` i `15ab3ed915d0`. Nie nadpisywać lokalnych zmian ani danych.
2. Dodać filtry roku i miesiąca w historii wydatków.
3. Sprawdzić jakość i koszt analizy Anthropic na zestawie polskich paragonów. Endpoint i przycisk „Odczytaj przez AI” są w aplikacji i domyślnie wyłączone. Testowy Render z OCR w przeglądarce już odpowiada; do dokończenia na telefonie zostało założenie konta i zapis przykładowego paragonu. Analiza AI na tym hostingu wymaga osobnego klucza w panelu, nie w repozytorium.

## Historia
- 2026-11-14: poprawki po recenzji odczytu AI. Ciało żądania nie jest czytane przed sesją ani po zbyt dużym `Content-Length`. Pytest z PostgreSQL 16: 211 passed, 1 skipped (płatny test). Ruff przeszedł (54 pliki). Frontend: 27 testów, lint, format i build. Płatnego wywołania nie było.
- 2026-11-14: endpoint analizy paragonu i przycisk „Odczytaj przez AI”. Pytest z PostgreSQL 16: 203 passed, 1 skipped (płatny test). Ruff przeszedł (54 pliki). Frontend na Node.js 22.23.4: 27 testów, lint, format i build. Płatnego wywołania nie było. Nie zmieniano schematu ani bazy właściciela.
- 2026-11-12: przeniesiono wdrożenie Render/Neon na aktualny `main`. Pytest z PostgreSQL 16.15: 185 passed, 1 skipped (płatny test). Ruff przeszedł (52 pliki). Frontend na Node.js 22.23.4: 23 testy, lint, format i build. Płatnego wywołania nie było.
- 2026-11-11: lista wydatków obsługuje starsze odpowiedzi API bez pola `items`. Na Node.js 24.20.0 przeszły 23 testy frontendu, lint, kontrola formatowania i build.
- 2026-11-11: uruchomiono [Expense Tracker na Renderze](https://expense-tracker-anzako.onrender.com) na planie Free we Frankfurcie z gałęzi `codex/render-neon` (commit `8440857`). Frontend i API mają wspólny adres HTTPS, a baza działa w Neon. Strona główna, `/health` i model OCR odpowiedziały HTTP 200. Próba logowania z nieprawidłowymi danymi zwróciła HTTP 401. Do sprawdzenia pozostaje założenie konta i zapis przykładowego paragonu z telefonu.
- 2026-11-11: PR #9 scalono do `main` (`9c58e06`). CI PR-u z PostgreSQL 18 zaliczyło 182 testy backendu i 22 frontendu. Płatny test był pominięty.
- 2026-11-11: kontrola PR #9 na gałęzi `qa/pr9-tests`. Pełne testy backendu z lokalnym PostgreSQL 16.15 (171 passed, 1 skipped, 2 xfailed), Ruff oraz frontend (22 testy, lint, format, build). Dwa xfail opisują błąd odpowiedzi HTTP 200, która nie jest JSON-em. Nie zmieniano kodu produkcyjnego ani bazy właściciela.
- 2026-11-07: scalono PR #8 (OCR w przeglądarce, pozycje, zdjęcia, salda). Pozytywne CI dotyczy gałęzi PR; zapisano plan integracji Anthropic API i późniejszego hostingu Render. Brak zmian w używanej bazie w ramach tego działania.
- 2026-11-06: dodano kategorie pozycji paragonu, ustawienie grupy i raportowanie według pozycji. Lokalnie przeszły 44 testy backendu bez PostgreSQL, 22 testy frontendu, Ruff, ESLint, Prettier i build. Sprawdzono syntetyczny obraz paragonu w Tesseract oraz SQL migracji offline. Pierwszy przebieg CI potwierdził testy zapisu i autoryzacji, a starsza asercja liczby kategorii wymagała aktualizacji.
- 2026-11-06: dodano osobny formularz paragonu, lokalny OCR i migrację zapisu zdjęć. Przeszły 43 testy backendu bez PostgreSQL i 20 testów frontendu. W przeglądarce potwierdzono odczyt syntetycznego paragonu. Weryfikacja zapisu i pobierania na PostgreSQL pozostaje do CI.
- 2026-11-06: dodano odczyt sald i propozycji przelewów dla zatwierdzonych wydatków. Lokalnie przeszło 38 testów backendu bez PostgreSQL i 18 testów frontendu. Testy integracyjne PostgreSQL czekają na CI.
- 2026-11-04: poprzedni status dokumentował etap przed wdrożeniem kont.
- 2026-11-06: audyt zdalnego `main`, synchronizacja instrukcji i statusu; brak lokalnego uruchomienia.
