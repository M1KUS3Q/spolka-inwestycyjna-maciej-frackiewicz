-- Modyfikacja: okno dostawy przenoszone z zamówienia na dostawę (Delivery).
-- Umożliwia różne godziny dla różnych dostaw w ramach jednego zamówienia
-- (np. śniadanie do domu ok. 6:00 i obiad do pracy ok. 12:00), przy zachowaniu
-- jednego adresu i jednego odbiorcy per dostawa.
-- Uruchamiane na schemacie po pg/migrations/001_delivery_per_plan_item.sql.

BEGIN;

-- 1. Delivery otrzymuje własne okno dostawy.
ALTER TABLE "Delivery" ADD COLUMN delivery_window_id INTEGER;

UPDATE "Delivery" d
SET delivery_window_id = o.delivery_window_id
FROM "Order" o
WHERE o.id = d.order_id;

ALTER TABLE "Delivery"
    ALTER COLUMN delivery_window_id SET NOT NULL,
    ADD CONSTRAINT fk_delivery_delivery_window
        FOREIGN KEY (delivery_window_id) REFERENCES "DeliveryWindow"(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT;

CREATE INDEX idx_delivery_window ON "Delivery" (delivery_window_id);

-- 2. Okno nie należy już do zamówienia.
ALTER TABLE "Order" DROP COLUMN delivery_window_id;

COMMIT;
