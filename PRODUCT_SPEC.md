# Expense Tracker — specyfikacja działania

Data ustaleń: 2026-10-28. Dokument zapisuje uzgodnioną logikę produktu i stanowi punkt odniesienia dla projektowania bazy, API, interfejsu oraz testów. Opisuje wymagania, a nie deklarację, że funkcje są już zaimplementowane. Zmiany wymagań aktualizujemy w tym pliku.

## 1. Cel i pierwsza użyteczna wersja

Aplikacja służy do dzielenia wydatków ze znajomymi podczas wyjazdów oraz w stałych grupach, np. wspólnym domu. Różne osoby płacą za różne zakupy, a aplikacja wylicza, kto komu i ile powinien zwrócić.

Priorytetem jest baza danych i lokalny odczyt paragonów, aby użytkownik mógł fotografować paragony telefonem, poprawiać odczyt, przypisywać produkty do osób i korzystać z zapisanych rozliczeń. Nie ograniczamy pierwszej wersji do pojedynczego konta: każdy rzeczywisty użytkownik ma własne konto i może korzystać z grupy ze swojego telefonu. Nadal można dodawać uczestników bez konta.

**Uwaga o aktualności (2026-11-06):** powyższy dokument określa wymagania produktu, a nie stan implementacji. Historyczny frontend demonstracyjny został zastąpiony interfejsem React korzystającym z API i PostgreSQL. Repozytorium zawiera już grupy, konta, sesje, członkostwo, wydatki, budżet grupy i równy podział wydatku. Tabela `households` została objęta migracjami do modelu `groups`. Faktyczny stan opisuje `PROJECT_STATUS.md`; implementację należy potwierdzać kodem i migracjami.

## 2. Środowisko i dostęp z telefonu

- Pierwsza wersja działa lokalnie i domyślnie używa bezpłatnego OCR w przeglądarce. Opcjonalna analiza przez płatne API Anthropic jest domyślnie wyłączona.
- Backend, PostgreSQL, przechowywanie zdjęć i lokalny odczyt paragonów działają na komputerze użytkownika.
- Interfejs jest responsywną aplikacją przeglądarkową, dostępną z telefonu.
- Telefon i komputer znajdują się w tej samej sieci Wi-Fi. Komputer musi być włączony, a usługi uruchomione.
- Użytkownik może zrobić zdjęcie przy dodawaniu paragonu lub wybrać istniejące zdjęcie, zależnie od możliwości przeglądarki telefonu.
- Pierwszy zakres nie obejmuje publicznego hostingu ani dostępu spoza tej sieci. Wspólne Wi-Fi nie zastępuje logowania ani autoryzacji.
- Obecny OCR Tesseract.js działa lokalnie w przeglądarce, bez wysyłania zdjęć do dostawcy AI.

Po włączeniu analizy przez Anthropic w konfiguracji backendu zdjęcie trafia do zewnętrznej usługi tylko po kliknięciu „Odczytaj przez AI”, obok lokalnego „Odczytaj paragon”. Formularz informuje, że zdjęcie zostanie wysłane. Wynik jest edytowalnym szkicem; wydatek, zdjęcie i pozycje zapisują się dopiero po zatwierdzeniu. Serwer poprawia typowe formaty szkicu (przecinki, jednostki, grosze, datę i walutę) zanim pokaże formularz i nie dopisuje nieczytelnych pól. Domyślnie analiza jest wyłączona. Szczegóły obejmujące prywatność, retencję oraz późniejsze udostępnienie aplikacji przez HTTPS na Render opisuje [plan wdrożenia](docs/AI_RECEIPT_AND_RENDER_PLAN.md).

## 3. Grupy, konta i uczestnicy

### Grupy

- Obsługujemy grupy na określoną okazję, np. wyjazd, i grupy stałe, np. dom.
- Grupa ma własnych uczestników, wydatki, salda i spłaty.
- Nie zakładamy ograniczenia do dwóch osób.

### Osoby z kontem

