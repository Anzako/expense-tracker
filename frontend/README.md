# Expense Tracker — frontend

Pierwszy interaktywny ekran aplikacji w React, TypeScript i Vite. To lokalna wersja demonstracyjna: przykładowe transakcje i budżet, podsumowanie miesiąca, wykres kategorii, wyszukiwanie, filtrowanie i formularz dodawania wydatku.

## Uruchomienie

Zainstaluj Node.js 24 LTS (wraz z npm). Z głównego katalogu repozytorium:

```powershell
cd frontend
npm ci
npm run dev
```

Otwórz adres wypisany przez Vite, zwykle <http://127.0.0.1:5173>. Serwer zatrzymasz przez `Ctrl+C`.

Frontend na tym etapie nie wymaga działającego API ani Dockera. Dane istnieją tylko w pamięci karty przeglądarki i wracają do przykładowych po odświeżeniu. Nie używaj tej wersji do przechowywania rzeczywistych wydatków. Nie ma jeszcze logowania, autoryzacji ani zapisu do PostgreSQL.

## Co można sprawdzić

1. Dodaj wydatek z kwotą `0,10`, a następnie `0,20` — podsumowanie wzrośnie dokładnie o 30 groszy.
2. Wybierz kategorię lub wpisz fragment nazwy w wyszukiwarce.
3. Kliknij kategorię obok wykresu, aby przejść do przefiltrowanej listy.
4. Zmień miesiąc; dla pustego miesiąca pojawi się komunikat zamiast transakcji.
5. Otwórz formularz i wpisz `0`, `-1` lub kwotę z trzema miejscami po przecinku — zapis zostanie odrzucony.
6. Odśwież stronę, aby przywrócić przykładowe dane.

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
