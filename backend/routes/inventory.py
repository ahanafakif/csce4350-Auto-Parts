# Store inventory dashboard, edits and low-stock report (A3, A5)

from datetime import date
from flask import Blueprint, request, jsonify, session
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from db import get_db_connection
from auth_helpers import employee_required, can_access_store
from inventory_helpers import adjust_stock, NoInventoryRecord, InsufficientStock

inventory = Blueprint("inventory", __name__)


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def resolve_store():
    """Store from ?store_id=, defaulting to the employee's own store."""
    store_id = request.args.get("store_id", type=int) or session.get("store_id")
    if not store_id or not can_access_store(store_id):
        return None
    return store_id


@inventory.get("/api/inventory")
@employee_required()
def list_inventory():
    store_id = resolve_store()
    if store_id is None:
        return jsonify({"error": "Access denied for this store"}), 403

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT i.store_id, i.part_id, p.part_number, p.part_name,
                           p.is_discontinued, i.quantity_on_hand,
                           i.reorder_level, i.shelf_location,
                           i.last_counted_date
                    FROM inventory i
                    JOIN part p ON p.part_id = i.part_id
                    WHERE i.store_id = %s
                    ORDER BY p.part_name, p.part_id
                """, (store_id,))
                rows = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to load inventory"}), 503

    keys = ["store_id", "part_id", "part_number", "part_name",
            "is_discontinued", "quantity_on_hand", "reorder_level",
            "shelf_location", "last_counted_date"]
    out = []
    for row in rows:
        item = dict(zip(keys, row))
        if item["last_counted_date"]:
            item["last_counted_date"] = item["last_counted_date"].isoformat()
        out.append(item)
    return jsonify(out)


# Create the first inventory record for a part at a store.
@inventory.post("/api/inventory")
@employee_required(["Manager", "Admin"])
def create_inventory_record():
    data = request.get_json(silent=True) or {}
    store_id, part_id = data.get("store_id"), data.get("part_id")
    quantity = data.get("quantity_on_hand", 0)
    reorder = data.get("reorder_level", 5)
    shelf = data.get("shelf_location")

    if not is_int(store_id) or not is_int(part_id):
        return jsonify({"error": "store_id and part_id are required"}), 400
    if not can_access_store(store_id):
        return jsonify({"error": "Access denied for this store"}), 403
    if not is_int(quantity) or quantity < 0 or not is_int(reorder) or reorder < 0:
        return jsonify({"error": "Quantities must be whole numbers >= 0"}), 400
    if shelf is not None and (not isinstance(shelf, str) or len(shelf) > 20):
        return jsonify({"error": "Invalid shelf location"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO inventory (store_id, part_id, quantity_on_hand,
                                           reorder_level, shelf_location,
                                           last_counted_date)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (store_id, part_id, quantity, reorder,
                      (shelf or "").strip() or None, date.today()))
        return jsonify({"message": "Inventory record created"}), 201
    except UniqueViolation:
        return jsonify({"error": "Part is already stocked at this store"}), 409
    except ForeignKeyViolation:
        return jsonify({"error": "Store or part does not exist"}), 400
    except Exception:
        return jsonify({"error": "Unable to create inventory record"}), 500


# Controlled relative adjustment: safe under concurrent updates.
@inventory.post("/api/inventory/adjustments")
@employee_required()
def adjust_inventory():
    data = request.get_json(silent=True) or {}
    store_id, part_id, delta = (data.get("store_id"), data.get("part_id"),
                                data.get("delta"))

    if not is_int(store_id) or not is_int(part_id) or not is_int(delta):
        return jsonify({"error": "store_id, part_id and integer delta are required"}), 400
    if delta == 0:
        return jsonify({"error": "Adjustment cannot be zero"}), 400
    if not can_access_store(store_id):
        return jsonify({"error": "Access denied for this store"}), 403

    try:
        with get_db_connection() as conn:
            quantity = adjust_stock(conn, store_id, part_id, delta)
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE inventory SET last_counted_date = CURRENT_DATE
                    WHERE store_id = %s AND part_id = %s
                """, (store_id, part_id))
        return jsonify({"store_id": store_id, "part_id": part_id,
                        "quantity_on_hand": quantity})
    except NoInventoryRecord:
        return jsonify({"error": "Part is not stocked at this store"}), 404
    except InsufficientStock:
        return jsonify({"error": "Stock cannot go below zero"}), 409
    except Exception:
        return jsonify({"error": "Unable to adjust stock"}), 500


# Edit reorder level / shelf location (not quantity).
@inventory.patch("/api/inventory/<int:store_id>/<int:part_id>")
@employee_required(["Manager", "Admin"])
def update_inventory_details(store_id, part_id):
    if not can_access_store(store_id):
        return jsonify({"error": "Access denied for this store"}), 403

    data = request.get_json(silent=True) or {}
    sets, params = [], []

    if "reorder_level" in data:
        if not is_int(data["reorder_level"]) or data["reorder_level"] < 0:
            return jsonify({"error": "Reorder level must be a whole number >= 0"}), 400
        sets.append("reorder_level = %s")
        params.append(data["reorder_level"])

    if "shelf_location" in data:
        shelf = data["shelf_location"]
        if shelf is not None and (not isinstance(shelf, str) or len(shelf) > 20):
            return jsonify({"error": "Invalid shelf location"}), 400
        sets.append("shelf_location = %s")
        params.append((shelf or "").strip() or None)

    if not sets:
        return jsonify({"error": "No changes supplied"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE inventory SET {', '.join(sets)} "
                    "WHERE store_id = %s AND part_id = %s RETURNING part_id",
                    [*params, store_id, part_id],
                )
                if cur.fetchone() is None:
                    return jsonify({"error": "Inventory record not found"}), 404
        return jsonify({"message": "Inventory updated"})
    except Exception:
        return jsonify({"error": "Unable to update inventory"}), 500


@inventory.get("/api/reports/low-stock")
@employee_required()
def low_stock_report():
    store_id = resolve_store()
    if store_id is None:
        return jsonify({"error": "Access denied for this store"}), 403

    # on_order = units still expected on live purchase orders
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT i.part_id, p.part_number, p.part_name,
                           i.quantity_on_hand, i.reorder_level,
                           p.supplier_id, s.supplier_name,
                           COALESCE((
                               SELECT SUM(sol.quantity_ordered - sol.quantity_received)
                               FROM store_order_line sol
                               JOIN store_order so
                                 ON so.store_order_id = sol.store_order_id
                               WHERE so.store_id = i.store_id
                                 AND sol.part_id = i.part_id
                                 AND so.store_order_status IN
                                     ('Open', 'Submitted', 'Partially Received')
                           ), 0) AS on_order
                    FROM inventory i
                    JOIN part p ON p.part_id = i.part_id
                    LEFT JOIN supplier s ON s.supplier_id = p.supplier_id
                    WHERE i.store_id = %s
                      AND i.quantity_on_hand <= i.reorder_level
                      AND p.is_discontinued = FALSE
                    ORDER BY (i.quantity_on_hand - i.reorder_level), p.part_name
                """, (store_id,))
                rows = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to build report"}), 503

    keys = ["part_id", "part_number", "part_name", "quantity_on_hand",
            "reorder_level", "supplier_id", "supplier_name", "on_order"]
    return jsonify({
        "store_id": store_id,
        "items": [{**dict(zip(keys, r)), "on_order": int(r[7])} for r in rows],
    })