- Każdy użytkownik ma własne konto.
- Początkowe zapraszanie znajomych odbywa się poprzez nazwę użytkownika.
- Linki zaproszeń i kody QR są możliwym późniejszym rozszerzeniem.
- Dokładny przebieg akceptacji zaproszenia i zasady wyszukiwania nazw wymagają doprecyzowania.

### Uczestnicy bez konta

- Można ręcznie dodać nazwanego uczestnika bez konta.
- Taka osoba może występować w podziale kosztów i rozliczeniach, dzięki czemu grupa nie musi w całości posiadać kont.
- Samo dopisanie nazwy nie tworzy konta i nie udziela dostępu do aplikacji.
- Łączenie ręcznego uczestnika z później utworzonym kontem wymaga osobnego zaprojektowania; nie łączymy osób automatycznie wyłącznie po nazwie.

## 4. Autor, płatnik i osoby ponoszące koszt

Te pojęcia są rozdzielone:

| Pojęcie | Znaczenie |
| --- | --- |
| Autor | Konto osoby dodającej paragon lub wydatek. |
| Płatnik | Osoba, która faktycznie wyłożyła pieniądze za zakup. |
| Uczestnik wydatku | Osoba uwzględniona w konkretnym wydatku. |
| Osoba ponosząca koszt | Osoba, której przypisano część kosztu produktu lub całego wydatku. |

Paragon pozostaje powiązany z autorem. Domyślnym płatnikiem jest autor, ale można wskazać inną osobę. Pierwsza wersja zakłada jednego płatnika paragonu; podział płatności między kilku płatników nie został zamówiony na ten etap.

Przykład: autor płaci 100 zł za zakupy, w tym produkt za 30 zł wyłącznie dla Gabi. Autor jest płatnikiem, a Gabi ponosi koszt tego produktu i powinna zwrócić mu 30 zł, z uwzględnieniem pozostałych wydatków i spłat grupy.

## 5. Uczestnicy konkretnego wydatku

- Każdy wydatek ma własną listę uczestników, domyślnie skopiowaną z grupy.
- Nieprzypisane produkty dzielimy między uczestników tego wydatku, a nie dynamicznie między aktualnych członków grupy.
- Dodanie osoby do grupy nie zmienia istniejących podziałów ani sald wynikających ze starych wydatków.
- Nową osobę można świadomie uwzględnić w starym wydatku poprzez edycję listy uczestników i podziału. Dopiero taka zmiana przelicza rozliczenie.

## 6. Dodawanie i odczytywanie paragonu

Pierwsza wersja ma osobny przycisk „Dodaj z paragonu” obok ręcznego dodawania. Użytkownik wybiera zdjęcie lub zrzut i może odczytać tekst lokalnie albo, gdy serwer ma włączone Anthropic, przyciskiem „Odczytaj przez AI”. Rozpoznaną sumę, datę i pozycje można wstawić do formularza, poprawić lub wpisać samodzielnie. Zapis wydatku przechowuje zdjęcie w PostgreSQL, a członkowie grupy mogą je otworzyć przy wydatku. Równy podział dotyczy całej kwoty. Podział według pozycji przypisuje produkty osobom, a różnicę między tą kwotą a sumą pozycji wlicza w ich udziały. Odczyt, także przez AI, nie zgaduje, dla kogo jest pozycja: ponowne wstawienie zachowuje przypisania pozycji o tej samej nazwie.

Docelowy przebieg:

1. Użytkownik wybiera grupę i dodaje zdjęcie z telefonu.
2. Lokalny OCR odczytuje dane widoczne na paragonie: pozycje, ilości i jednostki, ceny/kwoty pozycji, rabaty oraz sumę, o ile potrafi je rozpoznać.
3. Aplikacja proponuje kategorie poszczególnych produktów.
4. Użytkownik ogląda zdjęcie i wynik odczytu, poprawia błędy oraz uzupełnia brakujące informacje.
5. Wybiera płatnika i uczestników wydatku.
6. W tabeli produktów ręcznie przypisuje osoby lub ilości. Aplikacja nie zgaduje, dla kogo kupiono produkt.
7. Aplikacja pokazuje podział, rabaty i końcowe udziały osób oraz weryfikuje zgodność sum.
8. Użytkownik potwierdza zapis wydatku. Dopiero zatwierdzony wydatek wpływa na salda.

