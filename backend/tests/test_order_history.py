from decimal import Decimal

import pytest


def own_order_id(db):
    row = db.execute(
        """
        SELECT order_id
        FROM customer_order
        WHERE customer_id = 1
        ORDER BY order_id
        LIMIT 1
        """
    ).fetchone()
    assert row is not None
    return row[0]


def test_history_contains_only_customer_orders(customer, db):
    expected = [
        row[0]
        for row in db.execute(
            """
            SELECT order_id
            FROM customer_order
            WHERE customer_id = 1
            ORDER BY order_date DESC, order_id DESC
            """
        ).fetchall()
    ]
    assert expected

    response = customer.get("/api/orders/mine")

    assert response.status_code == 200
    assert [
        order["order_id"] for order in response.get_json()
    ] == expected


def test_customer_can_view_own_order(customer, db):
    order_id = own_order_id(db)

    response = customer.get(f"/api/orders/{order_id}")

    assert response.status_code == 200
    data = response.get_json()
    assert data["order_id"] == order_id

    expected_lines = db.execute(
        """
        SELECT part_id, quantity, unit_price, line_total
        FROM order_line
        WHERE order_id = %s
        ORDER BY part_id
        """,
        (order_id,),
    ).fetchall()

    actual_lines = [
        (
            item["part_id"],
            item["quantity"],
            Decimal(item["unit_price"]),
            Decimal(item["line_total"]),
        )
        for item in data["items"]
    ]

    assert actual_lines == expected_lines

    expected_total = db.execute(
        "SELECT order_total FROM customer_order WHERE order_id = %s",
        (order_id,),
    ).fetchone()[0]

    assert Decimal(data["order_total"]) == expected_total


def test_customer_cannot_view_another_customers_order(customer, db):
    other_order = db.execute(
        """
        SELECT order_id
        FROM customer_order
        WHERE customer_id <> 1
        ORDER BY order_id
        LIMIT 1
        """
    ).fetchone()
    assert other_order is not None

    response = customer.get(f"/api/orders/{other_order[0]}")

    assert response.status_code == 404
    assert response.get_json() == {"error": "Order not found."}


@pytest.mark.parametrize("page", ["history", "details"])
def test_anonymous_customer_cannot_read_orders(anon, db, page):
    url = (
        "/api/orders/mine"
        if page == "history"
        else f"/api/orders/{own_order_id(db)}"
    )

    response = anon.get(url)

    assert response.status_code == 401


@pytest.mark.parametrize("page", ["history", "details"])
def test_employee_cannot_use_customer_order_routes(manager1, db, page):
    url = (
        "/api/orders/mine"
        if page == "history"
        else f"/api/orders/{own_order_id(db)}"
    )

    response = manager1.get(url)

    assert response.status_code == 401


def test_catalog_price_change_does_not_change_purchase_price(customer, db):
    order_id = own_order_id(db)

    before = customer.get(f"/api/orders/{order_id}")
    assert before.status_code == 200
    original = before.get_json()
    assert original["items"]

    part_id = original["items"][0]["part_id"]

    # Change the catalog price only in the disposable test database.
    db.execute(
        """
        UPDATE part
        SET list_price = list_price + 50.00
        WHERE part_id = %s
        """,
        (part_id,),
    )

    after = customer.get(f"/api/orders/{order_id}")

    assert after.status_code == 200
    assert after.get_json()["items"] == original["items"]
    assert after.get_json()["order_total"] == original["order_total"]


def test_order_without_payment_or_delivery_still_loads(customer, db):
    order_id = own_order_id(db)

    db.execute(
        "DELETE FROM payment WHERE order_id = %s",
        (order_id,),
    )
    db.execute(
        "DELETE FROM delivery WHERE order_id = %s",
        (order_id,),
    )

    response = customer.get(f"/api/orders/{order_id}")

    assert response.status_code == 200
    assert response.get_json()["payment"] is None
    assert response.get_json()["delivery"] is None