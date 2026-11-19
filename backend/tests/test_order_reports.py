from collections import Counter
from decimal import Decimal

import pytest


URL = "/api/reports/orders"


def get_report(client, query=""):
    response = client.get(URL + query)
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def find_order(report, order_id):
    return next(
        row for row in report["orders"]
        if row["order_id"] == order_id
    )


def assert_summary_matches_rows(report):
    rows = report["orders"]
    summary = report["summary"]

    assert summary["order_count"] == len(rows)
    assert len({row["order_id"] for row in rows}) == len(rows)

    for field in ("order_total", "gross_payments", "refunds", "net_payments"):
        expected = sum(
            (Decimal(row[field]) for row in rows),
            Decimal("0"),
        )
        assert Decimal(summary[field]) == expected

    counts = Counter(row["order_status"] for row in rows)
    for status, count in summary["status_counts"].items():
        assert count == counts[status]

    assert Decimal(summary["net_payments"]) == (
        Decimal(summary["gross_payments"]) - Decimal(summary["refunds"])
    )


def test_totals_match_database_without_duplicate_orders(admin, db):
    report = get_report(admin)
    assert_summary_matches_rows(report)

    orders = db.execute(
        """
        SELECT order_id, order_total
        FROM customer_order
        ORDER BY order_id
        """
    ).fetchall()

    payments = {
        row[0]: (row[1], row[2])
        for row in db.execute(
            "SELECT order_id, payment_status, amount FROM payment"
        ).fetchall()
    }

    refund_records = db.execute(
        """
        SELECT order_id, refund_amount
        FROM part_return
        WHERE return_status = 'Refunded'
        """
    ).fetchall()

    return_totals = {}
    for order_id, amount in refund_records:
        return_totals[order_id] = (
            return_totals.get(order_id, Decimal("0")) + amount
        )

    assert {row["order_id"] for row in report["orders"]} == {
        row[0] for row in orders
    }

    for order_id, order_total in orders:
        row = find_order(report, order_id)
        status, amount = payments.get(order_id, (None, Decimal("0")))

        gross = amount if status in ("Captured", "Refunded") else Decimal("0")
        refunds = (
            amount
            if status == "Refunded"
            else return_totals.get(order_id, Decimal("0"))
        )

        assert Decimal(row["order_total"]) == order_total
        assert Decimal(row["gross_payments"]) == gross
        assert Decimal(row["refunds"]) == refunds
        assert Decimal(row["net_payments"]) == gross - refunds


@pytest.mark.parametrize(
    "actor, store_id",
    [
        ("manager1", 1),
        ("clerk1", 1),
        ("manager2", 2),
        ("clerk2", 2),
    ],
)
def test_employees_only_see_assigned_store(request, db, actor, store_id):
    client = request.getfixturevalue(actor)
    report = get_report(client)

    expected_ids = {
        row[0]
        for row in db.execute(
            "SELECT order_id FROM customer_order WHERE store_id = %s",
            (store_id,),
        ).fetchall()
    }

    assert report["filters"]["store_id"] == store_id
    assert {row["order_id"] for row in report["orders"]} == expected_ids
    assert all(row["store_id"] == store_id for row in report["orders"])
    assert_summary_matches_rows(report)


@pytest.mark.parametrize(
    "actor, other_store",
    [
        ("manager1", 2),
        ("clerk1", 2),
        ("manager2", 1),
        ("clerk2", 1),
    ],
)
def test_cross_store_filter_is_rejected(request, actor, other_store):
    client = request.getfixturevalue(actor)
    response = client.get(f"{URL}?store_id={other_store}")
    assert response.status_code == 403


def test_admin_can_view_all_stores_or_filter(admin):
    all_stores = get_report(admin)
    assert {row["store_id"] for row in all_stores["orders"]} == {1, 2}

    frisco = get_report(admin, "?store_id=2")
    assert frisco["orders"]
    assert all(row["store_id"] == 2 for row in frisco["orders"])
    assert_summary_matches_rows(frisco)


def test_status_filter_keeps_store_restriction(manager1, db):
    report = get_report(manager1, "?status=Delivered")

    expected_ids = {
        row[0]
        for row in db.execute(
            """
            SELECT order_id FROM customer_order
            WHERE store_id = 1 AND order_status = 'Delivered'
            """
        ).fetchall()
    }

    assert {row["order_id"] for row in report["orders"]} == expected_ids
    assert all(row["order_status"] == "Delivered" for row in report["orders"])
    assert_summary_matches_rows(report)


def test_date_range_includes_entire_end_date(admin, db):
    db.execute(
        """
        UPDATE customer_order
        SET order_date = CASE order_id
            WHEN 1 THEN TIMESTAMP '2026-08-10 00:00:00'
            WHEN 2 THEN TIMESTAMP '2026-08-10 23:59:59.999999'
            WHEN 3 THEN TIMESTAMP '2026-08-11 00:00:00'
            ELSE order_date
        END
        """
    )

    report = get_report(admin, "?start=2026-08-10&end=2026-08-10")
    assert {row["order_id"] for row in report["orders"]} == {1, 2}
    assert_summary_matches_rows(report)


