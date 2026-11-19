-- ---------------------------------------------------------------------
-- 0. Clear any previous load so this script can be re-run safely.
--
-- TRUNCATE ... CASCADE empties the tables without dropping them, and
-- RESTART IDENTITY resets the identity sequences. Naming store and
-- customer is enough: CASCADE follows every foreign key from there and
-- reaches all 14 tables.
-- ---------------------------------------------------------------------
TRUNCATE TABLE store, customer, supplier, part RESTART IDENTITY CASCADE;


-- ---------------------------------------------------------------------
-- 1. store (Req 0.1) -- the company's two existing locations
-- ---------------------------------------------------------------------
INSERT INTO store (store_id, store_name, street_address, city, state,
                   postal_code, phone, email, opened_date, is_active) VALUES
(1, 'Denton Auto Parts', '1501 W Hickory St', 'Denton', 'TX', '76201',
    '940-555-0118', 'denton@autoparts.example.com', '2011-04-18', TRUE),
(2, 'Frisco Auto Parts',  '8720 Preston Rd',   'Frisco', 'TX', '75034',
    '972-555-0243', 'frisco@autoparts.example.com', '2018-08-06', TRUE);


-- ---------------------------------------------------------------------
-- 2. supplier
-- ---------------------------------------------------------------------
INSERT INTO supplier (supplier_id, supplier_name, contact_name, phone, email,
                      street_address, city, state, postal_code) VALUES
(1, 'Lone Star Parts Distributors', 'Hector Ramos',  '214-555-0170',
    'orders@lonestarparts.example.com',  '4420 Industrial Blvd', 'Dallas',     'TX', '75207'),
(2, 'Gulf Coast Auto Supply',       'Mei Tran',      '713-555-0192',
    'sales@gulfcoastauto.example.com',   '915 Navigation Blvd',  'Houston',    'TX', '77003'),
(3, 'Precision Rebuilt Components', 'Darnell Pryor', '817-555-0135',
    'support@precisionrebuilt.example.com', '2210 E Lancaster Ave', 'Fort Worth', 'TX', '76103');


-- ---------------------------------------------------------------------
-- 3. part (Reqs 1.2, 2.3) -- company-wide catalog, mix of New and Rebuilt
-- ---------------------------------------------------------------------
INSERT INTO part (part_id, part_number, part_name, description, category,
                  manufacturer, condition, list_price, supplier_id, is_discontinued) VALUES
(1,  'BRK-1042', 'Ceramic Brake Pad Set (Front)',
     'Low-dust ceramic front pad set, includes wear sensors and shims.',
     'Brakes',     'Duralast', 'New',      64.99, 1, FALSE),
(2,  'BRK-2087', 'Brake Rotor 11.6 in',
     'Vented front rotor, 11.6 inch, zinc-coated hub face.',
     'Brakes',     'Duralast', 'New',      89.50, 1, FALSE),
(3,  'FLT-3310', 'Engine Oil Filter',
     'Spin-on oil filter with anti-drainback valve.',
     'Filters',    'Fram',     'New',      12.99, 2, FALSE),
(4,  'FLT-3412', 'Cabin Air Filter',
     'Activated-carbon cabin filter, reduces odor and pollen.',
     'Filters',    'Fram',     'New',      21.49, 2, FALSE),
(5,  'ELC-5501', 'Alternator 130A',
     'Remanufactured 130-amp alternator, bench-tested, 1-year warranty.',
     'Electrical', 'Bosch',    'Rebuilt', 189.99, 3, FALSE),
(6,  'ELC-5620', 'Starter Motor',
     'Remanufactured starter motor with new solenoid.',
     'Electrical', 'Bosch',    'Rebuilt', 154.75, 3, FALSE),
(7,  'BAT-7001', 'Battery Group 35, 650 CCA',
     'AGM battery, group 35 case, 650 cold-cranking amps.',
     'Electrical', 'Optima',   'New',     219.99, 1, FALSE),
