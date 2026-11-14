# Plan prac: Anthropic API, następnie Render

Status: **etap 1 jest w `main`. 14 listopada 2026 r. kod etapu 2 (zabezpieczony endpoint) i przycisk „Odczytaj przez AI” z etapu 3 są w gałęzi roboczej; analiza pozostaje domyślnie wyłączona i nie była mierzona na prawdziwych paragonach. 11 listopada 2026 r. zapisano testowe wdrożenie OCR w przeglądarce na Renderze z osobną bazą Neon (gałąź `codex/render-neon`); instrukcja jest w `backend/README.md`. Etap 0 na komputerze właściciela, pomiar jakości (etap 4) i włączenie analizy na Renderze pozostają do wykonania, podobnie jak konto testowe i zapis paragonu z telefonu na tym wdrożeniu.** Data decyzji: 2026-11-07. Właściciel projektu wybrał kolejność: najpierw ulepszenie odczytu paragonów przez Anthropic API na istniejącej lokalnej aplikacji, potem testowe wdrożenie internetowe na Render.

## Punkt wyjścia

- PR #8 (commit `0206711294be0bf381a5995c7038a6ed2ae821c7`) został scalony do `main`. Lokalny OCR działa w przeglądarce przez Tesseract.js z polskim modelem. Parser w `frontend/src/receiptText.ts` proponuje sumę, datę, pozycje i kategorie.
- Backend zapisuje obraz oraz potwierdzone pozycje paragonu w PostgreSQL; rozliczenie wydatku nadal jest równe między wskazanych uczestników. Widok sald i proponowanych przelewów już istnieje.
- CI PR #8 (backend, frontend) zakończyło się sukcesem; nie oznacza to potwierdzenia uruchomienia na lokalnym komputerze ani wykonania migracji w używanej bazie.
- Nowe migracje to `7f3e0b92a6c4` (zdjęcia) i `15ab3ed915d0` (pozycje i ustawienie grupy). Przed ich uruchomieniem na istniejącej bazie sprawdzić stan, przeczytać SQL/migracje i wykonać kopię zapasową. Nie używać `docker compose down -v`, nie resetować danych.

## Kolejność i kryteria ukończenia

### 0. Bezpieczna weryfikacja istniejącego środowiska

1. Znaleźć aktualne lokalne repozytorium, sprawdzić `git status`, `git branch`, połączenie z GitHubem i ewentualne zmiany niezatwierdzone.
2. Zweryfikować istniejący wolumen PostgreSQL, połączenie, `alembic current` i kopię zapasową. Przejrzeć nowe migracje przed ewentualnym `alembic upgrade head`; nie tworzyć zastępczej bazy.
3. Uruchomić aplikację z aktualnego katalogu, przetestować logowanie, dodanie wydatku z paragonem, edycję pozycji, dostęp tylko członków grupy i podgląd zdjęcia.
4. Zachować lokalny Tesseract.js jako opcję i punkt odniesienia do testów jakości.

**Gotowe, gdy:** wiadomo, co działa na lokalnym komputerze, jaka rewizja schematu jest aktywna i czy istniejący zapis wydatków jest zachowany.

### 1. Backend: adapter Anthropic bez zmiany bazy

1. Dodać zależność oficjalnego SDK Anthropic i konfigurację: `ANTHROPIC_API_KEY` (sekret tylko w backendzie), `RECEIPT_AI_PROVIDER` (domyślnie `disabled`), `ANTHROPIC_MODEL` (identyfikator zweryfikowany w aktualnej dokumentacji), limity żądania i odpowiedzi. Zaktualizować wyłącznie przykładowe nazwy ustawień w `.env.example`; nigdy prawdziwy klucz.
2. Zdefiniować kontrakt `ReceiptAnalyzer` i Pydantic `ReceiptAnalysis` (np. sklep, data, suma w groszach, lista pozycji, ilość, kwota pozycji, rabat, proponowana kategoria, ostrzeżenia). Pola niepewne lub brakujące muszą dopuszczać `null`; odpowiedź modelu nie jest potwierdzonym wydatkiem.
3. Zaimplementować `AnthropicReceiptAnalyzer` z wysyłką zdjęcia do Anthropic Messages API i walidacją ustrukturyzowanej odpowiedzi. Wspólny kontrakt ma umożliwiać późniejszy adapter Gemini/Mistral/OpenAI.
4. Na początek przygotować test serwisowy na sztucznym paragonie oraz testy z zamockowanym API; brak automatycznych płatnych wywołań w CI.

**Gotowe, gdy:** serwis potrafi na żądanie zwrócić ustrukturyzowany szkic z jednego zdjęcia, bez zapisu w bazie i bez ujawnienia klucza.

