# Expense Tracker — stan projektu

Stan `main` na 2026-11-28. Decyzje projektowe i kolejność prac są w [#17](https://github.com/Anzako/expense-tracker/issues/17).

## Działa na main

- Konta, sesje i grupy z opcjonalnym miesięcznym budżetem. Serwer sprawdza członkostwo przed dostępem do danych grupy.
- Wydatki z opcjonalnym paragonem, równy podział lub podział według pozycji i ilości. Grupa może uwzględniać osoby bez konta. Kwoty są zapisywane jako całkowite grosze.
- OCR w przeglądarce i opcjonalny odczyt przez Anthropic. Wynik odczytu jest szkicem. Zapis wymaga potwierdzenia użytkownika.
- Bieżące salda, proponowane przelewy oraz zapisywanie i anulowanie długów i spłat między uczestnikami grupy, także bez konta. Kwota spłaty jest ograniczona do aktualnej propozycji przelewu.

## Weryfikacja i wdrożenie

Po zmianach z [PR #20](https://github.com/Anzako/expense-tracker/pull/20) odnotowano 307 zaliczonych testów backendu i jeden pominięty test wymagający płatnego wywołania Anthropic. Odnotowano też 51 zaliczonych testów frontendu oraz pozytywne wyniki lintowania, kontroli formatowania i budowania. Testy backendu korzystały z odizolowanego PostgreSQL 16.

Długi i spłaty wymagają migracji Alembic `e6a1c9d84f20`, która przenosi istniejące spłaty do `balance_entries`. Na Renderze migracja jest uruchamiana przy starcie. Przed migracją bazy zawierającej dane sprawdź połączenie i wykonaj kopię zapasową. Instrukcje są w [README](README.md) i [przewodniku backendu](backend/README.md).

## Następne kroki

- [#19](https://github.com/Anzako/expense-tracker/issues/19) dokumentuje możliwą późniejszą zmianę limitu spłaty.
- Przed zmianą widoczności wykonaj końcową kontrolę materiałów przeznaczonych do publikacji.
