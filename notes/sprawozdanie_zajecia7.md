# Sprawozdanie - Agregator diet pudełkowych

### Założenia i ograniczenia przyjęte na starcie

Na wczesnym etapie prac świadomie wprowadzony został szereg uproszczeń, aby zachować kontrolę nad zakresem projektu. Zrezygnowano z integracji z zewnętrznymi bramkami płatniczymi, systemami kurierskimi i innym oprogramowaniem, tak aby baza pełnła wyłącznie rolę rejestru danych. Decyzja ta pozwoliła utrzymać prosty model, ale jednocześnie zamknęła drogę do pełnej obsługi zwrotów, płatności częściowych czy zaawansowanej logistyki dostaw.

System uprawnień zrealizowano jako tabelę ról w relacji wiele-do-wielu, co zapewniło elastyczny model, przykładowo jednak, sama struktura tabel nie gwarantuje, że konto pracownika cateringu ma przypisaną firmę, a konto klienta jest z nią niepowiązane. Znaczną część walidacji biznesowej pozostawiono po stronie aplikacji, co znacznie uprościło bazę. Skutkiem tego baza akceptuje stany niezgodne z wymaganiami dziedzinowymi, a funkcja dbania o integralność przeładowana została na seeder. 

Inny kompromis dotyczył danych testowych i kwestii środowiskowych. Projekt rozwijano wyłącznie na danych syntetycznych, bez udziału użytkowników i testerów. Zapewniło to powtarzalność eksperymentów oraz dowolną ilość danych, ale pozbawiło nas wiedzy o realnym rozkładzie zapytań i użytkowaniu bazy. W rezultacie dobór indeksów oraz progów raportowych oparto na założeniach oraz intuicji. Większość z nich prawdopodobnie nie sprawdziłaby się w produkcji.

Konsekwencje miało też uproszczenie rozliczeń. Przyjęliśmy, że jedno zamówienie odpowiada jednemu rozliczeniu, opłacanemu z góry według ceny zapisanej w momencie zakupu. Choć rozwiązanie to było proste i odporne na późniejsze zmiany cennika, uniemożliwiło rozliczanie klientów w cyklu miesięcznym, dzielenie długich zamówień na kilka okresów oraz korygowanie należności za niedostarczone dni.

Jeśli mówić o szczegółach z zakresu pracy nad projektem, postawiliśmy przede wszystkim na formę tekstową plików, to znaczy Markdown do dokumentacji słownej oraz Mermaid do diagramów. Usprawniło to znacznie kontrolę wersji oraz zarządanie projektem w systemie Git względem alternatyw. Format ten dobrze sprawdził się podczas przeglądów kodu i śledzenia różnic. Niestety nie rozwiązało to problemu z postępującą rozbieżnością dalszych etapów względem początkowych założeń.

### Analiza SWOT

**Mocne strony**
- Rozdzielenie danych zamówień na łańcuch `OrderItem` -> `DailyPlan` -> `PlanItem` -> `Delivery` oraz wprowadzenie tabeli pośredniej `DeliveryDailyPlan`, dzięki czemu jedna fizyczna dostawa może obsługiwać wiele dni i kilku domowników.
- Realizacja struktury posiłku w formie relacji `Meal`, `Ingredient` i `Allergen`, stanowiąca kompromis pomiędzy niską ziarnistością danych, a dobrym DX w projektowaniu kwerend.
- Utrwalanie ceny z danego momentu w `OrderItem`, chroniące poprawność historycznych wyliczeń niezależnie od zmian w cenniku.

**Słabe strony**
- Egzekwowanie kluczowych reguł biznesowych wyłącznie w seederze zamiast w strukturze.
- Sztywny model rozliczeniowy i nieegzekwowany na poziomie struktury model ról.
- Indeksowanie i optymalizacja oparte na założeniach, zamiast na pomiarach i danych o użytkowaniu.

**Szanse**
- Oparcie zarządzania indeksami o telemetrię.
- Przeniesienie reguł integralności i kontroli dostępu bezpośrednio do struktury bazy danych.
- Wdrożenie elastycznego rozliczenia miesięcznego.

**Zagrożenia**
- Błędy optymalizacyjne wynikające z rozbieżności między syntetycznym rozkładem danych a ruchem produkcyjnym.
- Szybki przypływ rekordów w tabelach `DailyPlan` i `PlanItem`, co może w przyszłości stanowić wąskie gardło.

### Wnioski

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


## Modyfikacja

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