(8,  'IGN-8120', 'Iridium Spark Plug',
     'Fine-wire iridium plug, pre-gapped. Sold individually.',
     'Ignition',   'NGK',      'New',       9.99, 2, FALSE),
(9,  'SUS-9040', 'Front Strut Assembly',
     'Complete front strut assembly with coil spring and mount.',
     'Suspension', 'Monroe',   'New',     142.00, 1, FALSE),
(10, 'ENG-1180', 'Serpentine Belt',
     'EPDM serpentine accessory drive belt, 6-rib.',
     'Engine',     'Gates',    'New',      34.25, 2, FALSE),
-- a discontinued part, to show is_discontinued is actually used
(11, 'FLT-2200', 'Fuel Filter (Legacy)',
     'Inline fuel filter for pre-2005 applications. Superseded.',
     'Filters',    'Fram',     'New',      18.99, 2, TRUE);


-- ---------------------------------------------------------------------
-- 4. employee (Reqs 2.1, 2.3, 2.5)
-- Covers all three roles (Clerk/Manager/Admin) and all three
-- employment statuses, so the Req 2.5 status report has real variety.
-- password_hash values are illustrative bcrypt-shaped strings.
-- ---------------------------------------------------------------------
INSERT INTO employee (employee_id, store_id, first_name, last_name, job_title,
                      department, email, phone, hire_date, employment_status,
                      role, username, password_hash) VALUES
(1, 1, 'Marcus', 'Webb',      'Store Manager',        'Management',
    'mwebb@autoparts.example.com',    '940-555-0119', '2019-03-11', 'Active',
    'Manager', 'mwebb',    '$2b$12$SAMPLEHASHdenton01managerXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(2, 1, 'Priya',  'Raman',     'Parts Specialist',     'Sales',
    'praman@autoparts.example.com',   '940-555-0121', '2022-07-05', 'Active',
    'Clerk',   'praman',   '$2b$12$SAMPLEHASHdenton02clerkXXXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(3, 1, 'Dale',   'Hutchins',  'Inventory Clerk',      'Inventory',
    'dhutchins@autoparts.example.com','940-555-0122', '2023-01-23', 'On Leave',
    'Clerk',   'dhutchins','$2b$12$SAMPLEHASHdenton03clerkXXXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(4, 2, 'Tanya',  'Alvarez',   'Store Manager',        'Management',
    'talvarez@autoparts.example.com', '972-555-0244', '2020-09-14', 'Active',
    'Manager', 'talvarez', '$2b$12$SAMPLEHASHfrisco01managerXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(5, 2, 'Chris',  'Okafor',    'Parts Specialist',     'Sales',
    'cokafor@autoparts.example.com',  '972-555-0245', '2024-02-19', 'Active',
    'Clerk',   'cokafor',  '$2b$12$SAMPLEHASHfrisco02clerkXXXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(6, 2, 'Brett',  'Lanier',    'Sales Associate',      'Sales',
    'blanier@autoparts.example.com',  '972-555-0246', '2021-05-30', 'Terminated',
    'Clerk',   'blanier',  '$2b$12$SAMPLEHASHfrisco03clerkXXXXXXXXXXXXXXXXXXXXXXXXXXXX'),
(7, 1, 'Sofia',  'Mendes',    'Systems Administrator','IT',
    'smendes@autoparts.example.com',  '940-555-0123', '2021-11-08', 'Active',
    'Admin',   'smendes',  '$2b$12$SAMPLEHASHadmin001sysadminXXXXXXXXXXXXXXXXXXXXXXXXX');


-- ---------------------------------------------------------------------
-- 5. customer (Reqs 1.1, 1.5, 1.8)
-- Victor Hsu has no preferred store, exercising the nullable FK.
-- ---------------------------------------------------------------------
INSERT INTO customer (customer_id, first_name, last_name, email, phone,
                      street_address, city, state, postal_code,
                      username, password_hash, preferred_store_id, created_at) VALUES
