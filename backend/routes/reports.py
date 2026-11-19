from datetime import date, timedelta
from decimal import Decimal

from flask import Blueprint, current_app, jsonify, request, session

from auth_helpers import employee_required, can_access_store
from db import get_db_connection


reports = Blueprint("reports", __name__)

ORDER_STATUSES = {
    "Placed", "Paid", "Shipped", "Delivered", "Cancelled", "Returned",
}


def parse_report_date(value):
    if value is None:
        return None

    parsed = date.fromisoformat(value)

    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")

    return parsed


def money(value):
    return format(value, ".2f")


@reports.get("/api/reports/orders")
@employee_required(["Clerk", "Manager", "Admin"])
def order_report():
    raw_store = request.args.get("store_id")
    store_id = None

    if raw_store is not None:
        try:
            store_id = int(raw_store)
        except ValueError:
            return jsonify(error="Invalid store ID."), 400

        if store_id <= 0:
            return jsonify(error="Invalid store ID."), 400

        if not can_access_store(store_id):
            return jsonify(error="You cannot access this store."), 403

    # An omitted filter must not expose other stores to non-admins.
    if session["role"] != "Admin":
        store_id = session["store_id"]

    status = request.args.get("status")

    if status is not None and status not in ORDER_STATUSES:
        return jsonify(error="Invalid order status."), 400

    try:
        start = parse_report_date(request.args.get("start"))
        end = parse_report_date(request.args.get("end"))

        if start and end and start > end:
            return jsonify(
                error="Start date cannot be after end date."
            ), 400

        # Exclusive next-day boundary includes the whole end date.
        end_exclusive = end + timedelta(days=1) if end else None

    except (ValueError, OverflowError):
        return jsonify(error="Provide valid dates using YYYY-MM-DD."), 400

    conditions = []
    parameters = []

    if store_id is not None:
        conditions.append("o.store_id = %s")
        parameters.append(store_id)

    if status is not None:
        conditions.append("o.order_status = %s")
        parameters.append(status)

    if start is not None:
        conditions.append("o.order_date >= %s")
        parameters.append(start)

    if end_exclusive is not None:
        conditions.append("o.order_date < %s")
        parameters.append(end_exclusive)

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
                        o.order_id,
                        o.order_date,
                        o.store_id,
                        s.store_name,
                        o.order_status,
                        o.order_total,
                        p.payment_status,
                        CASE
                            WHEN p.payment_status IN ('Captured', 'Refunded')
                            THEN p.amount
                            ELSE 0
                        END AS gross_payments,
                        CASE
                            WHEN p.payment_status = 'Refunded'
                            THEN p.amount
                            ELSE COALESCE(r.refund_total, 0)
                        END AS refunds
                    FROM customer_order o
                    JOIN store s ON s.store_id = o.store_id
                    LEFT JOIN payment p ON p.order_id = o.order_id
                    LEFT JOIN (
                        SELECT order_id, SUM(refund_amount) AS refund_total
                        FROM part_return
                        WHERE return_status = 'Refunded'
                        GROUP BY order_id
                    ) r ON r.order_id = o.order_id
                    {where_clause}
                    ORDER BY o.order_date DESC, o.order_id DESC
                    """,
                    parameters,
                )
                rows = cur.fetchall()

        total_orders = Decimal("0")
        total_gross = Decimal("0")
        total_refunds = Decimal("0")
        status_counts = {value: 0 for value in sorted(ORDER_STATUSES)}
        orders = []

        for row in rows:
            (
                order_id,
                ordered_at,
                order_store,
                store_name,
                order_status,
                order_total,
                payment_status,
                gross,
                refunded,
            ) = row

            total_orders += order_total
            total_gross += gross
            total_refunds += refunded
            status_counts[order_status] += 1

            orders.append({
                "order_id": order_id,
                "order_date": ordered_at.isoformat(),
                "store_id": order_store,
                "store_name": store_name,
                "order_status": order_status,
                "order_total": money(order_total),
                "payment_status": payment_status,
                "gross_payments": money(gross),
                "refunds": money(refunded),
                "net_payments": money(gross - refunded),
            })

        return jsonify(
            filters={
                "store_id": store_id,
                "status": status,
                "start": start.isoformat() if start else None,
                "end": end.isoformat() if end else None,
            },
            summary={
                "order_count": len(orders),
                "order_total": money(total_orders),
                "gross_payments": money(total_gross),
                "refunds": money(total_refunds),
                "net_payments": money(total_gross - total_refunds),
                "status_counts": status_counts,
            },
            orders=orders,
            simulated=True,
            date_basis="Order creation date; end date is inclusive.",
            refund_basis=(
                "Refunds recorded so far for the selected orders. "
                "Fully refunded payments are counted once, without "
                "adding their individual return refunds again."
            ),
        ), 200

    except Exception:
        current_app.logger.exception("Unable to generate order report")
        return jsonify(error="Unable to generate the order report."), 503