# API contract — catalog, inventory, supplier orders (Arish)

All JSON. Errors: `{"error": "..."}` with 400/401/403/404/409/500/503.
Employee routes use `employee_required`; Clerk / Manager / Admin as noted.
Store scope: Admin may use any store; everyone else only their own `store_id`.

## Catalog
| Route | Who | Notes |
|---|---|---|
| `GET /api/parts?q=&category=&condition=&store_id=` | public | Exact part-number match sorts first. With `store_id`, rows include `quantity_on_hand` (null = **not stocked**, 0 = out of stock) and `stocked`. Discontinued hidden unless employee passes `include_discontinued=1`. |
| `GET /api/parts/:id` | public | Includes per-store `stock`. 404 for discontinued parts if not an employee. |
| `POST /api/parts`, `PATCH /api/parts/:id` | Manager, Admin | 409 duplicate part number. Parts are discontinued (`is_discontinued`), never deleted. |
| `GET /api/suppliers` | employee | |

`GET /api/stores` is served by `routes/customers.py`.

## Inventory
| Route | Who |
|---|---|
| `GET /api/inventory?store_id=` | employee (own store; Admin any) |
| `POST /api/inventory` `{store_id, part_id, quantity_on_hand, reorder_level, shelf_location}` — first record for a pair, 409 if it exists | Manager, Admin |
| `POST /api/inventory/adjustments` `{store_id, part_id, delta}` — relative change, 409 if it would go below 0, 404 if not stocked | employee |
| `PATCH /api/inventory/:store_id/:part_id` `{reorder_level, shelf_location}` | Manager, Admin |
| `GET /api/reports/low-stock?store_id=` — `quantity_on_hand <= reorder_level`, excludes discontinued, includes `on_order` | employee |

## Supplier purchase orders
Statuses: Open → Submitted → Partially Received → Received; Stopped; Cancelled.
- Manual changes (`PATCH /api/store-orders/:id/status`, Manager/Admin): Open→Submitted|Cancelled, Submitted→Stopped|Cancelled, Partially Received→Stopped, Stopped→Submitted (resumes to Partially Received if stock already arrived). Cancel is refused once anything was received. Received / Partially Received are only set by receiving.
- `POST /api/store-orders` `{store_id, supplier_id, expected_date?, lines:[{part_id, quantity_ordered, unit_cost}]}` — Manager/Admin. Every part must belong to the chosen supplier; no duplicate parts.
- `GET /api/store-orders?store_id=&status=`, `GET /api/store-orders/:id` — employee.
- `POST /api/store-orders/:id/receive` `{lines:[{part_id, quantity_received_now, expected_received_so_far}]}` — employee. Incremental. A stale `expected_received_so_far` returns 409 and changes nothing, so a retry cannot add stock twice. Only Submitted / Partially Received orders can be received. All lines are validated first; one bad line rolls everything back.

## Shared stock helper (for checkout, cancel, returns)
`backend/inventory_helpers.py`:
- `adjust_stock(conn, store_id, part_id, delta) -> new_qty` raises `NoInventoryRecord` / `InsufficientStock`.
- `adjust_stock_many(conn, store_id, [(part_id, delta), ...])` locks rows in ascending `part_id` order. Use it for multi-line changes.
- The caller owns the transaction; the helper never commits.

## Running the tests
`cd backend && DB_PASSWORD=... python -m pytest tests` — builds `autoparts_test` from `database/schema.sql` + `sample_data.sql`. It refuses to run against `autoparts`. Tests skip if PostgreSQL is unreachable.
