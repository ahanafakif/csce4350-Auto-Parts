# Part catalog: public search/detail (A1) and staff maintenance (A2)

from decimal import Decimal, InvalidOperation
from flask import Blueprint, request, jsonify, session
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from db import get_db_connection
from auth_helpers import employee_required

parts = Blueprint("parts", __name__)

CONDITIONS = ("New", "Rebuilt")
PART_COLUMNS = ("part_id", "part_number", "part_name", "description",
                "category", "manufacturer", "condition", "list_price",
                "supplier_id", "is_discontinued")


def is_employee():
    return session.get("account_type") == "employee"


def part_to_dict(row):
    data = dict(zip(PART_COLUMNS, row))
    data["list_price"] = str(data["list_price"])
    return data


def parse_price(value):
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not price.is_finite() or price <= 0 or price >= Decimal("100000000"):
        return None
    return price.quantize(Decimal("0.01"))


@parts.get("/api/parts")
def search_parts():
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    condition = (request.args.get("condition") or "").strip()
    store_id = request.args.get("store_id", type=int)
    include_disc = is_employee() and request.args.get("include_discontinued") == "1"

    if condition and condition not in CONDITIONS:
        return jsonify({"error": "Invalid condition"}), 400

    where, params = [], []
    if not include_disc:
        where.append("p.is_discontinued = FALSE")
    if q:
        where.append("(p.part_name ILIKE %s OR p.part_number ILIKE %s)")
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params += [like, like]
    if category:
        where.append("p.category ILIKE %s")
        params.append(category)
    if condition:
        where.append("p.condition = %s")
        params.append(condition)

    # Stock is shown only for the requested store. A NULL quantity means
    # "not stocked here", which is different from zero.
    join_params = []
    if store_id:
        stock_cols = ", i.quantity_on_hand"
        stock_join = ("LEFT JOIN inventory i ON i.part_id = p.part_id "
                      "AND i.store_id = %s")
        join_params.append(store_id)
    else:
        stock_cols = ", NULL::integer"
        stock_join = ""

    sql = f"""
        SELECT p.part_id, p.part_number, p.part_name, p.description,
               p.category, p.manufacturer, p.condition, p.list_price,
               p.supplier_id, p.is_discontinued {stock_cols}
        FROM part p
        {stock_join}
        {"WHERE " + " AND ".join(where) if where else ""}
        ORDER BY (lower(p.part_number) = lower(%s)) DESC,
                 p.part_name, p.part_id
        LIMIT 200
    """

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, join_params + params + [q])
                rows = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to search parts"}), 503

    result = []
    for row in rows:
        item = part_to_dict(row[:10])
        if store_id:
            item["store_id"] = store_id
            item["quantity_on_hand"] = row[10]
            item["stocked"] = row[10] is not None
        result.append(item)
    return jsonify(result)


@parts.get("/api/parts/<int:part_id>")
def get_part(part_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT p.part_id, p.part_number, p.part_name, p.description,
                           p.category, p.manufacturer, p.condition, p.list_price,
                           p.supplier_id, p.is_discontinued, s.supplier_name
                    FROM part p
                    LEFT JOIN supplier s ON s.supplier_id = p.supplier_id
                    WHERE p.part_id = %s
                """, (part_id,))
                row = cur.fetchone()

                if row is None or (row[9] and not is_employee()):
                    return jsonify({"error": "Part not found"}), 404

                # Every active store; quantity is null when not stocked.
                cur.execute("""
                    SELECT st.store_id, st.store_name, st.city,
                           i.quantity_on_hand, i.shelf_location
                    FROM store st
                    LEFT JOIN inventory i
                      ON i.store_id = st.store_id AND i.part_id = %s
                    WHERE st.is_active = TRUE
                    ORDER BY st.store_name
                """, (part_id,))
                stock = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to load part"}), 503

    data = part_to_dict(row[:10])
    data["supplier_name"] = row[10]
    data["stock"] = [{
        "store_id": s[0], "store_name": s[1], "city": s[2],
        "quantity_on_hand": s[3], "stocked": s[3] is not None,
        "shelf_location": s[4] if is_employee() else None,
    } for s in stock]
    return jsonify(data)


def validate_part(data, partial):
    """Return (clean_fields, error). partial=True allows missing keys."""
    clean = {}
    text_fields = {"part_number": 30, "part_name": 100, "category": 50}
    for field, limit in text_fields.items():
        if field in data or not partial:
            value = data.get(field)
            if not isinstance(value, str) or not value.strip():
                return None, f"{field} is required"
            if len(value.strip()) > limit:
                return None, f"{field} is too long"
            clean[field] = value.strip()

    for field, limit in (("manufacturer", 80), ("description", 5000)):
        if field in data:
            value = data[field]
            if value is not None and not isinstance(value, str):
                return None, f"{field} must be text"
            value = (value or "").strip() or None
            if value and len(value) > limit:
                return None, f"{field} is too long"
            clean[field] = value

    if "condition" in data or not partial:
        if data.get("condition") not in CONDITIONS:
            return None, "Condition must be New or Rebuilt"
        clean["condition"] = data["condition"]

    if "list_price" in data or not partial:
        price = parse_price(data.get("list_price"))
        if price is None:
            return None, "Price must be a positive amount"
        clean["list_price"] = price

    if "supplier_id" in data or not partial:
        supplier_id = data.get("supplier_id")
        if not isinstance(supplier_id, int) or isinstance(supplier_id, bool):
            return None, "A supplier is required"
        clean["supplier_id"] = supplier_id

    if "is_discontinued" in data:
        if not isinstance(data["is_discontinued"], bool):
            return None, "is_discontinued must be true or false"
        clean["is_discontinued"] = data["is_discontinued"]

    return clean, None


@parts.post("/api/parts")
@employee_required(["Manager", "Admin"])
def create_part():
    data = request.get_json(silent=True) or {}
    clean, error = validate_part(data, partial=False)
    if error:
        return jsonify({"error": error}), 400

    cols = list(clean)
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"INSERT INTO part ({', '.join(cols)}) "
                    f"VALUES ({', '.join(['%s'] * len(cols))}) "
                    "RETURNING part_id",
                    [clean[c] for c in cols],
                )
                part_id = cur.fetchone()[0]
        return jsonify({"part_id": part_id}), 201
    except UniqueViolation:
        return jsonify({"error": "Part number already exists"}), 409
    except ForeignKeyViolation:
        return jsonify({"error": "Supplier does not exist"}), 400
    except Exception:
        return jsonify({"error": "Unable to create part"}), 500


@parts.patch("/api/parts/<int:part_id>")
@employee_required(["Manager", "Admin"])
def update_part(part_id):
    data = request.get_json(silent=True) or {}
    clean, error = validate_part(data, partial=True)
    if error:
        return jsonify({"error": error}), 400
    if not clean:
        return jsonify({"error": "No changes supplied"}), 400

    sets = ", ".join(f"{c} = %s" for c in clean)
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE part SET {sets} WHERE part_id = %s "
                    "RETURNING part_id",
                    [*clean.values(), part_id],
                )
                if cur.fetchone() is None:
                    return jsonify({"error": "Part not found"}), 404
        return jsonify({"message": "Part updated"})
    except UniqueViolation:
        return jsonify({"error": "Part number already exists"}), 409
    except ForeignKeyViolation:
        return jsonify({"error": "Supplier does not exist"}), 400
    except Exception:
        return jsonify({"error": "Unable to update part"}), 500
