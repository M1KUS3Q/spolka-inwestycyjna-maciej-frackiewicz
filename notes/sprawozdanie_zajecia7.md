# Sprawozdanie powykonawcze — Agregator diet pudełkowych

**Projekt:** relacyjna baza danych dla agregatora diet pudełkowych  
**Zajęcia:** 7 — faza fizyczna  
**Zespół:** 5 osób; każda faza była dzielona równo między członków  
**Data:** 3 grudnia 2026

## Streszczenie

Projekt dostarczył działający model relacyjny agregatora diet pudełkowych: 30 tabel, 20 raportów, 5 funkcji wyszukiwania i ponad 1,7 mln rekordów danych testowych. Największą wartością modelu jest rozdzielenie planu logicznego od fizycznej dostawy oraz znormalizowany katalog posiłków. Największą słabością — przeniesienie reguł biznesowych do seedera, rozjazd dokumentacji z DDL oraz dobór indeksów bez danych o rzeczywistym obciążeniu. Pomiary `EXPLAIN` pokazują, że część indeksów działa wyraźnie (`q1`, `f4`), jeden pomaga tylko w podplanie (`f1`), a indeksy trigramowe `f5` nie są używane przy obecnej skali. Proponowana modyfikacja zastępuje `Billing` 1:1 z zamówieniem rozliczeniem miesięcznym (`Settlement` + `SettlementLine`) opartym na faktycznie zrealizowanych dniach.

## 1. Cel i zakres sprawozdania

Sprawozdanie obejmuje fazy 1–6 projektu: analizę wymagań, diagram obiektowo-związkowy, schematy relacji i normalizację do III postaci normalnej, skrypt DDL, seeder, raporty i funkcje wyszukiwania oraz dobór indeksów wraz z pomiarami `EXPLAIN`.

Dokument nie jest opisem funkcjonalności systemu. Jest krytyczną analizą założeń i decyzji podjętych na początku projektu, oceną ich skutków w późniejszych fazach oraz listą wniosków, które powinny zmienić sposób pracy nad kolejnymi fazami. Druga część sprawozdania opisuje proponowaną modyfikację projektu — rozliczenie miesięczne oparte na faktycznie zrealizowanych dniach — która będzie podstawą zajęć 8 i 9.

Zakres oceny obejmuje artefakty w repozytorium: `notes/wymagania.md`, `notes/ERD.md`, `notes/3FN.md`, `pg/createdb.sql`, `seed/seed_database.py`, 20 zapytań w `pg/queries/`, 5 funkcji w `pg/functions/` oraz historię commitów. Poza zakresem pozostają: implementacja aplikacji użytkowej, integracje z bramkami płatności i systemami logistycznymi, testy z prawdziwymi użytkownikami oraz testy obciążeniowe w środowisku produkcyjnym.

## 2. Metoda oceny

Ocenę oparliśmy na trzech rodzajach danych:

1. **Artefakty projektu** — wymagania, diagram ERD, schematy relacji, DDL, seeder, zapytania i funkcje. Porównaliśmy je ze sobą, żeby wykryć rozjazdy i nieudokumentowane decyzje.
2. **Dane i skala** — seeder z `SEED=42` wygenerował 1 721 969 rekordów, w tym 100 000 posiłków, 12 000 zamówień, 113 625 dostaw, 139 798 planów dziennych, 629 828 pozycji planów, 4 500 opinii i 1 200 reklamacji. Stały seed pozwolił porównać plany zapytań na dokładnie tych samych danych.
3. **Pomiary `EXPLAIN (ANALYZE, BUFFERS)`** — dla wszystkich 20 zapytań i 5 funkcji, w dwóch wariantach: bez sześciu jawnych indeksów wydajnościowych i po ich utworzeniu. Pomiary zapisano w `measurements/`; metodę i ograniczenia opisano w aneksie A.

Pomiary wykonano na lokalnym PostgreSQL 18.7. Docelowe środowisko projektu to `postgres:17-alpine` z `pg/docker-compose.yml`; różnica wersji może wpływać na wybór planu, ale nie zmienia kierunku wniosków. W środowisku, w którym pracowaliśmy, nie było pluginu `docker compose`, dlatego użyliśmy lokalnego klastra na porcie `55432`.

## 3. Założenia i ograniczenia przyjęte na starcie

Poniższa tabela zestawia najważniejsze założenia z fazy konceptualnej i ich późniejsze skutki. Nie wszystkie były błędne — część z nich była świadomym uproszczeniem, które się opłaciło. Chodzi o to, żeby oddzielić decyzje nośne od tych, które ograniczyły projekt.

