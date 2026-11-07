# Expense Tracker — stan projektu

Aktualizacja dokumentacji: 2026-11-07. PR #8 z gałęzi `codex/receipt-ocr` został scalony do `main` jako commit `0206711294be0bf381a5995c7038a6ed2ae821c7`. CI PR #8 zakończyło się sukcesem (backend i frontend). Nie sprawdzono w tej rozmowie lokalnej bazy i nie uruchamiano na niej migracji.

## Potwierdzone w kodzie repozytorium
- Backend: FastAPI, `/health`, API grup, uczestników i wydatków, rejestracja/logowanie, sesje i kontrola członkostwa; pliki `auth_api.py`, `auth_service.py`, `auth_dependencies.py`, `access.py`.
- PostgreSQL 18 przez `compose.yaml` (tylko usługa `db`); konfiguracja z lokalnego `.env`; SQLAlchemy i Alembic.
- Migracje obejmują grupy, uczestników, wydatki, unikalność aktywnych nazw, rodzaj `personal`, budżet miesięczny, równy podział wydatku oraz konta/członkostwa. Migracje istnieją w repozytorium — ich wykonanie na bieżącej bazie wymaga osobnego sprawdzenia.
- Frontend React/TypeScript/Vite: ekrany sesji, grup, wydatków, budżetu i równego podziału; API w `frontend/src/api.ts`.
- Testy backendu w `backend/tests/`, testy frontendu w `frontend/src/*.test.ts`, CI w `.github/workflows/ci.yml`.
- Specyfikacja produktu: `PRODUCT_SPEC.md`; projekt danych: `DATABASE_DESIGN.md`; uruchamianie: `.README.md`, `backend/README.md`, `frontend/README.md`.
- Zakładka „Rozliczenia” pokazuje salda osób i proponowane przelewy na podstawie wszystkich zatwierdzonych wydatków grupy.
- „Dodaj z paragonu” odczytuje polski tekst w przeglądarce i proponuje sumę, datę i kategorie produktów. Po zatwierdzeniu zapisuje zdjęcie i pozycje w PostgreSQL. Raport sumuje pozycje według kategorii. Członkowie grupy mogą podejrzeć zdjęcie przy wydatku.
- Rozdzielanie kosztów produktów między osoby, automatyczne rozliczanie rabatów ogólnych, rejestrowanie spłat i synchronizacja offline pozostają do wdrożenia.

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
  nie uruchamiano bazy ani migracji. Pełna integracja PostgreSQL pozostaje do CI.
- Nie wykonano płatnych wywołań, pomiarów jakości/kosztu ani weryfikacji lokalnej instalacji.

## Najbliższe kroki

Szczegółowa kolejność, zadania i kryteria ukończenia: [Plan: Anthropic API → Render](docs/AI_RECEIPT_AND_RENDER_PLAN.md).

1. Sprawdzić istniejące lokalne repozytorium, bazę i rewizję Alembic; wykonać kopię zapasową przed migracjami `7f3e0b92a6c4` i `15ab3ed915d0`. Nie nadpisywać lokalnych zmian ani danych.
2. Przejrzeć i scalić etap 1: konfigurację Anthropic, adapter `ReceiptAnalyzer` i testy z mockami — bez zmian bazy i React.
3. Dodać zabezpieczony endpoint analizy i przycisk dobrowolnego wysłania zdjęcia do Claude; zachować lokalny Tesseract.
4. Sprawdzić jakość i koszt na zestawie polskich paragonów. Dopiero potem przygotować testowe wdrożenie Render z osobną bazą.

## Historia
- 2026-11-07: scalono PR #8 (OCR w przeglądarce, pozycje, zdjęcia, salda). Pozytywne CI dotyczy gałęzi PR; zapisano plan integracji Anthropic API i późniejszego hostingu Render. Brak zmian w używanej bazie w ramach tego działania.
- 2026-11-06: dodano kategorie pozycji paragonu, ustawienie grupy i raportowanie według pozycji. Lokalnie przeszły 44 testy backendu bez PostgreSQL, 22 testy frontendu, Ruff, ESLint, Prettier i build. Sprawdzono syntetyczny obraz paragonu w Tesseract oraz SQL migracji offline. Pierwszy przebieg CI potwierdził testy zapisu i autoryzacji, a starsza asercja liczby kategorii wymagała aktualizacji.
- 2026-11-06: dodano osobny formularz paragonu, lokalny OCR i migrację zapisu zdjęć. Przeszły 43 testy backendu bez PostgreSQL i 20 testów frontendu. W przeglądarce potwierdzono odczyt syntetycznego paragonu. Weryfikacja zapisu i pobierania na PostgreSQL pozostaje do CI.
- 2026-11-06: dodano odczyt sald i propozycji przelewów dla zatwierdzonych wydatków. Lokalnie przeszło 38 testów backendu bez PostgreSQL i 18 testów frontendu. Testy integracyjne PostgreSQL czekają na CI.
- 2026-11-04: poprzedni status dokumentował etap przed wdrożeniem kont.
- 2026-11-06: audyt zdalnego `main`, synchronizacja instrukcji i statusu; brak lokalnego uruchomienia.
