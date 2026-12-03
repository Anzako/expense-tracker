# Projekt bazy danych Expense Tracker

Data: 2026-10-28. Status: propozycja techniczna do implementacji etapami, oparta na [PRODUCT_SPEC.md](PRODUCT_SPEC.md). Dokument nie zmienia działającej bazy. Wymagania produktu są nadrzędne wobec proponowanych tu szczegółów; otwartych decyzji nie traktujemy jako zaakceptowanych reguł.

## 1. Najważniejsze rozdzielenia

1. **Konto nie jest uczestnikiem rozliczenia.** Uczestnik należy do grupy i może nie mieć konta. Członkostwo łączy konto z uczestnikiem oraz nadaje dostęp.
2. **Autor nie jest płatnikiem ani odbiorcą produktu.** Przechowujemy te relacje osobno.
3. **Skład grupy nie jest składem starego wydatku.** Wydatek ma utrwaloną listę uczestników.
4. **Odczyt OCR nie jest zatwierdzonym wydatkiem.** Niepełne dane robocze mogą być przechowywane, ale nie wpływają na salda.
5. **Podział produktu nie jest saldem.** Zapamiętujemy sposób podziału i jego wynik w groszach. Salda wyliczamy z zatwierdzonych wydatków, długów i spłat.
6. **Baza nie przechowuje samego zdjęcia.** Zawiera klucz prywatnego pliku i metadane. Początkowo plik jest na dysku, później może być w magazynie chmurowym.

## 2. Diagram głównych relacji