| Obszar | Założenie lub ograniczenie | Co dało | Gdzie ograniczyło |
|---|---|---|---|
| Zakres integracji | Brak integracji z bramkami płatności, flotą kurierską i ERP/WMS. Baza rejestruje dane, ale nie steruje procesami zewnętrznymi. | Kontrolowany zakres i prostszy model. | Brak statusów płatności, zwrotów i rozliczeń częściowych; logistyka dostaw poza modelem. |
| Role i uprawnienia | Wymagane minimum 4 poziomy dostępu; zrealizowaliśmy je jako 6 kodów uprawnień w relacji N:M. | Elastyczny RBAC, możliwość dodawania ról bez zmiany schematu. | Baza nie wymusza, że pracownik cateringu ma firmę, a klient jej nie ma; przypisania ról są poprawne tylko dzięki seederowi. |
| Walidacja reguł | Reguły biznesowe miały być pilnowane w warstwie aplikacji, a nie w bazie. | Prostszy DDL i szybsze iterowanie. | Baza akceptuje stany niezgodne z wymaganiami; seeder stał się faktycznym strażnikiem reguł, a nie tylko generatorem danych. |
| Dane | Tylko dane syntetyczne; brak prawdziwych użytkowników i testerów. | Powtarzalność, duża skala i możliwość testowania zapytań. | Brak rzeczywistego rozkładu użycia; decyzje o indeksach i progach raportowych opierają się na założeniach, nie na telemetrii. |
| Infrastruktura | Pojedynczy węzeł PostgreSQL, lokalny Docker, brak klastra i testów obciążeniowych. | Proste uruchomienie i niski koszt. | Nie sprawdziliśmy zachowania pod współbieżnością, przy awariach i przy większym ruchu. |
| Pieniądze i czas | Jedna waluta (PLN), `TIMESTAMP` bez strefy czasowej. | Prostszy model i mniej kolumn. | Model nie jest gotowy na wiele walut ani na precyzyjne rozliczenia międzynarodowe; strefa czasowa może wpływać na granice okresów rozliczeniowych. |
| Usuwanie danych | Zamiast fizycznego usuwania stosujemy `ON DELETE RESTRICT` i logiczne archiwizowanie (`User.archived`). | Zachowanie historii i spójności dokumentów finansowych. | Brak formalnej polityki retencji; utrudnione realizowanie prawa do usunięcia danych i rośnie objętość bazy. |
| Harmonogram dostaw | Zrezygnowaliśmy z flagi `exclude_weekends` na rzecz jawnych dat w `DailyPlan`. | Dokładny harmonogram dzień po dniu; jedna dostawa może obsłużyć wiele dni i domowników. | Więcej wierszy i głębsze złączenia w raportach; w `notes/ERD.md` pozostało pole `exclude_weekends`, którego nie ma w DDL. |
| Rozliczenia | Jedno zamówienie = jeden rekord `Billing`, opłata z góry, kwota zapisana jako snapshot. | Proste rozliczenie i odporność na zmiany cennika. | Brak rozliczenia miesięcznego, zwrotów i opłat częściowych; to jest główne założenie, które zmieniamy w tej fazie. |
| Dokumentacja | Markdown i Mermaid w repozytorium git. | Łatwe diffy, przegląd i wersjonowanie razem z kodem. | Ręcznie utrzymywane diagramy rozjeżdżają się z DDL; brak generowania diagramów z bazy. |

## 4. Analiza krytyczna (SWOT)

### 4.1 Mocne strony

- **Rozdzielenie planu logicznego od fizycznej dostawy.** `OrderItem` opisuje pozycję zamówienia, `DailyPlan` — konkretny dzień, `PlanItem` — posiłek na porę dnia, a `Delivery` — fizyczne doręczenie. Relacja `DeliveryDailyPlan` pozwala jednej dostawie obsłużyć plany z wielu dni i wielu domowników. To wymaganie byłoby bardzo trudne do wyrażenia przy dostawie 1:1 z dniem.
- **Znormalizowany katalog posiłków.** `Meal`, `Ingredient`, `Allergen`, `MealIngredient` i `MealAllergen` umożliwiają wyszukiwanie posiłków bez alergenów (`f1`), analizę współwystępowania składników (`q12`) i analizę alergenów w ofercie (`q13`). Przechowywanie składu jako tekstu albo JSON-a w `Meal` zablokowałoby te zapytania.
- **Elastyczny model uprawnień.** Sześć kodów uprawnień w relacji N:M (`UserPermission`) zamiast jednej kolumny `role` pozwala łączyć role i dodawać nowe bez migracji schematu.
- **Snapshoty cen.** `OrderItem.daily_price_snapshot` zabezpiecza historię przed zmianą cennika. To dobra decyzja, którą warto zachować także w nowym modelu rozliczeń.
- **Więzy deklaratywne.** Domena `postal_code`, `CHECK` dla NIP, REGON, e-maila, ocen i statusów, klucze unikalne oraz jawne akcje `ON DELETE` dają solidną podstawę integralności.
- **Powtarzalny seeder.** `SEED` pozwala odtworzyć dokładnie te same dane, a dane referencyjne są w CSV. Dzięki temu pomiary `EXPLAIN` są porównywalne.
- **Analityczne SQL.** 20 zapytań i 5 funkcji pokrywa CTE, funkcje okna, `FILTER`, percentyle i `GROUPING SETS`. To dobry warsztat do omawiania planów zapytań.
- **Utrwalone pomiary.** Po tej fazie dysponujemy pełnym zestawem planów przed i po indeksach oraz skryptem `measurements/run_explain.py`, więc wnioski można odtworzyć.

### 4.2 Słabe strony

- **Reguły biznesowe żyją w seederze, nie w bazie.** Seeder pilnuje pokrycia kodów pocztowych, własności adresu, jednego adresu domyślnego, blokady menu na 24 godziny i ocen dopiero po dostawie. Schemat nie wymusza tych reguł. Baza „przechodzi” testy tylko dlatego, że generator jest dobrze wychowany.
- **Rozjazd dokumentacji i DDL.** `notes/ERD.md` zawiera `Order.exclude_weekends`, `Review.moderation_note`, `Complaint.catering_company_id` i dopuszcza `Review.delivery_id = NULL`; w `pg/createdb.sql` tych elementów nie ma albo mają inne znaczenie. Część różnic to świadome przejście od modelu konceptualnego do logicznego, ale nie zapisaliśmy, które różnice są celowe. `notes/ERD.md` i `notes/3FN.md` zawierają dwa pełne diagramy, a katalog zapytań jest zdublowany między `notes/propozycje_kwerend.md` a `pg/queries/`.
- **Indeksy nie były dobierane pod rzeczywiste obciążenie.** Powstało sześć jawnych indeksów, głównie pod `f1`, `f4`, `f5` i `q1`. Nie mieliśmy telemetrii ani prawdziwych użytkowników. Pomiar pokazał, że indeksy trigramowe dla `f5` nie są w ogóle używane przy 1 200 reklamacjach, a `f1` zyskuje tylko w podplanie, nie end-to-end.
- **Raporty są związane z rozkładem danych i z datą.** `q18` ma wpisany na stałe zakres 2025-01-01–2026-01-01, więc w 2026 roku po cichu pomija nowsze dane. `q16` używa progów 100/150 opinii dobranych pod rozkład z seedera, a nie pod rzeczywistą istotność statystyczną.
- **Model rozliczeń jest sztywny.** `Billing` jest 1:1 z `Order`, opłata jest z góry, a kwota nie podlega korektom. Nie da się rozliczyć klienta miesięcznie ani rozłożyć jednego zamówienia na kilka okresów.
- **Brak ról bazodanowych i RLS.** Aplikacja łączy się jako właściciel schematu; nie ma rozdziału uprawnień ani izolacji danych między firmami cateringowymi.
- **Brak polityki retencji.** `RESTRICT` i `archived` to decyzja projektowa, ale nie wymaganie; nie ma dokumentu opisującego, jak długo trzymamy dane i jak je usuwać.
- **Brak testów obciążeniowych i współbieżnościowych.** Pomiary są jednowątkowe, na jednym węźle i na danych syntetycznych.

