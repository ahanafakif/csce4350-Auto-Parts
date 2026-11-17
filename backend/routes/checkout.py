import re

from datetime import date
from flask import Blueprint, jsonify, request, session

from db import get_db_connection
checkout = Blueprint("checkout", __name__)


@checkout.post("/api/demo/checkout-preview")
def preview_checkout():
    if (
        session.get("account_type") != "customer"
        or not session.get("customer_id")
    ):
        return jsonify(error="Customer login required."), 401
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send a valid JSON object."), 400

    shipping = data.get("shipping")
    items = data.get("items")
    payment = data.get("payment")

    if not isinstance(shipping, dict):
        return jsonify(error="Shipping information is required."), 400

    for field in ("name", "street", "city", "state", "postal"):
        value = shipping.get(field)

        if not isinstance(value, str) or not value.strip():
            return jsonify(error=f"Shipping field '{field}' is required."), 400

        if len(value) > 200:
            return jsonify(error=f"Shipping field '{field}' is too long."), 400

    if not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", shipping["postal"].strip()):
        return jsonify(error="Enter a valid ZIP code."), 400

    if not isinstance(items, list) or not items or len(items) > 100:
        return jsonify(error="Provide between 1 and 100 cart lines."), 400

    seen_parts = set()

    for item in items:
        if not isinstance(item, dict):
            return jsonify(error="Invalid cart item."), 400

        part_id = item.get("part_id")
        quantity = item.get("quantity")

        if type(part_id) is not int or part_id <= 0:
            return jsonify(error="Each part must have a positive integer ID."), 400

        if type(quantity) is not int or not 1 <= quantity <= 999:
            return jsonify(error="Each quantity must be between 1 and 999."), 400

        if part_id in seen_parts:
            return jsonify(error="Duplicate parts are not allowed."), 400

        seen_parts.add(part_id)

    if payment not in ("success", "decline"):
        return jsonify(error="Choose a valid demo payment option."), 400

    store_id = data.get("store_id")
    method_id = data.get("payment_method_id")

    if type(store_id) is not int or store_id <= 0:
        return jsonify(error="Choose a valid store."), 400

    if type(method_id) is not int or method_id <= 0:
        return jsonify(error="Choose a saved payment method."), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT store_id
                    FROM store
                    WHERE store_id = %s AND is_active = TRUE
                    """,
                    (store_id,),
                )

                if cur.fetchone() is None:
                    return jsonify(error="Selected store is unavailable."), 400

                cur.execute(
                    """
                    SELECT exp_year, exp_month
                    FROM customer_payment_method
                    WHERE payment_method_id = %s
                      AND customer_id = %s
                    """,
                    (method_id, session["customer_id"]),
                )

                method = cur.fetchone()

                if method is None:
                    return jsonify(
                        error="Payment method not found for your account."
                    ), 404

                today = date.today()

                if (method[0], method[1]) < (today.year, today.month):
                    return jsonify(
                        error="This payment method has expired."
                    ), 400

    except Exception:
        return jsonify(
            error="Unable to validate checkout. Please try again."
        ), 503
    message = (
        "Demo payment declined. No order was created."
        if payment == "decline"
        else "Flask validated your form. No payment was processed or order created."
    )

    return jsonify(
        message=message,
        demo=True,
        order_created=False,
    )

# Read actual parts and stock for one active store.
# This does not reserve inventory or create an order.
@checkout.get("/api/checkout/parts")
def get_checkout_parts():
    store_id = request.args.get("store_id", type=int)

    if store_id is None or store_id <= 0:
        return jsonify(error="Choose a valid store."), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT store_id, store_name
                    FROM store
                    WHERE store_id = %s
                      AND is_active = TRUE
                    """,
                    (store_id,),
                )

                store = cur.fetchone()

                if store is None:
                    return jsonify(error="Active store not found."), 404

                cur.execute(
                    """
                    SELECT
                        p.part_id,
                        p.part_number,
                        p.part_name,
                        p.list_price,
                        i.quantity_on_hand
                    FROM part p
                    LEFT JOIN inventory i
                        ON i.part_id = p.part_id
                       AND i.store_id = %s
                    WHERE p.is_discontinued = FALSE
                    ORDER BY p.part_name, p.part_id
                    """,
                    (store_id,),
                )

                rows = cur.fetchall()

        parts = [
            {
                "part_id": row[0],
                "part_number": row[1],
                "name": row[2],
                "priceCents": int(row[3] * 100),
                "stock": row[4],
                "stocked": row[4] is not None,
            }
            for row in rows
        ]

        return jsonify({
            "store_id": store[0],
            "store_name": store[1],
            "parts": parts,
        })

    except Exception:
        return jsonify(error="Unable to load parts for this store."), 503