(1, 'James',  'Whitaker',   'james.whitaker@example.com',  '940-555-0301',
    '2214 Oakland St',   'Denton',     'TX', '76201',
    'jwhitaker', '$2b$12$SAMPLEHASHcust001XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX', 1, '2025-02-14 09:12:00'),
(2, 'Elena',  'Sokolov',    'elena.sokolov@example.com',   '972-555-0302',
    '5531 Lebanon Rd',   'Frisco',     'TX', '75034',
    'esokolov',  '$2b$12$SAMPLEHASHcust002XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX', 2, '2025-06-03 16:40:00'),
(3, 'Rob',    'Castellano', 'rob.castellano@example.com',  '972-555-0303',
    '870 S Mill St',     'Lewisville', 'TX', '75057',
    'rcastellano','$2b$12$SAMPLEHASHcust003XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX', 1, '2025-09-21 11:05:00'),
(4, 'Aisha',  'Nkemdirim',  'aisha.nkemdirim@example.com', '469-555-0304',
    '1140 Legacy Dr',    'Plano',      'TX', '75024',
    'ankemdirim','$2b$12$SAMPLEHASHcust004XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX', 2, '2026-01-08 13:27:00'),
(5, 'Victor', 'Hsu',        'victor.hsu@example.com',      '940-555-0305',
    '403 Bernard St',    'Denton',     'TX', '76201',
    'vhsu',      '$2b$12$SAMPLEHASHcust005XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX', NULL, '2026-07-30 08:15:00');


-- ---------------------------------------------------------------------
-- 6. customer_payment_method (Req 1.4)
-- James has TWO saved cards, showing the 1:N relationship.
-- Victor has none, showing partial participation.
-- Tokens are fake; no PAN, no CVV.
-- ---------------------------------------------------------------------
INSERT INTO customer_payment_method (payment_method_id, customer_id, card_brand,
                                     card_last_four, card_token, exp_month,
                                     exp_year, billing_postal_code, is_default) VALUES
(1, 1, 'Visa',       '4242', 'tok_sample_c1_visa_001', 8, 2028, '76201', TRUE),
(2, 1, 'Mastercard', '5581', 'tok_sample_c1_mc_002',   3, 2027, '76201', FALSE),
(3, 2, 'Amex',       '9007', 'tok_sample_c2_amex_003',11, 2029, '75034', TRUE),
(4, 3, 'Visa',       '1881', 'tok_sample_c3_visa_004', 6, 2027, '75057', TRUE),
(5, 4, 'Discover',   '6011', 'tok_sample_c4_disc_005', 1, 2028, '75024', TRUE);


-- ---------------------------------------------------------------------
-- 7. inventory (Req 0.1) -- THE multi-store demonstration
--
-- Read this table across the two stores:
--   part 1 (BRK-1042): 24 at Denton, 9 at Frisco   -> same part, both stores
--   part 5 (ELC-5501):  4 at Denton, 0 at Frisco   -> out of stock at one
--   part 6 (ELC-5620):  3 at Denton, not carried   -> no row at all for store 2
--   part 11 (discontinued): only at Denton, qty 2
--
-- Rows at or below reorder_level feed the Req 2.2 reorder workflow:
--   Denton part 5 (4 <= 5), Denton part 6 (3 <= 4), Frisco part 5 (0 <= 5),
--   Frisco part 10 (6 <= 8)
-- ---------------------------------------------------------------------
INSERT INTO inventory (store_id, part_id, quantity_on_hand, reorder_level,
                       shelf_location, last_counted_date) VALUES