### 4.3 Szanse

- **Indeksy sterowane obciążeniem.** `pg_stat_statements`, `pg_stat_user_indexes` i `auto_explain` pozwalają po wdrożeniu ustalić, które zapytania dominują i które indeksy są rzeczywiście używane. To naturalne rozwinięcie wniosku o telemetrii.
- **Wymuszanie reguł w bazie.** Triggery, częściowe indeksy unikalne, `EXCLUDE` i ewentualne zmaterializowanie `catering_company_id` w `Order` mogą przenieść część reguł z seedera do DBMS.
- **Rozliczenie miesięczne i rezygnacja z dni.** Zmiana modelu `Billing` na `Settlement` + `SettlementLine` otwiera drogę do zwrotów, korekt i pomijania wybranych dni.
- **Wydajność raportów.** Widoki zmaterializowane, partycjonowanie `Delivery` i `DailyPlan` po dacie oraz indeksy BRIN dla tabel append-only mogą ograniczyć koszt raportów przy wzroście danych.
- **Audyt i historia.** Tabele historii statusów zamówień i dostaw oraz wersjonowanie cenników poprawiłyby rozliczalność.
- **Porównanie z NoSQL.** Model menu i planów dziennych nadaje się do dokumentowego podejścia; warto sprawdzić je w fazie 10–13, zachowując finansowe części w relacyjnej bazie.

### 4.4 Zagrożenia

- **Błąd wynikający z danych syntetycznych.** Rozkłady w seederze są zaprojektowane, a nie zaobserwowane. Wnioski o wydajności i progach raportowych mogą nie przenieść się na rzeczywiste dane.
- **Wzrost wolumenu.** `DailyPlan` i `PlanItem` rosną liniowo z liczbą klientów i dni; bez partycjonowania i archiwizacji raporty będą się degradować.
- **Dryf schematu i utrata uzasadnień.** Przy pięciu osobach i równym podziale faz koszt utrzymania spójności artefaktów rośnie. Bez źródła prawdy i snapshotów etapów łatwo powtórzyć rozjazd ERD–DDL.
- **Wymagania prawne i audytowe.** Dane osobowe, dokumenty finansowe i retencja wymagają polityki, której obecnie nie ma.
- **Zależność od specyfiki PostgreSQL.** `pg_trgm`, `percentile_cont`, `GROUPING SETS` i `FILTER` są wygodne, ale utrudniają przeniesienie na inny DBMS.
- **Koszt zapisu indeksów.** Każdy dodatkowy indeks obciąża `INSERT`/`UPDATE`; przy tabelach takich jak `Delivery` i `DailyPlan` trzeba go bilansować.

## 5. Wnioski konstruktywne

Poniższe wnioski są próbą odpowiedzi na pytanie „co zrobilibyśmy inaczej, mając już wiedzę z faz 1–6”. Każdy zawiera dowód, konsekwencję i propozycję działania.

### 5.1 Indeksy powinny wynikać z obciążenia, a nie tylko z kształtu zapytań

**Dowód.** Przy 1 200 reklamacjach PostgreSQL nie użył indeksów trigramowych `idx_complaint_subject_trgm` ani `idx_complaint_desc_trgm`; wybrał `Seq Scan on "Complaint"`. Czas `f5` wzrósł z 1,15 ms do 2,41 ms, co przy tak małej tabeli jest szumem, ale pokazuje, że indeks nie przynosi korzyści. Jednocześnie `q1` zyskał 38,9% dzięki `idx_delivery_order_status`, a `f4` — 44,0% dzięki `idx_complaint_order`. Ten sam indeks `idx_delivery_status_order` był używany dla `FAILED` i `IN_TRANSIT`, ale nie dla `DELIVERED`, które stanowi 91% dostaw.

**Konsekwencja.** „Optymalizacja” nie jest własnością zapytania, tylko pary zapytanie–rozrzut parametrów–skala. Bez danych o użyciu możemy uzasadnić indeks dla przewidywanego obciążenia, ale nie możemy twierdzić, że jest optymalny.

**Co dalej.** Rozdzielić indeksy wymagane przez więzy (`UNIQUE`, `PRIMARY KEY`, klucze obce) od indeksów dostępowych. Dla tych drugich zbierać `pg_stat_statements` i `pg_stat_user_indexes`, a przeglądu dokonywać okresowo, z możliwością usunięcia indeksu, który nie jest używany. Przy projektowaniu testów używać reprezentatywnych rozkładów parametrów, a nie jednego „ładnego” wywołania.

**Miara.** Udział zapytań, które korzystają z indeksu; liczba indeksów nieużywanych; p95 czasu odpowiedzi po wdrożeniu.

### 5.2 Rozdzielenie planu logicznego od fizycznej dostawy było decyzją nośną

**Dowód.** Wymaganie „jedno fizyczne doręczenie może realizować plany na więcej niż jeden dzień lub obejmować paczki dla wielu domowników” jest wyrażone przez `DeliveryDailyPlan`. Gdyby `Delivery` była 1:1 z `DailyPlan`, ta sama dostawa nie mogłaby obsłużyć weekendu ani dwóch domowników. Model wymusił jednak głębokie złączenia: `q10`, `q11` i `q18` łączą cztery–pięć tabel, a seeder musi generować spójne łańcuchy `OrderItem → DailyPlan → PlanItem → DeliveryDailyPlan`.

