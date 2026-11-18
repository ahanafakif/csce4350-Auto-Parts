import hashlib
import json
from psycopg.types.json import Jsonb
import re
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from flask import Blueprint, current_app, jsonify, request, session

from db import get_db_connection
from inventory_helpers import (
    adjust_stock_many,
    InsufficientStock,
    NoInventoryRecord,
)

orders = Blueprint("orders", __name__)


class OrderError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@orders.post("/api/orders")
def create_order():
    if (
        session.get("account_type") != "customer"
        or not session.get("customer_id")
    ):
        return jsonify(error="Customer login required."), 401

    if not request.is_json:
        return jsonify(error="Send checkout information as JSON."), 415

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Invalid checkout information."), 400

    customer_id = session["customer_id"]
    store_id = data.get("store_id")
    method_id = data.get("payment_method_id")
    items = data.get("items")
    shipping = data.get("shipping")
    payment_result = data.get("payment")

    if type(store_id) is not int or store_id <= 0:
        return jsonify(error="Choose a valid store."), 400

    if type(method_id) is not int or method_id <= 0:
        return jsonify(error="Choose a saved payment method."), 400

    if payment_result not in ("success", "decline"):
        return jsonify(error="Choose a simulated payment result."), 400

    if not isinstance(shipping, dict):
        return jsonify(error="Shipping information is required."), 400

    # Match the existing database column limits.
    limits = {
        "name": 100,
        "street": 150,
        "city": 60,
        "state": 2,
        "postal": 10,
    }

    address = {}

    for field, limit in limits.items():
        value = shipping.get(field)

        if not isinstance(value, str) or not value.strip():
            return jsonify(error=f"Shipping field '{field}' is required."), 400

        value = value.strip()

        if len(value) > limit:
            return jsonify(error=f"Shipping field '{field}' is too long."), 400

        address[field] = value

    address["state"] = address["state"].upper()

    if not re.fullmatch(r"[A-Z]{2}", address["state"]):
        return jsonify(error="Use a two-letter state abbreviation."), 400

    if not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", address["postal"]):
        return jsonify(error="Enter a valid ZIP code."), 400

    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        return jsonify(error="Provide between 1 and 100 cart lines."), 400

    quantities = {}

    for item in items:
        if not isinstance(item, dict):
            return jsonify(error="Invalid cart item."), 400

        part_id = item.get("part_id")
        quantity = item.get("quantity")

        if type(part_id) is not int or part_id <= 0:
            return jsonify(error="Invalid part ID."), 400

        if type(quantity) is not int or not 1 <= quantity <= 999:
            return jsonify(error="Quantities must be between 1 and 999."), 400

        if part_id in quantities:
            return jsonify(error="Duplicate cart items are not allowed."), 400

        quantities[part_id] = quantity

    raw_request_id = data.get("request_id")

    if not isinstance(raw_request_id, str):
        return jsonify(error="A checkout request ID is required."), 400

    try:
        request_id = UUID(raw_request_id)
    except ValueError:
        return jsonify(error="Invalid checkout request ID."), 400

    normalized_payload = {
        "store_id": store_id,
        "payment_method_id": method_id,
        "payment": payment_result,
        "shipping": address,
        "items": [
            {"part_id": part_id, "quantity": quantities[part_id]}
            for part_id in sorted(quantities)
        ],
    }

    payload_hash = hashlib.sha256(
        json.dumps(
            normalized_payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    try:
        # The connection commits only when this block exits successfully.
        # Any exception leaving the block rolls everything back.
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT customer_id
                    FROM customer
                    WHERE customer_id = %s
                    FOR KEY SHARE
                    """,
                    (customer_id,),
                )

                if cur.fetchone() is None:
                    raise OrderError("Customer account not found.", 401)

                # A concurrent request with the same key waits here
                # until the first transaction commits or rolls back.
                cur.execute(
                    """
                    INSERT INTO checkout_request (
                        customer_id, request_id, payload_hash
                    )
                    VALUES (%s, %s, %s)
                    ON CONFLICT (customer_id, request_id) DO NOTHING
                    RETURNING request_id
                    """,
                    (customer_id, request_id, payload_hash),
                )

                claimed = cur.fetchone()

                if claimed is None:
                    cur.execute(
                        """
                        SELECT payload_hash, response_body
                        FROM checkout_request
                        WHERE customer_id = %s AND request_id = %s
                        """,
                        (customer_id, request_id),
                    )

                    previous = cur.fetchone()

                    if previous is None:
                        raise OrderError(
                            "Unable to retrieve the checkout request.", 503
                        )

                    if previous[0] != payload_hash:
                        raise OrderError(
                            "This request ID was already used with different "
                            "checkout details. Start a new checkout attempt.",
                            409,
                        )

                    if previous[1] is None:
                        raise OrderError(
                            "Checkout has no completed result. Please try again.",
                            409,
                        )

                    # Replay the original confirmation without new writes.
                    return jsonify(previous[1]), 200
                cur.execute(
                    """
                    SELECT store_id
                    FROM store
                    WHERE store_id = %s AND is_active = TRUE
                    FOR SHARE
                    """,
                    (store_id,),
                )

                if cur.fetchone() is None:
                    raise OrderError("Selected store is unavailable.")

                cur.execute(
                    """
                    SELECT exp_year, exp_month
                    FROM customer_payment_method
                    WHERE payment_method_id = %s
                      AND customer_id = %s
                    FOR SHARE
                    """,
                    (method_id, customer_id),
                )

                method = cur.fetchone()

                if method is None:
                    raise OrderError(
                        "Payment method not found for your account.", 404
                    )

                today = date.today()

                if (method[0], method[1]) < (today.year, today.month):
                    raise OrderError("This payment method has expired.")

                # Read prices from PostgreSQL, never from the browser.
                cur.execute(
                    """
                    SELECT part_id, list_price, is_discontinued
                    FROM part
                    WHERE part_id = ANY(%s)
                    ORDER BY part_id
                    FOR SHARE
                    """,
                    (sorted(quantities),),
                )

                rows = cur.fetchall()

                if len(rows) != len(quantities):
                    raise OrderError("One or more parts no longer exist.", 409)

                if any(row[2] for row in rows):
                    raise OrderError("A selected part is discontinued.", 409)

                prices = {row[0]: row[1] for row in rows}

                expected_total = sum(
                    (
                        prices[part_id] * quantity
                        for part_id, quantity in quantities.items()
                    ),
                    Decimal("0.00"),
                )

                if not Decimal("0.00") < expected_total <= Decimal("99999999.99"):
                    raise OrderError("Order total is outside the allowed range.")

                # Arish's helper checks stock and updates in part-ID order.
                adjust_stock_many(
                    conn,
                    store_id,
                    [
                        (part_id, -quantity)
                        for part_id, quantity in quantities.items()
                    ],
                )

                cur.execute(
                    """
                    INSERT INTO customer_order (
                        customer_id, store_id, order_status,
                        ship_street_address, ship_city,
                        ship_state, ship_postal_code
                    )
                    VALUES (%s, %s, 'Placed', %s, %s, %s, %s)
                    RETURNING order_id
                    """,
                    (
                        customer_id,
                        store_id,
                        address["street"],
                        address["city"],
                        address["state"],
                        address["postal"],
                    ),
                )

                order_id = cur.fetchone()[0]

                for part_id in sorted(quantities):
                    cur.execute(
                        """
                        INSERT INTO order_line (
                            order_id, part_id, quantity, unit_price
                        )
                        VALUES (%s, %s, %s, %s)
                        """,
                        (
                            order_id,
                            part_id,
                            quantities[part_id],
                            prices[part_id],
                        ),
                    )

                # PostgreSQL generates line totals and updates order_total.
                cur.execute(
                    """
                    SELECT order_total
                    FROM customer_order
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )

                total = cur.fetchone()[0]

                if total != expected_total:
                    raise OrderError("Order total verification failed.", 500)

                # Raising here rolls back the order, lines, and stock change.
                if payment_result == "decline":
                    raise OrderError(
                        "Simulated payment declined. No order was created.",
                        409,
                    )

                cur.execute(
                    """
                    INSERT INTO payment (
                        order_id, payment_method_id, payment_type,
                        amount, payment_status, authorization_code
                    )
                    VALUES (%s, %s, 'Credit Card', %s, 'Captured', %s)
                    RETURNING payment_id
                    """,
                    (
                        order_id,
                        method_id,
                        total,
                        "SIM-" + uuid4().hex,
                    ),
                )

                payment_id = cur.fetchone()[0]

                cur.execute(
                    """
                    UPDATE customer_order
                    SET order_status = 'Paid'
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )

                result = {
                    "order_id": order_id,
                    "payment_id": payment_id,
                    "order_total": str(total),
                    "order_status": "Paid",
                    "payment_status": "Captured",
                    "simulated": True,
                    "message": "Order created with simulated payment.",
                }

                cur.execute(
                    """
                    UPDATE checkout_request
                    SET order_id = %s, response_body = %s
                    WHERE customer_id = %s AND request_id = %s
                    """,
                    (order_id, Jsonb(result), customer_id, request_id),
                )

        # Return success only after the transaction commits.
        return jsonify(result), 201

    except OrderError as exc:
        return jsonify(error=str(exc)), exc.status

    except (InsufficientStock, NoInventoryRecord) as exc:
        return jsonify(error=str(exc)), 409

    except Exception:
        current_app.logger.exception("Order creation failed")
        return jsonify(
            error="Unable to complete checkout. Check order history before retrying."
        ), 500
    
@orders.get("/api/orders/mine")
def list_my_orders():
    if (
        session.get("account_type") != "customer"
        or not session.get("customer_id")
    ):
        return jsonify(error="Customer login required."), 401

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT o.order_id, o.order_date, o.order_status,
                           o.order_total, s.store_name
                    FROM customer_order o
                    JOIN store s ON s.store_id = o.store_id
                    WHERE o.customer_id = %s
                    ORDER BY o.order_date DESC, o.order_id DESC
                    """,
                    (session["customer_id"],),
                )
                rows = cur.fetchall()

        return jsonify([
            {
                "order_id": row[0],
                "order_date": row[1].isoformat(),
                "order_status": row[2],
                "order_total": str(row[3]),
                "store_name": row[4],
            }
            for row in rows
        ])

    except Exception:
        current_app.logger.exception("Unable to load customer orders")
        return jsonify(error="Unable to load your orders."), 503


@orders.get("/api/orders/<int:order_id>")
def get_my_order(order_id):
    if (
        session.get("account_type") != "customer"
        or not session.get("customer_id")
    ):
        return jsonify(error="Customer login required."), 401

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Check ownership before reading any order details.
                cur.execute(
                    """
                    SELECT o.order_id, o.order_date, o.order_status,
                           o.order_total, s.store_name,
                           o.ship_street_address, o.ship_city,
                           o.ship_state, o.ship_postal_code
                    FROM customer_order o
                    JOIN store s ON s.store_id = o.store_id
                    WHERE o.order_id = %s AND o.customer_id = %s
                    """,
                    (order_id, session["customer_id"]),
                )
                order = cur.fetchone()

                if order is None:
                    return jsonify(error="Order not found."), 404

                cur.execute(
                    """
                    SELECT l.part_id, p.part_name, l.quantity,
                           l.unit_price, l.line_discount, l.line_total
                    FROM order_line l
                    JOIN part p ON p.part_id = l.part_id
                    WHERE l.order_id = %s
                    ORDER BY l.part_id
                    """,
                    (order_id,),
                )
                lines = cur.fetchall()

                cur.execute(
                    """
                    SELECT payment_type, amount, payment_status
                    FROM payment
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )
                payment = cur.fetchone()

                cur.execute(
                    """
                    SELECT delivery_method, delivery_status,
                           promised_date, delivery_date,
                           carrier, tracking_number
                    FROM delivery
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )
                delivery = cur.fetchone()

        return jsonify({
            "order_id": order[0],
            "order_date": order[1].isoformat(),
            "order_status": order[2],
            "order_total": str(order[3]),
            "store_name": order[4],
            "shipping": {
                "street": order[5],
                "city": order[6],
                "state": order[7].strip(),
                "postal": order[8],
            },
            "items": [
                {
                    "part_id": row[0],
                    "name": row[1],
                    "quantity": row[2],
                    "unit_price": str(row[3]),
                    "discount": str(row[4]),
                    "line_total": str(row[5]),
                }
                for row in lines
            ],
            "payment": {
                "type": payment[0],
                "amount": str(payment[1]),
                "status": payment[2],
            } if payment else None,
            "delivery": {
                "method": delivery[0],
                "status": delivery[1],
                "promised_date": (
                    delivery[2].isoformat() if delivery[2] else None
                ),
                "delivery_date": (
                    delivery[3].isoformat() if delivery[3] else None
                ),
                "carrier": delivery[4],
                "tracking_number": delivery[5],
            } if delivery else None,
        })

    except Exception:
        current_app.logger.exception("Unable to load customer order details")
        return jsonify(error="Unable to load this order."), 503