Wynik lokalnego OCR i opcjonalnej analizy Anthropic zawsze jest edytowalnym szkicem do sprawdzenia i potwierdzenia. Nieodczytane dane pozostają puste, a niepełny lub niespójny odczyt wymaga poprawienia. Zapis jako wydatek wymaga potwierdzenia użytkownika.

Potrzebne jest także ręczne dodawanie i poprawianie wydatków oraz produktów — zdjęcie nie jest warunkiem skorzystania z podziału kosztów.

## 7. Podział kosztów

### Bez rozpisywania produktów

Można podzielić cały wydatek równo pomiędzy wybrane osoby.

### Według produktów

- Interfejs przedstawia tabelę pozycji paragonu z możliwością wskazania jednej lub kilku osób ponoszących koszt każdej pozycji.
- Wskazanie jednej osoby przypisuje jej cały koszt produktu.
- Wskazanie kilku osób pozwala podzielić produkt równo między nie.
- Nieprzypisana pozycja jest dzielona równo między wszystkich uczestników danego wydatku. To domyślna reguła podziału, nie automatyczne rozpoznawanie konsumentów.
- **Decyzja z 2026-11-14:** formularz „Podział według pozycji” startuje od zaznaczenia wszystkich uczestników wydatku. Zapis wymaga co najmniej jednej osoby przy pozycji i utrwala ten wybór. Późniejsza zmiana składu grupy nie przelicza starego paragonu. Reszta groszy pozycji idzie do pierwszych osób według kolejności uczestników wydatku.
- Uprawniony uczestnik grupy może ręcznie wykonać przypisania; patrz sekcja uprawnień i otwartych decyzji.

### Według ilości

- Dla produktów liczonych w sztukach można przypisać różnym osobom konkretne ilości.
- Przykład: 6 napojów za 30 zł — autor bierze 3, Gabi 2, Bartek 1; ich koszty wynoszą odpowiednio 15 zł, 10 zł i 5 zł.
- Trzeba walidować, aby przypisania nie przekraczały ilości pozycji i nie powodowały zgubienia części jej kosztu. Zachowanie częściowo przypisanej ilości wymaga decyzji opisanej poniżej.
- Produkty ważone, np. 0,750 kg jabłek, dzielimy wyłącznie równo między wybrane osoby. Nie przypisujemy poszczególnym osobom ułamków masy. Ilość ułamkowa nadal może być potrzebna do opisania i sprawdzenia pozycji paragonu.
- Podział według procentów oraz dowolnych ręcznych kwot nie został uzgodniony jako wymaganie pierwszej wersji.

## 8. Kategorie produktów

- Kategoryzacja produktów jest domyślnie włączona w każdej grupie. Właściciel może ją wyłączyć dla nowych paragonów.
- Aplikacja proponuje kategorię automatycznie, z możliwością jej późniejszej ręcznej zmiany.
- Na jednym paragonie mogą być produkty z różnych kategorii, np. żywność, chemia domowa i alkohol.
- Rozwiązanie działa lokalnie; początkowym podejściem jest poprawialny słownik i reguły rozpoznawania produktów. Nie oznacza to gwarancji rozpoznania każdej nazwy.
- Lokalny słownik proponuje m.in. „Zakupy spożywcze” i „Higiena i kosmetyki”. Gdy słownik nie rozpozna produktu, użytkownik wybiera kategorię ręcznie. Słownik nie zapamiętuje poprawek.
- Użytkownik potwierdza edytowalne pozycje. Formularz pokazuje różnicę w groszach i pozwala zapisać cały paragon w jednej kategorii. Raport grupuje kwoty według kategorii pozycji, a lista nadal pokazuje jeden wydatek. Gdy suma pozycji różni się od kwoty wydatku, wykres rozdziela tę kwotę między kategorie metodą największej reszty, proporcjonalnie do sum pozycji. Suma wycinków równa się kwocie wydatku. Równy podział i salda korzystają z pełnej kwoty wydatku.