### 2. Zabezpieczony endpoint FastAPI

1. Dodać `POST /api/groups/{group_id}/receipts/analyze`. Wymagać zalogowania, aktywnego członkostwa grupy oraz istniejącej ochrony żądań modyfikujących (CSRF/Origin).
2. Akceptować JPG/PNG/WebP; ponownie wykorzystać limity rozmiaru (maks. 10 MB) i pikseli (maks. 25 MP) oraz weryfikację rzeczywistego formatu. Dodatkowo kontrolować timeout, rozmiar odpowiedzi i liczbę prób.
3. Dodać limity liczby wywołań na użytkownika, obsługę błędów API (timeout, 429, brak kredytów, niedostępność), bezpieczne komunikaty oraz minimalne metryki użycia tokenów i kosztów, **bez logowania obrazu, tekstu paragonu ani sekretów**.
4. Zweryfikować testami: nieautoryzowany użytkownik, inna grupa, zły obraz, za duży plik, błąd modelu, niepoprawny JSON, błędne sumy i ponowne zapytania. Nie dopuszczać do nieograniczonych automatycznych retry.

**Gotowe, gdy:** analiza jest bezpiecznie wywoływana przez backend, a awaria AI nie modyfikuje wydatków ani sald.

14 listopada 2026 r. endpoint, członkostwo, limity i mapowanie błędów są w kodzie. Awaria AI nie zapisuje wydatku. Nie dodano migracji.

### 3. React: opcjonalne „Analizuj przez AI”

1. W istniejącym formularzu „Dodaj z paragonu” dodać osobny przycisk `Analizuj przez AI` obok lokalnego `Odczytaj paragon`. Nie wysyłać zdjęć do chmury automatycznie.
2. Przed pierwszym wywołaniem czytelnie poinformować, że zdjęcie zostanie wysłane do Anthropic. Użytkownik świadomie uruchamia przesyłanie.
3. Ujednolicić wynik lokalnego OCR i Claude na poziomie szkicu: sumę, datę, pozycje i kategorie prezentować w tym samym edytowalnym formularzu. Zaznaczać brakujące/niepewne pola.
4. Sprawdzać kwoty jako całkowite grosze; nie ukrywać różnicy między sumą pozycji a sumą paragonu. Zapis zdjęcia, pozycji i wydatku dopiero po świadomym zatwierdzeniu użytkownika.

**Gotowe, gdy:** użytkownik może wybrać lokalny OCR albo AI, poprawić rezultat i bezpiecznie zapisać wydatek.

14 listopada 2026 r. formularz ma przycisk „Odczytaj przez AI” (taka jest etykieta w interfejsie) obok „Odczytaj paragon”. Wynik wypełnia istniejący szkic. Zapis nadal wymaga zatwierdzenia.

### 4. Pomiar jakości i kosztu

1. Przygotować 20–30 reprezentatywnych, zanonimizowanych zdjęć polskich paragonów: różne sklepy, rabaty, produkty ważone, niewyraźne zdjęcia; referencyjny odczyt ręczny.
2. Porównać lokalny Tesseract i Claude na tych samych danych: poprawność sumy, daty, liczby produktów, kwot, rabatów i kategorii; odnotować pola nierozpoznane.
3. Rejestrować tokeny i koszt, kontrolować pozostałe 5 USD kredytów. Model i cena nie są na stałe wpisane do planu — weryfikujemy je przed implementacją.
4. Wybrać domyślny sposób odczytu na podstawie jakości, kosztu i prywatności; zachować możliwość wyłączenia chmurowego AI.

**Gotowe, gdy:** decyzja jest oparta na pomiarach, nie na samym wrażeniu z pojedynczego zdjęcia.

### 5. Dopiero potem: testowe wdrożenie na Render

1. Rozdzielić konfiguracje `development` i `production`; zbudować React do statycznych zasobów i uruchamiać FastAPI za HTTPS pod jedną domeną. Nie udostępniać publicznie dev-serwera Vite.
2. Przygotować testowe środowisko Render oraz zewnętrzną bazę PostgreSQL, np. Neon (aktualne darmowe limity i warunki zweryfikować tuż przed wdrożeniem). Zastosować migracje **wyłącznie** na odrębnej bazie testowej hostingu. Nie kopiować automatycznie lokalnych prywatnych danych.
3. Skonfigurować w panelu hostingu sekrety Anthropic, produkcyjne ciasteczka sesyjne, dozwolone originy, HTTPS, kopie zapasowe, monitoring i limity wydatków.
4. Przed publikacją danych produkcyjnych ocenić przeniesienie zdjęć z PostgreSQL BYTEA do prywatnego magazynu obiektowego (np. R2), bo obrazy szybko zużywają miejsce w małej bazie. Migrację planować oddzielnie, bez utraty starych plików.
5. Przetestować logowanie i uprawnienia między grupami, przesyłanie zdjęcia, odczyt AI, zapis, ponowne otwarcie oraz działanie z telefonu poza Wi-Fi.

