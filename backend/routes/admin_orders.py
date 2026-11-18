from datetime import date
from flask import Blueprint, current_app, jsonify, request, session

from auth_helpers import employee_required, can_access_store
from db import get_db_connection
from inventory_helpers import adjust_stock_many, StockError

admin_orders = Blueprint("admin_orders", __name__)

ORDER_STATUSES = {
    "Placed", "Paid", "Shipped",
    "Delivered", "Cancelled", "Returned",
}


@admin_orders.get("/api/admin/orders")
@employee_required(["Clerk", "Manager", "Admin"])
def list_customer_orders():
    raw_store = request.args.get("store_id")
    selected_store = None

    if raw_store is not None:
        try:
            selected_store = int(raw_store)
        except ValueError:
            return jsonify(error="Invalid store ID."), 400

        if selected_store <= 0:
            return jsonify(error="Invalid store ID."), 400

        if not can_access_store(selected_store):
            return jsonify(error="You cannot access this store."), 403

    # Never rely only on the store filter supplied by the browser.
    if session["role"] != "Admin":
        selected_store = session["store_id"]

    status = request.args.get("status")

    if status is not None and status not in ORDER_STATUSES:
        return jsonify(error="Invalid order status."), 400

    conditions = []
    parameters = []

    if selected_store is not None:
        conditions.append("o.store_id = %s")
        parameters.append(selected_store)

    if status is not None:
        conditions.append("o.order_status = %s")
        parameters.append(status)

    # Only fixed SQL fragments are combined here.
    # All user-supplied values remain bound parameters.
    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT o.order_id, o.order_date, o.order_status,
                           o.order_total, o.store_id, s.store_name,
                           c.first_name, c.last_name,
                           p.payment_status
                    FROM customer_order o
                    JOIN store s ON s.store_id = o.store_id
                    JOIN customer c ON c.customer_id = o.customer_id
                    LEFT JOIN payment p ON p.order_id = o.order_id
                    {where_clause}
                    ORDER BY o.order_date DESC, o.order_id DESC
                    """,
                    parameters,
                )

                rows = cur.fetchall()

        return jsonify([
            {
                "order_id": row[0],
                "order_date": row[1].isoformat(),
                "order_status": row[2],
                "order_total": str(row[3]),
                "store_id": row[4],
                "store_name": row[5],
                "customer_name": f"{row[6]} {row[7]}",
                "payment_status": row[8],
            }
            for row in rows
        ])

    except Exception:
        current_app.logger.exception("Unable to load employee order list")
        return jsonify(error="Unable to load customer orders."), 503
    
class CancellationError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


@admin_orders.post("/api/admin/orders/<int:order_id>/cancel")
@employee_required(["Clerk", "Manager", "Admin"])
def cancel_customer_order(order_id):
    if not request.is_json:
        return jsonify(error="Send the cancellation request as JSON."), 415

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Lock the order first. Competing cancellations must wait.
                cur.execute(
                    """
                    SELECT store_id, order_status, order_total
                    FROM customer_order
                    WHERE order_id = %s
                    FOR UPDATE
                    """,
                    (order_id,),
                )

                order = cur.fetchone()

                if order is None:
                    raise CancellationError("Order not found.", 404)

                store_id, order_status, order_total = order

                if not can_access_store(store_id):
                    raise CancellationError(
                        "You cannot manage orders from this store.", 403
                    )

                # A repeat request must not restore inventory again.
                if order_status == "Cancelled":
                    return jsonify(
                        order_id=order_id,
                        order_status="Cancelled",
                        already_cancelled=True,
                        message="This order was already cancelled.",
                    ), 200

                if order_status != "Paid":
                    raise CancellationError(
                        "Only paid, unshipped orders can be cancelled."
                    )

                cur.execute(
                    """
                    SELECT delivery_status, delivery_date
                    FROM delivery
                    WHERE order_id = %s
                    FOR UPDATE
                    """,
                    (order_id,),
                )

                delivery = cur.fetchone()

                if delivery and (
                    delivery[0] != "Pending" or delivery[1] is not None
                ):
                    raise CancellationError(
                        "This order has delivery activity that prevents cancellation."
                    )

                # Existing return activity must be resolved separately.
                cur.execute(
                    """
                    SELECT 1
                    FROM part_return
                    WHERE order_id = %s
                    LIMIT 1
                    """,
                    (order_id,),
                )

                if cur.fetchone() is not None:
                    raise CancellationError(
                        "Orders with return records cannot use cancellation."
                    )

                cur.execute(
                    """
                    SELECT payment_id, payment_status, amount
                    FROM payment
                    WHERE order_id = %s
                    FOR UPDATE
                    """,
                    (order_id,),
                )

                payment = cur.fetchone()

                if payment is None or payment[1] != "Captured":
                    raise CancellationError(
                        "Cancellation requires a captured simulated payment."
                    )

                if payment[2] != order_total:
                    raise CancellationError(
                        "Payment and order totals do not match."
                    )

                cur.execute(
                    """
                    SELECT part_id, quantity
                    FROM order_line
                    WHERE order_id = %s
                    ORDER BY part_id
                    FOR UPDATE
                    """,
                    (order_id,),
                )

                lines = cur.fetchall()

                if not lines:
                    raise CancellationError("The order has no items.")

                # Positive quantities restore stock through Arish's helper.
                adjust_stock_many(conn, store_id, lines)

                cur.execute(
                    """
                    UPDATE payment
                    SET payment_status = 'Refunded'
                    WHERE payment_id = %s
                    """,
                    (payment[0],),
                )

                cur.execute(
                    """
                    UPDATE delivery
                    SET delivery_status = 'Cancelled'
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )

                cur.execute(
                    """
                    UPDATE customer_order
                    SET order_status = 'Cancelled'
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )

        # All changes have committed before returning success.
        return jsonify(
            order_id=order_id,
            order_status="Cancelled",
            payment_status="Refunded",
            already_cancelled=False,
            simulated=True,
            message="Order cancelled, stock restored, and simulated payment refunded.",
        ), 200

    except CancellationError as exc:
        return jsonify(error=str(exc)), exc.status

    except StockError as exc:
        # The connection rolls back any earlier stock changes.
        return jsonify(error=str(exc)), 409

    except Exception:
        current_app.logger.exception("Order cancellation failed")
        return jsonify(
            error="Unable to confirm cancellation. Refresh the order list before retrying."
        ), 500
    
class DeliveryError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def parse_delivery_date(value, label):
    if value is None or value == "":
        return None

    if not isinstance(value, str):
        raise DeliveryError(f"{label} must use YYYY-MM-DD.")

    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise DeliveryError(f"{label} must use YYYY-MM-DD.")

    if parsed.isoformat() != value:
        raise DeliveryError(f"{label} must use YYYY-MM-DD.")

    return parsed


@admin_orders.put("/api/admin/orders/<int:order_id>/delivery")
@employee_required(["Clerk", "Manager", "Admin"])
def update_order_delivery(order_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send delivery information as JSON."), 400

    method = data.get("delivery_method")
    status = data.get("delivery_status")

    if method not in ("Ship", "Store Pickup"):
        return jsonify(error="Choose Ship or Store Pickup."), 400

    if status not in ("Pending", "In Transit", "Delivered"):
        return jsonify(error="Invalid delivery status."), 400

    if method == "Store Pickup" and status == "In Transit":
        return jsonify(error="Store pickup cannot be In Transit."), 400

    carrier = data.get("carrier", "")
    tracking = data.get("tracking_number", "")

    if not isinstance(carrier, str) or not isinstance(tracking, str):
        return jsonify(error="Carrier and tracking must be text."), 400

    carrier = carrier.strip()
    tracking = tracking.strip()

    if len(carrier) > 50 or len(tracking) > 50:
        return jsonify(error="Carrier and tracking must be 50 characters or fewer."), 400

    if method == "Store Pickup":
        carrier = ""
        tracking = ""

    try:
        promised = parse_delivery_date(
            data.get("promised_date"), "Promised date"
        )
        actual = parse_delivery_date(
            data.get("delivery_date"), "Actual delivery date"
        )

        if status == "Delivered" and actual is None:
            raise DeliveryError("Delivered requires an actual delivery date.")

        if status != "Delivered" and actual is not None:
            raise DeliveryError(
                "Only Delivered records may have an actual delivery date."
            )

        if actual is not None and actual > date.today():
            raise DeliveryError("Actual delivery date cannot be in the future.")

        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # All order-lifecycle changes lock the order first.
                cur.execute(
                    """
                    SELECT store_id, order_status, order_date
                    FROM customer_order
                    WHERE order_id = %s
                    FOR UPDATE
                    """,
                    (order_id,),
                )
                order = cur.fetchone()

                if order is None:
                    raise DeliveryError("Order not found.", 404)

                store_id, order_status, ordered_at = order

                if not can_access_store(store_id):
                    raise DeliveryError(
                        "You cannot manage orders from this store.", 403
                    )

                if order_status not in ("Paid", "Shipped", "Delivered"):
                    raise DeliveryError(
                        "Delivery updates require a paid, shipped, or delivered order.",
                        409,
                    )

                ordered_on = ordered_at.date()

                if promised is not None and promised < ordered_on:
                    raise DeliveryError(
                        "Promised date cannot precede the order date."
                    )

                if actual is not None and actual < ordered_on:
                    raise DeliveryError(
                        "Actual delivery date cannot precede the order date."
                    )

                cur.execute(
                    """
                    SELECT delivery_method, delivery_status
                    FROM delivery
                    WHERE order_id = %s
                    FOR UPDATE
                    """,
                    (order_id,),
                )
                existing = cur.fetchone()

                # Require a consistent starting point.
                expected_status = {
                    "Paid": "Pending",
                    "Shipped": "In Transit",
                    "Delivered": "Delivered",
                }[order_status]

                if existing is None:
                    if order_status != "Paid":
                        raise DeliveryError(
                            "This order needs its delivery history reviewed.", 409
                        )
                    old_status = "Pending"
                else:
                    old_method, old_status = existing

                    if old_status != expected_status:
                        raise DeliveryError(
                            "Order and delivery statuses are inconsistent.", 409
                        )

                    if old_status != "Pending" and method != old_method:
                        raise DeliveryError(
                            "Delivery method cannot change after fulfillment starts.",
                            409,
                        )

                allowed = {
                    "Pending": {"Pending", "In Transit", "Delivered"},
                    "In Transit": {"In Transit", "Delivered"},
                    "Delivered": {"Delivered"},
                }

                if status not in allowed.get(old_status, set()):
                    raise DeliveryError(
                        "Delivery status cannot move backward.", 409
                    )

                if (
                    method == "Ship"
                    and old_status == "Pending"
                    and status == "Delivered"
                ):
                    raise DeliveryError(
                        "Mark a shipment In Transit before Delivered.", 409
                    )

                cur.execute(
                    """
                    INSERT INTO delivery (
                        order_id, delivery_method, delivery_status,
                        promised_date, delivery_date,
                        carrier, tracking_number
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (order_id) DO UPDATE SET
                        delivery_method = EXCLUDED.delivery_method,
                        delivery_status = EXCLUDED.delivery_status,
                        promised_date = EXCLUDED.promised_date,
                        delivery_date = EXCLUDED.delivery_date,
                        carrier = EXCLUDED.carrier,
                        tracking_number = EXCLUDED.tracking_number
                    """,
                    (
                        order_id, method, status, promised, actual,
                        carrier or None, tracking or None,
                    ),
                )

                new_order_status = {
                    "Pending": "Paid",
                    "In Transit": "Shipped",
                    "Delivered": "Delivered",
                }[status]

                cur.execute(
                    """
                    UPDATE customer_order
                    SET order_status = %s
                    WHERE order_id = %s
                    """,
                    (new_order_status, order_id),
                )

        return jsonify(
            order_id=order_id,
            order_status=new_order_status,
            delivery_status=status,
            message="Delivery information updated.",
        ), 200

    except DeliveryError as exc:
        return jsonify(error=str(exc)), exc.status

    except Exception:
        current_app.logger.exception("Delivery update failed")
        return jsonify(
            error="Unable to confirm delivery update. Refresh before retrying."
        ), 500
    
@admin_orders.get("/api/admin/orders/<int:order_id>/delivery")
@employee_required(["Clerk", "Manager", "Admin"])
def get_order_delivery(order_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT o.order_id, o.store_id, o.order_status,
                           o.order_date,
                           d.delivery_id, d.delivery_method,
                           d.delivery_status, d.promised_date,
                           d.delivery_date, d.carrier,
                           d.tracking_number
                    FROM customer_order o
                    LEFT JOIN delivery d ON d.order_id = o.order_id
                    WHERE o.order_id = %s
                    """,
                    (order_id,),
                )
                row = cur.fetchone()

        if row is None:
            return jsonify(error="Order not found."), 404

        if not can_access_store(row[1]):
            return jsonify(
                error="You cannot access orders from this store."
            ), 403

        delivery = None

        if row[4] is not None:
            delivery = {
                "delivery_method": row[5],
                "delivery_status": row[6],
                "promised_date": (
                    row[7].isoformat() if row[7] else None
                ),
                "delivery_date": (
                    row[8].isoformat() if row[8] else None
                ),
                "carrier": row[9] or "",
                "tracking_number": row[10] or "",
            }

        return jsonify(
            order_id=row[0],
            store_id=row[1],
            order_status=row[2],
            order_date=row[3].isoformat(),
            delivery=delivery,
        ), 200

    except Exception:
        current_app.logger.exception("Delivery lookup failed")
        return jsonify(
            error="Unable to load delivery information."
        ), 503