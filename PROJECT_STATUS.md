# Expense Tracker — stan projektu

Decyzje projektowe i kolejność prac są w [#17](https://github.com/Anzako/expense-tracker/issues/17).

## Działa na main

- Konta, sesje i grupy z opcjonalnym miesięcznym budżetem. Serwer sprawdza członkostwo przed dostępem do danych grupy.
- Wydatki z opcjonalnym paragonem, równy podział lub podział według pozycji i ilości. Grupa może uwzględniać osoby bez konta. Kwoty są zapisywane jako całkowite grosze.
- OCR w przeglądarce i opcjonalny odczyt przez Anthropic. Wynik odczytu jest szkicem. Zapis wymaga potwierdzenia użytkownika.
- Bieżące salda, proponowane przelewy oraz zapisywanie i anulowanie długów i spłat między uczestnikami grupy, także bez konta. Kwota spłaty jest ograniczona do aktualnej propozycji przelewu.
- Bieżącą grupę wybiera się z nagłówka. Przycisk pokazuje ikonę rodzaju i nazwę, a lista zawiera grupy, „Nowa grupa” i „Ustawienia grupy”. Ostatni wybór zostaje w przeglądarce. Przesunięcie palcem po treści nadal przełącza grupę.

## Przeglądanie historii wydatków ([PR #24](https://github.com/Anzako/expense-tracker/pull/24))

- „Przegląd” i „Wydatki” mają skróty „Ten miesiąc”, „Ten rok” i „Wszystkie” oraz listy roku i miesiąca. Początkowo wybrany jest bieżący miesiąc kalendarzowy.
- Wyszukiwanie po tytule lub płatniku obejmuje cały wybrany okres. Dla roku i pełnej historii lista pobiera strony po 200 wyników. Filtr kategorii zawęża bieżącą stronę.
- Łączna kwota, liczba wydatków, płatności zalogowanej osoby i wykres kategorii obejmują cały wybrany okres, także wydatki z dalszych stron i poza wynikami wyszukiwania. Budżet grupy jest widoczny dla jednego miesiąca. Rozliczenia obejmują całą historię grupy.
- Lista API zachowuje odpowiedź w formie tablicy i podaje liczbę oraz sumę groszy przed stronicowaniem w nagłówkach `X-Total-Count` i `X-Total-Minor`. Zmiana nie wymaga migracji.

## Weryfikacja i wdrożenie

Po zmianach z [PR #20](https://github.com/Anzako/expense-tracker/pull/20) odnotowano 307 zaliczonych testów backendu i jeden pominięty test wymagający płatnego wywołania Anthropic. Odnotowano też 51 zaliczonych testów frontendu oraz pozytywne wyniki lintowania, kontroli formatowania i budowania.

Przy przeniesieniu wyboru grupy do nagłówka lokalnie zaliczono 58 testów frontendu (`npm test`, `npm run lint`, `npm run format:check`, `npm run build`) oraz ponownie 307 testów backendu i jeden pominięty (`uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest -q`). Testy backendu korzystały z odizolowanego PostgreSQL 16. Nie było płatnego wywołania API.

Przy zmianie okresu i wyszukiwania lokalnie zaliczono 63 testy frontendu, lint i budowanie oraz Ruff i 14 wybranych testów backendu bez bazy. Sprawdzono selektory, stronicowanie, wyszukiwanie i układ przy 390 px i 1280 px z syntetycznymi odpowiedziami API. Pełny pakiet backendu jest weryfikowany w CI na odizolowanym PostgreSQL.

Po aktualizacji gałęzi PR #24 względem main lokalnie zaliczono 63 testy frontendu, lint, budowanie i kontrolę formatowania z uwzględnieniem końców linii Windows. Ruff i 29 testów backendu bez bazy również przeszły.

Osobny job `e2e` w GitHub Actions sprawdza w Chromium (390×844 i 1280×800) rejestrację, logowanie, tworzenie grupy, dodanie uczestnika, wydatek z równym podziałem, ręczny paragon, dług, częściową spłatę i salda. W PR #24 scenariusz obejmuje też wybór okresu i wyszukiwanie wydatku z poprzedniego roku. Job używa własnego PostgreSQL 18, syntetycznych danych i wyłączonej integracji AI. Oba rozmiary przeszły w [CI PR #23](https://github.com/Anzako/expense-tracker/actions/runs/46144982879), gdzie dostępny jest raport HTML. Job dołącza też ślad i wideo po niepowodzeniu. [Uruchomienie lokalne na Windows](frontend/README.md#testy-e2e-na-windows).

Długi i spłaty wymagają migracji Alembic `e6a1c9d84f20`, która przenosi istniejące spłaty do `balance_entries`. Na Renderze migracja jest uruchamiana przy starcie. Przed migracją bazy zawierającej dane sprawdź połączenie i wykonaj kopię zapasową. Instrukcje są w [README](README.md) i [przewodniku backendu](backend/README.md).

## Następne kroki

- [#19](https://github.com/Anzako/expense-tracker/issues/19) dokumentuje możliwą późniejszą zmianę limitu spłaty.
- Zgodnie z [#17](https://github.com/Anzako/expense-tracker/issues/17#issuecomment-7238888929) w planie pozostaje środowisko testowe na Renderze z osobną bazą Neon.
