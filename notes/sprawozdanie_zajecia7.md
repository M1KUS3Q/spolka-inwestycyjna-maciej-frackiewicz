# Sprawozdanie powykonawcze - Agregator diet pudełkowych

**Zajęcia 7 - faza fizyczna**  
Zespół 5-osobowy; każda faza dzielona równo między członków. 3 grudnia 2026.

## Streszczenie

Projekt dostarczył działający model relacyjny: 30 tabel, 20 raportów, 5 funkcji i 1,72 mln rekordów testowych. Największą wartością jest rozdzielenie planu logicznego od fizycznej dostawy oraz znormalizowany katalog posiłków. Największą słabością - reguły biznesowe pozostawione w seederze, rozjazd dokumentacji z DDL i dobór indeksów bez danych o obciążeniu. Pomiary `EXPLAIN` pokazują, że `q1` i `f4` zyskują wyraźnie, `f1` tylko w podplanie, a indeksy trigramowe `f5` nie są używane przy obecnej skali. Proponowana modyfikacja zastępuje `Billing` 1:1 z zamówieniem rozliczeniem miesięcznym za faktycznie zrealizowane dni.

## 1. Cel i metoda

Sprawozdanie ocenia fazy 1–6: wymagania, ERD, 3FN, DDL, seeder, raporty, funkcje i indeksy. Nie jest opisem funkcjonalności - wskazuje, które założenia się obroniły, a które ograniczyły projekt. Oparte jest na artefaktach repozytorium, danych z `SEED=42` (1,72 mln rekordów) oraz pomiarach `EXPLAIN (ANALYZE, BUFFERS)` przed i po utworzeniu sześciu indeksów.

## 2. Założenia i ograniczenia przyjęte na starcie

Na starcie przyjęliśmy kilka uproszczeń, które miały przyspieszyć pracę. Zrezygnowaliśmy z integracji z bramkami płatności, kurierami i ERP/WMS - baza miała rejestrować dane, a nie sterować procesami zewnętrznymi. Dało to prostszy, kontrolowany model, ale odcięło nas od zwrotów, rozliczeń częściowych i logistyki dostaw. Role zrealizowaliśmy jako sześć kodów uprawnień w relacji N:M, co zapewniło elastyczny RBAC; baza nie wymusza jednak, że pracownik cateringu ma firmę, a klient jej nie ma. Walidację reguł pozostawiliśmy warstwie aplikacji - DDL był prostszy i szybciej iterowaliśmy, ale baza akceptuje stany niezgodne z wymaganiami, a seeder stał się faktycznym strażnikiem reguł.

Podobnie postąpiliśmy z danymi i infrastrukturą. Pracowaliśmy wyłącznie na danych syntetycznych, bez użytkowników i testerów, co dało powtarzalność i dużą skalę, ale pozbawiło nas rzeczywistego rozkładu użycia; indeksy i progi raportowe opierają się więc na założeniach. Przyjęliśmy jedną walutę (PLN) i `TIMESTAMP` bez strefy czasowej - prościej, ale bez gotowości na wiele walut i precyzyjne granice okresów. Zamiast fizycznego usuwania stosujemy `ON DELETE RESTRICT` i logiczne `archived`, co chroni historię i dokumenty finansowe, lecz nie rozwiązuje retencji ani usuwania danych osobowych.

Najważniejsze dla dalszej części jest założenie rozliczeniowe: jedno zamówienie = jeden `Billing`, opłata z góry i snapshot ceny. Było proste i odporne na zmiany cennika, ale nie pozwala rozliczyć klienta miesięcznie, rozłożyć zamówienia na kilka okresów ani obsłużyć zwrotów. Dokumentację oparliśmy na Markdownie i Mermaid w git - dobrze znosi diffy i przegląd, ale ręcznie utrzymywane diagramy rozjeżdżają się z DDL.

## 3. Analiza krytyczna (SWOT)

**Mocne strony.** Rozdzielenie `OrderItem` → `DailyPlan` → `PlanItem` → `Delivery` i relacja `DeliveryDailyPlan` pozwalają jednej dostawie obsłużyć wiele dni i domowników. Znormalizowane `Meal` / `Ingredient` / `Allergen` umożliwiają `f1`, `q12` i `q13`. Snapshot ceny w `OrderItem` chroni historię. Mamy też solidne więzy deklaratywne, powtarzalny seeder i utrwalone pomiary.

