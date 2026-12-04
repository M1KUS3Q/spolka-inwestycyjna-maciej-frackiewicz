# Sprawozdanie - Agregator diet pudełkowych

## Streszczenie

W ramach projektu powstał kompletny relacyjny model bazy danych obejmujący 30 tabel, 20 zapytań raportowych, 5 funkcji bazodanowych oraz zbiór testowy liczący 1,72 mln rekordów. Największą wartością opracowanego rozwiązania okazało się rozdzielenie logicznego planu żywieniowego od fizycznej realizacji dostawy oraz spójna normalizacja katalogu posiłków. Do głównych słabości należą natomiast przeniesienie części reguł biznesowych do generatora danych zamiast do samej bazy, rozbieżności między dokumentacją a kodem DDL oraz dobór indeksów bez rzeczywistych danych o profilu obciążenia.

Pomiary wykonane za pomocą EXPLAIN (ANALYZE, BUFFERS) pokazały, że dodane indeksy wyraźnie przyspieszyły raport q1 oraz funkcję f4, w przypadku f1 usprawniły wyłącznie jeden z podplanów, natomiast indeksy trigramowe przygotowane dla f5 nie zostały przy obecnej skali danych wykorzystane przez planer. W odpowiedzi na zidentyfikowane ograniczenia finansowe zaproponowano modyfikację modelu: zastąpienie sztywnego powiązania 1:1 między zamówieniem a tabelą Billing elastycznym rozliczeniem miesięcznym, obejmującym wyłącznie dni faktycznie zrealizowanych dostaw.

## 1. Założenia i ograniczenia przyjęte na starcie

Na wczesnym etapie prac świadomie wprowadzono szereg uproszczeń, aby zachować kontrolę nad zakresem projektu. Zrezygnowano z integracji z zewnętrznymi bramkami płatniczymi, systemami kurierskimi oraz oprogramowaniem ERP/WMS - baza miała pełnić rolę rejestru danych, a nie silnika sterującego procesami operacyjnymi. Decyzja ta pozwoliła utrzymać przejrzysty model, ale jednocześnie zamknęła drogę do pełnej obsługi zwrotów, płatności częściowych czy zaawansowanej logistyki dostaw. System uprawnień zrealizowano jako sześć kodów ról w relacji wiele-do-wielu, co zapewniło elastyczny model RBAC, jednak sama struktura tabel nie gwarantuje, że konto pracownika cateringu ma przypisaną firmę, a konto klienta jest z nią niepowiązane. Znaczną część walidacji biznesowej pozostawiono po stronie aplikacji. Uprościło to kod DDL i przyspieszyło początkowe iteracje, lecz w efekcie baza akceptuje stany niezgodne z wymaganiami dziedzinowymi, a funkcję faktycznego strażnika spójności przejął seeder.

Podobny kompromis dotyczył danych testowych i kwestii środowiskowych. Projekt rozwijano wyłącznie na danych syntetycznych, bez udziału rzeczywistych użytkowników i testerów. Zapewniło to pełną powtarzalność eksperymentów oraz dużą ilość danych, ale pozbawiło zespół wiedzy o realnym rozkładzie zapytań i filtrów - w rezultacie dobór indeksów oraz progów raportowych oparto na założeniach teoretycznych. Przyjęcie jednej waluty (PLN) oraz typu TIMESTAMP bez strefy czasowej ułatwiło implementację, lecz ograniczyło gotowość bazy na obsługę wielu walut i precyzyjne wyznaczanie granic okresów rozliczeniowych. Z kolei zastąpienie fizycznego usuwania rekordów klauzulą ON DELETE RESTRICT oraz flagą logiczną archived skutecznie chroni integralność historii i dokumentów finansowych, ale nie rozwiązuje kwestii retencji danych ani prawa do usunięcia danych osobowych.

