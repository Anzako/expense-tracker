# Expense Tracker — frontend

Ekran wydatków w React, TypeScript i Vite. Kwoty są zapisywane przez API w PostgreSQL i zostają po odświeżeniu. Budżet na pasku nadal jest przykładową stałą, nie saldem grupy.

## Uruchomienie

Zainstaluj Node.js 24 LTS (wraz z npm). Z głównego katalogu repozytorium:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Na samym komputerze:

```powershell
npm run dev
```

Z telefonu w domowym Wi-Fi, gdy backend już działa:

```powershell
npm run dev:lan
```

Otwórz adres wypisany przez Vite. `dev` używa zwykle <http://127.0.0.1:5173>. `dev:lan` nasłuchuje na `0.0.0.0:5173`, a telefon wchodzi na IPv4 komputera. Pełna instrukcja, w tym zapora Windows i `ipconfig`: [Uruchomienie i dostęp z telefonu](../.README.md#uruchomienie-i-dostęp-z-telefonu). Serwer zatrzymasz przez `Ctrl+C`.

Bez działającego API ekran pokaże błąd połączenia. Nie ma logowania: każdy w tej sieci może czytać i zmieniać wydatki.

## Co można sprawdzić

1. Dodaj wydatek z kwotą `0,10`, a następnie `0,20` — podsumowanie wzrośnie dokładnie o 30 groszy.
2. Wybierz kategorię lub wpisz fragment nazwy w wyszukiwarce.
3. Kliknij kategorię obok wykresu, aby przejść do przefiltrowanej listy.
4. Zmień miesiąc; dla pustego miesiąca pojawi się komunikat zamiast transakcji.
5. Otwórz formularz i wpisz `0`, `-1` lub kwotę z trzema miejscami po przecinku — zapis zostanie odrzucony.
6. Odśwież stronę — dodany wydatek zostaje. Przyciski „Edytuj” i „Usuń” zapisują zmianę w bazie.
7. Otwórz „Osoby”, dodaj kogoś, spróbuj dodać to samo imię inną wielkością liter i wycofaj osobę, która nie jest ostatnia.
8. W formularzu wydatku wpisz imię, które już jest na liście — wybrana zostanie ta osoba, bez drugiej pozycji.

Wszystkie kwoty są przechowywane i sumowane jako całkowite grosze. Podział kategorii i pasek budżetu są wizualizacjami, nie rozliczeniem między użytkownikami. „Twój udział w płatnościach” to suma wpisów opłaconych przez „Ja”.

## Kontrola kodu

Z katalogu `frontend`:

```powershell
npm test
npm run lint
npm run format:check
npm run build
```

Testy wykorzystują wbudowany runner Node.js; sprawdzają parsowanie, walidację i formatowanie kwot. `build` sprawdza typy i tworzy pliki w ignorowanym `dist/`. `npm run format` poprawia formatowanie.

Po pobraniu zmian z Git uruchom `npm ci`, aby odtworzyć zależności z `package-lock.json`. Folderów `node_modules` i `dist` nie przenosimy przez Git.

## Równy podział wydatku

W formularzu nowego wydatku zaznaczeni są aktywni uczestnicy grupy. Wybierz dowolny niepusty podzbiór i sprawdź kwotę przy każdej osobie przed zapisem. Płatnika wybiera się osobno. Jeśli wpiszesz nowego płatnika, zapis utworzy jego wpis w grupie. Wybór osób do podziału obejmuje uczestników dostępnych w formularzu. Edycja otwiera zapisany skład, także gdy ktoś został później wycofany. Kolejność podglądu wyznacza kolejność przydziału pojedynczych groszy.

Funkcja wymaga backendu z migracją Alembic `b5e1a8d439c2`. Przy aktualizacji zastosuj `uv run alembic upgrade head` w katalogu `backend` zgodnie z instrukcją backendu, a potem uruchom ponownie obie usługi.
