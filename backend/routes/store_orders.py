# Supplier purchase orders, status changes and receiving (A4, A5)

from datetime import date
from decimal import Decimal, InvalidOperation
from flask import Blueprint, request, jsonify, session
from psycopg.errors import ForeignKeyViolation
from db import get_db_connection
from auth_helpers import employee_required, can_access_store
from inventory_helpers import adjust_stock, ensure_inventory_row

store_orders = Blueprint("store_orders", __name__)

STATUSES = ("Open", "Submitted", "Partially Received",
            "Received", "Stopped", "Cancelled")

# Statuses an employee may request directly. Partially Received and
# Received are derived only from receiving.
MANUAL_TRANSITIONS = {
    "Open": {"Submitted", "Cancelled"},
    "Submitted": {"Stopped", "Cancelled"},
    "Partially Received": {"Stopped"},
    "Stopped": {"Submitted"},  # resume
}

RECEIVABLE = ("Submitted", "Partially Received")


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def order_header(row):
    return {
        "store_order_id": row[0], "store_id": row[1], "supplier_id": row[2],
        "supplier_name": row[3], "ordered_by_employee_id": row[4],
        "order_date": row[5].isoformat(),
        "expected_date": row[6].isoformat() if row[6] else None,
        "received_date": row[7].isoformat() if row[7] else None,
        "store_order_status": row[8],
    }


HEADER_SQL = """
    SELECT so.store_order_id, so.store_id, so.supplier_id, s.supplier_name,
           so.ordered_by_employee_id, so.order_date, so.expected_date,
           so.received_date, so.store_order_status
    FROM store_order so
    JOIN supplier s ON s.supplier_id = so.supplier_id
"""


def load_lines(cur, order_id):
    cur.execute("""
        SELECT sol.part_id, p.part_number, p.part_name,
               sol.quantity_ordered, sol.quantity_received, sol.unit_cost
        FROM store_order_line sol
        JOIN part p ON p.part_id = sol.part_id
        WHERE sol.store_order_id = %s
        ORDER BY sol.part_id
    """, (order_id,))
    return [{
        "part_id": r[0], "part_number": r[1], "part_name": r[2],
        "quantity_ordered": r[3], "quantity_received": r[4],
        "unit_cost": str(r[5]),
    } for r in cur.fetchall()]


