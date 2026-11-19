-- Corrects sample order #4 on existing databases (no reset needed).
-- Order 4 was seeded as Returned/Refunded for $179, but its only return
-- record refunds 1 of 2 rotors ($89.50). A partial refund leaves the order
-- 'Delivered' and the payment 'Captured', matching backend/routes/returns.py.
-- Safe to re-run: it only touches order 4 while it is still inconsistent,
-- and only if the refunded returns do not cover every order line.
BEGIN;

UPDATE customer_order co
SET order_status = 'Delivered'
WHERE co.order_id = 4
  AND co.order_status = 'Returned'
  AND EXISTS (
      SELECT 1 FROM order_line ol
      WHERE ol.order_id = co.order_id
        AND ol.quantity > COALESCE((
            SELECT SUM(r.quantity_returned) FROM part_return r
            WHERE r.order_id = ol.order_id AND r.part_id = ol.part_id
              AND r.return_status = 'Refunded'), 0));

UPDATE payment p
SET payment_status = 'Captured'
WHERE p.order_id = 4
  AND p.payment_status = 'Refunded'
  AND EXISTS (
      SELECT 1 FROM order_line ol
      WHERE ol.order_id = p.order_id
        AND ol.quantity > COALESCE((
            SELECT SUM(r.quantity_returned) FROM part_return r
            WHERE r.order_id = ol.order_id AND r.part_id = ol.part_id
              AND r.return_status = 'Refunded'), 0));

COMMIT;
