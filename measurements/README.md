# Pomiary EXPLAIN (Zajęcia 6–7)

## Środowisko

* PostgreSQL **18.7** uruchomiony jako lokalny klaster w `/tmp/catering-pg` na porcie `55432`.
  Docelowe środowisko projektu to `postgres:17-alpine` z `pg/docker-compose.yml`; w tym
  środowisku nie było pluginu `docker compose`, więc pomiary wykonano na lokalnym serwerze.
  Różnica wersji może wpływać na wybór planu, ale nie na poprawność wniosków.
* Baza `catering`, schemat z `pg/createdb.sql`, funkcje z `pg/functions/`.
* Dane z `seed/seed_database.py` z `SEED=42` (powtarzalne): **1 721 969** rekordów,
  w tym 100 000 posiłków, 12 000 zamówień, 113 625 dostaw, 139 798 planów dziennych,
  629 828 pozycji planów, 150 363 powiązań posiłek–alergen, 4 500 opinii, 1 200 reklamacji.
* `jit = off`, domyślne ustawienia równoległości, `statement_timeout = 300s`.

## Metoda

Dwie fazy, każda po `VACUUM (ANALYZE)`:

* **before** — usunięte sześć jawnych indeksów wydajnościowych z `pg/createdb.sql`:
  `idx_mealallergen_allergen_id`, `idx_complaint_order`, `idx_delivery_status_order`,
  `idx_delivery_order_status`, `idx_complaint_subject_trgm`, `idx_complaint_desc_trgm`.
* **after** — te same indeksy utworzone ponownie.

Dla każdego z 20 zapytań i 5 funkcji wykonano jedno przebudzenie (bez `EXPLAIN`), a następnie
`EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)`. Zapisano drugi plan. Plany:
`queries/{before,after}/`, `functions/{before,after}/`. Dla funkcji dodatkowo zebrano logi
`auto_explain` z `log_nested_statements = on` w `functions/nested/`.

Funkcje są zadeklarowane jako `LANGUAGE sql`, więc PostgreSQL je inline'uje — wbrew uwadze
w `pg/README.md`, zwykły `EXPLAIN` na wywołaniu funkcji **pokazuje plan wewnętrzny**, a nie
tylko `Function Scan`. To również jest obserwacja o rozjeździe dokumentacji z rzeczywistością.

## Wyniki (Execution Time, ms)

| typ | obiekt | before | after | Δ ms | Δ % |
|---|---|---:|---:|---:|---:|
| query | q1_companies_stats | 62,682 | 38,327 | −24,355 | −38,9 |
| query | q13_allergen_offer_analysis | 279,774 | 207,156 | −72,618 | −26,0 |
| query | q10_diet_plan_calorie_compliance | 924,134 | 883,069 | −41,065 | −4,4 |
| query | q11_daily_plan_ingredient_diversity | 1 525,012 | 1 495,288 | −29,724 | −1,9 |
| query | q12_most_frequently_co_occurring_ingredients | 499,076 | 486,374 | −12,702 | −2,5 |
| query | q9_best_meal_value_to_calories_ratio | 296,805 | 289,511 | −7,294 | −2,5 |
| query | q3_postal_codes_analysis | 14,901 | 13,487 | −1,414 | −9,5 |
| query | q16_company_rating_distribution | 3,256 | 2,582 | −0,674 | −20,7 |
| query | q7_complaints_ratings | 10,444 | 9,885 | −0,559 | −5,4 |
| query | q14_complaints_analysis | 3,174 | 2,860 | −0,314 | −9,9 |
| query | q8_variant_popularity | 44,857 | 43,484 | −1,373 | −3,1 |
| query | q17_meal_ratings | 15,979 | 15,995 | +0,016 | +0,1 |
| query | q18_months_orders | 87,238 | 89,743 | +2,505 | +2,9 |
| query | q2_month_statistics | 26,674 | 27,168 | +0,494 | +1,9 |
| query | q4_rush_hour_analysis | 79,146 | 81,659 | +2,513 | +3,2 |
| query | q5_order_stats | 6,425 | 6,650 | +0,225 | +3,5 |
| query | q15_complaint_frequency | 14,362 | 14,818 | +0,456 | +3,2 |
| query | q19_geographic_distribution | 26,341 | 27,268 | +0,927 | +3,5 |
| query | q6_diet_ranking | 36,210 | 37,959 | +1,749 | +4,8 |
| query | q20_moderators_stats | 1,632 | 2,458 | +0,826 | +50,6 |
| function | f1_meals_without_allergens | 699,545 | 700,630 | +1,085 | +0,2 |
| function | f4_search_orders | 51,482 | 28,841 | −22,641 | −44,0 |
| function | f5_search_complaints | 1,153 | 2,407 | +1,254 | +108,8 |
| function | f2_companies_by_code_window | 0,828 | 0,801 | −0,027 | −3,3 |
| function | f3_search_diets | 0,406 | 0,424 | +0,018 | +4,4 |

Pełne dane: `summary.tsv`. Małe różnice bezwzględne (poniżej ~10 ms) należy traktować jako
szum pomiarowy, a nie efekt indeksu.

## Interpretacja planów

