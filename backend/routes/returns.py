from decimal import Decimal, ROUND_HALF_UP

from flask import Blueprint, current_app, jsonify, request, session

from auth_helpers import employee_required, can_access_store
from db import get_db_connection
from inventory_helpers import adjust_stock, StockError


returns = Blueprint("returns", __name__)


@returns.get("/api/admin/orders/<int:order_id>/return-items")
@employee_required(["Clerk", "Manager", "Admin"])
def get_return_items(order_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Keep the order stable while reading its return information.
                # Later return mutations will lock this same order first.
                cur.execute(
                    """
                    SELECT o.store_id, o.order_status, o.order_total
                    FROM customer_order o
                    WHERE o.order_id = %s
                    FOR SHARE
                    """,
                    (order_id,),
                )
                order = cur.fetchone()

                if order is None:
                    return jsonify(error="Order not found."), 404

                store_id, order_status, order_total = order

                if not can_access_store(store_id):
                    return jsonify(
                        error="You cannot access orders from this store."
                    ), 403

                cur.execute(
                    """
                    SELECT payment_status, amount
                    FROM payment
                    WHERE order_id = %s
                    """,
                    (order_id,),
                )
                payment = cur.fetchone()

                eligible = (
                    order_status == "Delivered"
                    and payment is not None
                    and payment[0] == "Captured"
                    and payment[1] == order_total
                )

                cur.execute(
                    """
                    SELECT
                        ol.part_id,
                        p.part_number,
                        p.part_name,
                        ol.quantity,
                        ol.unit_price,
                        ol.line_discount,
                        ol.line_total,
                        COALESCE(r.committed_quantity, 0),
                        COALESCE(r.refunded_quantity, 0),
                        COALESCE(r.refunded_amount, 0)
                    FROM order_line ol
                    JOIN part p ON p.part_id = ol.part_id
                    LEFT JOIN (
                        SELECT
                            part_id,
                            SUM(quantity_returned) FILTER (
                                WHERE return_status IN (
                                    'Requested', 'Approved', 'Refunded'
                                )
                            ) AS committed_quantity,
                            SUM(quantity_returned) FILTER (
                                WHERE return_status = 'Refunded'
                            ) AS refunded_quantity,
                            SUM(refund_amount) FILTER (
                                WHERE return_status = 'Refunded'
                            ) AS refunded_amount
                        FROM part_return
                        WHERE order_id = %s
                        GROUP BY part_id
                    ) r ON r.part_id = ol.part_id
                    WHERE ol.order_id = %s
                    ORDER BY ol.part_id
                    """,
                    (order_id, order_id),
                )
                rows = cur.fetchall()

        items = []

        for row in rows:
            remaining = max(0, row[3] - row[7])

            items.append({
                "part_id": row[0],
                "part_number": row[1],
                "part_name": row[2],
                "quantity_purchased": row[3],
                "unit_price": str(row[4]),
                "line_discount": str(row[5]),
                "line_total": str(row[6]),
                "committed_return_quantity": row[7],
                "refunded_quantity": row[8],
                "refunded_amount": str(row[9]),
                "returnable_quantity": remaining if eligible else 0,
            })

        return jsonify(
            order_id=order_id,
            store_id=store_id,
            order_status=order_status,
            payment_status=payment[0] if payment else None,
            eligible=eligible,
            eligibility_message=(
                "Choose an item with a remaining returnable quantity."
                if eligible
                else "Returns require a delivered order with a captured "
                     "payment matching the order total."
            ),
            items=items,
        ), 200

    except Exception:
        current_app.logger.exception("Unable to load returnable items")
        return jsonify(
            error="Unable to load purchased items for this order."
        ), 503
    
class ReturnError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


def lock_return_order(cur, order_id):
    # Every return action locks its order before touching other records.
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
        raise ReturnError("Order not found.", 404)

    if not can_access_store(order[0]):
        raise ReturnError("You cannot manage this store's orders.", 403)

    return order


def require_return_payment(cur, order_id, order):
    if order[1] != "Delivered":
        raise ReturnError("Only delivered orders accept new return actions.")

    cur.execute(
        """
        SELECT payment_status, amount
        FROM payment
        WHERE order_id = %s
        FOR UPDATE
        """,
        (order_id,),
    )
    payment = cur.fetchone()

    if (
        payment is None
        or payment[0] != "Captured"
        or payment[1] != order[2]
    ):
        raise ReturnError(
            "A captured payment matching the order total is required."
        )

    return payment


def read_return_totals(cur, order_id, part_id):
    cur.execute(
        """
        SELECT
            COALESCE(SUM(quantity_returned) FILTER (
                WHERE return_status IN (
                    'Requested', 'Approved', 'Refunded'
                )
            ), 0),
            COALESCE(SUM(quantity_returned) FILTER (
                WHERE return_status = 'Refunded'
            ), 0),
            COALESCE(SUM(refund_amount) FILTER (
                WHERE return_status = 'Refunded'
            ), 0)
        FROM part_return
        WHERE order_id = %s AND part_id = %s
        """,
        (order_id, part_id),
    )
    return cur.fetchone()


@returns.post("/api/admin/orders/<int:order_id>/returns")
@employee_required(["Clerk", "Manager", "Admin"])
def create_return(order_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send return information as JSON."), 400

    part_id = data.get("part_id")
    quantity = data.get("quantity_returned")
    expected = data.get("expected_committed_quantity")
    reason = data.get("reason")
    restock = data.get("restock")

    if type(part_id) is not int or part_id <= 0:
        return jsonify(error="A valid part ID is required."), 400

    if type(quantity) is not int or quantity <= 0:
        return jsonify(error="Return quantity must be a positive integer."), 400

    if type(expected) is not int or expected < 0:
        return jsonify(
            error="Include the committed quantity from the latest item lookup."
        ), 400

    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 100:
        return jsonify(error="Reason must contain 1 to 100 characters."), 400

    if type(restock) is not bool:
        return jsonify(error="Restock must be true or false."), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                order = lock_return_order(cur, order_id)
                require_return_payment(cur, order_id, order)

                cur.execute(
                    """
                    SELECT quantity, line_total
                    FROM order_line
                    WHERE order_id = %s AND part_id = %s
                    FOR UPDATE
                    """,
                    (order_id, part_id),
                )
                line = cur.fetchone()

                if line is None:
                    raise ReturnError("This part is not on the order.", 404)

                if line[1] < 0:
                    raise ReturnError("The purchase amount needs review.")

                committed, _, _ = read_return_totals(
                    cur, order_id, part_id
                )

                # A repeated or stale submission must reload first.
                if committed != expected:
                    raise ReturnError(
                        "Return quantities changed. Reload before submitting."
                    )

                if committed + quantity > line[0]:
                    raise ReturnError(
                        "Return quantity exceeds the remaining purchased quantity."
                    )

                cur.execute(
                    """
                    INSERT INTO part_return (
                        order_id, part_id, quantity_returned,
                        reason, refund_amount, return_status,
                        restock, processed_by_employee_id
                    )
                    VALUES (%s, %s, %s, %s, 0, 'Requested', %s, %s)
                    RETURNING return_id
                    """,
                    (
                        order_id,
                        part_id,
                        quantity,
                        reason.strip(),
                        restock,
                        session["employee_id"],
                    ),
                )
                return_id = cur.fetchone()[0]

        return jsonify(
            return_id=return_id,
            order_id=order_id,
            return_status="Requested",
            message="Return requested. No refund or stock change yet.",
        ), 201

    except ReturnError as exc:
        return jsonify(error=str(exc)), exc.status

    except Exception:
        current_app.logger.exception("Return creation failed")
        return jsonify(
            error="Unable to confirm the request. Reload before retrying."
        ), 500


@returns.patch("/api/admin/returns/<int:return_id>/status")
@employee_required(["Clerk", "Manager", "Admin"])
def update_return_status(return_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send the new status as JSON."), 400

    target = data.get("return_status")

    if target not in ("Approved", "Rejected", "Refunded"):
        return jsonify(error="Invalid return status."), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Find the order without locking the return first.
                cur.execute(
                    "SELECT order_id FROM part_return WHERE return_id = %s",
                    (return_id,),
                )
                found = cur.fetchone()

                if found is None:
                    raise ReturnError("Return not found.", 404)

                order_id = found[0]
                order = lock_return_order(cur, order_id)

                cur.execute(
                    """
                    SELECT part_id, quantity_returned, return_status,
                           restock, refund_amount
                    FROM part_return
                    WHERE return_id = %s AND order_id = %s
                    FOR UPDATE
                    """,
                    (return_id, order_id),
                )
                row = cur.fetchone()

                if row is None:
                    raise ReturnError("Return not found.", 404)

                part_id, quantity, old_status, restock, refund_amount = row

                # Repeat actions are safe, including after a full refund.
                if old_status == target:
                    return jsonify(
                        return_id=return_id,
                        return_status=old_status,
                        refund_amount=str(refund_amount),
                        already_processed=True,
                        simulated=True,
                        message="This return already has that status.",
                    ), 200

                allowed = {
                    "Requested": {"Approved", "Rejected"},
                    "Approved": {"Rejected", "Refunded"},
                    "Rejected": set(),
                    "Refunded": set(),
                }

                if target not in allowed.get(old_status, set()):
                    raise ReturnError(
                        "This return status change is not allowed."
                    )

                # Rejection releases reserved return quantities.
                # Approval/refund require a valid delivered purchase.
                if target != "Rejected":
                    require_return_payment(cur, order_id, order)

                    cur.execute(
                        """
                        SELECT quantity, line_total
                        FROM order_line
                        WHERE order_id = %s AND part_id = %s
                        FOR UPDATE
                        """,
                        (order_id, part_id),
                    )
                    line = cur.fetchone()

                    if line is None:
                        raise ReturnError("Purchased item not found.", 404)

                    purchased, line_total = line
                    committed, refunded_qty, refunded_amount = (
                        read_return_totals(cur, order_id, part_id)
                    )

                    if committed > purchased or line_total < 0:
                        raise ReturnError(
                            "Existing return quantities or amounts need review."
                        )

                if target == "Refunded":
                    new_refunded_qty = refunded_qty + quantity

                    if new_refunded_qty > purchased:
                        raise ReturnError("Refund quantity exceeds purchase.")

                    # Use the discounted original line total.
                    # Cumulative rounding ensures the final unit receives
                    # any remaining cent, without exceeding the line total.
                    cumulative_amount = (
                        line_total
                        * Decimal(new_refunded_qty)
                        / Decimal(purchased)
                    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                    refund_amount = cumulative_amount - refunded_amount

                    if (
                        refund_amount < 0
                        or refunded_amount + refund_amount > line_total
                    ):
                        raise ReturnError("Existing refund amounts need review.")

                    cur.execute(
                        """
                        SELECT COALESCE(SUM(refund_amount), 0)
                        FROM part_return
                        WHERE order_id = %s AND return_status = 'Refunded'
                        """,
                        (order_id,),
                    )
                    total_refunded = cur.fetchone()[0]

                    if total_refunded + refund_amount > order[2]:
                        raise ReturnError("Refund exceeds the paid order total.")

                    if restock:
                        adjust_stock(conn, order[0], part_id, quantity)

                cur.execute(
                    """
                    UPDATE part_return
                    SET return_status = %s,
                        refund_amount = %s,
                        processed_by_employee_id = %s
                    WHERE return_id = %s
                    """,
                    (
                        target,
                        refund_amount if target == "Refunded" else Decimal("0"),
                        session["employee_id"],
                        return_id,
                    ),
                )

                if target == "Refunded":
                    cur.execute(
                        """
                        SELECT NOT EXISTS (
                            SELECT 1
                            FROM order_line ol
                            WHERE ol.order_id = %s
                              AND ol.quantity > COALESCE((
                                  SELECT SUM(r.quantity_returned)
                                  FROM part_return r
                                  WHERE r.order_id = ol.order_id
                                    AND r.part_id = ol.part_id
                                    AND r.return_status = 'Refunded'
                              ), 0)
                        )
                        """,
                        (order_id,),
                    )
                    fully_returned = cur.fetchone()[0]

                    if fully_returned:
                        if total_refunded + refund_amount != order[2]:
                            raise ReturnError(
                                "Full return total does not match payment."
                            )

                        cur.execute(
                            """
                            UPDATE customer_order
                            SET order_status = 'Returned'
                            WHERE order_id = %s
                            """,
                            (order_id,),
                        )
                        cur.execute(
                            """
                            UPDATE payment
                            SET payment_status = 'Refunded'
                            WHERE order_id = %s
                            """,
                            (order_id,),
                        )

        return jsonify(
            return_id=return_id,
            order_id=order_id,
            return_status=target,
            refund_amount=(
                str(refund_amount) if target == "Refunded" else "0.00"
            ),
            already_processed=False,
            simulated=True,
            message=f"Return marked {target}.",
        ), 200

    except ReturnError as exc:
        return jsonify(error=str(exc)), exc.status

    except StockError as exc:
        # The transaction also rolls back the return/payment changes.
        return jsonify(error=str(exc)), 409

    except Exception:
        current_app.logger.exception("Return status update failed")
        return jsonify(
            error="Unable to confirm the update. Reload before retrying."
        ), 500
    
@returns.get("/api/admin/returns")
@employee_required(["Clerk", "Manager", "Admin"])
def list_returns():
    conditions = []
    parameters = []

    # Managers and clerks can only see their own store.
    if session["role"] != "Admin":
        conditions.append("o.store_id = %s")
        parameters.append(session["store_id"])

    raw_order_id = request.args.get("order_id")

    if raw_order_id is not None:
        try:
            order_id = int(raw_order_id)
        except ValueError:
            return jsonify(error="Invalid order ID."), 400

        if order_id <= 0:
            return jsonify(error="Invalid order ID."), 400

        conditions.append("r.order_id = %s")
        parameters.append(order_id)

    status = request.args.get("status")

    if status is not None:
        if status not in ("Requested", "Approved", "Rejected", "Refunded"):
            return jsonify(error="Invalid return status."), 400

        conditions.append("r.return_status = %s")
        parameters.append(status)

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT
                        r.return_id,
                        r.order_id,
                        r.part_id,
                        p.part_name,
                        p.part_number,
                        r.quantity_returned,
                        r.reason,
                        r.restock,
                        r.return_status,
                        r.refund_amount,
                        r.return_date,
                        o.store_id,
                        s.store_name,
                        c.first_name,
                        c.last_name,
                        r.processed_by_employee_id
                    FROM part_return r
                    JOIN customer_order o ON o.order_id = r.order_id
                    JOIN part p ON p.part_id = r.part_id
                    JOIN store s ON s.store_id = o.store_id
                    JOIN customer c ON c.customer_id = o.customer_id
                    {where_clause}
                    ORDER BY r.return_date DESC, r.return_id DESC
                    """,
                    parameters,
                )
                rows = cur.fetchall()

        return jsonify([
            {
                "return_id": row[0],
                "order_id": row[1],
                "part_id": row[2],
                "part_name": row[3],
                "part_number": row[4],
                "quantity_returned": row[5],
                "reason": row[6],
                "restock": row[7],
                "return_status": row[8],
                "refund_amount": str(row[9]),
                "return_date": row[10].isoformat(),
                "store_id": row[11],
                "store_name": row[12],
                "customer_name": f"{row[13]} {row[14]}",
                "processed_by_employee_id": row[15],
            }
            for row in rows
        ]), 200

    except Exception:
        current_app.logger.exception("Unable to load returns")
        return jsonify(error="Unable to load return requests."), 503