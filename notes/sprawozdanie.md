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

1. Nie należy lekceważyć zgłębiania domeny przed podejściem do implementacji.
2. Rozdział odpowiedzialności za egzekwowanie reguł biznesowych - zwłaszcza zakres, w jakim opieramy się na warstwie aplikacji i seederach - to istotna decyzja projektowa, którą warto udokumentować oraz świadomie adresować w dalszym designie i implementacji.
3. Indeksy należy dobierać na podstawie obciążenia i rozkładu danych.
4. Istotnym problemem jest utrzymywanie prawd pomiędzy artefaktami.

### Modyfikacja

Model uzupełniłyby dwie nowe encje. `Settlement` wskazywałby klienta i opcjonalne dane nabywcy, okres, status, numer dokumentu, sumę oraz daty wystawienia i płatności. `SettlementLine` byłby pojedynczą pozycją - wskazywałby `Settlement` i `DailyPlan`, przechowywałby snapshot ceny jednostkowej oraz ilość, a kwotę wyliczałby z tych dwóch wartości.

Zamiast „jedno zamówienie = jedno rozliczenie” przyjmujemy, że klient jest rozliczany raz w miesiącu za dni faktycznie zrealizowane. Obecny model nie pozwala rozłożyć zamówienia na kilka miesięcy, wystawić jednego dokumentu za wiele zamówień ani rozliczyć pominiętych dni.

W myśl modyfikacji istnieje jedno rozliczenie na klienta i miesiąc. Płatne są tylko dni z `Delivery.status = 'DELIVERED'`. Kwota to `daily_price_snapshot * quantity`. Suma rozliczenia jest niezmienna po wystawieniu. Zamówienie może obejmować wiele miesięcy. `Order.status = 'PAID'` znika, bo płatność należy do `Settlement`. `Billing` podlega archiwizacji. Rezygnacja z dni zostaje odłożona, bo po wprowadzeniu rozliczeń wystarczy nie generować linii.
