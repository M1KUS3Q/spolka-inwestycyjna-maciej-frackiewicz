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

4. **Cykl życia artefaktów wymaga jednego źródła prawdy** 
    ERD i DDL różnią się bez zapisu, które różnice są celowe; diagramy są zdublowane; `q13` ma inne rozszerzenie; `q18` ma stałą datę; wcześniej nie zapisywaliśmy wyników `EXPLAIN`; pierwsza wersja seedera była zbyt surowa i trudna w utrzymaniu. Rozwiązanie: DDL jako źródło prawdy, generowane diagramy, ADR i katalog `measurements/`.

### Modyfikacja

Zamiast „jedno zamówienie = jedno rozliczenie” przyjmujemy, że klient jest rozliczany raz w miesiącu za dni faktycznie zrealizowane. Obecny model nie pozwala rozłożyć zamówienia na kilka miesięcy, wystawić jednego dokumentu za wiele zamówień ani rozliczyć pominiętych dni.

W myśl modyfikacji istnieje jedno rozliczenie na klienta i miesiąc. Płatne są tylko dni z `Delivery.status = 'DELIVERED'`. Kwota to `daily_price_snapshot * quantity`. Suma rozliczenia jest niezmienna po wystawieniu. Zamówienie może obejmować wiele miesięcy. `Order.status = 'PAID'` znika, bo płatność należy do `Settlement`. `Billing` podlega archiwizacji. Rezygnacja z dni zostaje odłożona, bo po wprowadzeniu rozliczeń wystarczy nie generować linii.

Model uzupełniłyby dwie nowe encje. `Settlement` wskazywałby klienta i opcjonalne dane nabywcy, okres, status, numer dokumentu, sumę oraz daty wystawienia i płatności. `SettlementLine` byłby pojedynczą pozycją - wskazywałby rozliczenie i `DailyPlan`, przechowywałby snapshot ceny jednostkowej oraz ilość, a kwotę wyliczałby z tych dwóch wartości.