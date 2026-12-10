Done — only the two blueprints are modified: [notes/3FN.md](notes/3FN.md) and [notes/ERD.md](notes/ERD.md). The SQL, seeder and queries are untouched.

## Answering your question: yes, moving just those two columns has problems

**1. Granularity is wrong (the main issue).** `Delivery` isn't per mealtime — it's a physical drop, and `DeliveryDailyPlan` links it to a whole `DailyPlan` (one *recipient-day*). Address on `Delivery` therefore buys you "different address per delivery trip", but not "breakfast at home, lunch at work" on the same day: a `DailyPlan` can only be attached wholesale to one delivery. To get per-mealtime routing, the link must move down to `PlanItem` (day × recipient × mealtime). So in the notes I dropped `DeliveryDailyPlan` and added `PlanItem.delivery_id`. A `Delivery` can still bundle many `PlanItem`s (multi-day weekend batches) as long as they share address/window.

**2. The order loses its company anchor.** Today `Order.delivery_window_id → DeliveryWindow.catering_company_id` is the *only* path from an order to its company. Remove the window and an order has no company; "one company per order" becomes unenforceable and every company-based report breaks. I added `Order.catering_company_id NOT NULL` as the replacement anchor.

**3. Cross-table rules need triggers, not FKs.** With the new model you want:
- delivery window belongs to the order's company,
- delivery address's postal code is covered by that company,
- order items' diets belong to that company,
- a `PlanItem`'s delivery belongs to the same order.

Plain composite FKs would require copying `catering_company_id`, `postal_code_id` or `order_id` into child tables (transitive dependencies → 3NF violation). The ERD notes now state that these belong in triggers.

**4. Your address-book idea already exists.** `UserDeliveryAddress(user_id, delivery_address_id, label, is_default)` is exactly "a table of addresses with defaults". The only missing piece is a partial unique index on `(user_id) WHERE is_default` to enforce a single default — worth adding when you implement.

**5. One caveat about checkout intent.** With address/window off `Order`, a choice made at checkout has nowhere to live until `Delivery`/`PlanItem` rows exist. If deliveries are created lazily (after menu lock), you'd want an `OrderMealRoute(order_item_id, mealtime_id, delivery_address_id, delivery_window_id)` table to persist "lunch → office" before the plan is materialized. I left it out of the notes since it's optional, but it's the clean way to keep your "adjust at order time" mechanism.

## What changed in the notes

- **Order**: address/window removed, `catering_company_id` added.
- **Delivery**: now owns `delivery_address_id` and `delivery_window_id`.
- **PlanItem**: gains `delivery_id`.
- **DeliveryDailyPlan**: removed; relationships updated (`DeliveryAddress`/`DeliveryWindow` now point at `Delivery`, `Delivery → PlanItem`).
- **ERD "Uwagi do modelu"**: added the rationale for per-slot routing and the trigger/3NF trade-off.

Heads-up: since only notes changed, `createdb.sql`, the seeder and the reports are now out of sync with the blueprints — any implementation pass later will need to touch `q1`–`q5`, `q7`, `q15`, `q19`, `f4`, `f5` and `seed_database.py`, as they all reference `Order.delivery_address_id`/`delivery_window_id`.