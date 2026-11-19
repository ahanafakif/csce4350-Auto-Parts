# API contract — catalog, inventory, supplier orders (Arish)

All JSON. Errors: `{"error": "..."}` with 400/401/403/404/409/500/503.
Employee routes use `employee_required`; Clerk / Manager / Admin as noted.
Store scope: Admin may use any store; everyone else only their own `store_id`.

## Catalog

| Route                                              | Who            | Notes                                                                                                                                                                                                                |
| -------------------------------------------------- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /api/parts?q=&category=&condition=&store_id=` | public         | Exact part-number match sorts first. With `store_id`, rows include `quantity_on_hand` (null = **not stocked**, 0 = out of stock) and `stocked`. Discontinued hidden unless employee passes `include_discontinued=1`. |
| `GET /api/parts/:id`                               | public         | Includes per-store `stock`. 404 for discontinued parts if not an employee.                                                                                                                                           |
| `POST /api/parts`, `PATCH /api/parts/:id`          | Manager, Admin | 409 duplicate part number. Parts are discontinued (`is_discontinued`), never deleted.                                                                                                                                |
| `GET /api/suppliers`                               | employee       |                                                                                                                                                                                                                      |

`GET /api/stores` is served by `routes/customers.py`.

## Inventory

| Route                                                                                                                                    | Who                             |
| ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------- |
| `GET /api/inventory?store_id=`                                                                                                           | employee (own store; Admin any) |
| `POST /api/inventory` `{store_id, part_id, quantity_on_hand, reorder_level, shelf_location}` — first record for a pair, 409 if it exists | Manager, Admin                  |
| `POST /api/inventory/adjustments` `{store_id, part_id, delta}` — relative change, 409 if it would go below 0, 404 if not stocked         | employee                        |
| `PATCH /api/inventory/:store_id/:part_id` `{reorder_level, shelf_location}`                                                              | Manager, Admin                  |
| `GET /api/reports/low-stock?store_id=` — `quantity_on_hand <= reorder_level`, excludes discontinued, includes `on_order`                 | employee                        |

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

## Customer orders, delivery, returns, and reporting — Ahanaf Akif Islam

### Authentication and CSRF

Customer routes require a logged-in customer. Employee routes below allow active Clerks, Managers, and Admins. Clerks and Managers are restricted to their assigned store; Admins can access all stores.

Before a POST, PUT, PATCH, or DELETE request:

1. Call `GET /api/csrf-token` using the same browser session.
2. Read the `csrf_token` from the response.
3. Send it in the `X-CSRF-Token` header.

Missing or incorrect tokens return HTTP 403 with `code: "csrf_failed"`. Login and logout clear the session, invalidating its old token. The frontend helper in `frontend/src/api/csrfFetch.js` obtains the current token before writes.

Send JSON request bodies with `Content-Type: application/json`. Use fictional payment details only; payments and refunds are simulated.

### Cart and checkout

The cart uses the localStorage key `autoparts-store-cart-v2`:

```json
{
  "storeId": 1,
  "lines": [{ "part_id": 1, "quantity": 2 }]
}
```

A cart belongs to one store. Changing stores with existing items requires confirmation. Browser prices are for display only; checkout reads current database prices and checks stock again.

| Endpoint                             | Access   | Purpose                                                                                |
| ------------------------------------ | -------- | -------------------------------------------------------------------------------------- |
| `GET /api/checkout/parts?store_id=1` | Public   | Checkout parts and stock for an active store.                                          |
| `POST /api/orders`                   | Customer | Create an order, capture a simulated payment, and deduct stock atomically.             |
| `GET /api/orders/mine`               | Customer | List the current customer’s orders.                                                    |
| `GET /api/orders/:id`                | Customer | Read an owned order, purchased items, shipping address, payment, and delivery details. |

Checkout part responses use `priceCents`, `stock`, and `stocked`. A null stock quantity means the part is not stocked at that store; zero means out of stock.

Example order request:

```json
{
  "request_id": "051f45ae-8968-4447-96c3-8cb7f587a628",
  "store_id": 1,
  "payment_method_id": 1,
  "payment": "success",
  "shipping": {
    "name": "Demo Customer",
    "street": "123 Test Street",
    "city": "Denton",
    "state": "TX",
    "postal": "76201"
  },
  "items": [{ "part_id": 1, "quantity": 2 }]
}
```

Use a new UUID for a new checkout attempt. Retry an uncertain attempt with the same UUID and unchanged payload. The example UUID is illustrative.

- Initial success returns HTTP 201 with order/payment IDs, order total, `Paid` order status, `Captured` payment status, and `simulated: true`.
- Repeating a completed request with the same customer, UUID, and payload returns its saved response with HTTP 200.
- Reusing its UUID with changed content returns HTTP 409.
- `"payment": "decline"` simulates rejection and rolls back the transaction.
- Orders accept 1–100 distinct part lines, with integer quantities from 1–999.
- Saved payment methods must belong to the customer and must not be expired.
- Order, lines, payment, stock changes, and checkout-request record commit or roll back together.
- History displays original purchase prices, not current catalog prices.
- The recipient name is validated but is not stored separately by the current schema.

`POST /api/demo/checkout-preview` remains a validation-only endpoint. It does not create an order and is not the final checkout endpoint.

### Employee order management

| Endpoint                                       | Purpose                                                |
| ---------------------------------------------- | ------------------------------------------------------ |
| `GET /api/admin/orders?store_id=1&status=Paid` | List accessible customer orders; filters are optional. |
| `POST /api/admin/orders/:id/cancel`            | Cancel an eligible order. Send `{}` as the JSON body.  |

Valid order statuses are `Placed`, `Paid`, `Shipped`, `Delivered`, `Cancelled`, and `Returned`.

Cancellation requires a Paid order with a matching Captured payment, no conflicting delivery activity, and no return records. It restores stock, marks the payment Refunded, and marks the order Cancelled in one transaction. Repeated cancellation does not restore stock twice.

### Delivery

| Endpoint                             | Purpose                                                                   |
| ------------------------------------ | ------------------------------------------------------------------------- |
| `GET /api/admin/orders/:id/delivery` | Read order status and delivery information; `delivery` is null if absent. |
| `PUT /api/admin/orders/:id/delivery` | Create or update the order’s single delivery record.                      |

Example update:

```json
{
  "delivery_method": "Ship",
  "delivery_status": "In Transit",
  "promised_date": "2026-11-20",
  "delivery_date": null,
  "carrier": "Demo Shipping",
  "tracking_number": "DEMO-ORDER-5-001"
}
```

- Methods: `Ship` or `Store Pickup`.
- Shipping progresses from Pending to In Transit to Delivered.
- Store Pickup can progress directly from Pending to Delivered.
- Status cannot move backward; method cannot change after fulfillment begins.
- Delivered requires an actual delivery date that is neither before the order date nor in the future.
- Promised dates cannot precede the order date.
- Delivery statuses map to order statuses: Pending → Paid, In Transit → Shipped, Delivered → Delivered.
- Delivery updates do not change stock.
- Customers read delivery details through their own order-detail endpoint.

### Returns and simulated refunds

| Endpoint                                             | Purpose                                                            |
| ---------------------------------------------------- | ------------------------------------------------------------------ |
| `GET /api/admin/orders/:id/return-items`             | Purchased items, eligibility, and remaining returnable quantities. |
| `GET /api/admin/returns?order_id=5&status=Requested` | Accessible return records; both filters are optional.              |
| `POST /api/admin/orders/:id/returns`                 | Create a return request.                                           |
| `PATCH /api/admin/returns/:id/status`                | Approve, reject, or refund a return.                               |

Example return request:

```json
{
  "part_id": 4,
  "quantity_returned": 1,
  "expected_committed_quantity": 0,
  "reason": "Customer returned unused filter",
  "restock": true
}
```

Read `expected_committed_quantity` from the latest item lookup’s `committed_return_quantity`. Requested, Approved, and Refunded quantities count against purchased quantity. Rejected requests release their reserved quantity.

A stale committed quantity returns HTTP 409. This is a stale-data guard, not a permanent request UUID: after an uncertain result, reload and review existing requests before submitting again.

Example status update:

```json
{ "return_status": "Approved" }
```

Allowed transitions:

- Requested → Approved or Rejected.
- Approved → Refunded or Rejected.
- Rejected and Refunded are final.
- Repeating the current status changes nothing.

New requests require a Delivered order with a matching Captured payment. Creation and approval do not change stock. At Refunded, inventory is restored once if `restock` is true.

Refund amounts use original discounted line totals. Cumulative rounding ensures that refunding all units returns exactly the line total.

For partial returns, the order remains Delivered and payment remains Captured; refund amounts are recorded in `part_return`. When all purchased quantities are refunded, the order becomes Returned and payment becomes Refunded. Original payment amounts are preserved.

### Order report

`GET /api/reports/orders?store_id=2&status=Delivered&start=2026-10-01&end=2026-10-31`

All filters are optional. Dates use `YYYY-MM-DD`; the end date includes the entire day. Non-Admin employees are always restricted to their store.

The response contains applied `filters`, a `summary`, matching `orders`, and calculation notes.

Summary fields:

- `order_count`: number of matching orders.
- `order_total`: original order totals, including unpaid and cancelled orders.
- `gross_payments`: original Captured or Refunded payment amounts.
- `refunds`: recorded partial-return refunds, or the full amount of a Refunded payment.
- `net_payments`: gross payments minus refunds.
- `status_counts`: matching order counts by status.

Date filters select by order creation date. Refunds include all refunds recorded so far for those orders, including refunds made later. This is an order-based report, not a daily cash-flow report.

Fully refunded payments are counted once, without adding their return records again. Return aggregation avoids duplicating an order with multiple items or returns.

### Setup and validation for these features

Apply `database/migrations/001_checkout_requests.sql` after the base schema. It creates the checkout-request table used for duplicate-request protection. Existing databases need this migration without rerunning destructive schema or seed scripts.

From the backend folder with the virtual environment activated:

```bash
TEST_DB_NAME=autoparts_orders_test python -m pytest tests -v
```

The fixture recreates this disposable test database and loads schema, migrations, and sample data. Never use a database containing data you need to keep. Skipped tests are not passing tests.

From the frontend folder:

```bash
npm run lint
npm run build
```

### Known sample-data issue for team review

The original sample order #4 is marked Returned with a fully Refunded payment of $179.00, but its return record contains only one rotor and an $89.50 refund. Arish should reconcile these records before the final demo. Until corrected, the report treats the Refunded payment as a full $179.00 refund.
