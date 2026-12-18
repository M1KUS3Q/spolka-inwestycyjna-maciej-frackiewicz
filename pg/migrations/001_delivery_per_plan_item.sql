BEGIN;

ALTER TABLE "Delivery" ADD COLUMN delivery_address_id INTEGER;

UPDATE "Delivery" d
SET delivery_address_id = o.delivery_address_id
FROM "Order" o
WHERE o.id = d.order_id;

ALTER TABLE "Delivery"
    ALTER COLUMN delivery_address_id SET NOT NULL,
    ADD CONSTRAINT fk_delivery_delivery_address
        FOREIGN KEY (delivery_address_id) REFERENCES "DeliveryAddress"(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT;

ALTER TABLE "PlanItem" ADD COLUMN delivery_id INTEGER;

UPDATE "PlanItem" pi
SET delivery_id = ddp.delivery_id
FROM "DeliveryDailyPlan" ddp
WHERE ddp.daily_plan_id = pi.daily_plan_id;

ALTER TABLE "PlanItem"
    ALTER COLUMN delivery_id SET NOT NULL,
    ADD CONSTRAINT fk_planitem_delivery
        FOREIGN KEY (delivery_id) REFERENCES "Delivery"(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE;

DROP TABLE "DeliveryDailyPlan";

ALTER TABLE "Order" DROP COLUMN delivery_address_id;

COMMIT;