@store_orders.post("/api/store-orders")
@employee_required(["Manager", "Admin"])
def create_store_order():
    data = request.get_json(silent=True) or {}
    store_id, supplier_id = data.get("store_id"), data.get("supplier_id")
    lines = data.get("lines")
    expected = data.get("expected_date")

    if not is_int(store_id) or not is_int(supplier_id):
        return jsonify({"error": "store_id and supplier_id are required"}), 400
    if not can_access_store(store_id):
        return jsonify({"error": "Access denied for this store"}), 403
    if not isinstance(lines, list) or not lines:
        return jsonify({"error": "An order needs at least one line"}), 400

    expected_date = None
    if expected:
        try:
            expected_date = date.fromisoformat(expected)
        except (TypeError, ValueError):
            return jsonify({"error": "expected_date must be YYYY-MM-DD"}), 400
        if expected_date < date.today():
            return jsonify({"error": "expected_date cannot be in the past"}), 400

    clean, seen = [], set()
    for line in lines:
        if not isinstance(line, dict):
            return jsonify({"error": "Invalid line"}), 400
        part_id, qty = line.get("part_id"), line.get("quantity_ordered")
        if not is_int(part_id) or not is_int(qty) or qty <= 0:
            return jsonify({"error": "Each line needs a part and a positive quantity"}), 400
        if part_id in seen:
            return jsonify({"error": "Duplicate part in order"}), 400
        seen.add(part_id)
        try:
            cost = Decimal(str(line.get("unit_cost"))).quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            return jsonify({"error": "Invalid unit cost"}), 400
        if not cost.is_finite() or cost < 0 or cost >= Decimal("100000000"):
            return jsonify({"error": "Invalid unit cost"}), 400
        clean.append((part_id, qty, cost))

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM store WHERE store_id = %s AND is_active = TRUE",
                    (store_id,))
                if cur.fetchone() is None:
                    return jsonify({"error": "Store not found"}), 400

                cur.execute("SELECT 1 FROM supplier WHERE supplier_id = %s",
                            (supplier_id,))
                if cur.fetchone() is None:
                    return jsonify({"error": "Supplier not found"}), 400

                # Policy: every part must be sold by the chosen supplier.
                cur.execute("""
                    SELECT part_id, supplier_id, is_discontinued
                    FROM part WHERE part_id = ANY(%s)
                """, ([c[0] for c in clean],))
                found = {r[0]: r for r in cur.fetchall()}
                for part_id, _, _ in clean:
                    if part_id not in found:
                        return jsonify({"error": f"Part {part_id} not found"}), 400
                    if found[part_id][1] != supplier_id:
                        return jsonify({"error": f"Part {part_id} is not supplied by this supplier"}), 400
                    if found[part_id][2]:
                        return jsonify({"error": f"Part {part_id} is discontinued"}), 400

                cur.execute("""
                    INSERT INTO store_order (store_id, supplier_id,
                                             ordered_by_employee_id,
                                             expected_date)
                    VALUES (%s, %s, %s, %s)
                    RETURNING store_order_id
                """, (store_id, supplier_id, session["employee_id"],
                      expected_date))
                order_id = cur.fetchone()[0]

                cur.executemany("""
                    INSERT INTO store_order_line (store_order_id, part_id,
                                                  quantity_ordered, unit_cost)
                    VALUES (%s, %s, %s, %s)
                """, [(order_id, p, q, c) for p, q, c in clean])

        return jsonify({"store_order_id": order_id,
                        "store_order_status": "Open"}), 201
    except ForeignKeyViolation:
        return jsonify({"error": "Invalid store, supplier or part"}), 400
    except Exception:
        return jsonify({"error": "Unable to create order"}), 500


@store_orders.get("/api/store-orders")
@employee_required()
def list_store_orders():
    store_id = request.args.get("store_id", type=int) or session.get("store_id")
    status = request.args.get("status")
    if not store_id or not can_access_store(store_id):
        return jsonify({"error": "Access denied for this store"}), 403
    if status and status not in STATUSES:
        return jsonify({"error": "Invalid status"}), 400

    sql = HEADER_SQL + " WHERE so.store_id = %s"
    params = [store_id]
    if status:
        sql += " AND so.store_order_status = %s"
        params.append(status)
    sql += " ORDER BY so.store_order_id DESC"

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to load orders"}), 503
    return jsonify([order_header(r) for r in rows])


