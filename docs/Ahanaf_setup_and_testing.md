# Checkout, orders, returns, and reports: setup and testing

## Implemented features

- Catalog-to-cart integration with one store per cart.
- Database-backed checkout and simulated payment approval/decline.
- Transactional inventory deduction and duplicate-checkout protection.
- Customer order history and original purchase details.
- Employee order listing, cancellation, and delivery management.
- Return requests, approval/rejection, simulated refunds, and optional restocking.
- Order reports with store, date, and status filters.
- Integration changes: CSRF protection, employee store permissions, and frontend lint fixes.

No real payment or banking transaction is performed.

## Database setup

PostgreSQL must be running.

For a new, empty development database named `autoparts`, run these files in order using pgAdmin’s Query Tool:

1. `database/schema.sql`
2. `database/sample_data.sql`
3. `database/migrations/001_checkout_requests.sql`
4. `database/migrations/002_fix_sample_order_4_status.sql` (no-op on fresh data; included for consistency)

The schema and sample-data scripts reset data. Do not rerun them on a working database containing accounts or orders you want to keep.

For an existing database that already has the base tables and data, apply the checkout migration only if it has not been applied. It creates the table used to prevent duplicate checkout requests.

Also apply `database/migrations/002_fix_sample_order_4_status.sql` to existing databases. It changes sample order #4 from Returned/Refunded to Delivered/Captured, since only 1 of its 2 rotors ($89.50) was refunded. It is safe to re-run and does not reset data.

## Backend configuration

From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If the virtual environment already exists, activate it and install the requirements without recreating it.

Create a local `backend/.env` with:

```dotenv
DB_HOST=localhost
DB_NAME=autoparts
DB_USER=postgres
DB_PASSWORD=your_local_postgresql_password
SECRET_KEY=your_random_local_secret
```

Generate a random secret with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Use the generated value locally. Do not commit `.env`, passwords, or actual secret values.

Start Flask from the backend folder:

```bash
python -m flask --app app run --debug --port 5001
```

The development server must remain running.

## Frontend startup

In a second terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open the address printed by Vite, normally `http://localhost:5173`.

Vite forwards `/api` requests to Flask. Use the frontend address for browser testing so login cookies and API requests use the same origin.

## Accounts

Create a customer account through Register, then add a fictional saved payment method.

The original seed data contains placeholder password hashes. Do not assume sample usernames have working login passwords. Use an employee account already configured locally, or coordinate initial employee-account setup with Caden.

After an Admin account works, authorized employee accounts can be created through Employee Management.

Use fictional card details only. No real card number or CVV is needed.

## CSRF integration

Frontend API writes use `frontend/src/api/csrfFetch.js`, directly or through `frontend/src/api/client.js`.

The helper obtains a session token from `GET /api/csrf-token` and sends it as `X-CSRF-Token` on writes. Login and logout invalidate the old session token. New frontend write requests must use the helper.

## Automated checks

From the backend folder with the virtual environment activated:

```bash
TEST_DB_NAME=autoparts_orders_test python -m pytest tests -v
```

This recreates the disposable `autoparts_orders_test` database and loads test data. Never choose a database containing data you need to keep.

PostgreSQL must be reachable, and the configured database role must be able to create and drop the test database. Skipped tests do not count as passed tests.

From the frontend folder:

```bash
npm run lint
npm run build
```

Record the actual results for the commit being handed off; test counts may change as new tests are added.

## Manual verification

Use separate orders for cancellation, delivery, and return scenarios.

1. Log in as a customer.
2. Select a store in Catalog, add a part, and confirm it appears in Cart / Checkout.
3. Try switching stores with a nonempty cart. Verify cancelling preserves it and confirming replaces it.
4. Submit an approved simulated checkout. Confirm the order appears in My Orders and stock decreases.
5. Submit a declined checkout. Confirm no new completed order or stock deduction remains.
6. Log in as an employee with access to the order’s store.
7. Cancel a new Paid order. Confirm stock is restored once and its simulated payment is Refunded.
8. Deliver a different order: Ship uses Pending → In Transit → Delivered; Store Pickup can go directly to Delivered.
9. Request, approve, and refund a return for a delivered order.
10. Confirm a restockable refund restores only the returned quantity. A non-restock refund does not change inventory.
11. Confirm partial returns remain Delivered with separate refund records; fully returned orders become Returned with Refunded payments.
12. Generate Order Reports and check store, date, and status filters.
13. Verify a Manager cannot manage another store’s employees or orders.
14. Verify logout, login, and subsequent updates work with CSRF protection.

## Report interpretation

Date filters use order creation dates, with an inclusive end date. Refunds include those recorded so far for the selected orders, even when refunded later.

Original order totals include unpaid and cancelled orders. Gross payments include Captured and Refunded payment amounts. Net payments subtract simulated refunds. Fully refunded payments are counted once.

## Team handoff items

- Arish: reconcile sample order #4. Its original payment indicates a full $179.00 refund, but its return record shows only one rotor refunded for $89.50.
- Caden: review employee store-permission and authentication-related integration changes; confirm a reproducible initial employee-account setup.
- Team: review shared-file changes before merging and complete the final report/demo together.

Until the sample inconsistency is corrected, the order report follows the payment’s fully Refunded status for order #4.