### q1 — `idx_delivery_order_status` działa

Before: `Seq Scan on "Delivery"` (113 625 wierszy) z hash joinem do `Order`.
After: `Parallel Index Only Scan using idx_delivery_order_status on "Delivery"`.
Execution Time spada z 62,7 do 38,3 ms (−38,9%). Indeks `(order_id, status)` pokrywa
potrzebne kolumny, więc PostgreSQL może wykonać `Index Only Scan`.

### f4 — `idx_complaint_order` działa, ale `idx_delivery_status_order` zależy od parametru

Dla `p_delivery_status = 'DELIVERED'` (91% dostaw) planner **nie używa**
`idx_delivery_status_order` — `Seq Scan on "Delivery"` jest tańszy. Używa natomiast
`idx_complaint_order` w podplanach `EXISTS`, co daje 51,5 → 28,8 ms (−44,0%).

Dla `p_delivery_status = 'FAILED'` (3 198 z 113 625 dostaw) plan używa
`Index Only Scan using idx_delivery_status_order` (3 198 wierszy), a dla `'IN_TRANSIT'`
(64 wiersze) również. Plany zapisano w
`functions/after/f4_search_orders_FAILED.txt` i `..._IN_TRANSIT.txt`.

Wniosek: ten sam indeks jest użyteczny albo nie, zależnie od selektywności parametru.
To argument za tym, żeby dobierać indeksy do **rozkładu parametrów**, a nie tylko do
samego kształtu zapytania.

### q13 — indeks dodany dla f1 pomaga też raportowi

`idx_mealallergen_allergen_id` nie był projektowany pod q13, ale q13 korzysta z niego
przy agregacji `MealAllergen`; execution time 279,8 → 207,2 ms (−26,0%). To przykład
efektu ubocznego, którego nie przewidywano w `notes/proponowane_indeksy.sql`.

### f1 — indeks pomaga podplanowi, ale nie całemu zapytaniu

Po indeksie anty-złączenie (`NOT EXISTS`) używa
`Index Only Scan using idx_mealallergen_allergen_id` i jego część spada z ~14,7 ms do
~0,64 ms. Całe zapytanie nadal trwa ~700 ms, bo dominuje `GroupAggregate` i
`array_agg` po 100 000 posiłków. Indeks nie zmienia czasu end-to-end.

### f5 — indeksy trigramowe nie są używane przy 1 200 reklamacjach

Zarówno przed, jak i po utworzeniu `idx_complaint_subject_trgm` i
`idx_complaint_desc_trgm` planner wybiera `Seq Scan on "Complaint"` (1 200 wierszy).
Po dodaniu indeksów czas nieznacznie **rośnie** (1,15 → 2,41 ms), co jest szumem
przy tak małej tabeli, ale pokazuje, że indeksy GIN nie są tu potrzebne. Byłyby
uzasadnione przy większym wolumenie i bardziej selektywnym zapytaniu.

### Pozostałe zapytania

Brak istotnych zmian. Większość raportów i tak skanuje całe tabele albo korzysta
z indeksów narzuconych przez klucze główne i unikalne. To spójne z tym, że sześć
jawnych indeksów było projektowanych pod konkretne funkcje, a nie pod wszystkie raporty.

## Wnioski do sprawozdania

1. Indeksy nie dają jednolitego zysku: q1 i f4 zyskują wyraźnie, f1 tylko w podplanie,
   a f5 nie korzysta z indeksów trigramowych przy obecnej skali.
2. „Before/after” trzeba raportować razem z parametrami i selektywnością; inaczej
   wynik jest mylący (f4 `DELIVERED` vs `FAILED`).
3. f5 jest bezpośrednim dowodem na notatkę o potrzebie danych o rzeczywistym użyciu
   i skali: indeks został dodany „na przyszłość”, ale przy 1 200 wierszach nie jest używany.
4. q13 pokazuje, że indeks dodany pod jedną funkcję może poprawić niezwiązany raport —
   warto mierzyć cały zestaw, a nie tylko zapytanie docelowe.
5. Uwaga w `pg/README.md` o `Function Scan` nie dotyczy tych funkcji `LANGUAGE sql`
   (są inline'owane); dokumentacja wymaga aktualizacji.

## Reprodukcja

```sh
# klaster i schemat
initdb -D /tmp/catering-pg -A trust -U postgres
pg_ctl -D /tmp/catering-pg -o "-p 55432 -k /tmp" -l /tmp/catering-pg.log start
createdb -h /tmp -p 55432 -U postgres catering
psql -h /tmp -p 55432 -U postgres -d catering -v ON_ERROR_STOP=1 -f pg/createdb.sql
for f in pg/functions/*.pgsql; do
  psql -h /tmp -p 55432 -U postgres -d catering -v ON_ERROR_STOP=1 -f "$f"
done

# dane
DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  SEED=42 uv run seed/seed_database.py

# pomiary
DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  python measurements/run_explain.py before
DATABASE_URL='postgresql://postgres@localhost:55432/catering' \
  python measurements/run_explain.py after
```

`run_explain.py` wymaga `psycopg`; w tym środowisku użyto venv w `/tmp/catering-venv`.