@store_orders.get("/api/store-orders/<int:order_id>")
@employee_required()
def get_store_order(order_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(HEADER_SQL + " WHERE so.store_order_id = %s",
                            (order_id,))
                row = cur.fetchone()
                if row is None or not can_access_store(row[1]):
                    return jsonify({"error": "Order not found"}), 404
                lines = load_lines(cur, order_id)
    except Exception:
        return jsonify({"error": "Unable to load order"}), 503
    return jsonify({**order_header(row), "lines": lines})


@store_orders.patch("/api/store-orders/<int:order_id>/status")
@employee_required(["Manager", "Admin"])
def change_status(order_id):
    data = request.get_json(silent=True) or {}
    target = data.get("status")
    if target not in STATUSES:
        return jsonify({"error": "Invalid status"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT store_id, store_order_status
                    FROM store_order WHERE store_order_id = %s FOR UPDATE
                """, (order_id,))
                row = cur.fetchone()
                if row is None or not can_access_store(row[0]):
                    return jsonify({"error": "Order not found"}), 404
                current = row[1]

                if target not in MANUAL_TRANSITIONS.get(current, set()):
                    return jsonify({"error": f"Cannot change order from {current} to {target}"}), 409

                if target == "Cancelled":
                    cur.execute("""
                        SELECT 1 FROM store_order_line
                        WHERE store_order_id = %s AND quantity_received > 0
                    """, (order_id,))
                    if cur.fetchone():
                        return jsonify({"error": "Cannot cancel an order that has received stock"}), 409

                # Resuming a partly received order goes back to Partially Received.
                if current == "Stopped" and target == "Submitted":
                    cur.execute("""
                        SELECT 1 FROM store_order_line
                        WHERE store_order_id = %s AND quantity_received > 0
                    """, (order_id,))
                    if cur.fetchone():
                        target = "Partially Received"

                cur.execute("""
                    UPDATE store_order SET store_order_status = %s
                    WHERE store_order_id = %s
                """, (target, order_id))
        return jsonify({"store_order_id": order_id, "store_order_status": target})
    except Exception:
        return jsonify({"error": "Unable to change status"}), 500


@store_orders.post("/api/store-orders/<int:order_id>/receive")
@employee_required()
def receive_stock(order_id):
    data = request.get_json(silent=True) or {}
    lines = data.get("lines")
    if not isinstance(lines, list) or not lines:
        return jsonify({"error": "Provide at least one line to receive"}), 400

    wanted = {}
    for line in lines:
        if not isinstance(line, dict):
            return jsonify({"error": "Invalid line"}), 400
        part_id = line.get("part_id")
        now = line.get("quantity_received_now")
        before = line.get("expected_received_so_far")
        if not is_int(part_id) or not is_int(now) or now <= 0 or not is_int(before) or before < 0:
            return jsonify({"error": "Each line needs part_id, a positive quantity_received_now and expected_received_so_far"}), 400
        if part_id in wanted:
            return jsonify({"error": "Duplicate part in receipt"}), 400
        wanted[part_id] = (now, before)

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT store_id, store_order_status
                    FROM store_order WHERE store_order_id = %s FOR UPDATE
                """, (order_id,))
                row = cur.fetchone()
                if row is None or not can_access_store(row[0]):
                    return jsonify({"error": "Order not found"}), 404
                store_id, status = row

                if status not in RECEIVABLE:
                    return jsonify({"error": f"Cannot receive stock on a {status} order"}), 409

                cur.execute("""
                    SELECT part_id, quantity_ordered, quantity_received
                    FROM store_order_line
                    WHERE store_order_id = %s ORDER BY part_id FOR UPDATE
                """, (order_id,))
                current = {r[0]: r for r in cur.fetchall()}

                # Validate every line before changing anything.
                for part_id, (now, before) in wanted.items():
                    if part_id not in current:
                        return jsonify({"error": f"Part {part_id} is not on this order"}), 400
                    _, ordered, received = current[part_id]
                    if received != before:
                        return jsonify({"error": f"Part {part_id} was already updated; reload the order"}), 409
                    if received + now > ordered:
                        return jsonify({"error": f"Part {part_id} would exceed the quantity ordered"}), 409

                for part_id in sorted(wanted):
                    now = wanted[part_id][0]
                    cur.execute("""
                        UPDATE store_order_line
                        SET quantity_received = quantity_received + %s
                        WHERE store_order_id = %s AND part_id = %s
                    """, (now, order_id, part_id))
                    ensure_inventory_row(conn, store_id, part_id)
                    adjust_stock(conn, store_id, part_id, now)

                cur.execute("""
                    SELECT bool_and(quantity_received = quantity_ordered)
                    FROM store_order_line WHERE store_order_id = %s
                """, (order_id,))
                complete = cur.fetchone()[0]
                new_status = "Received" if complete else "Partially Received"
                cur.execute("""
                    UPDATE store_order
                    SET store_order_status = %s,
                        received_date = CASE WHEN %s THEN CURRENT_DATE
                                             ELSE received_date END
                    WHERE store_order_id = %s
                """, (new_status, complete, order_id))
                lines_out = load_lines(cur, order_id)

        return jsonify({"store_order_id": order_id,
                        "store_order_status": new_status,
                        "lines": lines_out})
    except Exception:
        return jsonify({"error": "Unable to receive stock"}), 500