**Konsekwencja.** Decyzja zwiększyła elastyczność, ale przeniosła złożoność do zapytań analitycznych i generatora danych. To klasyczny kompromis: poprawność modelu za cenę kosztu odczytu.

**Co dalej.** Zachować model. Dla raportów wprowadzić widoki zmaterializowane lub tabele agregujące (np. dzienne podsumowanie planów i dostaw), odświeżane po zamknięciu dnia. Zapisać tę decyzję jako ADR, żeby przy kolejnej modyfikacji nie „uproszczono” modelu przypadkiem.

**Miara.** p95 dla `q10`, `q11`, `q18`; koszt odświeżania widoków; czas generowania seedera.

### 5.3 Reguły biznesowe nie mogą być egzekwowane wyłącznie przez seeder

**Dowód.** Seeder pilnuje, żeby adres zamówienia należał do użytkownika, żeby kod pocztowy był obsługiwany przez firmę, żeby istniał dokładnie jeden adres domyślny i żeby opinia powstała po dostawie. Schemat tego nie wymusza:

- brak częściowego indeksu unikalnego `UserDeliveryAddress(user_id) WHERE is_default`;
- `Order` przechowuje `delivery_address_id` i `delivery_window_id`, ale nie ma `catering_company_id`, więc pokrycia kodów nie da się sprawdzić prostym więzem;
- `DailyPlan.locked_at` jest w seederze ustawiane na godzinę 18:00 dnia poprzedniego, a nie na 24 godziny przed dostawą;
- `Review` nie ma więzu wiążącego datę opinii z datą dostawy;
- nic nie wymusza, że `COMPANY_STAFF` ma `catering_company_id`, a `CLIENT` nie ma.

**Konsekwencja.** Baza akceptuje stany, które w aplikacji są zabronione. Testy przechodzą, bo seeder jest poprawny, a nie dlatego, że DBMS pilnuje reguł. To szczególnie ryzykowne przy importach, migracjach i ręcznych poprawkach.

**Co dalej.** Przenieść reguły do bazy tam, gdzie to możliwe: częściowy indeks unikalny dla adresu domyślnego, `CHECK`/trigger dla blokady 24 godzin, trigger lub materializacja `catering_company_id` w `Order`, trigger walidujący pokrycie kodu i własność adresu. Tam, gdzie reguła jest zbyt złożona, przynajmniej dodać testy negatywne, które próbują zapisać niepoprawny stan.

**Miara.** Odsetek reguł wymuszonych w DB; liczba testów negatywnych przechodzących bez warstwy aplikacji; liczba ręcznych korekt danych.

### 5.4 Cykl życia artefaktów wymaga jednego źródła prawdy i snapshotów etapów

**Dowód.** `notes/ERD.md` i `pg/createdb.sql` różnią się w kilku miejscach, ale nie ma zapisu, które różnice są celowe. Dwa pełne diagramy (`ERD.md`, `3FN.md`) są utrzymywane ręcznie. Katalog zapytań jest zdublowany. `q13` ma rozszerzenie `.sql`, pozostałe `.pgsql`. `pg/README.md` twierdzi, że `EXPLAIN` na funkcji pokazuje tylko `Function Scan`, a nasze funkcje `LANGUAGE sql` są inline'owane i plan wewnętrzny jest widoczny. Do tej fazy nie mieliśmy zapisanych wyników `EXPLAIN`; uzasadnienia indeksów częściowo pozostały tylko w historii commitów. Doświadczenie z seederem pokazało ten sam problem w warstwie wykonawczej: pierwsza wersja była zbyt surowa i trudna w utrzymaniu, a dopiero przepisanie jej dało powtarzalne dane i sensowne pomiary.

**Konsekwencja.** Nie można odróżnić świadomej decyzji od przypadku, a przy zmianie zespołu lub powrocie do projektu trzeba odtwarzać kontekst z historii git. To nie jest wniosek o „systematyczności”, tylko o braku zdefiniowanego cyklu życia artefaktów.

**Co dalej.** Przyjąć `pg/createdb.sql` jako źródło prawdy dla schematu, generować diagramy z DDL, zapisywać decyzje jako ADR, a wyniki `EXPLAIN` traktować jako artefakt eksperymentu (katalog `measurements/`). Dodać do CI kontrolę, czy diagram i DDL są spójne.

**Miara.** Zero niewyjaśnionych różnic ERD–DDL; każdy raport z pomiarów odtwarzalny z commita; liczba decyzji bez ADR.

### 5.5 Markdown i Mermaid w git były właściwym formatem, ale diagramy trzeba generować

**Dowód.** Markdown i Mermaid dobrze znoszą diffy, przegląd i wersjonowanie razem z kodem — to realna zaleta. Jednak ręcznie edytowane diagramy zaczęły się rozjeżdżać z DDL, a pełny diagram jest zdublowany w dwóch plikach.

**Konsekwencja.** Format był trafny; zabrakło procesu. Sam Markdown nie zapewnia spójności, jeśli źródłem prawdy jest ręcznie rysowany obrazek.

**Co dalej.** Generować diagramy z bazy (np. SchemaSpy, dbdocs, `pg_dump` + generator) i aktualizować je w tym samym commicie co DDL. Mermaid może pozostać warstwą prezentacji, ale nie źródłem prawdy.

**Miara.** Diagram odtwarzalny w CI; brak ręcznych edycji pliku diagramu.

### 5.6 Raporty muszą być parametryzowane i odporne na rozkład danych

**Dowód.** `q18` ma wpisany na stałe zakres 2025-01-01–2026-01-01; w 2026 roku pomija nowsze dane. `q16` używa progów 100/150 opinii dobranych pod rozkład z seedera, a nie pod rzeczywistą niepewność statystyczną. Wszystkie pomiary pochodzą z danych syntetycznych.

