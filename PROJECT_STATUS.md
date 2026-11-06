# Expense Tracker — stan projektu

Aktualizacja dokumentacji: 2026-11-06. Źródło: przegląd plików zdalnej gałęzi `main` na GitHubie (commit `c6d03496771ffc0388ade9fa7420d9b9e3105542`). **Nie zweryfikowano lokalnego dysku, działających usług, faktycznej zawartości bazy ani wyników testów.**

## Potwierdzone w kodzie repozytorium
- Backend: FastAPI, `/health`, API grup, uczestników i wydatków, rejestracja/logowanie, sesje i kontrola członkostwa; pliki `auth_api.py`, `auth_service.py`, `auth_dependencies.py`, `access.py`.
- PostgreSQL 18 przez `compose.yaml` (tylko usługa `db`); konfiguracja z lokalnego `.env`; SQLAlchemy i Alembic.
- Migracje obejmują grupy, uczestników, wydatki, unikalność aktywnych nazw, rodzaj `personal`, budżet miesięczny, równy podział wydatku oraz konta/członkostwa. Migracje istnieją w repozytorium — ich wykonanie na bieżącej bazie wymaga osobnego sprawdzenia.
- Frontend React/TypeScript/Vite: ekrany sesji, grup, wydatków, budżetu i równego podziału; API w `frontend/src/api.ts`.
- Testy backendu w `backend/tests/`, testy frontendu w `frontend/src/*.test.ts`, CI w `.github/workflows/ci.yml`. **Nie uruchamiano ich podczas tego przeglądu.**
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

## Najbliższe kroki
1. Uruchomić testy integracyjne zapisu, migracji i autoryzacji na izolowanej bazie CI.
2. Przed wdrożeniem migracji `15ab3ed915d0` sprawdzić aktualny stan PostgreSQL i wykonać kopię zapasową.
3. Sprawdzić słownik i parser na rzeczywistych paragonach z różnych sklepów.

## Historia
- 2026-11-06: dodano kategorie pozycji paragonu, ustawienie grupy i raportowanie według pozycji. Lokalnie przeszły 44 testy backendu bez PostgreSQL, 22 testy frontendu, Ruff, ESLint, Prettier i build. Sprawdzono syntetyczny obraz paragonu w Tesseract oraz SQL migracji offline. Testy integracyjne PostgreSQL pozostają do CI.
- 2026-11-06: dodano osobny formularz paragonu, lokalny OCR i migrację zapisu zdjęć. Przeszły 43 testy backendu bez PostgreSQL i 20 testów frontendu. W przeglądarce potwierdzono odczyt syntetycznego paragonu. Weryfikacja zapisu i pobierania na PostgreSQL pozostaje do CI.
- 2026-11-06: dodano odczyt sald i propozycji przelewów dla zatwierdzonych wydatków. Lokalnie przeszło 38 testów backendu bez PostgreSQL i 18 testów frontendu. Testy integracyjne PostgreSQL czekają na CI.
- 2026-11-04: poprzedni status dokumentował etap przed wdrożeniem kont.
- 2026-11-06: audyt zdalnego `main`, synchronizacja instrukcji i statusu; brak lokalnego uruchomienia.