Diagram upraszcza relacje: szczegółowe klucze i tabele pomocnicze opisano dalej.

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : posiada
    USERS ||--o{ GROUP_MEMBERSHIPS : uzyskuje_dostep
    GROUPS ||--o{ GROUP_PARTICIPANTS : zawiera
    GROUPS ||--o{ GROUP_ROLES : definiuje
    GROUP_ROLES ||--o{ GROUP_ROLE_PERMISSIONS : przyznaje
    GROUP_ROLES ||--o{ GROUP_MEMBERSHIPS : nadaje_role
    GROUP_PARTICIPANTS ||--o| GROUP_MEMBERSHIPS : opcjonalne_konto
    GROUPS ||--o{ GROUP_INVITATIONS : zaprasza
    GROUPS ||--o{ EXPENSES : zawiera
    USERS ||--o{ EXPENSES : jest_autorem
    GROUP_PARTICIPANTS ||--o{ EXPENSES : jest_platnikiem
    EXPENSES ||--o{ EXPENSE_PARTICIPANTS : utrwala_sklad
    GROUP_PARTICIPANTS ||--o{ EXPENSE_PARTICIPANTS : uczestniczy
    CATEGORIES ||--o{ EXPENSES : klasyfikuje
    EXPENSES ||--o| RECEIPTS : opcjonalny_zalacznik
    RECEIPTS ||--o{ RECEIPT_FILES : ma_zdjecia
    RECEIPT_FILES ||--o{ OCR_RUNS : jest_odczytywany
    RECEIPTS ||--o{ RECEIPT_ITEMS : ma_pozycje
    RECEIPT_ITEMS ||--o{ ITEM_SHARES : dzieli_koszt
    EXPENSE_PARTICIPANTS ||--o{ ITEM_SHARES : ponosi_koszt
    EXPENSE_PARTICIPANTS ||--o| EQUAL_SHARES : ma_udzial_rownolegly
    EXPENSES ||--o{ EXPENSE_DISCOUNTS : ma_rabat_ogolny
    EXPENSE_DISCOUNTS ||--o{ DISCOUNT_SHARES : rozdziela_rabat
    EXPENSE_PARTICIPANTS ||--o{ DISCOUNT_SHARES : korzysta
    GROUPS ||--o{ BALANCE_ENTRIES : rejestruje_dlugi_i_splaty
    GROUP_PARTICIPANTS ||--o{ BALANCE_ENTRIES : jest_strona_od
    GROUP_PARTICIPANTS ||--o{ BALANCE_ENTRIES : jest_strona_do
    EXPENSES ||--o{ EXPENSE_REVISIONS : ma_historie
```

## 3. Konwencje i typy

| Dane | Typ / zasada |
| --- | --- |
| Identyfikatory głównych obiektów | PostgreSQL `UUID`, generowane na serwerze. UUID nie jest zabezpieczeniem dostępu. |
| Kwoty | `BIGINT`, całkowite grosze; nazwy kończą się `_minor`. `12,34 zł` to `1234`. |
| Waluta | `VARCHAR(3)` z `CHECK (currency = 'PLN')`. |
| Ilości | `NUMERIC(12,3)` i Python `Decimal`; dla sztuk wymagana liczba całkowita. Nie używamy `float`. |
| Czas zdarzeń | `TIMESTAMPTZ`; API zwraca znaczniki ze strefą, prezentacja według czasu użytkownika. |
| Dzień zakupu / spłaty | `DATE`, bez sztucznego dopisywania godziny ze zdjęcia. |
| Statusy i tryby | `TEXT` + nazwane `CHECK` dla zamkniętego zbioru wartości. |
| Dane surowego odczytu | `JSONB`, tylko w roboczych wynikach OCR; nie jako główny model rozliczeń. |
| Pola wymagane dopiero przy zatwierdzeniu | `NULL` dozwolone w szkicu, obowiązek sprawdzany przy zatwierdzaniu. Brak nie staje się zerem. |
| Edycja z kilku telefonów | `version INTEGER NOT NULL DEFAULT 1`, porównywany z wersją przesłaną przez klienta. |

Limity akceptowanych kwot ustalimy w walidacji API. Nie wykorzystujemy całego zakresu `BIGINT` w JavaScript: API musi gwarantować bezpieczne liczby całkowite albo przesyłać duże kwoty jako tekst. Do obliczeń po stronie serwera używamy `int` i `Decimal`.

## 4. Konta i dostęp

### `users` — konta

| Pole | Znaczenie |
| --- | --- |
| `id` PK | Identyfikator konta. |
| `email` UNIQUE | Adres logowania zapisany małymi literami i porównywany bez rozróżniania wielkości liter. |
| `display_name` | Nazwa wyświetlana, np. Gabi; nie jest unikalnym identyfikatorem. |
| `password_hash` | Hash hasła wraz z informacją o algorytmie; nigdy hasło jawne. |
| `is_active` | Możliwość zablokowania logowania bez zrywania historii finansowej. |
| `created_at`, `updated_at` | Czas utworzenia i zmiany. |

Etap 2 używa e-maila do logowania i przechowuje osobną, nieunikalną nazwę wyświetlaną. Weryfikacja adresu i odzyskiwanie hasła są poza tym etapem.

### `auth_sessions` — sesje logowania

`id`, `user_id` FK, `token_hash` UNIQUE, `created_at`, `expires_at`, `revoked_at`.

Propozycja: losowy token sesji w bezpiecznym ciasteczku; w bazie wyłącznie jego hash. Sesje można wygaszać i odwoływać. HTTPS, atrybuty ciasteczek i ochrona żądań zmieniających dane muszą zostać wdrożone razem z logowaniem. Nie zapisujemy tokenów w logach.

## 5. Grupy i uczestnicy

### `groups` — grupa stała lub wyjazdowa

`id`, `name`, `kind` (`home`, `personal`, `trip`, `other`), `created_by_user_id` FK, `currency` = `PLN`, `created_at`, `updated_at`, opcjonalne `archived_at`, opcjonalne `monthly_budget_minor`, `version`.

`kind` opisuje zastosowanie, nie zmienia algorytmu rozliczeń. `personal` to grupa wydatków jednej osoby, na przykład poza domem. Pole archiwizacji przewiduje późniejsze zamknięcie grupy; warunki zamykania pozostają otwarte.

`monthly_budget_minor` to opcjonalny budżet miesiąca w groszach (`BIGINT`). `NULL` oznacza brak budżetu. Gdy jest ustawiony, `CHECK (monthly_budget_minor IS NULL OR monthly_budget_minor > 0)` wymaga wartości większej od zera. Górny limit jest taki sam jak dla wydatku i sprawdza go API, nie pełny zakres `BIGINT`. Migracja `c1d8e4a7b903` poszerza `CHECK` rodzaju o `personal` i dodaje tę kolumnę. Istniejące grupy zostają bez budżetu.

### `group_participants` — osoby uwzględniane finansowo

`id`, `group_id` FK, `display_name`, `name_key`, `created_by_user_id` FK, `created_at`, opcjonalne `retired_at`.

- Rekord istnieje również dla osoby bez konta.
- Aktywna nazwa w jednej grupie jest unikalna po normalizacji. `name_key` to imię po obcięciu końców, zsunięciu białych znaków i porównaniu bez wielkości liter. Częściowy indeks unikalny obowiązuje przy `retired_at IS NULL`. Wycofane rekordy mogą powtórzyć tę samą nazwę.
- Ponowne dodanie nazwy wycofanej osoby wznawia ten sam rekord. Gdy wycofanych jest kilka, wraca ostatnio wycofany.
- Nazwa nie służy do automatycznego łączenia tożsamości z kontem.
- Referencje w wydatkach wskazują ten rekord, a nie bezpośrednio `users`. Spłata wskazuje konta płatnika i odbiorcy. Jej wpływ na saldo idzie przez uczestników powiązanych z tymi kontami w tej grupie.
- `UNIQUE (group_id, id)` pozwala tworzyć klucze obce sprawdzające zgodność grupy.
- Wycofanie uczestnika nie kasuje wiersza i nie usuwa jego dawnych wydatków.

### `group_memberships` — kto może wejść do grupy

`id`, `group_id`, `user_id` FK, `participant_id`, `is_owner`, `status` (`active`, `left`, `revoked`), `joined_at`, opcjonalne `ended_at`.

Ograniczenia:

- `UNIQUE (group_id, user_id)` — jedno członkostwo konta w grupie, reaktywowane zamiast mnożenia rekordów.
- `UNIQUE (participant_id)` — uczestnik nie jest równocześnie powiązany z kilkoma kontami.
- `(group_id, participant_id)` wskazuje uczestnika tej samej grupy. Etap 2 ma jednego aktywnego właściciela grupy. Konfigurowane role pozostają projektem.
- Dostęp wymaga aktywnego członkostwa i aktywnego konta.

Brak członkostwa dla uczestnika oznacza osobę ręcznie dodaną bez dostępu. Powiązanie z kontem odbywa się jawnie w procesie zaakceptowania zaproszenia; nie przepina historycznego uczestnika na podstawie podobieństwa nazw. Szczegóły akceptacji są propozycją, wymagają potwierdzenia.

### `group_roles` i `group_role_permissions` — dostosowywane uprawnienia

- `group_roles`: `id`, `group_id`, `name`, `is_owner`, `created_at`; `UNIQUE (group_id, id)` oraz `UNIQUE (group_id, name)`.
- `group_role_permissions`: `role_id` FK, `permission_code`; PK `(role_id, permission_code)`.

Proponowane role startowe: właściciel, zarządzający, uczestnik. Proponowane kody: `expense.create`, `expense.edit_any`, `expense.assign_any`, `expense.void_any`, `member.invite`, `member.manage`, `role.manage`, `receipt.view`, `settlement.create`, `settlement.edit_any`.

Własny wydatek autor edytuje na podstawie uzgodnionej reguły, ale nadal musi mieć dostęp do grupy. Prawo edycji przypisań w cudzym wydatku jest oddzielone od prawa edycji jego kwot. Zestawy uprawnień i ich wartości domyślne nie są jeszcze uzgodnione. Serwis musi chronić przed usunięciem ostatniego właściciela oraz samodzielnym nadaniem sobie praw.

### `group_invitations` — projekt zaproszeń

`id`, `group_id`, `invited_user_id` FK, `invited_by_user_id` FK, opcjonalne `participant_id`, `role_id`, `status` (`pending`, `accepted`, `declined`, `cancelled`, `expired`), `created_at`, `expires_at`, `responded_at`.

Sposób wyszukiwania kont wymaga uzgodnienia. Zaproszenie wskazuje stabilne `user_id`. Częściowy indeks unikalny `(group_id, invited_user_id) WHERE status = 'pending'` zapobiega duplikatom. Opcjonalny uczestnik i rola muszą należeć do tej samej grupy. Przyjęcie zaproszenia i utworzenie członkostwa następują w jednej transakcji, z ponownym sprawdzeniem adresata i aktualnego stanu.

## 6. Wydatek i jego uczestnicy

### `expenses` — wydatek z opcjonalnym paragonem

Każdy wydatek ma kategorię używaną w raportach bez pozycji. Jeśli paragon ma zatwierdzone pozycje, raport przypisuje ich kwoty poszczególnym kategoriom. Wydatek ma zero albo jeden paragon.

| Pole | Znaczenie |
| --- | --- |
| `id`, `group_id` | Identyfikator i grupa. `UNIQUE (group_id, id)`. |
| `category_id` | Jedna kategoria całego wydatku, FK do `categories`. Obowiązkowa dla zapisanego wydatku prostego. |
| `created_by_user_id` | Niezmienny autor. |
| `payer_participant_id` | Jeden płatnik, przy tworzeniu domyślnie uczestnik autora. W szkicu może być nieustalony. |
| `title`, `merchant_name` | Opis oraz opcjonalna nazwa sklepu. |
| `purchase_date` | Dzień zakupu; może być brakujący w odczycie. |
| `currency` | Wyłącznie `PLN`. |
| `total_minor` | Potwierdzona suma do zapłaty; `NULL` w niepełnym szkicu, dodatnia przy zatwierdzeniu. |
| `split_mode` | `equal` lub `items`. |
| `status` | `draft`, `confirmed`, `voided`. |
| `confirmed_by_user_id`, `confirmed_at` | Kto i kiedy zaakceptował wydatek/odczyt. |
| `created_at`, `updated_at`, `version` | Czas i kontrola współbieżności. |
| `voided_at`, `voided_by_user_id` | Propozycja anulowania zamiast usuwania historii. Uprawnienia wymagają uzgodnienia. |
| `client_request_id` | UUID żądania utworzenia, unikalny z autorem, aby ponowienie wysyłania z telefonu nie tworzyło drugiego wydatku. |

Płatnik musi być uczestnikiem tej samej grupy: FK `(group_id, payer_participant_id)` do `group_participants (group_id, id)`. Nie musi ponosić kosztu żadnego produktu, dlatego nie wymagamy, aby był na liście osób dzielących wydatek.

`CHECK` wymaga przy `confirmed` niepustego tytułu, daty, płatnika, dodatniej sumy i informacji o potwierdzeniu. Status `voided` zachowuje ostatnie dane i przestaje wpływać na salda. Szkic nie może przypadkowo trafić do zapytań sald.

### `expense_participants` — utrwalony skład wydatku

PK `(expense_id, participant_id)`, `group_id`, `allocation_order`, opcjonalne `name_snapshot`.

- FK `(group_id, expense_id)` do wydatku, `(group_id, participant_id)` do uczestnika.
- `UNIQUE (expense_id, allocation_order)` — porządek od zera, zgodny z listą identyfikatorów w żądaniu. Przy pominięciu listy podczas tworzenia używamy aktywnych uczestników w kolejności `created_at, id`. Aktualizacja bez listy zachowuje poprzednią kolejność.
- Lista jest kopiowana przy tworzeniu, nie wyliczana ponownie z aktualnego członkostwa przy odczycie.
- `name_snapshot` może zachować nazwę z momentu potwierdzenia. Zmiana nazwy nie zmienia tożsamości osoby ani należności.
- Przy ręcznym wydatku `equal` finalny podział jest wyliczany z tej listy i sumy oraz utrwalany w `equal_shares`. Przy paragonie `items` serwer liczy udziały z przypisań pozycji i różnicy względem kwoty wydatku, a wynik w groszach zapisuje w tym samym `equal_shares`.

### `equal_shares` — wynik podziału prostego wydatku

PR 5 utrwala równy podział ręcznych wydatków. Dla `n` osób każda otrzymuje `total_minor // n` groszy. Pierwsze `total_minor % n` osób według `allocation_order` otrzymuje po dodatkowym groszu. Udział może wynosić zero, a suma udziałów równa się sumie wydatku. Płatnik jest wybierany niezależnie. Utrwalony uczestnik pozostaje w historii po wycofaniu z grupy. Można go zachować przy edycji tego wydatku, a nowe osoby do podziału muszą być aktywne.

Migracja `b5e1a8d439c2` zapisuje dotychczasowe wydatki z całą kwotą przypisaną ich płatnikowi. Poprzednia wersja nie zapisywała składu podziału. Cofnięcie migracji pozostawia wydatki i usuwa zapis podziałów, dlatego przed cofnięciem trzeba wykonać kopię bazy.


PK/FK `(expense_id, participant_id)` do `expense_participants`, `amount_minor >= 0`.

Serwer oblicza i zapisuje dokładne grosze przy zapisie. Ich suma musi równać się sumie wydatku. Pozwala to zachować wynik także po późniejszej zmianie implementacji algorytmu reszt. Od podziału według pozycji (`split_mode = 'items'`) ta sama tabela przechowuje końcowy koszt każdej osoby, dlatego salda czytają jeden zestaw udziałów. Nazwa tabeli zostaje historyczna. Serwis przy zmianie trybu w jednej transakcji usuwa poprzedni skład i przypisania pozycji, a potem zapisuje nowy wynik. Przy trybie `equal` nie zapisujemy przypisań pozycji. Przy równej kwocie bez pozycji nie stosujemy jednocześnie rabatów produktowych ani osobnego rabatu od już końcowej sumy; szczegółowy paragon może użyć `items`.

Tabele `item_shares` i `discount_shares` opisane niżej pozostają propozycją podziału według sztuk i osobnych rekordów rabatu. Bieżący tryb `items` ich nie tworzy.

## 7. Zdjęcia i OCR

### `receipts` — opcjonalny paragon wydatku

Migracja `7f3e0b92a6c4` dodaje pierwszy wariant tej tabeli. `expense_id` jest kluczem głównym, a `group_id` i `expense_id` tworzą złożony klucz obcy do wydatku. `mime_type` i `content` (PostgreSQL BYTEA) przechowują jeden obraz JPG, PNG albo WebP do 10 MB i 25 MP. Obraz zapisuje się w transakcji tworzenia wydatku i pozostaje w historii po anulowaniu. Pobranie wymaga aktywnego członkostwa w grupie.

- `expense_id` jest obowiązkowy. `UNIQUE (expense_id)` — co najwyżej jeden paragon na wydatek.
- FK `(group_id, expense_id)` do `expenses (group_id, id)`, żeby paragon nie przeszedł do innej grupy.
- Wydatek bez tego wiersza nie ma paragonu. Sam wydatek (tytuł, kwota, data, kategoria, płatnik) jest kompletny bez niego.
- Usuwanie: dopóki etap bez kont kasuje wydatek fizycznie, przyszły klucz obcy może użyć `ON DELETE CASCADE` na tym załączniku. Docelowo wydatek ma być wycofywany, nie kasowany; to jest do poprawy razem z kontami, nie blokuje dodania tabeli.

### `receipt_files` — prywatne pliki

Poniższy model wielu plików pozostaje propozycją. Pierwszy wariant zapisuje obraz bezpośrednio w `receipts`.

`id`, `group_id`, `receipt_id`, `uploaded_by_user_id`, `storage_key` UNIQUE, `mime_type`, `size_bytes`, `sha256`, `created_at`, `status` (`pending`, `ready`, `failed`, `deleted`).

- Plik należy do paragonu, nie bezpośrednio do wydatku. Jeden paragon może mieć kilka zdjęć.
- `storage_key` jest wygenerowanym kluczem, nie ścieżką przekazaną przez użytkownika ani publicznym URL-em.
- FK `(group_id, receipt_id)` zapewnia zgodność grupy. Endpoint pobrania zawsze sprawdza dostęp i docelowe prawo do zdjęć.
- Format i rozmiar są sprawdzane po zawartości pliku. Hash służy do wykrycia możliwego duplikatu; nie jest globalnie unikalny, bo ponowne zdjęcie nie dowodzi tego samego wydatku.
- Zapis pliku i bazy nie stanowią jednej transakcji: status oraz procedura porządkowania plików obsługują przerwanie przesyłania i osierocone dane.
- Przyszła zmiana dysku na prywatny magazyn chmurowy nie wymaga zmiany identyfikatorów paragonów.

### `ocr_runs` — próby lokalnego odczytu

Pierwszy wariant OCR działa w przeglądarce i nie zapisuje surowego tekstu ani prób odczytu w bazie. Opcjonalny odczyt Anthropic (`POST /api/groups/{group_id}/receipts/analyze`) też nie tworzy wiersza `ocr_runs`, paragonu ani wydatku. Zwraca tylko szkic do potwierdzenia.

`id`, `receipt_file_id` FK, `status` (`queued`, `running`, `succeeded`, `failed`), `engine`, `engine_version`, `started_at`, `finished_at`, `result_json`, `error_code`.

Wynik zawiera odczytane teksty, pozycje, wartości i opcjonalne pewności rozpoznania. Brakujące pola pozostają brakujące. JSON zapisuje kwoty jako tekst lub całkowite grosze, a ilości dziesiętne jako tekst — bez obliczeń `float`. Dane surowe są prywatne i nie trafiają do logów. Kolejna próba tworzy nowy rekord; nie nadpisuje automatycznie poprawek użytkownika ani zatwierdzonego wydatku. Przy zadaniach w tle potrzebne będą ograniczone ponowienia i odzyskiwanie przerwanych zadań; wybór kolejki jest osobnym zadaniem.

## 8. Produkty, kategorie i podziały

### `categories`

`id`, `name` UNIQUE, `is_active`, `sort_order`. Wspólny słownik aplikacji. Wydatek wskazuje jedną pozycję tego słownika przez `expenses.category_id`. Własne kategorie grup nie są jeszcze wymaganiem.

### `receipt_items` — poprawione pozycje paragonu

Migracja `15ab3ed915d0` dodaje `groups.receipt_item_categories_enabled` z domyślnym `true` także dla istniejących grup, kategorię „Higiena i kosmetyki” oraz tabelę pozycji. Ustawienie właściciela dotyczy tworzenia nowych paragonów. Istniejące pozycje nadal liczą się w raportach i można je poprawić.

| Pole | Znaczenie |
| --- | --- |
| `expense_id` | FK do `receipts.expense_id`. Część klucza głównego. |
| `position` | Kolejność od zera. Część klucza głównego. |
| `name` | Zatwierdzona, niepusta nazwa produktu. |
| `amount_minor` | Końcowa, nieujemna kwota pozycji w groszach. |
| `category_id` | FK do `categories.id`. |

Przy trybie `equal` suma pozycji musi odpowiadać kwocie wydatku. Przy trybie `items` różnica jest dozwolona i rozdzielana na osoby według reguły z `receipt_item_assignments`. Pusta lista pozycji oznacza cały paragon w kategorii wydatku. Podział według pozycji wymaga co najmniej jednej pozycji. Zatwierdzony wydatek, obraz i pozycje zapisują się w jednej transakcji. Pozycje pozostają w bazie po anulowaniu, a raporty pomijają anulowany wydatek. Ilości i osobne rekordy rabatów pozostają projektem dalszego etapu.

### `receipt_item_assignments` — kto dzieli pozycję

Migracja `9f2c6b18e4a7` dodaje tę tabelę i poszerza `expenses.split_mode` o wartość `items`. Istniejące wydatki zostają przy `equal`. Cofnięcie migracji odmawia pracy, gdy jest choć jeden wydatek `items` albo jakikolwiek wiersz przypisania, więc nie kasuje tych danych.

| Pole | Znaczenie |
| --- | --- |
| `expense_id`, `position` | Pozycja paragonu. FK do `receipt_items`, `ON DELETE CASCADE`. |
| `participant_id` | Osoba z `expense_participants` tego wydatku. FK `ON DELETE CASCADE`. |

Klucz główny to `(expense_id, position, participant_id)`. Indeks `(expense_id, participant_id)` przyspiesza sprawdzenie osoby. Przypisanie dotyczy tylko uczestników tego wydatku i tej grupy; składa to klucz obcy, a serwis odrzuca osobę spoza listy wydatku.

Pusta lista nie jest zapisywana. Formularz zaczyna od wszystkich uczestników wydatku, a zapis wymaga co najmniej jednej osoby przy pozycji. Dzięki temu późniejsza zmiana składu grupy nie przelicza starego paragonu.

Serwer, nie klient, liczy grosze:

1. Pozycja przypisana `n` osobom dzieli się przez `n`. Pierwsze `kwota % n` osób według `allocation_order` dostaje po jednym dodatkowym groszu.
2. `różnica = expenses.total_minor - suma amount_minor pozycji`. Dodatnia różnica (pozycje nie pokrywają kwoty) i ujemna (rabat ogólny albo zaokrąglenie) rozchodzą się metodą największej reszty, proporcjonalnie do sumy pozycji każdej osoby. Dodatkowy grosz dostaje największa część ułamkowa, a przy remisie wcześniejszy `allocation_order`. Osoba bez pozycji dostaje z różnicy zero.
3. Suma końcowych udziałów musi równać się kwocie wydatku. Wynik, nieujemne całkowite grosze, trafia do `equal_shares`. Suma pozycji równa zero przy dodatniej kwocie wydatku jest odrzucana, bo nie ma podstawy proporcji.

Edycja wydatku w tej samej transakcji podmienia pozycje, skład, przypisania i `equal_shares`. Anulowanie zostawia przypisania, ale wydatek znika z sald. Podział według sztuk nie jest zapisany w tej tabeli.

### `item_shares` — kto ponosi koszt produktu

Poniższy model ilości zostaje propozycją. Wdrożone przypisanie osób jest w `receipt_item_assignments`, a końcowe grosze w `equal_shares`.

`expense_id`, `item_id`, `participant_id`, `assigned_quantity` (opcjonalny dodatni `INTEGER`), `amount_minor` (nieujemny `BIGINT`), `selection_source` (`explicit`, `default`). PK `(item_id, participant_id)`.

- FK `(receipt_id, item_id)` do pozycji paragonu i `(expense_id, participant_id)` do uczestników wydatku. `expense_id` musi być wydatkiem tego paragonu. Nie da się podpiąć udziału do osoby z innego wydatku.
- `default_equal`: serwer tworzy wynik dla utrwalonej listy uczestników; nie pozostawia pustej listy do późniejszego dynamicznego przeliczenia.
- `selected_equal`: wybrane osoby dzielą koszt równo; `assigned_quantity` jest puste.
- `quantity`: przypisania są całkowitą liczbą sztuk, a kwoty dzielimy z wartości całej pozycji według ilości. Ten tryb nie jest dostępny dla produktów ważonych.
- `amount_minor` jest wynikiem serwera, nie zaufaną kwotą od klienta. Suma udziałów pozycji musi być równa jej `total_minor`.
- Propozycja dla niekompletnego podziału sztuk: pozostawić szkic i wymagać poprawienia przed potwierdzeniem. Nie wdrażamy tej reguły bez uzgodnienia z użytkownikiem.

### `expense_discounts` i `discount_shares` — rabaty ogólne

- `expense_discounts`: `id`, `expense_id`, `label`, `amount_minor > 0`, `split_method` (`equal`, `proportional`), `position`; `UNIQUE (expense_id, id)`.
- `discount_shares`: `expense_id`, `discount_id`, `participant_id`, `amount_minor >= 0`; PK `(discount_id, participant_id)`, z FK do rabatu oraz uczestnika tego samego wydatku.

Rabat produktu jest już uwzględniony w `receipt_items.amount_minor`. Poniższe osobne tabele rabatu pozostają propozycją. Wdrożony tryb `items` wlicza różnicę między kwotą wydatku a sumą pozycji bezpośrednio w `equal_shares`.

Rabaty ogólne w tym projekcie byłyby odejmowane dopiero na poziomie paragonu:

```text
suma kwot pozycji po rabatach produktowych − suma rabatów ogólnych
    = expenses.total_minor

koszt osoby = suma jej item_shares.amount_minor
             − suma jej discount_shares.amount_minor
```

Każdy rabat ma dokładnie rozdzieloną pełną kwotę. Nie sumujemy jednocześnie tych kwot i drugiego niezależnego „ostatecznego udziału”, bo tworzyłoby to dwa źródła prawdy. Proponujemy blokować ujemny koszt osoby przed zatwierdzeniem; sposób rozdziału nadmiernego rabatu równego wymaga uzgodnienia. Opłaty dodatkowe i zwroty dostaną osobny projekt zamiast ukrywania ich jako rabatów lub fałszywych produktów.

## 9. Długi, spłaty i salda

### `balance_entries`

Wdrożona tabela. Migracja `d4b7e2a91c58` utworzyła `settlements` ze stronami będącymi kontami. Migracja `e6a1c9d84f20` zmienia nazwę na `balance_entries`, dopisuje `kind` i przenosi strony na uczestników. Istniejące wiersze dostają `kind = 'settlement'`. Konto jest mapowane na uczestnika powiązanego z nim w tej grupie przez `group_memberships`. Gdy którejś strony nie da się tak wskazać, podniesienie się wycofuje i nie usuwa wiersza. `currency`, `version` i `client_request_id` nadal nie wchodzą do tabeli.

`id`, `group_id` FK, `kind` (`debt` albo `settlement`), `from_participant_id`, `to_participant_id`, `amount_minor > 0` (`BIGINT`, grosze), `settled_on` (`DATE`), opcjonalne `note` (do 200 znaków), `created_by_user_id` FK, `created_at`, opcjonalne `canceled_at` i `canceled_by_user_id`.

- Strony są różnymi uczestnikami tej samej grupy. Złożone FK `(group_id, from_participant_id)` i `(group_id, to_participant_id)` wskazują `group_participants`. Uczestnik nie musi mieć konta.
- `CHECK` wymaga rodzaju `debt` albo `settlement`, dodatniej kwoty, różnicy stron, notatki pustej albo niepustej do 200 znaków oraz pary pól anulowania: oba puste albo oba ustawione.
- Anulowanie nie kasuje wiersza. Cofnięcie `e6a1c9d84f20` odmawia pracy, gdy jest dług albo strona bez konta, i nie kasuje tych wierszy. Spłatę, której obie strony mają konto, cofnięcie zapisuje z powrotem jako `payer_user_id` i `receiver_user_id` w `settlements`. Cofnięcie `d4b7e2a91c58` nadal odmawia pracy, gdy w `settlements` jest choć jeden wiersz.
- Wpis jest rejestracją długu albo spłaty, bez oczekiwania na potwierdzenie drugiej strony. Dług nie ma flagi „spłacony”; spłata jest osobnym wpisem.
- Dla spłaty serwis odrzuca kwotę większą niż bieżąca propozycja przelewu od uczestnika płatnika do uczestnika odbiorcy. Dług nie używa tego limitu. Obie kwoty muszą być dodatnią liczbą groszy nie większą niż 99 999 999 999.
- Między dwoma kontami zapisać i anulować może płatnik, odbiorca albo właściciel grupy. Gdy jedna strona nie ma konta, robi to strona z kontem albo właściciel. Serwis blokuje wiersz grupy na czas zapisu. Nowy wpis nie przyjmuje osoby wycofanej.
- Klucz idempotencji `client_request_id` nadal nie jest zapisany. Formularz blokuje drugie wysłanie w tej samej chwili; nowej kolumny na to nie dodajemy.
- `settled_on` w bazie jest zwykłą datą. Serwis przyjmuje dzień od 2000-01-01 do roku od dzisiaj.
- Lista API zwraca najnowsze wiersze, domyślnie 50 i najwyżej 100. To limit zapytania, nie ograniczenie tabeli. Ścieżka to `/api/groups/{group_id}/balance-entries`, a anulowanie to `POST .../balance-entries/{id}/cancel`.
- Gdy salda grupy nie sumują się do zera, odczyt nie kończy się nieobsłużonym błędem. Serwer zapisuje w logu identyfikator grupy, bez kwot i nazw, i zwraca polski komunikat.

### Saldo jest wyliczane, nie ręcznie edytowane

Nie tworzymy tabeli `balances` ze zmienianym licznikiem. Dla uczestnika danej grupy:

```text
saldo uczestnika = zapłacone za zatwierdzone wydatki
                 − przypisane koszty zatwierdzonych wydatków
                 + nieanulowane spłaty, w których jest stroną „od”
                 − nieanulowane spłaty, w których jest stroną „do”
                 − nieanulowane długi, w których jest stroną „od”
                 + nieanulowane długi, w których jest stroną „do”
```

To jest wydatki + długi − spłaty. Jedna suma na osobę powstaje przy odczycie. Saldo dodatnie: osoba ma dostać zwrot. Saldo ujemne: ma dopłacić. Suma sald grupy musi wynosić zero. Uwzględniamy wyłącznie wydatki `confirmed` oraz wpisy z pustym `canceled_at`. Stroną jest uczestnik, także bez konta. Oba tryby, `equal` i `items`, odejmują koszt osoby z `equal_shares`. Dla `items` ta kwota jest już po podziale pozycji i różnicy, więc saldo nie sumuje pozycji drugi raz. Osobne gałęzie SQL dla `item_shares` i `discount_shares` pozostają propozycją na podział według sztuk.

Przykład: Ty płacisz 100 zł, koszty dzielicie po 50 zł z Gabi. Twoje saldo to +50 zł, Gabi −50 zł. Gabi rejestruje zwrot 20 zł: Twoje saldo wynosi +30 zł, Gabi −30 zł.

Propozycje uproszczonych przelewów wyliczamy z aktualnych sald. Nie zapisujemy ich jako rzeczywistych spłat i nie obiecujemy matematycznie minimalnej liczby przelewów bez wybranego algorytmu.

Bieżący widok korzysta z GET /api/groups/{group_id}/balances po sprawdzeniu członkostwa. Zapytanie sumuje płatności, odejmuje zapisane udziały i dolicza nieanulowane długi oraz spłaty w jednym odczycie. Pokazuje aktywne osoby także przy zerowym saldzie, a wycofane osoby tylko przy niezerowym. Algorytm łączy dłużników i wierzycieli w kolejności utworzenia uczestnika, z identyfikatorem jako rozstrzygnięciem remisu. API zwraca kwoty w groszach jako ciągi cyfr z ewentualnym znakiem minus, by przeglądarka mogła odczytać je dokładnie jako BigInt.

## 10. Potwierdzanie, historia i równoczesna edycja

### Proponowana transakcja potwierdzenia

1. Sprawdź aktywne konto, członkostwo i wymagane uprawnienia.
2. Zablokuj rekord wydatku (`SELECT ... FOR UPDATE`) i porównaj `version` z wersją klienta. Konflikt oznacza konieczność odświeżenia danych, nie nadpisanie cudzej zmiany.
3. Sprawdź, czy płatnik, uczestnicy i wszystkie przypisania należą do właściwej grupy/wydatku.
4. Sprawdź kompletność danych, ilości, kwoty i rabaty; oblicz udziały dokładnie w groszach.
5. Sprawdź zgodność sum pozycji, udziałów, rabatów i kosztów osób z końcową sumą.
6. Zapisz wynik i jawne potwierdzenie użytkownika, zwiększ wersję i zatwierdź transakcję.

Utworzenie grupy z właścicielem, przyjęcie zaproszenia oraz edycja finansowa również muszą być atomowe. Operacje wpływające na właścicieli wymagają blokady grupy, aby dwa równoległe żądania nie pozbawiły jej ostatniego właściciela.

### `expense_revisions` — proponowana historia zatwierdzonych zmian

`id`, `expense_id`, `version`, `changed_by_user_id`, `created_at`, `change_kind`, `snapshot_json`; `UNIQUE (expense_id, version)`.

To prywatny, ograniczony schematem snapshot poprawionych danych i udziałów po zatwierdzeniu/edycji/anulowaniu, bez surowego OCR, tokenów i pliku zdjęcia. Kwoty zapisane są jako całkowite grosze. Aktualne tabele relacyjne pozostają źródłem sald; historii nie doliczamy drugi raz. Nie jest to log aplikacji. Wprowadzenie historii i jej dostępność są propozycją techniczną, nie dotychczas zatwierdzoną funkcją. Długi i spłaty nie mają osobnej historii edycji: korekta to anulowanie wiersza i nowy zapis.

## 11. Co sprawdza baza, a co serwisy

**W bazie:** klucze główne/obce, zgodność rodziców przez złożone FK, unikalność nazw kont i członkostw, brak wpisu samemu sobie, nieujemne kwoty pozycji/udziałów, dodatnie długi i spłaty, waluta, dozwolone statusy, warunkowa kompletność rekordu wydatku.

**W serwisach w jednej transakcji:** członkostwo i role, kompletność pozycji zależna od statusu rodzica, suma udziałów, suma ilości sztuk, zgodność sum całego paragonu, dzielenie groszy i rabatów, ochrona ostatniego właściciela, przejścia statusów, konflikt wersji.

Zwykłe `CHECK` PostgreSQL nie zapewnia reguł sumujących inne wiersze/tabele. Nie opisujemy `CHECK (sum(udziałów) = suma)` jako wykonalnego ograniczenia. Jeśli później potrzebna będzie ochrona także przed bezpośrednimi zapisami SQL, rozważymy odroczone constraint triggers. Pierwsza implementacja ma jeden autoryzowany kanał zapisu: serwisy backendu.

## 12. Indeksy i usuwanie danych

Poza indeksami PK/UNIQUE potrzebujemy przede wszystkim:

- `group_memberships (user_id, status, group_id)` — lista dostępnych grup.
- `group_participants (group_id)` i `group_roles (group_id)`.
- `group_invitations (invited_user_id, status)`.
- `ix_expenses_group_purchase_date` na `expenses (group_id, purchase_date, id)` obsługuje zakres dat i kolejność listy od najnowszych wydatków. Lista i raporty wybierają wydatki ze statusem `confirmed`.
- `expenses (group_id, payer_participant_id)`.
- `receipts (expense_id)` — unikalność i tak daje ten indeks; osobny nie jest potrzebny.
- `receipt_items (receipt_id)`.
- `item_shares (expense_id, participant_id)`.
- `receipt_files (receipt_id)`; `ocr_runs (receipt_file_id, started_at DESC)`.
- `balance_entries (group_id, created_at, id)` oraz indeksy `from_participant_id` i `to_participant_id`. Lista jest od najnowszego zapisu.
- `auth_sessions (user_id)` i indeksu daty wygaśnięcia do porządkowania.

Nie dodajemy indeksu na każde pole. FK po stronie dziecka wymagają świadomego dobrania indeksów — sam PostgreSQL nie tworzy ich automatycznie dla wszystkich referencji.

Referencje finansowe do kont, grup i uczestników: `ON DELETE RESTRICT` lub równoważne zachowanie `NO ACTION`. Nie kaskadujemy usunięcia konta na historię wydatków. Członkostwo można wyłączyć bez usuwania uczestnika. Zależne wiersze roboczego szkicu mogą mieć `CASCADE`, ale uprawniona operacja usunięcia musi wcześniej sprawdzić status. Docelowe anonimizowanie kont, retencja zdjęć i usuwanie historii wymagają osobnych zasad.

## 13. Migracje istniejącego projektu

Nie zmieniamy już zastosowanej migracji `c47dca04048e`. Nie usuwamy bazy ani wolumenu.

1. **Grupy i tożsamość:** utwórz konta; migracją zmień nazwę `households` na `groups`, zachowując UUID, nazwy i czas utworzenia. Dodaj typ grupy (`home` dla istniejących gospodarstw), walutę i pozostałe pola. Przemianuj ograniczenia. Dodaj uczestników, role, członkostwa i sesje.
2. **Własność starych grup:** nowy autor/właściciel nie może zostać wymyślony w migracji. Najpierw dopuszczalne puste pole, potem jawne przypisanie istniejących grup do wskazanego konta i członkostwa, a dopiero następnie wymagane `NOT NULL`. Jeżeli baza jest pusta, należy to sprawdzić, nie zakładać. Zmiana modelu `Household` na `Group` i API idzie razem z migracją; nie zmieniamy nazwy kolumny wyłącznie w kodzie.
3. **Zaproszenia:** dołóż zaproszenia i jawne łączenie kont z uczestnikami.
4. **Szkice i pliki:** wydatki są rodzicem. Paragon, zdjęcia i próby OCR dochodzą później jako opcjonalny załącznik `receipts` (zero albo jeden na wydatek), bez zmiany identyfikatora wydatku.
5. **Podział:** kategoria wydatku jest już przy `expenses.category_id`. Pozycje paragonu, udziały i rabaty oraz serwis potwierdzania dochodzą później. Kategoria pojedynczego produktu pozostaje otwarta.
6. **Rozliczenia:** salda i propozycje przelewów są w aplikacji. Spłaty doszły migracją `d4b7e2a91c58` jako pusta tabela `settlements`. Migracja `e6a1c9d84f20` zmienia jej nazwę na `balance_entries`, dopisuje rodzaj `debt` | `settlement` i przenosi istniejące strony z kont na uczestników tej grupy. Przed jej uruchomieniem na używanej bazie potrzebna jest kopia. Cofnięcie odmawia pracy przy długu albo stronie bez konta. Historia edycji wpisów pozostaje poza tą migracją: korekta to anulowanie i nowy zapis.

Przed każdą migracją na używanej bazie robimy backup. Testujemy przejście od obecnej rewizji na tymczasowej bazie PostgreSQL, zachowanie istniejącego rekordu grupy i poprawność ograniczeń. Nie wykonujemy testowych `downgrade` na bazie z rzeczywistymi danymi.

## 14. Plan testów akceptacyjnych

- Konto bez członkostwa nie odczyta grupy, wydatku, zdjęcia ani OCR nawet po podaniu prawidłowego UUID.
- Nie da się użyć uczestnika z innej grupy ani przypisać udziału do innego wydatku.
- Ręczny uczestnik bez konta może być płatnikiem i mieć udziały, ale nie może się zalogować.
- Dodanie członka grupy nie zmienia wcześniejszych udziałów; jawna edycja konkretnego wydatku może je zmienić.
- Paragon 100 zł podzielony na trzy osoby daje dokładnie 100 zł łącznie, z jawnym rozdziałem grosza.
- Sześć sztuk za 30 zł w proporcji 3/2/1 daje 15/10/5 zł; produkt ważony nie pozwala na przypisania ilościowe.
- Rabat produktowy i ogólny nie są odliczane dwukrotnie; brak kwoty nie jest zerem.
- Niepełny odczyt i szkic nie wpływają na saldo; zatwierdzenie wymaga działania użytkownika.
- Zmiana zatwierdzonego paragonu wpływa na saldo raz, a nie dodaje drugiego wydatku.
- Spłata częściowa zmniejsza zadłużenie, a suma sald grupy wynosi zero.
- Ponowienie żądania po utracie połączenia nie tworzy kolejnej spłaty ani wydatku.
- Dwie edycje tej samej wersji kończą się jednym zapisem i jednym konfliktem.
- Migracja zachowuje istniejące gospodarstwo oraz jego identyfikator.

## 15. Decyzje przed implementacją poszczególnych etapów

Nie musimy rozstrzygać wszystkiego przed utworzeniem kont i grup. Przed uruchomieniem odpowiedniej funkcji trzeba ustalić:

1. Akceptację zaproszeń, wyszukiwanie kont i jawne łączenie uczestników z kontami.
2. Domyślne role i prawa do cudzych przypisań, zdjęć, anulowania i spłat.
3. Pełność podziału sztuk, zasady rabatu ogólnego i regułę rozdzielania groszy.
4. Opłaty dodatkowe, zwroty, nadpłaty, opuszczanie grup oraz historię zmian.
5. Listę kategorii, limity plików i zasady przechowywania szkiców/zdjęć.

## 16. Późniejsza chmura

Ten sam schemat może działać na lokalnym i hostowanym PostgreSQL. Aplikacje telefonów nadal korzystają wyłącznie z API. Przy przenosinach przenosimy bazę i prywatne pliki, ustawiamy konfigurację połączeń, uruchamiamy migracje oraz backupy. Jedna wspólna baza jest źródłem danych; ten projekt nie implementuje synchronizacji wielu baz ani trybu offline. Wydatków finansowych nie rozstrzygamy automatycznie zasadą „ostatni zapis wygrywa”.

## Źródła techniczne

- [PostgreSQL 18 — constraints](https://www.postgresql.org/docs/18/ddl-constraints.html): CHECK, klucze obce, unikalność i ograniczenia obejmujące wiele wierszy.
- [PostgreSQL 18 — typy liczbowe](https://www.postgresql.org/docs/18/datatype-numeric.html): liczby całkowite i dokładne NUMERIC.
- [PostgreSQL 18 — blokady](https://www.postgresql.org/docs/18/explicit-locking.html): blokowanie wierszy przy współbieżnej aktualizacji.