### Przeglądanie wydatków

- Domyślnie widać bieżący miesiąc. Skróty „Ten miesiąc”, „Ten rok” i „Wszystkie” oraz listy roku i miesiąca pozwalają zmienić okres bez wpisywania daty.
- Wyszukiwanie po fragmencie tytułu lub nazwy płatnika obejmuje cały wybrany okres. Lista roku i całej historii jest stronicowana.
- Suma, liczba wydatków, płatności zalogowanej osoby i wykres kategorii obejmują cały wybrany okres. Budżet miesięczny pojawia się przy widoku jednego miesiąca. Rozliczenia zawsze obejmują całą historię grupy.

## 9. Rabaty i zgodność sum

- Rabat przypisany do konkretnego produktu zmniejsza koszt ponoszony przez osoby, którym przypisano ten produkt.
- Rabat na cały paragon może być dzielony równo albo proporcjonalnie. Użytkownik chce mieć obie możliwości.
- Dokładna podstawa proporcji, grono odbiorców rabatu ogólnego i domyślna metoda wymagają doprecyzowania przed implementacją.
- **Decyzja z 2026-11-14 dla podziału według pozycji:** różnica między kwotą wydatku a sumą pozycji (rabat ogólny, dopłata albo zaokrąglenie) jest rozdzielana proporcjonalnie do sumy pozycji każdej osoby, metodą największej reszty. Remis rozstrzyga wcześniejsza osoba na liście uczestników wydatku. Osobny wybór „równo albo proporcjonalnie” nie jest jeszcze w interfejsie. Rabat już wliczony w cenę pozycji nie jest odejmowany drugi raz.
- Nie pomijamy rabatów ani nie naliczamy ich podwójnie, gdy kwota pozycji jest już po rabacie.
- Weryfikujemy zgodność pozycji, rabatów i sumy paragonu. Nie ukrywamy różnic przez automatyczne dopisywanie brakujących pozycji.
- Reguły dla napiwków, dostawy, opłat serwisowych, kaucji i zwrotów nie zostały jeszcze ustalone.

## 10. Salda, uproszczone rozliczenia, długi i spłaty

Zakładka „Rozliczenia” pokazuje saldo każdej aktywnej osoby oraz wycofane osoby z niezerowym saldem. Podstawą są wszystkie zatwierdzone wydatki wybranej grupy oraz nieanulowane długi i spłaty, niezależnie od miesiąca. Saldo jest liczone w locie: wydatki + długi − spłaty. Nic nie jest zapisywane jako suma pary. Lista „Kto komu ile” podaje proponowane kwoty wyrównania sald. Przy każdym takim przelewie jest „Oznacz jako spłacone”. Jeden formularz przyjmuje rodzaj „Dług” albo „Spłata”, obie aktywne osoby (także bez konta), kwotę w złotych, datę i opcjonalną notatkę. Nie ma nazwy ani kategorii.