**Słabe strony.** Reguły biznesowe żyją w seederze, nie w bazie. Dokumentacja rozjeżdża się z DDL, a `pg/README.md` błędnie twierdzi, że `EXPLAIN` na funkcji pokazuje tylko `Function Scan`. Indeksy dobieraliśmy bez telemetrii: indeksy trigramowe `f5` nie są używane przy 1 200 reklamacjach. `q18` ma wpisany zakres 2025, a `q16` - progi dobrane pod seed. Model `Billing` jest sztywny, brakuje RLS, ról bazodanowych i polityki retencji.

**Szanse.** Indeksy sterowane obciążeniem (`pg_stat_statements`, `pg_stat_user_indexes`), wymuszanie reguł w DBMS, rozliczenie miesięczne, widoki zmaterializowane i partycjonowanie, audyt historii oraz pilotaż NoSQL dla menu i planów.

**Zagrożenia.** Błąd wynikający z danych syntetycznych, wzrost wolumenu `DailyPlan` i `PlanItem`, dryf schematu przy pięciu osobach, wymagania GDPR/audytowe, zależność od funkcji PostgreSQL i koszt zapisu dodatkowych indeksów.

## 4. Wnioski konstruktywne

1. **Indeksy muszą wynikać z obciążenia i rozkładu parametrów, nie tylko z kształtu zapytania.** `q1` zyskał 38,9% dzięki `idx_delivery_order_status`, `f4` - 44,0% dzięki `idx_complaint_order`, ale `f5` nie użył indeksów trigramowych. Ten sam `idx_delivery_status_order` działa dla `FAILED` i `IN_TRANSIT`, a nie dla `DELIVERED` (91% dostaw). Trzeba rozdzielić indeksy wymagane przez więzy od dostępowych i dobierać te drugie na podstawie telemetrii oraz reprezentatywnych parametrów.

2. **Rozdzielenie planu logicznego od fizycznej dostawy było decyzją nośną.** Bez `DeliveryDailyPlan` nie dałoby się obsłużyć jednej dostawy dla wielu dni i domowników. Koszt to głębokie złączenia w `q10`, `q11` i `q18`; rozwiązaniem są widoki zmaterializowane, a nie upraszczanie modelu.

3. **Reguły biznesowe nie mogą być egzekwowane wyłącznie przez seeder.** Brakuje częściowego indeksu unikalnego dla jednego adresu domyślnego, `Order` nie ma `catering_company_id`, `locked_at` nie odpowiada regule 24 godzin, a `Review` nie jest powiązany z datą dostawy. Trzeba przenieść te reguły do triggerów, więzów i częściowych indeksów oraz dodać testy negatywne.

4. **Cykl życia artefaktów wymaga jednego źródła prawdy.** ERD i DDL różnią się bez zapisu, które różnice są celowe; diagramy są zdublowane; `q13` ma inne rozszerzenie; `q18` ma stałą datę; wcześniej nie zapisywaliśmy wyników `EXPLAIN`; pierwsza wersja seedera była zbyt surowa i trudna w utrzymaniu. Rozwiązanie: DDL jako źródło prawdy, generowane diagramy, ADR i katalog `measurements/`.

5. **Markdown i Mermaid były właściwym formatem, ale diagramy trzeba generować.** Format dobrze znosi diffy i przegląd, jednak ręcznie edytowane diagramy dryfują. Należy generować je z DDL (SchemaSpy, dbdocs) w tym samym commicie co zmiana schematu.

6. **Raporty muszą być parametryzowane i odporne na rozkład danych.** `q18` pomija dane po 2025 roku, a `q16` używa progów dobranych pod seed. Trzeba wprowadzić parametry okresu, liczyć progi z danych i testować raporty na różnych okresach.

## 5. Kierunki rozwoju

1. Obserwowalność i cykl życia indeksów (`pg_stat_statements`, `pg_stat_user_indexes`).
2. Wymuszanie reguł w bazie, role bazodanowe i RLS.
3. Rozliczenie miesięczne - modyfikacja z sekcji 6.
4. Widoki zmaterializowane, partycjonowanie i indeksy BRIN dla raportów.
5. Audyt historii, wersjonowanie cenników i polityka retencji.
6. Pilotaż NoSQL dla menu i planów oraz testy kontraktowe i migracje w CI.

## 6. Modyfikacja projektu: rozliczenie miesięczne