11 listopada 2026 r. uruchomiono wcześniejszy wariant tego etapu: statyczny frontend i API pod jednym adresem HTTPS, baza Neon oraz originy ze zmiennej `AUTH_ALLOWED_ORIGINS`. Nie obejmuje on jeszcze analizy Anthropic, kopii zapasowych ani pełnego sprawdzenia z telefonu.

**Gotowe, gdy:** testowa aplikacja działa przez publiczny HTTPS, a lokalna instalacja i jej dane pozostają nietknięte.

## Zasady i zakres poza pierwszą iteracją

- Nie przebudowujemy teraz całego formularza, bazy i algorytmu rozliczeń. Pierwsza integracja AI służy **odczytowi szkicu**, nie automatycznemu zatwierdzaniu.
- Dokładne rozliczanie produktów między osobami, złożone rabaty i rejestrowanie spłat pozostają osobnymi funkcjami. Wyniku AI nie wolno używać jako źródła prawdy dla sald bez walidacji i potwierdzenia.
- Obecny lokalny Tesseract działa bez wysyłania zdjęć do dostawcy. Anthropic to **opcjonalny** zewnętrzny transfer danych. Przed uruchomieniem produkcyjnym trzeba udokumentować zasady prywatności, retencję i zgodę użytkownika.
- `DATABASE_DESIGN.md` opisuje też przyszły model tabel i przechowywania plików; nie traktujemy planowanych tabel jako już wdrożonych.
- Dokumentacja objęta tym planem: `PROJECT_STATUS.md`, `PRODUCT_SPEC.md` i `.README.md`. `AGENTS.md`, `DATABASE_DESIGN.md` oraz README backend/frontend nie wymagają zmian przy samym zapisie roadmapy; zaktualizujemy je przy faktycznych zmianach architektury, schematu lub sposobu uruchamiania.

## Pierwsze konkretne zadanie

Zweryfikować lokalne repozytorium i aktywną bazę, zabezpieczyć dane, a następnie wykonać mały PR zawierający wyłącznie konfigurację Anthropic, interfejs `ReceiptAnalyzer`, adapter i testy z mockami — bez zmian schematu bazy i bez zmian w frontendzie.


## Realizacja etapu 1 — 2026-11-07

Dodano konfigurację, kontrakt, adapter i testy z mockami; szczegóły ustawień w
`backend/README.md`. Model `claude-haiku-4-5` sprawdzono w aktualnej dokumentacji.
Pierwsze sprawdzenie etapu 1 (2026-11-07): 69 testów bez PostgreSQL, Ruff i formatowanie
przeszły. Nie wykonywano wtedy wywołań płatnych.

Kontrola QA 2026-11-11 na gałęzi `qa/pr9-tests` (Python 3.13.18, lokalny PostgreSQL 16.15
zamiast obrazu `postgres:18`, Node.js 22.23.4): pełne `pytest -q` dało 171 passed, 1 skipped,
2 xfailed; Ruff i formatowanie przeszły; frontend 22 testy, lint, Prettier i build przeszły.
Dwa xfail to błąd odpowiedzi HTTP 200, która nie jest JSON-em. Płatnego wywołania nie było.
Skrypt `backend/scripts/live_anthropic_receipts.py` i marker `live_anthropic` pozwalają
właścicielowi później sprawdzić własne zdjęcia z ignorowanego katalogu `local_receipts/`.
Etap 0 na komputerze właściciela pozostaje niezweryfikowany. Nie zmieniano schematu.
Poprawki PR #9 obsługują uszkodzoną odpowiedź HTTP 200, rozróżniają błędy dostawcy
i sprawdzają limit Base64 przed wysyłką. Aktualny model domyślny i jego źródło
opisuje [README backendu](../backend/README.md#opcjonalny-adapter-anthropic-etap-1).
14 listopada 2026 r. dodano `POST /api/groups/{group_id}/receipts/analyze`,
`GET /api/capabilities` i przycisk „Odczytaj przez AI” obok lokalnego Tesseracta.
Szkic nie zapisuje wydatku. Testy używają fałszywego analizatora; marker `live_anthropic`
zostaje pomijany. Następny zakres to etap 4: pomiar jakości i kosztu na własnych zdjęciach.