-- Store 1: Denton
(1,  1,  24,  8, 'A-12-3', '2026-10-01'),
(1,  2,  12,  6, 'A-12-4', '2026-10-01'),
(1,  3,  60, 20, 'B-04-1', '2026-10-01'),
(1,  4,  30, 12, 'B-04-2', '2026-10-01'),
(1,  5,   4,  5, 'C-21-1', '2026-10-15'),
(1,  6,   3,  4, 'C-21-2', '2026-10-15'),
(1,  7,  18,  6, 'D-01-1', '2026-10-01'),
(1,  8, 120, 40, 'E-08-5', '2026-10-01'),
(1,  9,   8,  4, 'F-15-2', '2026-10-01'),
(1, 10,  22, 10, 'B-09-3', '2026-10-01'),
(1, 11,   2,  0, 'Z-99-1', '2026-09-02'),
-- Store 2: Frisco (note: no row for part 6, and part 5 is at zero)
(2,  1,   9,  8, 'A-03-1', '2026-10-02'),
(2,  2,   5,  6, 'A-03-2', '2026-10-02'),
(2,  3,  45, 20, 'B-11-1', '2026-10-02'),
(2,  4,  16, 12, 'B-11-2', '2026-10-02'),
(2,  5,   0,  5, 'C-07-1', '2026-10-17'),
(2,  7,  11,  6, 'D-02-1', '2026-10-02'),
(2,  8,  80, 40, 'E-05-5', '2026-10-02'),
(2,  9,  14,  4, 'F-06-2', '2026-10-02'),
(2, 10,   6,  8, 'B-12-3', '2026-10-02');


-- ---------------------------------------------------------------------
-- 8. customer_order (Reqs 1.3, 1.6, 2.4)
-- Orders span BOTH stores. James (customer 1) has two orders, which is
-- the Req 1.6 order-history demonstration.
--
-- NOTE: order_total is deliberately NOT supplied here. The column
-- defaults to 0, and the trg_order_line_total trigger fills it in as
-- soon as section 9 inserts the order lines. That is the point: the
-- application never sets this value, so it cannot be set wrongly.
-- Run verify_queries.sql Q4 afterwards to see the computed totals.
-- ---------------------------------------------------------------------
INSERT INTO customer_order (order_id, customer_id, store_id, order_date,
                            order_status, ship_street_address,
                            ship_city, ship_state, ship_postal_code) VALUES
(1, 1, 1, '2026-09-12 10:24:00', 'Delivered',
    '2214 Oakland St', 'Denton',     'TX', '76201'),
(2, 2, 2, '2026-09-28 14:52:00', 'Delivered',
    '5531 Lebanon Rd', 'Frisco',     'TX', '75034'),
(3, 3, 1, '2026-10-05 09:03:00', 'Shipped',
    '870 S Mill St',   'Lewisville', 'TX', '75057'),
(4, 1, 1, '2026-10-14 17:41:00', 'Delivered',
    '2214 Oakland St', 'Denton',     'TX', '76201'),
(5, 4, 2, '2026-10-18 12:16:00', 'Paid',
    '1140 Legacy Dr',  'Plano',      'TX', '75024'),
(6, 5, 1, '2026-10-20 19:08:00', 'Cancelled',
    '403 Bernard St',  'Denton',     'TX', '76201');


-- ---------------------------------------------------------------------
-- 9. order_line (Req 1.3)
-- line_total is NOT inserted -- PostgreSQL generates it.
-- Order 3 carries a $10 discount on the alternator, exercising
-- line_discount and showing unit_price is independent of list_price.
--
-- Each row inserted here also fires trg_order_line_total, which
-- updates the parent order's order_total. The expected totals are in
-- the comments at the end of each order's lines.
-- ---------------------------------------------------------------------
INSERT INTO order_line (order_id, part_id, quantity, unit_price, line_discount) VALUES
(1,  1, 1,  64.99,  0.00),   --  64.99
(1,  3, 2,  12.99,  0.00),   --  25.98  => order 1 total  90.97
(2,  7, 1, 219.99,  0.00),   -- 219.99
(2,  8, 4,   9.99,  0.00),   --  39.96  => order 2 total 259.95
(3,  5, 1, 189.99, 10.00),   -- 179.99  (discounted)
(3, 10, 1,  34.25,  0.00),   --  34.25  => order 3 total 214.24
(4,  2, 2,  89.50,  0.00),   -- 179.00  => order 4 total 179.00
(5,  9, 2, 142.00,  0.00),   -- 284.00
(5,  4, 1,  21.49,  0.00),   --  21.49  => order 5 total 305.49
(6,  6, 1, 154.75,  0.00);   -- 154.75  => order 6 total 154.75