@pytest.mark.parametrize(
    "query, expected_ids",
    [
        ("?start=2026-10-18", {5, 6}),
        ("?end=2026-09-28", {1, 2}),
    ],
)
def test_one_sided_date_filters(admin, query, expected_ids):
    report = get_report(admin, query)
    assert {row["order_id"] for row in report["orders"]} == expected_ids


def test_empty_report_returns_zero_totals(admin):
    report = get_report(admin, "?start=2000-01-01&end=2000-01-02")

    assert report["orders"] == []
    assert report["summary"]["order_count"] == 0
    for field in ("order_total", "gross_payments", "refunds", "net_payments"):
        assert report["summary"][field] == "0.00"
    assert all(value == 0 for value in report["summary"]["status_counts"].values())


@pytest.mark.parametrize(
    "query",
    [
        "?store_id=abc",
        "?store_id=0",
        "?status=Invalid",
        "?start=not-a-date",
        "?start=2026-02-30",
        "?end=2026-1-1",
        "?start=2026-11-20&end=2026-11-01",
        "?end=9999-12-31",
    ],
)
def test_invalid_filters_are_rejected(admin, query):
    response = admin.get(URL + query)
    assert response.status_code == 400, response.get_json()


@pytest.mark.parametrize(
    "actor, expected",
    [("anon", 401), ("customer", 401), ("terminated", 403)],
)
def test_nonemployees_and_inactive_employees_are_rejected(
    request, actor, expected
):
    client = request.getfixturevalue(actor)
    response = client.get(URL)
    assert response.status_code == expected


def test_partial_refund_uses_order_date_not_refund_date(admin, db):
    # Build a controlled partial-return record in the test database.
    db.execute(
        """
        UPDATE customer_order SET order_status = 'Delivered'
        WHERE order_id = 5
        """
    )
    db.execute(
        """
        INSERT INTO part_return (
            order_id, part_id, quantity_returned, return_date,
            reason, refund_amount, return_status, restock
        )
        VALUES (
            5, 4, 1, DATE '2026-11-18',
            'Report test', 21.49, 'Refunded', FALSE
        )
        """
    )

    # The October order remains in the October report, including its
    # November refund recorded so far.
    report = get_report(
        admin,
        "?store_id=2&start=2026-10-18&end=2026-10-18",
    )
    assert len(report["orders"]) == 1
    row = find_order(report, 5)
    assert row["gross_payments"] == "305.49"
    assert row["refunds"] == "21.49"
    assert row["net_payments"] == "284.00"
    assert_summary_matches_rows(report)


def test_multiple_returns_do_not_multiply_order_totals(admin, db):
    db.execute(
        """
        INSERT INTO part_return (
            order_id, part_id, quantity_returned,
            reason, refund_amount, return_status, restock
        )
        VALUES
            (2, 8, 1, 'First report test', 9.99, 'Refunded', FALSE),
            (2, 8, 1, 'Second report test', 9.99, 'Refunded', FALSE)
        """
    )

    report = get_report(admin)
    row = find_order(report, 2)

    assert row["order_total"] == "259.95"
    assert row["gross_payments"] == "259.95"
    assert row["refunds"] == "19.98"
    assert row["net_payments"] == "239.97"
    assert_summary_matches_rows(report)


def test_full_refund_is_not_added_to_return_refunds_again(admin, db):
    # Make the sample return consistent with its fully refunded payment.
    db.execute(
        """
        UPDATE part_return
        SET quantity_returned = 2, refund_amount = 179.00
        WHERE return_id = 1
        """
    )

    row = find_order(get_report(admin), 4)
    assert row["gross_payments"] == "179.00"
    assert row["refunds"] == "179.00"
    assert row["net_payments"] == "0.00"


def test_cancelled_refunded_payment_without_return_records(admin, db):
    db.execute(
        """
        UPDATE customer_order SET order_status = 'Cancelled'
        WHERE order_id = 5
        """
    )
    db.execute(
        """
        UPDATE payment SET payment_status = 'Refunded'
        WHERE order_id = 5
        """
    )

    row = find_order(get_report(admin), 5)
    assert row["gross_payments"] == "305.49"
    assert row["refunds"] == "305.49"
    assert row["net_payments"] == "0.00"


@pytest.mark.parametrize("payment_state", ["Declined", "Authorized", "Missing"])
def test_uncaptured_payments_do_not_count_as_gross(admin, db, payment_state):
    if payment_state == "Missing":
        db.execute("DELETE FROM payment WHERE order_id = 5")
    else:
        db.execute(
            "UPDATE payment SET payment_status = %s WHERE order_id = 5",
            (payment_state,),
        )

    row = find_order(get_report(admin), 5)
    assert row["order_total"] == "305.49"
    assert row["gross_payments"] == "0.00"
    assert row["refunds"] == "0.00"
    assert row["net_payments"] == "0.00"