Największe konsekwencje miało jednak uproszczenie rozliczeń: jedno zamówienie odpowiadało jednemu rekordowi w tabeli Billing, opłacanemu z góry według ceny zapisanej w momencie zakupu. Choć rozwiązanie to było proste i odporne na późniejsze zmiany cennika, uniemożliwiło rozliczanie klientów w cyklu miesięcznym, dzielenie długich zamówień na kilka okresów oraz korygowanie należności za niedostarczone dni. W warstwie dokumentacyjnej postawiono na pliki Markdown i diagramy Mermaid przechowywane w systemie Git. Format ten dobrze sprawdził się podczas przeglądów kodu i śledzenia różnic, jednak ręczne aktualizowanie diagramów doprowadziło z czasem do ich rozbieżności z faktycznym schematem DDL.

## 2. Analiza SWOT

**Mocne strony**
*   Rozdzielenie łańcucha `OrderItem` -> `DailyPlan` -> `PlanItem` -> `Delivery` oraz wprowadzenie tabeli pośredniej `DeliveryDailyPlan`, dzięki czemu jedna fizyczna dostawa może obsługiwać wiele dni i kilku domowników.
*   Znormalizowana struktura katalogu (`Meal`, `Ingredient`, `Allergen`), pozwalająca na sprawne realizowanie analiz alergenów i oferty w obiektach `f1`, `q12` oraz `q13`.
*   Utrwalanie ceny w `OrderItem` (snapshot), chroniące poprawność historycznych wyliczeń niezależnie od zmian w cenniku.
*   Spójny zestaw podstawowych więzów deklaratywnych, deterministyczny seeder generujący dużą ilość danych oraz utrwalone wyniki pomiarów wydajnościowych.

**Słabe strony**
*   Egzekwowanie kluczowych reguł biznesowych wyłącznie w seederze zamiast w mechanizmach DBMS.
<!-- *   Dryf dokumentacji względem schematu DDL oraz błędy merytoryczne w opisach (m.in. nieścisłe stwierdzenie w `pg/README.md`, że `EXPLAIN` na funkcji zawsze zwraca jedynie `Function Scan`, z pominięciem mechanizmu inliningu funkcji SQL).
*   Indeksowanie bez danych telemetrycznych, skutkujące utworzeniem nieużywanych indeksów trigramowych dla `f5`.
*   Raporty wrażliwe na zmianę danych wejściowych: stały zakres roku 2025 wpisany na sztywno w `q18` oraz progi w `q16` dopasowane pod rozkład z generatora. -->
*   Sztywny model `Billing` (1:1 z zamówieniem) oraz brak ról bazodanowych, polityk RLS i zasad retencji.

**Szanse**
*   Oparcie zarządzania indeksami o realną telemetrię (`pg_stat_statements`, `pg_stat_user_indexes`).
*   Przeniesienie reguł integralności i kontroli dostępu bezpośrednio do silnika PostgreSQL.
*   Wdrożenie elastycznego rozliczenia miesięcznego za faktycznie dostarczone dni.
*   Optymalizacja ciężkich zapytań analitycznych za pomocą widoków zmaterializowanych, partycjonowania i indeksów BRIN.
*   Wprowadzenie pełnego audytu zmian oraz pilotażowe przeniesienie luźniej ustrukturyzowanych obszarów (np. katalogu menu) do bazy NoSQL.

**Zagrożenia**
*   Błędy optymalizacyjne wynikające z rozbieżności między syntetycznym rozkładem danych a ruchem produkcyjnym.
*   Szybki przyrost wolumenu w tabelach `DailyPlan` i `PlanItem`, pogarszający czasy odpowiedzi raportów.
*   Utrata spójności schematu przy równoległej pracy pięcioosobowego zespołu.
*   Niespełnienie wymogów prawnych i audytowych (RODO/GDPR) w obecnym modelu bez polityki usuwania danych osobowych.
*   Uzależnienie logiki od specyficznych mechanizmów PostgreSQL oraz narzut na operacje zapisu przy niekontrolowanym dokładaniu kolejnych indeksów.