**Zmienione założenie.** Zamiast „jedno zamówienie = jeden `Billing` z góry” przyjmujemy, że klient jest rozliczany raz w miesiącu za dni faktycznie zrealizowane. Obecny model nie pozwala rozłożyć zamówienia na kilka miesięcy, wystawić jednego dokumentu za wiele zamówień ani rozliczyć pominiętych dni. Modyfikacja nie była jeszcze konsultowana z prowadzącym.

**Reguły.** Jedno rozliczenie na klienta i miesiąc; płatne tylko dni z `Delivery.status = 'DELIVERED'`; kwota linii to snapshot `daily_price_snapshot × quantity`; suma rozliczenia jest niezmienna po wystawieniu; zamówienie może obejmować wiele miesięcy; `Order.status = 'PAID'` znika, bo płatność należy do `Settlement`; `Billing` staje się tabelą legacy; rezygnacja z dni zostaje odłożona - po wprowadzeniu rozliczeń wystarczy nie generować linii.

Model uzupełniłyby dwa nowe byty. `Settlement` byłby nagłówkiem dokumentu: wskazywałby klienta i opcjonalne dane nabywcy, okres, status, numer dokumentu, sumę oraz daty wystawienia i płatności. `SettlementLine` byłby pojedynczą pozycją: wskazywałby rozliczenie i `DailyPlan`, przechowywałby snapshot ceny jednostkowej oraz ilość, a kwotę wyliczałby z tych dwóch wartości. Powiązania byłyby proste: `Settlement` do `User` i opcjonalnie do `BillingData`, a `SettlementLine` do `Settlement` i `DailyPlan`.

Kluczowe ograniczenia wynikałyby wprost z reguł biznesowych: jeden okres na klienta, brak nakładających się okresów (np. przez `EXCLUDE` z rozszerzeniem `btree_gist`), jedna linia na `DailyPlan` oraz kwota linii wyliczana, a nie wpisywana ręcznie. Suma rozliczenia byłaby snapshotem dokumentu finansowego - świadomą denormalizacją, której spójność pilnowałby trigger, a rozjazdy wykrywałoby zapytanie uzgadniające. `UNIQUE(daily_plan_id)` blokowałoby podwójne rozliczenie; ewentualne korekty wymagałyby dodatkowego pola wskazującego korygowaną linię i częściowego indeksu unikalnego.

**Migracja.** Zmieniamy `Billing` na `BillingLegacy`, tworzymy nowe tabele, wypełniamy je z dostarczonych `DailyPlan` i porównujemy sumy ze starym modelem (różnice wynikają z dni `FAILED`/`PLANNED`). Aktualizujemy `q1`, `q2`, `q5`, `q18`, dodajemy `q21` i indeksy `Settlement(user_id, period_start)` oraz `SettlementLine(settlement_id)`. Po okresie kontrolnym usuwamy legacy albo zostawiamy jako archiwum.

**Ryzyka.** Niezgodność historii, późna zmiana statusu dostawy po wystawieniu rozliczenia, granice okresu i strefa czasowa, objętość backfillu (139 798 planów, 113 625 dostaw) oraz korekty skonfliktowane z `UNIQUE(daily_plan_id)`.

## Aneks. Pomiary `EXPLAIN`

Pomiary wykonano na PostgreSQL 18.7 (docelowo 17), `SEED=42`, `jit=off`, po jednym przebiegu rozgrzewkowym. Faza „before” nie miała sześciu jawnych indeksów; „after” - miała. Pełne plany są w `measurements/`.

| Obiekt | Before (ms) | After (ms) | Δ | Interpretacja |
|---|---:|---:|---:|---|
| `q1_companies_stats` | 62,7 | 38,3 | −38,9% | `Parallel Index Only Scan` zamiast seq scan 113 625 dostaw |
| `q13_allergen_offer_analysis` | 279,8 | 207,2 | −26,0% | korzysta z indeksu dodanego pod `f1` |
| `f4_search_orders` | 51,5 | 28,8 | −44,0% | `idx_complaint_order`; `idx_delivery_status_order` zależy od selektywności |
| `f1_meals_without_allergens` | 699,5 | 700,6 | +0,2% | indeks pomaga podplanowi, ale dominuje agregacja 100 tys. posiłków |
| `f5_search_complaints` | 1,15 | 2,41 | +108,8% | indeksy trigramowe nieużywane przy 1 200 reklamacjach |

Pozostałe różnice są poniżej ~10 ms i należy traktować je jako szum. `q18` nadal ma wpisany zakres 2025, więc mierzy tylko część danych. Wnioski są jakościowe: indeks trzeba oceniać razem z rozkładem parametrów i skalą, a nie tylko po kształcie SQL.
