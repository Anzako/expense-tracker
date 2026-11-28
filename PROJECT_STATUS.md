# Expense Tracker — stan projektu

Stan `main` na 2026-11-28. Decyzje projektowe i kolejność prac są w [#17](https://github.com/Anzako/expense-tracker/issues/17).

## Działa na main

- Konta, sesje i grupy z opcjonalnym miesięcznym budżetem. Serwer sprawdza członkostwo przed dostępem do danych grupy.
- Wydatki z opcjonalnym paragonem, równy podział lub podział według pozycji i ilości. Grupa może uwzględniać osoby bez konta. Kwoty są zapisywane jako całkowite grosze.
- OCR w przeglądarce i opcjonalny odczyt przez Anthropic. Wynik odczytu jest szkicem. Zapis wymaga potwierdzenia użytkownika.
- Bieżące salda, proponowane przelewy oraz zapisywanie i anulowanie długów i spłat między uczestnikami grupy, także bez konta. Kwota spłaty jest ograniczona do aktualnej propozycji przelewu.
- Bieżącą grupę wybiera się z nagłówka. Przycisk pokazuje ikonę rodzaju i nazwę, a lista zawiera grupy, „Nowa grupa” i „Ustawienia grupy”. Ostatni wybór zostaje w przeglądarce. Przesunięcie palcem po treści nadal przełącza grupę.

## Weryfikacja i wdrożenie

Po zmianach z [PR #20](https://github.com/Anzako/expense-tracker/pull/20) odnotowano 307 zaliczonych testów backendu i jeden pominięty test wymagający płatnego wywołania Anthropic. Odnotowano też 51 zaliczonych testów frontendu oraz pozytywne wyniki lintowania, kontroli formatowania i budowania.

Przy przeniesieniu wyboru grupy do nagłówka lokalnie zaliczono 58 testów frontendu (`npm test`, `npm run lint`, `npm run format:check`, `npm run build`) oraz ponownie 307 testów backendu i jeden pominięty (`uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest -q`). Testy backendu korzystały z odizolowanego PostgreSQL 16. Nie było płatnego wywołania API.

Osobny job `e2e` w GitHub Actions sprawdza w Chromium (390×844 i 1280×800) rejestrację, logowanie, tworzenie grupy, dodanie uczestnika, wydatek z równym podziałem, ręczny paragon, dług, częściową spłatę i salda. Job używa własnego PostgreSQL 18, syntetycznych danych i wyłączonej integracji AI. Oba rozmiary przeszły w [CI PR #23](https://github.com/Anzako/expense-tracker/actions/runs/46144982879), gdzie dostępny jest raport HTML. Job dołącza też ślad i wideo po niepowodzeniu. [Uruchomienie lokalne na Windows](frontend/README.md#testy-e2e-na-windows).

Długi i spłaty wymagają migracji Alembic `e6a1c9d84f20`, która przenosi istniejące spłaty do `balance_entries`. Na Renderze migracja jest uruchamiana przy starcie. Przed migracją bazy zawierającej dane sprawdź połączenie i wykonaj kopię zapasową. Instrukcje są w [README](README.md) i [przewodniku backendu](backend/README.md).

## Następne kroki

- [#19](https://github.com/Anzako/expense-tracker/issues/19) dokumentuje możliwą późniejszą zmianę limitu spłaty.
- Przed zmianą widoczności wykonaj końcową kontrolę materiałów przeznaczonych do publikacji.