## 3. Wnioski konstruktywne

1. **Indeksy trzeba dobierać na podstawie obciążenia i rozkładu danych, a nie samej składni SQL.**  
   Testy pokazały, że idx_delivery_order_status przyspieszył q1 o 38,9%, a idx_complaint_order skrócił czas f4 o 44,0%, ale indeksy trigramowe dla f5 zostały pominięte przez planer przy 1 200 reklamacjach. Podobnie idx_delivery_status_order pomaga przy rzadkich statusach (FAILED, IN_TRANSIT), lecz nie ma sensu dla DELIVERED (91% dostaw). Indeksy dostępowe należy oddzielić od tych wynikających z więzów i projektować na podstawie rzeczywistych statystyk użycia.

2. **Rozdzielenie planu logicznego od fizycznej dostawy było właściwą decyzją.**
   Tabela DeliveryDailyPlan pozwala jednej przesyłce obsłużyć kilka dni diety lub kilku domowników. Ceną są rozbudowane złączenia w raportach q10, q11 i q18. Zamiast jednak upraszczać model kosztem funkcjonalności, lepiej odciążyć warstwę raportową widokami zmaterializowanymi.

3. **Reguły biznesowe nie mogą być pilnowane wyłącznie przez warstwę aplikacji lub seeder.**
   Obecny schemat dopuszcza błędne stany: brakuje pilnowania pojedynczego adresu domyślnego, tabela Order nie ma powiązania z catering_company_id, locked_at nie sprawdza reguły 24 godzin, a Review nie weryfikuje daty dostawy. Ograniczenia te powinny trafić do bazy (więzy CHECK, częściowe indeksy unikalne, wyzwalacze) i zostać sprawdzone testami negatywnymi.

<!-- 4. **Cykl życia artefaktów wymaga jednego źródła prawdy** 
    ERD i DDL różnią się bez zapisu, które różnice są celowe; diagramy są zdublowane; `q13` ma inne rozszerzenie; `q18` ma stałą datę; wcześniej nie zapisywaliśmy wyników `EXPLAIN`; pierwsza wersja seedera była zbyt surowa i trudna w utrzymaniu. Rozwiązanie: DDL jako źródło prawdy, generowane diagramy, ADR i katalog `measurements/`.

5. **Markdown i Mermaid były właściwym formatem, ale diagramy trzeba generować.** Format dobrze znosi diffy i przegląd, jednak ręcznie edytowane diagramy dryfują. Należy generować je z DDL (SchemaSpy, dbdocs) w tym samym commicie co zmiana schematu.

6. **Raporty muszą być parametryzowane i odporne na rozkład danych.** `q18` pomija dane po 2025 roku, a `q16` używa progów dobranych pod seed. Trzeba wprowadzić parametry okresu, liczyć progi z danych i testować raporty na różnych okresach. -->


<!-- ## 4. Kierunki rozwoju

1. Obserwowalność i cykl życia indeksów (`pg_stat_statements`, `pg_stat_user_indexes`).
2. Wymuszanie reguł w bazie, role bazodanowe i RLS.
3. Rozliczenie miesięczne - modyfikacja z sekcji 6.
4. Widoki zmaterializowane, partycjonowanie i indeksy BRIN dla raportów.
5. Audyt historii, wersjonowanie cenników i polityka retencji.
6. Pilotaż NoSQL dla menu i planów oraz testy kontraktowe i migracje w CI. -->

## 5. Modyfikacja projektu: rozliczenie miesięczne

**Zmienione założenie.** Zamiast „jedno zamówienie = jeden `Billing` z góry” przyjmujemy, że klient jest rozliczany raz w miesiącu za dni faktycznie zrealizowane. Obecny model nie pozwala rozłożyć zamówienia na kilka miesięcy, wystawić jednego dokumentu za wiele zamówień ani rozliczyć pominiętych dni. Modyfikacja nie była jeszcze konsultowana z prowadzącym.

