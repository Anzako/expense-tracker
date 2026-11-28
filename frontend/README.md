# Expense Tracker — frontend

Ekran wydatków w React, TypeScript i Vite. Kwoty są zapisywane przez API w PostgreSQL i zostają po odświeżeniu. Pasek budżetu pokazuje wykorzystanie budżetu grupy.

## Uruchomienie

Zainstaluj Node.js 24 LTS (wraz z npm). Z głównego katalogu repozytorium:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Otwórz <http://127.0.0.1:5173>, zarejestruj konto i zaloguj się e-mailem. Serwer zatrzymasz przez Ctrl+C. Backend dla lokalnego HTTP wymaga ustawienia `SESSION_COOKIE_SECURE=false`. [Instrukcja backendu](../backend/README.md#7-api-i-konta).

Z telefonu korzystaj z osobnego serwera HTTPS pod adresem Wi-Fi komputera, np. na porcie `8443`. Deweloperski port Vite `5173` pozostaw na `127.0.0.1`. [Konfiguracja HTTPS, certyfikatu i zapory](../backend/README.md#dostęp-z-telefonu-przez-https-windows).

## Co można sprawdzić

1. Dodaj wydatek z kwotą `0,10`, a następnie `0,20` — podsumowanie wzrośnie dokładnie o 30 groszy.
2. Wybierz kategorię lub wpisz fragment nazwy w wyszukiwarce.
3. Kliknij kategorię obok wykresu, aby przejść do przefiltrowanej listy.
4. Zmień miesiąc; dla pustego miesiąca pojawi się komunikat zamiast transakcji.
5. Otwórz formularz i wpisz `0`, `-1` lub kwotę z trzema miejscami po przecinku — zapis zostanie odrzucony.
6. Odśwież stronę — dodany wydatek zostaje. Przyciski „Edytuj” i „Anuluj” zapisują zmianę w bazie. Anulowany wydatek zachowuje udziały i historię.
7. Otwórz „Osoby”, dodaj kogoś, spróbuj dodać to samo imię inną wielkością liter i wycofaj osobę, która nie jest ostatnia.
8. W formularzu wydatku wpisz imię, które już jest na liście — wybrana zostanie ta osoba, bez drugiej pozycji.
9. Nazwa grupy w nagłówku otwiera listę. Wybór zostaje po odświeżeniu. Przesunięcie palcem w lewo lub prawo po treści zmienia grupę.

Wszystkie kwoty są przechowywane i sumowane jako całkowite grosze. Podział kategorii i pasek budżetu są wizualizacjami, nie rozliczeniem między użytkownikami. „Twój udział w płatnościach” to suma wpisów opłaconych przez uczestnika przypisanego do zalogowanego konta.

## Kontrola kodu

Z katalogu `frontend`:

```powershell
npm test
npm run lint
npm run format:check
npm run build
```

Testy wykorzystują wbudowany runner Node.js; sprawdzają parsowanie, walidację i formatowanie kwot oraz klawiaturę menu grupy. `build` sprawdza typy i tworzy pliki w ignorowanym `dist/`. `npm run format` poprawia formatowanie.

Po pobraniu zmian z Git uruchom `npm ci`, aby odtworzyć zależności z `package-lock.json`. Folderów `node_modules` i `dist` nie przenosimy przez Git.

## Testy E2E na Windows

Playwright sprawdza tę samą ścieżkę w Chromium przy 390×844 i 1280×800. Każdy przebieg zapisuje syntetyczne konto, grupę i wydatki. W GitHub Actions job `e2e` korzysta z osobnego PostgreSQL 18 i publikuje raport HTML oraz ślady i wideo z nieudanych testów.

Aby uruchomić testy lokalnie, użyj lokalnego środowiska przeznaczonego do testów. Z katalogu głównego uruchom `docker compose up -d` i przygotuj backend według [instrukcji Windows](../backend/README.md#pierwsze-uruchomienie-na-nowym-komputerze). Ustaw `SESSION_COOKIE_SECURE=false` i `RECEIPT_AI_PROVIDER=disabled`. Po migracji uruchom backend na `127.0.0.1:8000`.

W drugim oknie PowerShell, z katalogu głównego:

```powershell
Set-Location frontend
npm ci
npx playwright install chromium
npm run test:e2e
```

Backend musi już działać, a port 5173 musi być wolny. Playwright sam uruchamia na nim Vite przez `npm run dev`. Raport otworzysz poleceniem `npx playwright show-report`.

## Rozliczenia

Otwórz „Rozliczenia” w menu grupy, aby zobaczyć jej bieżące salda i propozycje przelewów. Plus oznacza kwotę do otrzymania, minus kwotę do zapłaty. Widok obejmuje wszystkie zatwierdzone wydatki grupy oraz nieanulowane długi i spłaty, niezależnie od miesiąca. Przy propozycji jest „Oznacz jako spłacone”. Formularz ma wybór „Dług” albo „Spłata”, listę aktywnych osób (także bez konta), kwotę w złotych, datę i opcjonalną notatkę. Spłata nie może być większa niż bieżąca propozycja przelewu. Dług nie używa tego limitu. Data może być od 2000-01-01 do roku naprzód. Lista pokazuje najwyżej 50 najnowszych wpisów, z rodzajem, i pozwala anulować wpis zgodnie z uprawnieniami. Drugie kliknięcie w tej samej chwili nie wysyła drugiej prośby. Na wąskim ekranie pola i przyciski układają się jeden pod drugim. Funkcja wymaga migracji `e6a1c9d84f20`.

## Dodawanie z paragonu

Wybierz „Dodaj z paragonu”, wskaż JPG, PNG albo WebP i kliknij „Odczytaj paragon”. Przejrzyj tekst i wstaw rozpoznaną sumę, datę i pozycje. Obok jest „Odczytaj przez AI”. Zanim serwer odpowie, czy analiza jest włączona, przycisk jest nieaktywny i widać „Sprawdzam dostępność AI…”. Gdy analiza jest wyłączona, zostaje krótkie wyjaśnienie. Po włączeniu w `.env` backendu (`RECEIPT_AI_PROVIDER=anthropic` i `ANTHROPIC_API_KEY`, bez commitu tego pliku) kliknięcie wysyła zdjęcie do Anthropic i uzupełnia ten sam formularz: nazwę, sumę, datę, kategorię i pozycje. Ostrzeżenia, na przykład różnica sum, zostają na ekranie. Nic nie jest zapisane, dopóki nie zatwierdzisz formularza. Zapis używa dotychczasowej ścieżki wydatku ze zdjęciem. Ponowny odczyt, lokalny albo przez AI, zostawia przypisania osób przy pozycjach o tej samej nazwie.

Możesz poprawić pozycje, dopisać brakujące i wybrać kategorie dla nieznanych produktów. Przy równym podziale dopasuj sumę pozycji albo wybierz jedną kategorię dla całego paragonu. Przy podziale według pozycji różnica zostaje i jest rozdzielana między osoby. Właściciel może wyłączyć kategoryzację dla nowych paragonów w ustawieniach grupy. Silnik OCR i polski model są dostarczane z frontendem. Zdjęcie większe niż 10 MB przeglądarka zmniejsza przed użyciem. Członkowie grupy otwierają zapisane zdjęcie przyciskiem „Paragon” na liście wydatków.

## Równy podział wydatku

W formularzu nowego wydatku zaznaczeni są aktywni uczestnicy grupy. Wybierz dowolny niepusty podzbiór i sprawdź kwotę przy każdej osobie przed zapisem. Płatnika wybiera się osobno. Jeśli wpiszesz nowego płatnika, zapis utworzy jego wpis w grupie. Wybór osób do podziału obejmuje uczestników dostępnych w formularzu. Edycja otwiera zapisany skład, także gdy ktoś został później wycofany. Kolejność podglądu wyznacza kolejność przydziału pojedynczych groszy.

Funkcja wymaga backendu z migracją Alembic `b5e1a8d439c2`. Przy aktualizacji zastosuj `uv run alembic upgrade head` w katalogu `backend` zgodnie z instrukcją backendu, a potem uruchom ponownie obie usługi.

## Podział według pozycji

Gdy paragon ma pozycje, w formularzu wybierz „Podział według pozycji”. Przy każdej pozycji zaznacz jedną lub kilka osób spośród uczestników wydatku. Na początku zaznaczeni są wszyscy, czyli pozycja jest wspólna. Podgląd pokazuje kwotę każdej osoby przed zapisem, łącznie z resztą groszy i z różnicą między kwotą paragonu a sumą pozycji. Ta różnica nie blokuje zapisu w tym trybie: dopłata jest doliczana, a rabat odejmowany, proporcjonalnie do sumy pozycji osoby. Telefon pokazuje osoby jako duże pola do zaznaczenia. Funkcja wymaga migracji `9f2c6b18e4a7`.