**Konsekwencja.** Raport może działać poprawnie na danych, na których go tworzono, i dawać mylące wyniki na innych. To szczególnie niebezpieczne w raportach finansowych i statystycznych.

**Co dalej.** Parametryzować okresy (np. `p_date_from`, `p_date_to` albo zakres względny), unikać stałych progów na rzecz wartości liczonych z danych (percentyle, przedziały ufności) i dokumentować założenia przy każdym raporcie. Dodać test, który uruchamia raport na co najmniej dwóch różnych okresach.

**Miara.** Raport działa na dowolnym poprawnym okresie; brak „magicznych” stałych w SQL; liczba raportów z jawnym parametrem czasu.

## 6. Kierunki rozwoju

Kierunki uszeregowaliśmy według stosunku korzyści do kosztu. Nie wszystkie są równie pilne; pierwsze dwa wynikają bezpośrednio z wniosków, a trzeci jest przedmiotem modyfikacji z sekcji 7.

1. **Obserwowalność i cykl życia indeksów (niski koszt, wysoka korzyść).** Włączyć `pg_stat_statements`, zbierać `pg_stat_user_indexes`, okresowo przeglądać indeksy nieużywane. Uzupełnić pomiary o reprezentatywne rozkłady parametrów, nie tylko pojedyncze wywołania.
2. **Wymuszanie reguł w bazie i RLS (średni koszt, wysoka korzyść).** Przenieść do DBMS reguły, które dziś zna tylko seeder; dodać role bazodanowe i polityki wierszy dla pracowników firm cateringowych. To także warunek bezpieczeństwa multi-tenant.
3. **Rozliczenie miesięczne (wysoki koszt, wysoka korzyść).** Zmiana modelu `Billing` na `Settlement` + `SettlementLine`, opisana w sekcji 7. To jednocześnie ćwiczenie `ALTER`, normalizacji i aktualizacji raportów na zajęcia 8–9.
4. **Wydajność raportów (średni koszt, średnia korzyść).** Widoki zmaterializowane dla `q10`, `q11`, `q18`; partycjonowanie `Delivery` i `DailyPlan` po dacie; indeksy BRIN dla tabel append-only; ewentualne tabele agregujące dzienne.
5. **Audyt i historia (średni koszt, średnia korzyść).** Historia statusów zamówień i dostaw, wersjonowanie cenników, rejestr korekt rozliczeń. Bez tego trudno odpowiedzieć na pytanie „dlaczego kwota się zmieniła”.
6. **Retencja i zgodność (średni koszt, wysoka odpowiedzialność).** Formalna polityka retencji, pseudonimizacja, procedura usuwania danych, rozdzielenie danych finansowych od operacyjnych.
7. **Pilotaż NoSQL (średni koszt, średnia korzyść).** Sprawdzić model dokumentowy dla menu i planów dziennych w fazie 10–13; finansowe części pozostawić w relacyjnej bazie. To dobre porównanie paradygmatów, ale nie zamiennik całości.
8. **Testy i CI (średni koszt, wysoka korzyść).** Testy kontraktowe reguł biznesowych, testy negatywne, migracje wersjonowane (np. Flyway/Liquibase) i automatyczne uruchamianie pomiarów `EXPLAIN` na wybranym zestawie zapytań.

## 7. Modyfikacja projektu: rozliczenie miesięczne

### 7.1 Zmienione założenie i uzasadnienie

Pierwotne założenie brzmiało: „jedno zamówienie generuje dokładnie jeden rekord rozliczeniowy”. W praktyce klient cateringu zamawia dietę na wiele dni, często na cały miesiąc, a płatność rozlicza za okres, nie za pojedyncze zamówienie. Przy obecnym modelu `Billing` 1:1 z `Order` nie da się:

- rozliczyć jednego zamówienia w dwóch miesiącach;
- rozliczyć klienta jednym dokumentem za wiele zamówień;
- pominąć dni, których nie zrealizowano;
- wystawić korekty bez nadpisywania historii.

Dlatego zmieniamy założenie na: **klient jest rozliczany raz w miesiącu, za dni faktycznie zrealizowane, a dokument rozliczeniowy jest niezmienny po wystawieniu**. To zmiana wymagania biznesowego, nie tylko porządki w schemacie. Nie była jeszcze konsultowana z prowadzącym; poniższa propozycja jest do zatwierdzenia.

### 7.2 Reguły biznesowe

Przyjęliśmy następujące reguły. Każda ma uzasadnienie biznesowe i techniczne:

1. **Jedno rozliczenie na klienta na miesiąc.** Uzasadnienie: typowy cykl fakturowania, jeden dokument na okres, łatwiejsze uzgodnienie. Technicznie wymuszamy unikalność `(user_id, period_start, period_end)` oraz brak nakładania się okresów.
2. **Płatne są tylko dni zrealizowane.** Uzasadnienie: przychód rozpoznajemy za usługę wykonaną; klient nie płaci za dostawę, która się nie odbyła. Technicznie: linia powstaje tylko dla `DailyPlan`, którego powiązana `Delivery` ma status `DELIVERED`. Dni `FAILED`, `CANCELLED` i `PLANNED` nie generują linii.
3. **Kwota linii jest snapshotem ceny.** Uzasadnienie: zmiana cennika nie może zmieniać historii. Technicznie: `unit_price_snapshot` z `OrderItem.daily_price_snapshot` i `quantity`; `amount` jako kolumna generowana.
4. **Suma rozliczenia jest snapshotem dokumentu.** Uzasadnienie: faktura musi być niezmienna. Technicznie: `total_amount` przechowywane i aktualizowane triggerem; dodatkowo widok kontrolny i zapytanie uzgadniające.
5. **Zamówienie może obejmować wiele miesięcy.** Uzasadnienie: dieta na przełomie miesiąca jest normalnym przypadkiem. Technicznie: jedna `OrderItem` może mieć `DailyPlan` w różnych okresach, więc linie trafiają do różnych `Settlement`.
6. **`Order.status = 'PAID'` znika z modelu zamówienia.** Uzasadnienie: płatność jest faktem rozliczeniowym, a nie statusem realizacji. Zamówienie opisuje cykl `NEW → CONFIRMED → IN_PROGRESS → COMPLETED/CANCELLED`; płatność opisuje `Settlement.status`.
7. **`Billing` przechodzi w stan legacy.** Uzasadnienie: nie usuwamy historii bez weryfikacji. Po migracji i okresie kontrolnym można go usunąć albo pozostawić jako archiwum.
8. **Rezygnacja z wybranych dni nie wchodzi do tej modyfikacji.** Uzasadnienie: bez modelu rozliczeniowego tworzyłaby tylko dług/zwrot. Po wprowadzeniu `Settlement` można ją dodać jako `DailyPlan.status` i po prostu nie generować linii.