-- ---------------------------------------------------------------------
-- 10. payment (Reqs 1.7, 2.4)
-- Order 4 is only partially returned (1 of 2 rotors, $89.50 refunded), so
-- the order stays 'Delivered' and its payment stays 'Captured'. The app
-- only sets Returned/Refunded once every line is fully refunded.
-- Order 6 was DECLINED with no saved card on file (Victor has none),
-- which is why that order is Cancelled -- and it exercises the
-- nullable payment_method_id.
-- ---------------------------------------------------------------------
INSERT INTO payment (payment_id, order_id, payment_method_id, payment_type,
                     amount, payment_date, payment_status, authorization_code) VALUES
(1, 1, 1,    'Credit Card',  90.97, '2026-09-12 10:24:30', 'Captured', 'AUTH-5F3C9A21'),
(2, 2, 3,    'Credit Card', 259.95, '2026-09-28 14:52:18', 'Captured', 'AUTH-7B1D4E88'),
(3, 3, 4,    'Credit Card', 214.24, '2026-10-05 09:03:44', 'Captured', 'AUTH-2C8A6F05'),
(4, 4, 2,    'Credit Card', 179.00, '2026-10-14 17:41:22', 'Captured', 'AUTH-9E4B7C63'),
(5, 5, 5,    'Credit Card', 305.49, '2026-10-18 12:16:09', 'Captured', 'AUTH-1A7D3B40'),
(6, 6, NULL, 'Credit Card', 154.75, '2026-10-20 19:08:51', 'Declined', NULL);
-- (no payment row exists for any order that was never submitted --
--  the 1:1 is optional on the order side)


-- ---------------------------------------------------------------------
-- 11. delivery (Req 2.4)
-- Order 5 deliberately has NO delivery row: it is paid but not yet
-- dispatched, demonstrating partial participation in the 1:1.
-- ---------------------------------------------------------------------
INSERT INTO delivery (delivery_id, order_id, delivery_method, promised_date,
                      delivery_date, carrier, tracking_number, delivery_status) VALUES
(1, 1, 'Ship',         '2026-09-16', '2026-09-15', 'FedEx', '7729481003112', 'Delivered'),
(2, 2, 'Store Pickup', '2026-09-29', '2026-09-29', NULL,     NULL,            'Delivered'),
(3, 3, 'Ship',         '2026-10-09', NULL,         'UPS',   '1Z9A8X7740055'   ,'In Transit'),
(4, 4, 'Ship',         '2026-10-17', '2026-10-16', 'FedEx', '7729481006548',  'Delivered'),
(5, 6, 'Ship',         '2026-10-24', NULL,         NULL,     NULL,            'Cancelled');


-- ---------------------------------------------------------------------
-- 12. part_return (Req 2.2)
-- A real return against order 4, line (order 4, part 2). The composite
-- foreign key makes it impossible to record a return for a part that
-- was never on that order -- try changing part_id to 3 and it fails.
-- ---------------------------------------------------------------------
INSERT INTO part_return (return_id, order_id, part_id, quantity_returned,
                         return_date, reason, refund_amount, return_status,
                         restock, processed_by_employee_id) VALUES
(1, 4, 2, 1, '2026-10-19', 'Wrong rotor diameter for customer vehicle',
    89.50, 'Refunded', TRUE, 2);