**Reguły.** Jedno rozliczenie na klienta i miesiąc; płatne tylko dni z `Delivery.status = 'DELIVERED'`; kwota linii to snapshot `daily_price_snapshot × quantity`; suma rozliczenia jest niezmienna po wystawieniu; zamówienie może obejmować wiele miesięcy; `Order.status = 'PAID'` znika, bo płatność należy do `Settlement`; `Billing` staje się tabelą legacy; rezygnacja z dni zostaje odłożona - po wprowadzeniu rozliczeń wystarczy nie generować linii.

Model uzupełniłyby dwa nowe byty. `Settlement` byłby nagłówkiem dokumentu: wskazywałby klienta i opcjonalne dane nabywcy, okres, status, numer dokumentu, sumę oraz daty wystawienia i płatności. `SettlementLine` byłby pojedynczą pozycją: wskazywałby rozliczenie i `DailyPlan`, przechowywałby snapshot ceny jednostkowej oraz ilość, a kwotę wyliczałby z tych dwóch wartości. Powiązania byłyby proste: `Settlement` do `User` i opcjonalnie do `BillingData`, a `SettlementLine` do `Settlement` i `DailyPlan`.

Kluczowe ograniczenia wynikałyby wprost z reguł biznesowych: jeden okres na klienta, brak nakładających się okresów (np. przez `EXCLUDE` z rozszerzeniem `btree_gist`), jedna linia na `DailyPlan` oraz kwota linii wyliczana, a nie wpisywana ręcznie. Suma rozliczenia byłaby snapshotem dokumentu finansowego - świadomą denormalizacją, której spójność pilnowałby trigger, a rozjazdy wykrywałoby zapytanie uzgadniające. `UNIQUE(daily_plan_id)` blokowałoby podwójne rozliczenie; ewentualne korekty wymagałyby dodatkowego pola wskazującego korygowaną linię i częściowego indeksu unikalnego.

**Migracja.** Zmieniamy `Billing` na `BillingLegacy`, tworzymy nowe tabele, wypełniamy je z dostarczonych `DailyPlan` i porównujemy sumy ze starym modelem (różnice wynikają z dni `FAILED`/`PLANNED`). Aktualizujemy `q1`, `q2`, `q5`, `q18`, dodajemy `q21` i indeksy `Settlement(user_id, period_start)` oraz `SettlementLine(settlement_id)`. Po okresie kontrolnym usuwamy legacy albo zostawiamy jako archiwum.

**Ryzyka.** Niezgodność historii, późna zmiana statusu dostawy po wystawieniu rozliczenia, granice okresu i strefa czasowa, objętość backfillu (139 798 planów, 113 625 dostaw) oraz korekty skonfliktowane z `UNIQUE(daily_plan_id)`.

## Aneks. Pomiary `EXPLAIN`

| Obiekt | Before (ms) | After (ms) | Δ | Interpretacja |
|---|---:|---:|---:|---|
| `q1_companies_stats` | 62,7 | 38,3 | −38,9% | `Parallel Index Only Scan` zamiast seq scan 113 625 dostaw |
| `q13_allergen_offer_analysis` | 279,8 | 207,2 | −26,0% | korzysta z indeksu dodanego pod `f1` |
| `f4_search_orders` | 51,5 | 28,8 | −44,0% | `idx_complaint_order`; `idx_delivery_status_order` zależy od selektywności |
| `f1_meals_without_allergens` | 699,5 | 700,6 | +0,2% | indeks pomaga podplanowi, ale dominuje agregacja 100 tys. posiłków |
| `f5_search_complaints` | 1,15 | 2,41 | +108,8% | indeksy trigramowe nieużywane przy 1 200 reklamacjach |

Pozostałe różnice są poniżej ~10 ms i należy traktować je jako szum. `q18` nadal ma wpisany zakres 2025, więc mierzy tylko część danych. Wnioski są jakościowe: indeks trzeba oceniać razem z rozkładem parametrów i skalą, a nie tylko po kształcie SQL.
