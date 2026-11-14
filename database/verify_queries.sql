-- =====================================================================
-- Q1 | Req 0.1 -- THE multi-store proof.
-- The same part, stocked in different quantities at both stores.
-- This single result is the strongest evidence for the two-store
-- requirement; make it the first screenshot in the report.
-- =====================================================================
SELECT  p.part_number,
        p.part_name,
        p.condition,
        MAX(CASE WHEN s.store_id = 1 THEN i.quantity_on_hand END) AS denton_qty,
        MAX(CASE WHEN s.store_id = 2 THEN i.quantity_on_hand END) AS frisco_qty
FROM        part      p
JOIN        inventory i ON i.part_id  = p.part_id
JOIN        store     s ON s.store_id = i.store_id
GROUP BY    p.part_id, p.part_number, p.part_name, p.condition
ORDER BY    p.part_number;
-- Expect: BRK-1042 shows 24 / 9. ELC-5501 shows 4 / 0 (out of stock at
-- Frisco). ELC-5620 shows 3 / NULL (not carried at Frisco at all).


-- =====================================================================
-- Q2 | Req 1.2 -- customer searches for a part by name and sees
-- per-store availability. Case-insensitive, uses idx_part_name_lower.
-- =====================================================================
SELECT  p.part_number,
        p.part_name,
        p.list_price,
        p.condition,
        s.store_name,
        i.quantity_on_hand,
        CASE WHEN i.quantity_on_hand > 0 THEN 'In Stock'
             ELSE 'Out of Stock' END AS availability
FROM        part      p
JOIN        inventory i ON i.part_id  = p.part_id
JOIN        store     s ON s.store_id = i.store_id
WHERE       LOWER(p.part_name) LIKE '%brake%'
  AND       p.is_discontinued = FALSE
ORDER BY    p.part_number, s.store_name;


-- =====================================================================
-- Q3 | Req 1.6 -- full order history for one customer, joining five
-- tables. This is the "linked records" evidence.
-- =====================================================================
SELECT  co.order_id,
        co.order_date::date           AS order_date,
        co.order_status,
        st.store_name                 AS fulfilled_by,
        p.part_number,
        p.part_name,
        ol.quantity,
        ol.unit_price,
        ol.line_total,
        co.order_total
FROM        customer       c
JOIN        customer_order co ON co.customer_id = c.customer_id
JOIN        store          st ON st.store_id    = co.store_id
JOIN        order_line     ol ON ol.order_id    = co.order_id
JOIN        part           p  ON p.part_id      = ol.part_id
WHERE       c.username = 'jwhitaker'
ORDER BY    co.order_date, p.part_number;


-- =====================================================================
-- Q4 | Derived-value consistency -- the order_total mechanism.
--
-- order_total is stored on customer_order but never written by the
-- application: the trg_order_line_total trigger maintains it from the
-- order_line rows. The sample data inserts orders with NO total at all
-- (the column defaults to 0); every figure below was computed by the
-- database.
--
-- 'difference' must be 0.00 on every row.
-- =====================================================================
SELECT * FROM v_order_total ORDER BY order_id;


-- =====================================================================
-- Q4b | PROOF that the trigger actually maintains it.
--
-- Run this whole block at once. It changes a line quantity, shows the
-- total following it automatically, then rolls everything back so the
-- sample data is left untouched. Screenshot the two totals side by
-- side -- this is the evidence that the value cannot drift.
-- =====================================================================
BEGIN;

    -- order 1 starts at 90.97 (1 x 64.99 brake pads + 2 x 12.99 filters)
    SELECT 'BEFORE' AS stage, order_id, stored_total, computed_total
      FROM v_order_total WHERE order_id = 1;

    -- the customer changes their mind and wants 5 oil filters, not 2
    UPDATE order_line SET quantity = 5
     WHERE order_id = 1 AND part_id = 3;

    -- nothing touched customer_order, yet the total has moved to 129.94
    SELECT 'AFTER UPDATE' AS stage, order_id, stored_total, computed_total
      FROM v_order_total WHERE order_id = 1;

    -- now remove that line entirely: total must fall back to 64.99
    DELETE FROM order_line WHERE order_id = 1 AND part_id = 3;

    SELECT 'AFTER DELETE' AS stage, order_id, stored_total, computed_total
      FROM v_order_total WHERE order_id = 1;

ROLLBACK;   -- leaves the sample data exactly as it was

-- Confirm the rollback worked -- order 1 is back to 90.97:
SELECT * FROM v_order_total WHERE order_id = 1;


-- =====================================================================
-- Q5 | Req 2.2 -- reorder report: what is at or below reorder level,
-- per store. This is what drives placing a store order.
-- =====================================================================
SELECT  s.store_name,
        p.part_number,
        p.part_name,
        i.quantity_on_hand,
        i.reorder_level,
        sup.supplier_name             AS order_from
FROM        inventory i
JOIN        store     s   ON s.store_id    = i.store_id
JOIN        part      p   ON p.part_id     = i.part_id
LEFT JOIN   supplier  sup ON sup.supplier_id = p.supplier_id
WHERE       i.quantity_on_hand <= i.reorder_level
  AND       p.is_discontinued = FALSE
ORDER BY    s.store_name, p.part_number;


-- =====================================================================
-- Q6 | Req 2.2 -- returns, traced back through the order line to the
-- customer and the employee who processed it.
-- =====================================================================
SELECT  r.return_id,
        r.return_date,
        c.first_name || ' ' || c.last_name AS customer,
        p.part_number,
        p.part_name,
        r.quantity_returned,
        r.refund_amount,
        r.return_status,
        r.restock,
        e.first_name || ' ' || e.last_name AS processed_by,
        co.order_status                    AS order_now