-- ---------------------------------------------------------------------
-- 13. store_order (Req 2.2 -- order new parts, reorder, STOP orders)
-- Store order 3 is 'Stopped', which is the explicit Req 2.2 case.
-- Store order 4 is 'Partially Received'.
-- ---------------------------------------------------------------------
INSERT INTO store_order (store_order_id, store_id, supplier_id,
                         ordered_by_employee_id, order_date, expected_date,
                         received_date, store_order_status) VALUES
(1, 1, 3, 1, '2026-10-10', '2026-10-17', '2026-10-16', 'Received'),
(2, 2, 1, 4, '2026-10-19', '2026-10-26', NULL,         'Submitted'),
-- stopped: the part was discontinued by the manufacturer mid-order
(3, 2, 2, 4, '2026-10-20', '2026-10-27', NULL,         'Stopped'),
(4, 1, 1, 1, '2026-10-12', '2026-10-20', '2026-10-20', 'Partially Received');


-- ---------------------------------------------------------------------
-- 14. store_order_line
-- unit_cost is wholesale and is visibly below part.list_price.
-- Store order 4 shows a partial receipt (6 of 10 received).
-- ---------------------------------------------------------------------
INSERT INTO store_order_line (store_order_id, part_id, quantity_ordered,
                              quantity_received, unit_cost) VALUES
(1,  5, 10, 10, 118.00),
(1,  6,  6,  6,  96.50),
(2,  7, 12,  0, 141.00),
(2,  1, 20,  0,  38.75),
(3, 11, 15,  0,  11.25),   -- the stopped order, for the discontinued part
(4,  9, 10,  6,  95.00);   -- partial receipt


-- ---------------------------------------------------------------------
-- 15. Re-sync the identity sequences
--
-- IMPORTANT: the inserts above supply explicit primary key values so the
-- data is readable and the relationships are easy to trace. That leaves
-- each table's identity sequence still sitting at 1, so the NEXT insert
-- without an explicit id would collide. These calls move each sequence
-- past the highest id in use. Without this block, Phase III inserts
-- would fail with duplicate key errors.
-- ---------------------------------------------------------------------
SELECT setval(pg_get_serial_sequence('store',                   'store_id'),          (SELECT MAX(store_id)          FROM store));
SELECT setval(pg_get_serial_sequence('supplier',                'supplier_id'),       (SELECT MAX(supplier_id)       FROM supplier));
SELECT setval(pg_get_serial_sequence('part',                    'part_id'),           (SELECT MAX(part_id)           FROM part));
SELECT setval(pg_get_serial_sequence('employee',                'employee_id'),       (SELECT MAX(employee_id)       FROM employee));
SELECT setval(pg_get_serial_sequence('customer',                'customer_id'),       (SELECT MAX(customer_id)       FROM customer));
SELECT setval(pg_get_serial_sequence('customer_payment_method', 'payment_method_id'), (SELECT MAX(payment_method_id) FROM customer_payment_method));
SELECT setval(pg_get_serial_sequence('customer_order',          'order_id'),          (SELECT MAX(order_id)          FROM customer_order));
SELECT setval(pg_get_serial_sequence('payment',                 'payment_id'),        (SELECT MAX(payment_id)        FROM payment));
SELECT setval(pg_get_serial_sequence('delivery',                'delivery_id'),       (SELECT MAX(delivery_id)       FROM delivery));
SELECT setval(pg_get_serial_sequence('part_return',             'return_id'),         (SELECT MAX(return_id)         FROM part_return));
SELECT setval(pg_get_serial_sequence('store_order',             'store_order_id'),    (SELECT MAX(store_order_id)    FROM store_order));

-- =====================================================================
-- End of sample data.
-- 2 stores | 3 suppliers | 11 parts | 7 employees | 5 customers
-- 5 saved cards | 20 inventory rows | 6 orders | 10 order lines
-- 6 payments | 5 deliveries | 1 return | 4 store orders | 6 store order lines
-- =====================================================================