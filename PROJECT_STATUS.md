# Expense Tracker — stan projektu

Aktualizacja dokumentacji: 2026-11-28. Gałąź `cursor/balance-entries-debts-48f7` nie jest scalona z `main`. Nie ruszano bazy właściciela. Migracja `e6a1c9d84f20` jest tylko w repozytorium; przed jej uruchomieniem na używanej bazie potrzebna jest kopia. Na Renderze `alembic upgrade head` odpala się przy starcie usługi.

## Długi i spłaty w jednej tabeli (2026-11-28)

Zakładka „Rozliczenia” zapisuje dwa rodzaje wpisów w `balance_entries`: dług (`debt`) i spłatę (`settlement`). Stronami są uczestnicy grupy, także bez konta. Saldo jest liczone w locie i nic nie jest zapisywane jako suma: wydatki + długi − spłaty. Dług od A do B (A jest winien B) obniża saldo A i podnosi saldo B. Spłata działa jak dotychczas: podnosi saldo płatnika i obniża saldo odbiorcy. Anulowanie zostawia wiersz. Proponowane przelewy biorą się z tych sald.

- Kwota jest całkowitą liczbą groszy, większą od zera i nie większą niż 99 999 999 999. Dług nie ma limitu proponowanego przelewu. Spłata nadal nie może przekroczyć bieżącej propozycji przelewu od płatnika do odbiorcy (issue #19 bez zmian).
- Nowy wpis nie przyjmuje osoby wycofanej.
- Gdy jedna strona nie ma konta, zapisuje i anuluje strona z kontem albo właściciel. Między dwoma kontami: płatnik, odbiorca albo właściciel. Inny członek dostaje 403. Osoba spoza grupy dostaje 404.
- Formularz ma wybór „Dług” albo „Spłata”, obie aktywne osoby, kwotę, datę i opcjonalną notatkę. Nie ma nazwy ani kategorii. Zniknął komunikat o dwóch kontach. Historia pokazuje rodzaj i anulowanie. Poniżej 700 px pola są w jednej kolumnie, a przyciski rodzaju mają wysokość dotykową.
- Data mieści się między 2000-01-01 a rokiem od dzisiaj. Złe kwoty i daty wracają po polsku. Lista ma domyślnie 50 i najwyżej 100 wpisów. Drugie wysłanie formularza w tej samej chwili nie idzie drugi raz. CSRF zostaje.

Migracja `e6a1c9d84f20` zmienia nazwę `settlements` na `balance_entries`, dopisuje `kind` (istniejące wiersze to `settlement`) i zamienia konta stron na uczestników powiązanych z tymi kontami w tej grupie. Gdy strony nie da się zmapować, podniesienie się wycofuje i zostawia starą tabelę. Cofnięcie odmawia pracy, gdy jest dług albo strona bez konta, i nie kasuje tych wierszy. Pusta tabela przechodzi w obie strony. Spłata, której obie strony mają konto, wraca przy cofnięciu do `payer_user_id` i `receiver_user_id`.

Weryfikacja na jednorazowym PostgreSQL 16 (pakiet Ubuntu, nie baza właściciela), Python 3.13.18 (`uv sync --locked`). Node.js 22.23.4.

- `uv run ruff check .` i `uv run ruff format --check .`: przeszły (62 pliki).
- `uv run pytest -q`: **307 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było. Przebieg obejmował testy PostgreSQL, w tym migrację `e6a1c9d84f20` w górę i w dół, obecność nazw constraintów i indeksów `balance_entries` (PostgreSQL 18 może dodać własne `NOT NULL`), uczestnika z innej grupy oraz sumę sald równą zero po wydatku trzech osób i po długu.
- Frontend: `npm test` **51 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły. Test etykiet sprawdza „Anulowany” przy długu i „Anulowana” przy spłacie.

W przeglądarce, na jednorazowej bazie tej weryfikacji (nie baza właściciela), przy szerokości 390 px formularz pokazał „Dług” i „Spłatę” oraz osoby Antek i Gabi, w tym osobę bez konta. Dług 10,00 zł od Gabi do Antka dał +10,00 zł i −10,00 zł. Spłata 15,00 zł została odrzucona komunikatem o 10,00 zł, widocznym nad przyciskiem, a salda zostały. Anulowanie wróciło do zera. Pola były w jednej kolumnie, bez poziomego przewijania. Telefonu właściciela nie używano.

## Spłaty w zakładce „Rozliczenia” (2026-11-27, zastąpione 2026-11-28)

**Zastąpione przez sekcję „Długi i spłaty w jednej tabeli” z 2026-11-28.** Ten akapit nie opisuje bieżącego zachowania. Tego dnia stronami spłaty były konta, osoba bez konta nie mogła być płatnikiem ani odbiorcą, a formularz nazywał się „Dodaj spłatę”. Od 2026-11-28 stronami są uczestnicy (także bez konta), a formularz wybiera „Dług” albo „Spłatę”.

Członek grupy mógł wtedy zapisać spłatę: kto oddał pieniądze, komu, ile groszy, jakiego dnia i z opcjonalną notatką. Nieanulowana spłata zwiększała saldo uczestnika powiązanego z kontem płatnika i zmniejszała saldo uczestnika powiązanego z odbiorcą. Proponowane przelewy liczyły się od tych sald. Anulowanie zostawiało wiersz i przywracało saldo.

- Kwota była całkowitą liczbą groszy. Serwis odrzucał kwotę większą niż bieżąca propozycja przelewu od płatnika do odbiorcy, w tym spłatę między osobami, których ta lista nie łączy. Ten limit kwoty spłaty obowiązuje nadal.
- Zapisać i anulować mógł płatnik, odbiorca albo właściciel grupy. Inny członek dostawał 403. Osoba spoza grupy dostawała 404. Identyfikator grupy z adresu był sprawdzany przez członkostwo sesji.
- W interfejsie przy propozycji było „Oznacz jako spłacone” (cała kwota, po potwierdzeniu). Formularz nazywał się „Dodaj spłatę”, przyjmował złote jako tekst i zamieniał je na grosze bez arytmetyki float. Lista pokazywała ostatnie spłaty i anulowanie, gdy serwer na to pozwalał.
- Stronami spłaty były konta w grupie. Osoba bez konta zostawała w saldzie, ale nie była płatnikiem ani odbiorcą spłaty. To zdanie zostało zastąpione 2026-11-28.
- Nie było edycji spłaty ani klucza chroniącego przed podwójnym wysłaniem tego samego żądania. Korekta to anulowanie i nowy zapis. To nadal obowiązuje.

Po recenzji tamtego PR formularz zaczynał od pierwszej propozycji przelewu, a ta sama osoba po obu stronach dostawała komunikat, że to muszą być różne osoby. Zła kwota (zero, ujemna, ułamek, wartość logiczna) i data spoza zakresu 2000-01-01 do roku od dzisiaj wracały po polsku; ten komunikat zostaje. Lista miała najwyżej 50 wierszy, a `limit` od 1 do 100; drugie wysłanie w tej samej chwili nie szło drugi raz do serwera. Klucza idempotencji nie dodano. Gdy salda nie sumują się do zera, odpowiedź ma polski komunikat i status 500, a log zawiera identyfikator grupy bez kwot i nazw. Limit kwoty spłaty wobec bieżącej propozycji przelewu zostaje bez zmian.

Weryfikacja na jednorazowym PostgreSQL 16 (pakiet Ubuntu, nie baza właściciela), Python 3.13.18 (`uv sync --locked`). Node.js 22.23.4 zamiast 24 z README.

- `uv run ruff check .` i `uv run ruff format --check .`: przeszły (61 plików).
- `uv run pytest -q`: **301 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było. Przebieg obejmował testy PostgreSQL, w tym migrację `d4b7e2a91c58` w górę i w dół oraz zachowanie istniejącej grupy.
- Frontend: `npm test` **48 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły.

W przeglądarce, na jednorazowej bazie tej weryfikacji (nie baza właściciela), wydatek 10,00 zł podzielony po równo pokazał Antek +5,00 zł i Ala −5,00 zł oraz przelew 5,00 zł. Spłata 2,50 zł zmieniła to na +2,50 zł i −2,50 zł. Anulowanie przywróciło 5,00 zł. „Oznacz jako spłacone” wyzerowało salda i listę przelewów. Przy szerokości około 408 px (okno nie zeszło do 390 px) pola i przyciski były w jednej kolumnie i dało się z nich korzystać. Telefonu właściciela nie używano.

## Odczyt AI: tolerancyjna normalizacja szkicu (2026-11-15)

„Odczytaj przez AI” nie odrzuca już całego szkicu, gdy model odda jedno pole w złym formacie. Przed ścisłą walidacją `ReceiptAnalysis` funkcja `normalize_raw_draft` poprawia surowy argument narzędzia `receipt_draft`. Wynik nadal jest tylko szkicem: endpoint nic nie zapisuje, a wydatek powstaje dopiero po zatwierdzeniu formularza.

- Ilość: przecinek zamienia się na kropkę, a jednostki i odstępy odpadają (`0,535 kg`, `2 szt`, `1x`). Ilość, której nie da się tak odczytać, staje się `null` i dostaje ostrzeżenie.
- Kwoty `amount_minor`, `total_minor` i `discount_minor` wychodzą jako całkowite grosze albo `null`. Sam napis cyfr (`1299`, `12`) i napis `1299.0` są groszami. Przecinek, znacznik `zł`/`zl`/`PLN` oraz kropka z prawdziwą częścią ułamkową (`12,0`, `12 zł`, `12.00`, `12,99`) są złotymi i przez `Decimal` zamieniają się na grosze (`1200`, `1200`, `1200`, `1299`). Spacja tysięcy bez części ułamkowej (`1 299`) zostaje pusta. Każdy float dostaje ostrzeżenie: całkowity float zostaje groszami (`12.0` to 12), ułamkowy float nie jest mnożony i zostaje pusty.
- Osobna ujemna linia po produkcie obniża jego `amount_minor` o wartość bezwzględną i dopisuje ją do `discount_minor`, także gdy linii jest kilka. Cena nie schodzi poniżej zera. Gdy suma pozycji już równa się `total_minor`, linia jest pomijana i powstaje ostrzeżenie, bez drugiego odejmowania. Linia bez poprzedniej ceny albo bez poprzedniego produktu jest pomijana. Ujemne pole `discount_minor` na tej samej pozycji staje się dodatnie i nie obniża ceny drugi raz. Ujemna suma zostaje pusta.
- Waluta `zł`, `zl` i `PLN` z odstępami staje się `PLN`. Inna waluta to `null` i ostrzeżenie.
- Brakujący klucz to `null`, brak `warnings` to `[]`. Pusty napis to `null`. Nazwa dłuższa niż 200 znaków jest skracana. Data przyjmuje `YYYY-MM-DD`, `D.M.YYYY` i `D-M-YYYY`, także bez zera na początku (`7.11.2026`); inna data to `null` i ostrzeżenie. Ponad 200 pozycji albo 50 ostrzeżeń jest obcinane z ostrzeżeniem. Nieznane klucze odpadają.
- Ścisły model zostaje bramką, a grosze zostają `StrictInt`. Gdy szkic po normalizacji nadal jest niezgodny, użytkownik widzi „AI zwróciło niepoprawny szkic paragonu.”
- Log ma `receipt_ai_normalized` z nazwami pól i licznikami oraz, przy błędzie walidacji, `receipt_ai_invalid` z lokalizacją i typem (na przykład `items.3.quantity string_pattern_mismatch`). Nie zapisuje kwot, nazw, obrazu ani klucza.
- Prompt i opisy pól w schemacie narzędzia wymieniają każde pole, grosze, ilość bez jednostek, rabat przy poprzednim produkcie, wagę i linię `2 x 3,49`.

Weryfikacja na jednorazowym PostgreSQL 16.15 (pakiet Ubuntu, nie baza właściciela), Python 3.13.18 (`uv sync --locked`):

- `uv run ruff check .` i `uv run ruff format --check .`: przeszły (58 plików).
- `uv run pytest -q`: **291 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było.
- Frontendu nie zmieniano, więc testów frontendu nie uruchamiano.

Nie sprawdzano jakości na prawdziwych paragonach. Normalizacja nie dopisuje nieczytelnych pól. `AGENTS.md` i `DATABASE_DESIGN.md` nie wymagały zmiany: zasady groszy i brak migracji zostają.

## Stan z 2026-11-14

Gałąź `cursor/item-split-d14b` łączy podział paragonu według pozycji z odczytem przez AI z `main` (`1e3b5bc`). Nie ruszano bazy właściciela. Migracja `9f2c6b18e4a7` jest tylko w repozytorium; przed jej uruchomieniem na używanej bazie potrzebna jest kopia.

Weryfikacja po połączeniu z `main` (`1e3b5bc`) i testami `qa/pr13-tests`, na jednorazowym PostgreSQL 16.15 (to nie jest baza właściciela). Python 3.13.18 (`uv sync --locked`). Node.js 22.23.4 zamiast 24 z README. Alembic ma jedną głowę: `9f2c6b18e4a7`.

- `uv run --locked --python 3.13 ruff check .` i `ruff format --check .`: przeszły (format: 56 plików zgodne).
- `uv run --locked --python 3.13 pytest -q`: **227 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było. Przebieg obejmował testy PostgreSQL, w tym migrację w górę i w dół.
- Frontend: `npm test` **39 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły. Po przeglądzie wykres kategorii dopasowuje wycinki do kwoty wydatku.
- W przeglądarce, na jednorazowej bazie tej weryfikacji, edycja paragonu 2,50 zł (chleb 1,00 zł tylko dla Ja, mleko 2,00 zł wspólne) pokazała 1,67 zł i 0,83 zł. Po przypisaniu mleka tylko Ali podgląd zmienił się na 0,83 zł i 1,67 zł, zapis utrzymał wybór, a „Rozliczenia” pokazały +1,67 zł i −1,67 zł oraz przelew 1,67 zł. Układ przy szerokości 390 px mieścił pola osób.

## Kontrola jakości PR #13 (2026-11-14)

Gałąź `qa/pr13-tests` powstała z `cursor/item-split-d14b` (`ceb9a61`). Nie wypychano jej do `main` ani do gałęzi PR. Kodu produkcyjnego nie zmieniano. To nie jest komputer właściciela i nie jest jego baza. PostgreSQL 16.15 lokalnie, Python 3.13.18 (`uv sync --locked`), Node.js 22.23.4.

Na jednorazowej bazie z wydatkiem zapisanym przed migracją `9f2c6b18e4a7`:

- Podniesienie zostawiło stary wydatek jako `equal`, razem z pozycjami i udziałami. Cofnięcie bez podziału według pozycji zachowało te dane. Ponowne podniesienie też.
- Cofnięcie zostało odrzucone, gdy wydatek miał tryb `items`, gdy został sam wiersz przypisania przy trybie `equal`, oraz gdy były oba. Komunikat: `Cannot downgrade while item splits are stored`. Rewizja i dane zostały.
- Po skasowaniu przypisań i przywróceniu `equal` cofnięcie i ponowne podniesienie zachowały pozycje i grosze.

W działającej aplikacji (właściciel, członek bez prawa edycji i konto spoza grupy; w grupie także osoba bez konta):

- Paragon z rabatem 50 gr dla trzech osób dał 175, 87 i 88 gr. Zmiana przypisań przeliczyła udziały. Anulowanie zdjęło kwotę z sald i zostawiło przypisania przy historii.
- W przeglądarce nowy paragon 2,50 zł (chleb 1,00 zł tylko dla Antka, mleko 2,00 zł wspólne z Alą) pokazał 0,83 zł i 1,67 zł, bo Ala jest wcześniej na liście uczestników. Po przypisaniu mleka tylko Ali podgląd zmienił się na 1,67 zł i 0,83 zł. „Rozliczenia” po zapisie: Ala −2,66 zł, Ja +1,00 zł z etykietą osoby wycofanej, Antek −0,84 zł, Bartek +2,50 zł. Po anulowaniu wróciły poprzednie salda. Wycofanie Bartka zostawiło go w rozliczeniach z +2,50 zł i tą samą etykietą.
- Wydatek sprzed migracji, po zmianie na podział pozycji, dał 200 gr i 100 gr. Osoby powiązanej z kontem nie da się wycofać. Nowy wydatek nie przyjmuje osoby wycofanej.
- API odrzuciło osobę spoza składu wydatku, osobę z innej grupy, identyfikator konta spoza grupy, losowy identyfikator, puste i podwójne przypisanie, złą liczbę przypisań, obce pola `item_id`, `position` i `expense_id`, kwoty float, bool i tekst, ujemną pozycję oraz sumę pozycji zero. Nieudany zapis nie zmienił wydatku. Konto spoza grupy dostało 404, a członek bez prawa edycji 403. Przyciski „Edytuj” i „Anuluj” są na liście także dla tej osoby, ale pozostają wyłączone, gdy `can_edit` jest fałszem.

Nie znaleziono błędu w groszach, saldach, walidacji ani migracji. Podział według sztuk i osobny wybór równego rabatu ogólnego nadal nie są w tej zmianie.

Wyniki tej kontroli, które faktycznie wykonano:

- `ruff check .` i `ruff format --check .`: przeszły (54 pliki).
- `pytest -q`: **201 passed, 1 skipped**. Pominięty test to płatny `live_anthropic`. Płatnego wywołania nie było.
- Frontend na Node.js 22.23.4: `npm test` **33 passed, 0 failed**, `npm run lint`, `npm run format:check` i `npm run build` przeszły.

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
- Migracje obejmują grupy, uczestników, wydatki, unikalność aktywnych nazw, rodzaj `personal`, budżet miesięczny, równy podział wydatku, konta/członkostwa, zdjęcia, pozycje paragonu, przypisania pozycji (`9f2c6b18e4a7`), spłaty (`d4b7e2a91c58`) oraz przemianowanie ich na `balance_entries` z rodzajem dług/spłata (`e6a1c9d84f20`). Migracje istnieją w repozytorium — ich wykonanie na bieżącej bazie właściciela wymaga osobnego sprawdzenia i kopii.
- Frontend React/TypeScript/Vite: ekrany sesji, grup, wydatków, budżetu, równego podziału i podziału według pozycji; API w `frontend/src/api.ts`.
- Testy backendu w `backend/tests/`, testy frontendu w `frontend/src/*.test.ts`, CI w `.github/workflows/ci.yml`.
- Specyfikacja produktu: `PRODUCT_SPEC.md`; projekt danych: `DATABASE_DESIGN.md`; uruchamianie: `.README.md`, `backend/README.md`, `frontend/README.md`.
- Zakładka „Rozliczenia” pokazuje salda osób i proponowane przelewy na podstawie wszystkich zatwierdzonych wydatków grupy oraz nieanulowanych długów i spłat. Przy podziale według pozycji korzysta z końcowych groszy zapisanych w `equal_shares`. Wpis między dwoma kontami zapisuje i anuluje płatnik, odbiorca albo właściciel. Gdy jedna strona nie ma konta, robi to strona z kontem albo właściciel.
- „Dodaj z paragonu” odczytuje polski tekst w przeglądarce (Tesseract) albo, gdy backend ma włączone Anthropic, przyciskiem „Odczytaj przez AI”. Oba wyniki trafiają do tego samego edytowalnego formularza. Po zatwierdzeniu zapisuje zdjęcie i pozycje w PostgreSQL. Sam odczyt AI nic nie zapisuje. Raport sumuje pozycje według kategorii. Członkowie grupy mogą podejrzeć zdjęcie przy wydatku.
- Gdy paragon ma pozycje, formularz pozwala wybrać „Podział według pozycji”. Pozycja dzieli się równo między zaznaczone osoby (domyślnie wszystkich uczestników wydatku). Resztę groszy dostają pierwsze osoby na liście. Różnica kwoty wydatku i sumy pozycji rozchodzi się proporcjonalnie, metodą największej reszty. Przypisania są w `receipt_item_assignments`. Ponowny odczyt, także przez AI, zachowuje przypisania pozycji o tej samej nazwie. Wykres „Na co wydajecie?” rozdziela kwotę wydatku między kategorie tą samą metodą, więc wycinki sumują się do kwoty miesiąca także wtedy, gdy suma pozycji jest inna.
- Podział według sztuk i synchronizacja offline pozostają do wdrożenia. Osobny wybór równego albo proporcjonalnego rabatu ogólnego nie jest w interfejsie; wdrożona różnica sumy jest zawsze proporcjonalna do sumy pozycji. Długi i spłaty są wdrożone. Stroną wpisu może być osoba bez konta. Limit kwoty spłaty nadal jest bieżącą propozycją przelewu (issue #19).
- `backend/src/expense_tracker/render_app.py` serwuje zbudowany `frontend/dist` pod tym samym adresem co API. Aplikacja może połączyć się przez `DATABASE_URL` (pula), a Alembic przez `DATABASE_URL_UNPOOLED`. Dla hostów `*.neon.tech` wymuszane jest `sslmode=verify-full`. Lokalna konfiguracja `POSTGRES_*` zostaje. Adres usługi Render wchodzi do istniejącej listy `AUTH_ALLOWED_ORIGINS` ze zmiennej środowiska; w kodzie nie ma na sztywno nazwy hosta.

## Ważne rozbieżności dokumentacji
- Poprzednia wersja tego pliku (2026-11-04) twierdziła, że konta nie istnieją; na aktualnej gałęzi są już zaimplementowane mechanizmy kont, sesji i członkostwa.
- `PRODUCT_SPEC.md` zawiera historyczne zdanie o demonstracyjnym frontendzie i tabeli `households`. To opis stanu z 2026-10-28, a nie bieżącej implementacji.
- `.README.md` jest faktyczną nazwą pliku głównego README; nie zmieniać nazwy bez sprawdzenia odwołań.

## Zasady pracy i uruchamiania
- Przed pracą przeczytaj [Decyzje i ustalenia (#17)](https://github.com/Anzako/expense-tracker/issues/17): wspólne, niezależne od gałęzi źródło decyzji.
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
- 2026-11-28: poprawki po recenzji PR #20. Sekcja spłat z 27.11 jest oznaczona jako zastąpiona. Diagram bazy łączy `BALANCE_ENTRIES` z uczestnikami. Anulowany dług czyta się „Anulowany”. Pytest z PostgreSQL 16: 307 passed, 1 skipped (płatny test). Ruff przeszedł (62 pliki). Frontend: 51 testów, lint, format i build. Logiki, migracji i uprawnień nie zmieniano. Płatnego wywołania nie było. Bazy właściciela nie ruszano.
- 2026-11-28: długi i spłaty w `balance_entries`. Migracja `e6a1c9d84f20` przenosi strony z kont na uczestników. Pytest z PostgreSQL 16: 305 passed, 1 skipped (płatny test). Ruff przeszedł (62 pliki). Frontend na Node.js 22.23.4: 51 testów, lint, format i build. W przeglądarce przy 390 px dług, odrzucona nadpłata i anulowanie zadziałały na jednorazowej bazie. Płatnego wywołania nie było. Bazy właściciela nie ruszano. Limitu kwoty spłaty wobec propozycji przelewu nie zmieniano.
- 2026-11-28: połączono `main` (`a96076b`, PR #18) z gałęzią spłat. Zostają i obowiązek czytania issue #17, i opis spłat. Limitu kwoty wobec propozycji przelewu nie zmieniano. Po połączeniu ruff przeszedł (61 plików), a pytest dał 301 passed, 1 skipped (płatny test). Kodu spłat nie zmieniano. Płatnego wywołania nie było. Bazy właściciela nie ruszano.
- 2026-11-27: w `AGENTS.md`, `.README.md` i w „Zasadach pracy” dopisano obowiązek czytania issue #17 oraz sprawdzenia otwartych issues i PR przed pracą. Kodu, testów i bazy nie ruszano.
- 2026-11-27: poprawki spłat po recenzji. Formularz zaczyna od propozycji przelewu, złe kwoty i daty są po polsku, lista ma limit, a niespójne saldo nie kończy się nieobsłużonym błędem. Pytest z PostgreSQL 16: 301 passed, 1 skipped (płatny test). Ruff przeszedł (61 plików). Frontend na Node.js 22.23.4: 48 testów, lint, format i build. Płatnego wywołania nie było. Bazy właściciela nie ruszano. Limitu kwoty wobec propozycji przelewu nie zmieniano.
- 2026-11-27: spłaty w „Rozliczeniach”. Migracja `d4b7e2a91c58` dodaje pustą tabelę `settlements`. Pytest z PostgreSQL 16: 296 passed, 1 skipped (płatny test). Ruff przeszedł (61 plików). Frontend na Node.js 22.23.4: 45 testów, lint, format i build. Płatnego wywołania nie było. Bazy właściciela nie ruszano.
- 2026-11-15: osobna linia rabatu obniża cenę poprzedniej pozycji, a napisy `12,0` i `12 zł` są złotymi. Pytest z PostgreSQL 16.15: 291 passed, 1 skipped (płatny test). Ruff przeszedł (58 plików). Płatnego wywołania nie było. Bazy właściciela nie ruszano.
- 2026-11-15: normalizacja szkicu AI przed ścisłą walidacją. Pytest z PostgreSQL 16.15: 265 passed, 1 skipped (płatny test). Ruff przeszedł (58 plików). Frontendu nie zmieniano. Płatnego wywołania nie było. Bazy właściciela nie ruszano. Migracji nie dodano.
- 2026-11-14: połączono testy kontroli PR #13 oraz `main` z odczytem przez AI. Pytest z PostgreSQL 16.15: 227 passed, 1 skipped. Frontend: 39 testów, lint, format i build. Jedna głowa Alembic: `9f2c6b18e4a7`. Płatnego wywołania nie było. Bazy właściciela nie ruszano.
- 2026-11-14: poprawki po recenzji odczytu AI. Ciało żądania nie jest czytane przed sesją ani po zbyt dużym `Content-Length`. Pytest z PostgreSQL 16: 211 passed, 1 skipped (płatny test). Ruff przeszedł (54 pliki). Frontend: 27 testów, lint, format i build. Płatnego wywołania nie było.
- 2026-11-14: endpoint analizy paragonu i przycisk „Odczytaj przez AI”. Pytest z PostgreSQL 16: 203 passed, 1 skipped (płatny test). Ruff przeszedł (54 pliki). Frontend na Node.js 22.23.4: 27 testów, lint, format i build. Płatnego wywołania nie było. Nie zmieniano schematu ani bazy właściciela.
- 2026-11-14: kontrola PR #13 na gałęzi `qa/pr13-tests`. Pytest z PostgreSQL 16.15: 201 passed, 1 skipped (płatny test). Frontend: 33 testy, lint, format i build. Błędu produktu nie znaleziono. Bazy właściciela nie ruszano. Płatnego wywołania nie było.
- 2026-11-14: podział paragonu według pozycji. Migracja `9f2c6b18e4a7` nie zmienia istniejących wydatków `equal`. Pytest z PostgreSQL 16.15: 197 passed, 1 skipped. Frontend: 31 testów, lint, format i build. Wykres kategorii sumuje się do kwoty wydatku także przy różnicy pozycji. Płatnego wywołania nie było. Bazy właściciela nie ruszano.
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