FROM        part_return    r
JOIN        order_line     ol ON ol.order_id = r.order_id AND ol.part_id = r.part_id
JOIN        customer_order co ON co.order_id = r.order_id
JOIN        customer       c  ON c.customer_id = co.customer_id
JOIN        part           p  ON p.part_id     = r.part_id
LEFT JOIN   employee       e  ON e.employee_id = r.processed_by_employee_id;


-- =====================================================================
-- Q7 | Req 2.2 -- supplier orders including the STOPPED one.
-- =====================================================================
SELECT  so.store_order_id,
        s.store_name,
        sup.supplier_name,
        e.first_name || ' ' || e.last_name AS ordered_by,
        so.order_date,
        so.expected_date,
        so.store_order_status,
        SUM(sol.quantity_ordered)          AS units_ordered,
        SUM(sol.quantity_received)         AS units_received
FROM        store_order      so
JOIN        store            s   ON s.store_id      = so.store_id
JOIN        supplier         sup ON sup.supplier_id = so.supplier_id
JOIN        employee         e   ON e.employee_id   = so.ordered_by_employee_id
JOIN        store_order_line sol ON sol.store_order_id = so.store_order_id
GROUP BY    so.store_order_id, s.store_name, sup.supplier_name,
            e.first_name, e.last_name, so.order_date, so.expected_date,
            so.store_order_status
ORDER BY    so.store_order_id;


-- =====================================================================
-- Q8 | Req 2.4 -- order, payment and delivery together.
-- Note order 5 has a payment but NO delivery row yet (paid, not
-- dispatched), and order 6 shows a Declined payment on a Cancelled
-- order. The LEFT JOINs are what make the optional 1:1 visible.
-- =====================================================================
SELECT  co.order_id,
        co.order_date::date   AS ordered,
        co.order_status,
        co.order_total,
        pm.payment_type,
        pm.payment_status,
        COALESCE(cpm.card_brand || ' ****' || cpm.card_last_four,
                 'no saved card') AS paid_with,
        d.delivery_method,
        d.promised_date,
        d.delivery_date,
        d.delivery_status
FROM        customer_order          co
LEFT JOIN   payment                 pm  ON pm.order_id          = co.order_id
LEFT JOIN   customer_payment_method cpm ON cpm.payment_method_id = pm.payment_method_id
LEFT JOIN   delivery                d   ON d.order_id           = co.order_id
ORDER BY    co.order_id;


-- =====================================================================
-- Q9 | Req 2.5 -- employee status report, by store.
-- =====================================================================
SELECT  s.store_name,
        e.employee_id,
        e.first_name || ' ' || e.last_name AS employee,
        e.job_title,
        e.department,
        e.role,
        e.hire_date,
        e.employment_status
FROM        employee e
JOIN        store    s ON s.store_id = e.store_id
ORDER BY    s.store_name, e.employment_status, e.last_name;


-- =====================================================================
-- Q10 | Req 2.5 -- sales by store, the headline report figure.
-- Cancelled orders are excluded.
-- =====================================================================
SELECT  s.store_name,
        COUNT(DISTINCT co.order_id) AS orders,
        SUM(ol.line_total)          AS gross_sales
FROM        store          s
JOIN        customer_order co ON co.store_id = s.store_id
JOIN        order_line     ol ON ol.order_id = co.order_id
WHERE       co.order_status <> 'Cancelled'
GROUP BY    s.store_name
ORDER BY    gross_sales DESC;


-- =====================================================================
-- Q11 | Req 1.4 -- saved cards per customer. Shows James with two
-- cards and Victor with none. No PAN or CVV exists to display.
-- =====================================================================
SELECT  c.first_name || ' ' || c.last_name AS customer,
        COALESCE(cpm.card_brand, '(none saved)') AS card_brand,
        cpm.card_last_four,
        cpm.exp_month,
        cpm.exp_year,
        cpm.is_default
FROM        customer                c
LEFT JOIN   customer_payment_method cpm ON cpm.customer_id = c.customer_id
ORDER BY    c.customer_id, cpm.is_default DESC;


-- =====================================================================
-- Q12 | Schema evidence -- every table with its row count and comment.
-- One screenshot that proves all 14 tables were created and populated.
-- =====================================================================
SELECT  c.relname                        AS table_name,
        c.reltuples::bigint              AS approx_rows,
        obj_description(c.oid, 'pg_class') AS purpose
FROM        pg_class     c
JOIN        pg_namespace n ON n.oid = c.relnamespace
WHERE       n.nspname = 'public'
  AND       c.relkind = 'r'
ORDER BY    c.relname;
-- If approx_rows shows -1 or 0, run ANALYZE; first, then re-run.


-- =====================================================================
-- Q13 | Constraint evidence -- every PK, FK, UNIQUE and CHECK in the
-- schema. The grading rubric asks for integrity constraints to be
-- documented; this prints them straight from the database.
-- =====================================================================
SELECT  conrelid::regclass                AS table_name,
        conname                           AS constraint_name,
        CASE contype WHEN 'p' THEN 'PRIMARY KEY'
                     WHEN 'f' THEN 'FOREIGN KEY'
                     WHEN 'u' THEN 'UNIQUE'
                     WHEN 'c' THEN 'CHECK' END AS constraint_type,
        pg_get_constraintdef(oid)         AS definition
FROM        pg_constraint
WHERE       connamespace = 'public'::regnamespace
  AND       contype IN ('p','f','u','c')
ORDER BY    conrelid::regclass::text,
            CASE contype WHEN 'p' THEN 1 WHEN 'u' THEN 2
                         WHEN 'f' THEN 3 ELSE 4 END,
            conname;