- Pierwsza wersja obsługuje wyłącznie PLN.
- Koszt przypisany osobie i kwota faktycznie przez nią zapłacona są odrębne i wpływają na saldo.
- Dług od A do B oznacza, że A jest winien B. Obniża saldo A i podnosi saldo B. Nie ma limitu poza kwotą większą od zera i nie większą niż 99 999 999 999 groszy.
- Spłata podnosi saldo płatnika i obniża saldo odbiorcy. Aplikacja dopuszcza uproszczenie przelewów między uczestnikami grupy z zachowaniem ich sald netto.
- Przykład: Gabi jest winna Bartkowi 50 zł, a Bartek autorowi 50 zł. Można zaproponować przelew 50 zł od Gabi do autora. Zapis tej spłaty zeruje salda. Spłata Gabi do Bartka, której nie ma na liście propozycji, jest odrzucana jako nadpłata.
- Można rejestrować częściowe spłaty, do wysokości bieżącej propozycji przelewu od płatnika do odbiorcy. Większa kwota jest odrzucana. Ten limit zostaje (osobno issue #19).
- Między dwoma kontami wpis może zapisać albo anulować płatnik, odbiorca albo właściciel grupy. Gdy jedna strona nie ma konta, robi to strona z kontem albo właściciel. Inny członek widzi listę, ale dostaje 403. Osoba spoza grupy dostaje 404.
- Anulowanie zostawia wiersz i przywraca saldo. Nie ma edycji ani twardego kasowania.
- W pierwszej wersji nie ma etapu potwierdzania wpisu przez drugą stronę.
- Nie uzgodniono integracji płatniczej. Zakres zakłada ewidencję długów i spłat, nie automatyczne wykonywanie przelewów.
- Stronami wpisu są uczestnicy grupy, także bez konta. Osoba wycofana nie może być stroną nowego wpisu. Zostaje w saldzie, gdy jej kwota nie jest zerem.
- Formularz zaczyna od pierwszej propozycji przelewu, której obie strony są nadal aktywne. Gdy takiej pary nie ma, pierwszą osobą jest zalogowany uczestnik.
- Ta sama osoba po obu stronach dostaje komunikat „Strony wpisu muszą być różnymi osobami.”
- Data mieści się między 2000-01-01 a rokiem od dzisiaj. Kwota 0, ujemna, ułamkowa albo logiczna jest odrzucana po polsku jako nieprawidłowe grosze.
- Lista pokazuje najnowsze wpisy, z rodzajem i anulowaniem. Domyślnie jest ich 50, a parametr `limit` przyjmuje od 1 do 100.
- Drugie wysłanie formularza w tej samej chwili nie wysyła drugiej prośby. Osobnego klucza idempotencji w bazie nie ma.

## 11. Widoczność i uprawnienia

- Każdy członek grupy widzi wszystkie wydatki grupy.
- Autor wydatku może go edytować.
- Administrator lub osoba zarządzająca grupą również może edytować wydatki.
- Ma istnieć możliwość dostosowywania uprawnień.
- Użytkownik wskazał także, że ręczne przypisanie produktów może wykonywać on lub inna osoba z grupy. Dokładny zakres: edycja wyłącznie przypisań kontra całego cudzego wydatku — wymaga doprecyzowania. Nie przyjmujemy automatycznie, że każdy może zmieniać wszystko.
- Zasady usuwania wydatków, dostępu do samych zdjęć i historii zmian wymagają decyzji. Widoczność wydatków nie rozstrzyga automatycznie widoczności oryginalnych zdjęć.
- Przynależność do grupy i uprawnienia są zawsze sprawdzane na serwerze. Sam identyfikator grupy od klienta nie stanowi dowodu dostępu.
- Osoba bez konta jest uczestnikiem rozliczenia, ale nie ma własnego zalogowanego dostępu.

## 12. Poprawność finansowa i bezpieczeństwo

Obowiązują zasady [AGENTS.md](AGENTS.md), w szczególności:

- Kwoty zapisujemy jako całkowite grosze. Nie używamy `float` do obliczeń pieniężnych.
- Ilości ważone wymagają dokładnej reprezentacji, jeśli są wykorzystywane przy sprawdzaniu ceny; nie dzielimy ich między osoby według masy.
- Suma udziałów musi być dokładnie równa kosztowi do rozdzielenia. Rozdział reszt groszowych ma być deterministyczny i widoczny w podglądzie. Dla równego podziału i dla każdej pozycji pierwsze `kwota % n` osób według kolejności listy dostaje po jednym groszu. Dla różnicy między kwotą wydatku a sumą pozycji dodatkowy grosz dostaje największa część ułamkowa, a przy remisie wcześniejsza osoba.
- Edycja zatwierdzonego wydatku musi aktualizować odpowiadające mu udziały i salda spójnie, bez podwójnego naliczania.
- Zmiany schematu bazy wykonujemy migracjami Alembic. Logika biznesowa trafia do serwisów, a schematy API są oddzielone od modeli bazy.
- Walidujemy przesyłane pliki i ograniczamy dostęp do paragonów. Formaty, rozmiary i retencję ustalimy podczas implementacji przesyłania zdjęć.
- Nie logujemy treści paragonów, haseł ani tokenów. Sekrety i zdjęcia nie trafiają do Git.
- Testujemy logikę podziałów, sum i rabatów oraz autoryzację dostępu do grup i plików.

## 13. Kierunek modelu danych i kolejność prac

Poniższe elementy są zakresem projektowania, nie gotowym schematem tabel:

- konta użytkowników;
- grupy, członkostwa, role i zaproszenia;
- uczestnicy rozliczeń, również bez konta;
- wydatki/paragony: autor, płatnik, grupa, uczestnicy i status potwierdzenia;
- pliki zdjęć oraz roboczy wynik odczytu;
- pozycje paragonu, kategorie i rabaty;
- udziały kosztów i przypisane ilości;
- zarejestrowane długi i spłaty;
- wyliczane salda i propozycje uproszczonych rozliczeń.

Kolejność realizacji:

1. Doprecyzowanie reguł blokujących model danych, projekt bazy i migracje.
2. Konta, logowanie, grupy i sprawdzanie dostępu — pierwsza użyteczna wersja ma obsługiwać osobne konta.
3. Bezpieczne dodawanie zdjęć z telefonu w lokalnej sieci i szkic paragonu.
4. Lokalny OCR i proponowanie kategorii, sprawdzone na rzeczywistych paragonach.
5. Korekta odczytu, tabela podziału, zatwierdzanie i trwały zapis.
6. Salda, uproszczone rozliczenia, długi i częściowe spłaty.

## 14. Decyzje pozostałe do uzgodnienia

W Etapie 2 konta logują się unikalnym adresem e-mail i hasłem. Nazwa wyświetlana może się powtarzać. Członek może dodać wydatek, zmienić własny lub go anulować. Właściciel może także zmieniać i anulować pozostałe wydatki grupy, w tym historyczne. Starszą grupę przypisuje administrator, a uczestnik bez konta pozostaje osobnym rekordem.

Pozostałe kwestie:

1. Akceptacja zaproszeń, wyszukiwanie kont i późniejsze łączenie ręcznego uczestnika z kontem.
2. Uprawnienia do zmiany przypisań cudzych wydatków, usuwania i oglądania zdjęć; szczegóły konfigurowania ról. Spłatę zapisuje i anuluje płatnik, odbiorca albo właściciel. Nadpłata ponad bieżącą propozycję przelewu jest odrzucana.
3. Podział częściowo przypisanej ilości sztuk i ewentualne mieszanie metod w jednej pozycji.
4. Domyślna metoda i dokładne reguły rabatu na cały paragon. Dla podziału według pozycji różnica sumy jest już proporcjonalna do sumy pozycji; wybór metody równej dla tej różnicy nadal nie jest w interfejsie.
5. Obsługa niespójnej sumy, opłat dodatkowych, kaucji, zwrotów i nadpłat. Różnica sumy przy podziale według pozycji jest rozdzielana, a nie ukrywana. Pozostałe opłaty nadal nie mają osobnego modelu.
6. Rozszerzenia słownika kategorii na podstawie rzeczywistych odczytów.
7. Dokładny algorytm reszt groszowych i propozycji przelewów. Reszty pozycji i różnicy są opisane wyżej. Propozycje przelewów nadal łączą dłużników i wierzycieli w kolejności utworzenia uczestnika.
8. Zachowanie przy opuszczeniu grupy z nierozliczonym saldem i zamykaniu wyjazdu.
9. Dostępność szkiców dla innych członków, przechowywanie/retencja zdjęć i historia zmian.
10. Wydatki między dwiema osobami poza grupą — dotychczas potwierdzono grupy, nie osobny tryb bez grup.
