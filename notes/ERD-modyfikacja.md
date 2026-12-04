# Diagram ERD - modyfikacja rozliczeń miesięcznych

Wycinek schematu obejmujący wyłącznie część rozliczeniową. Tabele niezmienione
względem [ERD.md](ERD.md) pokazano tylko w zakresie potrzebnym do zrozumienia
powiązań.

## Struktura po modyfikacji

```mermaid
erDiagram
    User {
        BIGINT id PK
        VARCHAR email "NOT NULL, UNIQUE"
        VARCHAR first_name "NOT NULL"
        VARCHAR last_name "NOT NULL"
    }

    BillingData {
        BIGINT id PK
        BIGINT user_id FK "NOT NULL"
        VARCHAR buyer_type "NOT NULL"
        VARCHAR company_name "NULL"
        CHAR nip "NULL"
        VARCHAR city "NOT NULL"
    }

    Order {
        BIGINT id PK
        BIGINT user_id FK "NOT NULL"
        VARCHAR status "NOT NULL - bez wartosci PAID"
        TIMESTAMP created_at "NOT NULL"
    }

    OrderItem {
        BIGINT id PK
        BIGINT order_id FK "NOT NULL"
        VARCHAR recipient "NOT NULL"
        SMALLINT quantity "NOT NULL"
        DECIMAL daily_price_snapshot "NOT NULL - cena z momentu zakupu"
    }

    DailyPlan {
        BIGINT id PK
        BIGINT order_item_id FK "NOT NULL"
        DATE date "NOT NULL"
    }

    Delivery {
        BIGINT id PK
        BIGINT order_id FK "NOT NULL"
        DATE scheduled_date "NOT NULL"
        VARCHAR status "DELIVERED / FAILED / PLANNED / ..."
    }

    Settlement {
        BIGINT id PK
        BIGINT user_id FK "NOT NULL"
        BIGINT billing_data_id FK "NULL"
        JSONB billing_snapshot "NULL - dane nabywcy utrwalone"
        DATE period_start "NOT NULL"
        DATE period_end "NOT NULL"
        VARCHAR status "NOT NULL, DEFAULT 'DRAFT'"
        VARCHAR document_type "NOT NULL"
        VARCHAR document_number "NULL, UNIQUE"
        DECIMAL total_amount "NOT NULL - niezmienna po wystawieniu"
        TIMESTAMP issued_at "NULL"
        TIMESTAMP paid_at "NULL"
    }

    SettlementLine {
        BIGINT id PK
        BIGINT settlement_id FK "NOT NULL"
        BIGINT daily_plan_id FK "NOT NULL, UNIQUE - dzien rozliczony tylko raz"
        DECIMAL unit_price_snapshot "NOT NULL - z OrderItem"
        SMALLINT quantity "NOT NULL - z OrderItem"
        DECIMAL line_amount "GENERATED: unit_price_snapshot * quantity"
    }

    BillingLegacy {
        BIGINT id PK
        BIGINT order_id FK "NOT NULL, UNIQUE - model archiwalny"
        BIGINT billing_data_id FK "NULL"
        VARCHAR document_type "NOT NULL"
        VARCHAR document_number "NULL, UNIQUE"
        DECIMAL amount "NOT NULL"
        TIMESTAMP paid_at "NULL"
    }

    User ||--o{ Settlement : "jest rozliczany w"
    BillingData |o--o{ Settlement : "widoczne na dokumencie"
    Settlement ||--|{ SettlementLine : "zawiera pozycje"

    SettlementLine }o--|| DailyPlan : "rozlicza dzien"
    DailyPlan }o--|| OrderItem : "wynika z pozycji"
    OrderItem }o--|| Order : "nalezy do zamowienia"
    Order }o--|| User : "sklada"

    Delivery }o--|{ DailyPlan : "realizuje"
    Delivery }o--|| Order : "dotyczy"
    Order ||--o{ Delivery : "obejmuje"

    Order ||--o{ BillingLegacy : "LEGACY - model 1:1 wycofany"
```

### Co zmieniło się względem obecnego modelu

| Element | Przed | Po |
|---|---|---|
| Jednostka rozliczenia | jedno `Order` = jeden `Billing` | jeden `User` = jeden `Settlement` na miesiąc |
| Powiązanie dokumentu | `Billing.order_id` (`UNIQUE`) | `Settlement.user_id` + okres; brak `order_id` |
| Pozycja dokumentu | brak — kwota na nagłówku | `SettlementLine` wskazujący `DailyPlan` |
| Co jest płatne | całość zamówienia z góry | tylko dni z `Delivery.status = 'DELIVERED'` |
| Źródło ceny | `OrderItem.daily_price_snapshot` | ten sam snapshot, kopiowany do linii |
| Status płatności | `Order.status = 'PAID'` | status i daty płatności na `Settlement` |
| Stara tabela | `Billing` | `BillingLegacy` (archiwum) |

### Ograniczenia niewyrażalne w ERD

Poniższe reguły wymagają konstrukcji PostgreSQL, których diagram ERD nie pokazuje:

- **Brak nakładania się okresów** — `EXCLUDE USING gist (user_id WITH =, daterange(period_start, period_end, '[]') WITH &&)`
  na `Settlement`, z pominięciem dokumentów anulowanych. Wymaga rozszerzenia `btree_gist`.
- **Brak podwójnego rozliczenia dnia** — `UNIQUE (daily_plan_id)` na `SettlementLine`.
- **Niezmienność sumy** — `total_amount` jest świadomą denormalizacją; zgodność z sumą
  linii sprawdza wyzwalacz przy wystawieniu oraz zapytanie uzgadniające.
- **Ochrona dokumentów księgowych** — `ON DELETE RESTRICT` z `SettlementLine` i `Settlement`.
- **Snapshot nabywcy** — `billing_snapshot` można rozbić na jawne kolumny
  (`buyer_type`, `company_name`, `nip`, adres) zamiast `JSONB`.

## Jak powstają linie rozliczenia

```mermaid
flowchart LR
    DP["DailyPlan<br/>(dzień diety domownika)"] --> Q{"Czy istnieje Delivery<br/>ze statusem DELIVERED?"}
    Q -- "tak" --> L["SettlementLine<br/>unit_price_snapshot × quantity"]
    Q -- "nie (FAILED / PLANNED / CANCELLED)" --> X["Brak linii<br/>(dzień niepłatny)"]

    L --> S["Settlement<br/>klient × miesiąc"]
    S --> C{"Wszystkie dni<br/>w okresie rozliczone?"}
    C -- "tak" --> I["issued_at ustawione<br/>total_amount zamrożona"]
    I --> P["paid_at ustawione<br/>status = PAID"]
```

Kluczowa konsekwencja: rezygnacja z dnia nie wymaga korekty ani dokumentu
korygującego — wystarczy, że dla tego `DailyPlan` nie powstanie `SettlementLine`.