### 7.3 Zmiana modelu danych

Nowe tabele:

```sql
CREATE TABLE "Settlement" (
    id              BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES "User"(id) ON DELETE RESTRICT,
    billing_data_id INTEGER NULL REFERENCES "BillingData"(id) ON DELETE SET NULL,
    period_start    DATE NOT NULL,
    period_end      DATE NOT NULL,
    status          VARCHAR NOT NULL DEFAULT 'OPEN',
    document_number VARCHAR NULL UNIQUE,
    total_amount    DECIMAL NOT NULL DEFAULT 0,
    issued_at       TIMESTAMP NULL,
    paid_at         TIMESTAMP NULL,
    CONSTRAINT chk_settlement_period CHECK (period_start <= period_end),
    CONSTRAINT chk_settlement_status CHECK (
        status IN ('OPEN', 'ISSUED', 'PAID', 'OVERDUE', 'CANCELLED')
    ),
    CONSTRAINT chk_settlement_total CHECK (total_amount >= 0),
    CONSTRAINT uq_settlement_user_period
        UNIQUE (user_id, period_start, period_end)
);

CREATE TABLE "SettlementLine" (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    settlement_id       BIGINT NOT NULL
        REFERENCES "Settlement"(id) ON DELETE CASCADE,
    daily_plan_id       BIGINT NOT NULL UNIQUE
        REFERENCES "DailyPlan"(id) ON DELETE RESTRICT,
    unit_price_snapshot DECIMAL NOT NULL,
    quantity            INTEGER NOT NULL,
    amount              DECIMAL GENERATED ALWAYS AS
        (unit_price_snapshot * quantity) STORED,
    CONSTRAINT chk_line_price CHECK (unit_price_snapshot >= 0),
    CONSTRAINT chk_line_quantity CHECK (quantity > 0)
);
```

Dodatkowo, żeby wykluczyć nakładające się okresy dla tego samego klienta:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE "Settlement"
    ADD CONSTRAINT ex_settlement_no_overlap
    EXCLUDE USING gist (
        user_id WITH =,
        daterange(period_start, period_end, '[]') WITH &&
    );
```

`EXCLUDE` jest mocniejszy niż `UNIQUE`: pozwala wykryć każdy okres nachodzący na już istniejący, nie tylko identyczny. To dobra ilustracja tego, że PostgreSQL potrafi wyrazić regułę biznesową deklaratywnie.

### 7.4 Normalizacja i więzy integralności

- `SettlementLine.amount` jest kolumną generowaną, więc nie można jej niezależnie zaktualizować. To zachowuje spójność i nie wprowadza anomalii aktualizacji.
- `Settlement.total_amount` jest agregatem wielu wierszy. W ścisłej III postaci normalnej byłby to atrybut pochodny i można by go nie przechowywać. Przechowujemy go świadomie jako snapshot dokumentu finansowego; spójność pilnuje trigger, a widok `v_settlement_reconciliation` oraz zapytanie `q21` wykrywają rozjazdy. To kontrolowana denormalizacja, nie przypadkowa.
- `SettlementLine.daily_plan_id UNIQUE` zapobiega podwójnemu rozliczeniu tego samego dnia. Jeśli w przyszłości dopuścimy korekty, trzeba będzie dodać `reversal_of_line_id` i zmienić unikalność na częściową (`WHERE reversal_of_line_id IS NULL`). To otwarta decyzja, ale pierwsza wersja może działać bez korekt.
- `Settlement` ma klucz obcy do `User` i opcjonalnie do `BillingData`; dane nabywcy są snapshotem z `BillingData` w momencie wystawienia. Jeśli klient zmieni dane firmy, historia faktury pozostaje poprawna.
- `SettlementLine` ma klucz obcy do `DailyPlan` z `ON DELETE RESTRICT`; nie można usunąć dnia, który został rozliczony.
- `Settlement.status` przechodzi przez `OPEN → ISSUED → PAID`; `OVERDUE` i `CANCELLED` obsługują wyjątki. Po `ISSUED` linie i suma są niezmienne.

### 7.5 Wpływ na raporty i funkcje

- `q1` (wielowymiarowa ocena firm): zamiast `SUM(Billing.amount)` trzeba sumować `SettlementLine.amount` i łączyć przez `DailyPlan → OrderItem → Order → DeliveryWindow`. To więcej złączeń, ale daje przychód per firma i per okres.
- `q2` (miesięczne przychody): może korzystać wprost z `Settlement.period_start` i `SettlementLine`, zamiast grupować `Billing` po dacie zamówienia.
- `q5` (struktura statusów zamówień): trzeba usunąć `PAID` z listy statusów albo zdefiniować go jako status pochodny. Rekomendacja: usunąć i przenieść płatność do `Settlement`.
- `q18` (aktywność miesięczna): bez zmian w logice dostaw; można dodać kolumnę z rozliczonym przychodem.
- Nowe `q21` (uzgodnienie): powinno zwracać co najmniej cztery klasy problemów: rozliczenia, których suma linii różni się od `total_amount`; zrealizowane dni bez linii; linie dla dni niezrealizowanych; nakładające się okresy (te ostatnie powinny być niemożliwe dzięki `EXCLUDE`).
- `q10`, `q11`, `q13`, `q16`, `q17`, `q19`, `q20` nie wymagają zmian, ale warto zastanowić się, czy `q10` i `q11` nie powinny pomijać dni niezrealizowanych — to zależy od definicji raportu.

### 7.6 Migracja i skrypt `ALTER`

Plan na zajęcia 9:

1. `ALTER TABLE "Billing" RENAME TO "BillingLegacy";` — zachowujemy historię i możliwość porównania.
2. Utworzyć `Settlement` i `SettlementLine` oraz rozszerzenie `btree_gist`.
3. Wypełnić nowe tabele z danych historycznych: dla każdego klienta i miesiąca utworzyć `Settlement`, a dla każdego `DailyPlan` powiązanego z `Delivery.status = 'DELIVERED'` — linię z `OrderItem.daily_price_snapshot` i `quantity`.
4. Ustawić `total_amount` triggerem lub jednym `UPDATE` po wstawieniu linii.
5. Porównać sumy z `BillingLegacy.amount`; różnice wynikają z dni `FAILED`/`PLANNED`, które stary model rozliczał, a nowy nie. Różnice trzeba opisać i zaakceptować biznesowo.
6. Zmienić `CHECK` na `Order.status`: najpierw zaktualizować istniejące `PAID` na status wynikający z dostaw (`COMPLETED` albo `IN_PROGRESS`), potem usunąć `PAID` z więzu.
7. Zaktualizować `q1`, `q2`, `q5`, `q18`; dodać `q21`; dodać indeksy `Settlement(user_id, period_start)` i `SettlementLine(settlement_id)`.
8. Po okresie kontrolnym usunąć `BillingLegacy` albo pozostawić jako archiwum.

To ćwiczenie dobrze pasuje do zajęć 9, bo łączy `ALTER TABLE ... RENAME`, zmianę więzów `CHECK`, tworzenie nowych tabel, migrację danych i aktualizację zapytań.

### 7.7 Ryzyka i otwarte decyzje

- **Niezgodność historii.** Stary `Billing` obejmował wszystkie dni zamówienia, także planowane i nieudane. Nowy model rozlicza tylko zrealizowane. Trzeba zdecydować, czy różnice traktujemy jako korektę historyczną, czy jako saldo otwarcia.
- **Późna zmiana statusu dostawy.** Jeśli dostawa po wystawieniu rozliczenia zmieni status z `FAILED` na `DELIVERED`, potrzebna jest korekta. Pierwsza wersja może tego zabraniać (statusy dostaw są zamknięte po rozliczeniu) albo dopuszczać dokument korygujący.
- **Granice okresu i strefa czasowa.** `DailyPlan.date` jest datą lokalną, a `TIMESTAMP` nie ma strefy. Dla Polski przyjmujemy Europe/Warsaw; przy ekspansji zagranicznej trzeba to zmienić.
- **Wydajność.** `q1` i `q21` będą wymagały nowych indeksów i prawdopodobnie widoków zmaterializowanych. Backfill obejmie 139 798 planów dziennych i 113 625 dostaw — trzeba go wykonać partiami.
- **Korekty i unikalność.** `UNIQUE(daily_plan_id)` jest dobre dla pierwszej wersji, ale blokuje korekty. Decyzja o `reversal_of_line_id` i częściowym indeksie unikalnym powinna zapaść przed zajęciami 8.
- **Znaczenie `Order.status`.** Usunięcie `PAID` upraszcza model, ale wymaga migracji danych i aktualizacji raportów. Alternatywa — pozostawienie `PAID` jako statusu zgodnościowego — jest mniej czysta.

### 7.8 Dlaczego nie „rezygnacja z wybranych dni”

Rezygnacja z dni jest naturalnym wymaganiem, ale bez modelu rozliczeniowego tworzy tylko pytanie „jak oddać pieniądze”. Uważamy, że kolejność powinna być odwrotna: najpierw wprowadzić `Settlement` i regułę „płacimy za zrealizowane dni”, a potem dodać `DailyPlan.status = 'SKIPPED'` i po prostu nie generować linii. Dzięki temu rezygnacja z dnia nie wymaga osobnego mechanizmu zwrotów — jest brakiem linii w rozliczeniu. Dlatego w tej fazie odkładamy ją do kierunków rozwoju.

## 8. Podsumowanie

Projekt dostarczył kompletny, działający model relacyjny: 30 tabel, ponad 1,7 mln rekordów w danych testowych, 20 raportów i 5 funkcji wyszukiwania. Największą wartością modelu jest rozdzielenie planu logicznego od fizycznej dostawy oraz znormalizowany katalog posiłków; to decyzje, które umożliwiły realizację trudnych wymagań bez późniejszej przebudowy.

Największą słabością nie jest pojedynczy błąd SQL, ale sposób, w jaki traktowaliśmy artefakty i reguły biznesowe: dokumentacja rozjechała się z DDL, część reguł została tylko w seederze, a dobór indeksów opierał się na przewidywaniach, nie na pomiarach. Pomiary `EXPLAIN` z tej fazy pokazują, że nie każdy dodany indeks się opłaca — i to jest zdrowy wniosek, a nie porażka.

Kolejnym krokiem jest modyfikacja rozliczeń: `Settlement` i `SettlementLine` zamiast `Billing` 1:1 z zamówieniem. Daje ona modelowi cykl biznesowy, którego wcześniej brakowało, i jednocześnie tworzy dobre ćwiczenie z `ALTER`, normalizacji i aktualizacji raportów na zajęcia 8–9.

## Aneks A. Pomiary `EXPLAIN`

### A.1 Środowisko i metoda

- PostgreSQL 18.7, lokalny klaster `/tmp/catering-pg`, port `55432`.
- Schemat z `pg/createdb.sql`, funkcje z `pg/functions/`.
- Dane z `seed/seed_database.py`, `SEED=42`: 1 721 969 rekordów.
- Faza **before**: usunięte sześć jawnych indeksów wydajnościowych; `VACUUM (ANALYZE)`.
- Faza **after**: indeksy utworzone ponownie; `VACUUM (ANALYZE)`.
- Dla każdego zapytania: jedno wykonanie rozgrzewkowe, następnie `EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)`; `jit = off`, domyślna równoległość.
- Funkcje `LANGUAGE sql` są inline'owane, więc `EXPLAIN` pokazuje plan wewnętrzny. Dla funkcji zebrano także logi `auto_explain` z `log_nested_statements = on`.

### A.2 Wyniki (Execution Time, ms)

| Obiekt | Before | After | Δ ms | Δ % |
|---|---:|---:|---:|---:|
| q1_companies_stats | 62,682 | 38,327 | −24,355 | −38,9 |
| q13_allergen_offer_analysis | 279,774 | 207,156 | −72,618 | −26,0 |
| q10_diet_plan_calorie_compliance | 924,134 | 883,069 | −41,065 | −4,4 |
| q11_daily_plan_ingredient_diversity | 1 525,012 | 1 495,288 | −29,724 | −1,9 |
| q12_most_frequently_co_occurring_ingredients | 499,076 | 486,374 | −12,702 | −2,5 |
| q9_best_meal_value_to_calories_ratio | 296,805 | 289,511 | −7,294 | −2,5 |
| q3_postal_codes_analysis | 14,901 | 13,487 | −1,414 | −9,5 |
| q16_company_rating_distribution | 3,256 | 2,582 | −0,674 | −20,7 |
| q7_complaints_ratings | 10,444 | 9,885 | −0,559 | −5,4 |
| q14_complaints_analysis | 3,174 | 2,860 | −0,314 | −9,9 |
| q8_variant_popularity | 44,857 | 43,484 | −1,373 | −3,1 |
| q17_meal_ratings | 15,979 | 15,995 | +0,016 | +0,1 |
| q18_months_orders | 87,238 | 89,743 | +2,505 | +2,9 |
| q2_month_statistics | 26,674 | 27,168 | +0,494 | +1,9 |
| q4_rush_hour_analysis | 79,146 | 81,659 | +2,513 | +3,2 |
| q5_order_stats | 6,425 | 6,650 | +0,225 | +3,5 |
| q15_complaint_frequency | 14,362 | 14,818 | +0,456 | +3,2 |
| q19_geographic_distribution | 26,341 | 27,268 | +0,927 | +3,5 |
| q6_diet_ranking | 36,210 | 37,959 | +1,749 | +4,8 |
| q20_moderators_stats | 1,632 | 2,458 | +0,826 | +50,6 |
| f1_meals_without_allergens | 699,545 | 700,630 | +1,085 | +0,2 |
| f4_search_orders | 51,482 | 28,841 | −22,641 | −44,0 |
| f5_search_complaints | 1,153 | 2,407 | +1,254 | +108,8 |
| f2_companies_by_code_window | 0,828 | 0,801 | −0,027 | −3,3 |
| f3_search_diets | 0,406 | 0,424 | +0,018 | +4,4 |

Różnice poniżej ~10 ms należy traktować jako szum pomiarowy. Pełne plany są w `measurements/queries/{before,after}/` i `measurements/functions/{before,after}/`.

### A.3 Interpretacja wybranych planów

- **q1:** przed indeksami `Seq Scan on "Delivery"` po 113 625 wierszach; po dodaniu `idx_delivery_order_status` plan zmienia się na `Parallel Index Only Scan`, a czas spada z 62,7 do 38,3 ms.
- **f4:** dla `p_delivery_status = 'DELIVERED'` (91% dostaw) planner wybiera `Seq Scan on "Delivery"`, ale używa `idx_complaint_order` w podplanach `EXISTS`; czas spada z 51,5 do 28,8 ms. Dla `FAILED` (3 198 wierszy) i `IN_TRANSIT` (64 wiersze) używa `idx_delivery_status_order`.
- **q13:** indeks `idx_mealallergen_allergen_id`, dodany pod `f1`, jest używany także przez `q13`; czas spada z 279,8 do 207,2 ms.
- **f1:** indeks pomaga anty-złączeniu (`NOT EXISTS`), ale całe zapytanie pozostaje w okolicach 700 ms, bo dominuje agregacja `array_agg` po 100 000 posiłków.
- **f5:** indeksy trigramowe nie są używane; przy 1 200 reklamacjach planner wybiera `Seq Scan on "Complaint"`. To dowód, że indeks dodany „na przyszłość” nie musi być użyteczny przy obecnej skali.

### A.4 Ograniczenia pomiarów

- Pomiary pochodzą z jednego przebiegu na jednym węźle; nie są testem obciążeniowym.
- Wersja PostgreSQL (18.7) różni się od docelowej (17); plany mogą się różnić.
- Dane są syntetyczne i mają rozkłady zaprojektowane w seederze.
- `q18` ma wpisany zakres 2025, więc mierzy tylko część danych.
- Małe różnice bezwzględne są dominowane przez szum i nie powinny być interpretowane jako efekt indeksu.

### A.5 Reprodukcja

```sh
initdb -D /tmp/catering-pg -A trust -U postgres
pg_ctl -D /tmp/catering-pg -o "-p 55432 -k /tmp" -l /tmp/catering-pg.log start
createdb -h /tmp -p 55432 -U postgres catering
psql -h /tmp -p 55432 -U postgres -d catering -v ON_ERROR_STOP=1 -f pg/createdb.sql
for f in pg/functions/*.pgsql; do
  psql -h /tmp -p 55432 -U postgres -d catering -v ON_ERROR_STOP=1 -f "$f"
done

DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  SEED=42 uv run seed/seed_database.py

DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  python measurements/run_explain.py before
DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  python measurements/run_explain.py after
```
