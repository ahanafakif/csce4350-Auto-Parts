from uuid import uuid4

import pytest


@pytest.fixture
def paid_order(customer, db):
    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    response = customer.post("/api/orders", json={
        "request_id": str(uuid4()),
        "store_id": 1,
        "payment_method_id": 1,
        "payment": "success",
        "shipping": {
            "name": "Test Customer",
            "street": "123 Test Street",
            "city": "Denton",
            "state": "TX",
            "postal": "76201",
        },
        "items": [
            {"part_id": 1, "quantity": 2},
            {"part_id": 3, "quantity": 1},
        ],
    })

    assert response.status_code == 201, response.get_json()
    order_id = response.get_json()["order_id"]

    db.execute(
        """
        INSERT INTO delivery (order_id, delivery_method, delivery_status)
        VALUES (%s, 'Ship', 'Pending')
        """,
        (order_id,),
    )

    return order_id


def snapshot(db, order_id):
    return {
        "order": db.execute(
            "SELECT * FROM customer_order WHERE order_id = %s",
            (order_id,),
        ).fetchall(),
        "lines": db.execute(
            """
            SELECT * FROM order_line
            WHERE order_id = %s ORDER BY part_id
            """,
            (order_id,),
        ).fetchall(),
        "payment": db.execute(
            "SELECT * FROM payment WHERE order_id = %s",
            (order_id,),
        ).fetchall(),
        "delivery": db.execute(
            "SELECT * FROM delivery WHERE order_id = %s",
            (order_id,),
        ).fetchall(),
        "inventory": db.execute(
            "SELECT * FROM inventory ORDER BY store_id, part_id"
        ).fetchall(),
    }


@pytest.mark.parametrize("actor", ["manager1", "clerk1", "admin"])
def test_cancel_restores_stock_and_refunds_once(request, db, paid_order, actor):
    client = request.getfixturevalue(actor)

    before_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    before_lines = snapshot(db, paid_order)["lines"]

    response = client.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert response.status_code == 200, response.get_json()
    assert response.get_json()["already_cancelled"] is False

    assert db.execute(
        "SELECT order_status FROM customer_order WHERE order_id = %s",
        (paid_order,),
    ).fetchone()[0] == "Cancelled"

    assert db.execute(
        "SELECT payment_status FROM payment WHERE order_id = %s",
        (paid_order,),
    ).fetchone()[0] == "Refunded"

    assert db.execute(
        "SELECT delivery_status FROM delivery WHERE order_id = %s",
        (paid_order,),
    ).fetchone()[0] == "Cancelled"

    after_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    assert after_stock[1] == before_stock[1] + 2
    assert after_stock[3] == before_stock[3] + 1
    assert snapshot(db, paid_order)["lines"] == before_lines

    # A second cancellation must change nothing.
    after_first = snapshot(db, paid_order)

    repeated = client.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert repeated.status_code == 200
    assert repeated.get_json()["already_cancelled"] is True
    assert snapshot(db, paid_order) == after_first


@pytest.mark.parametrize(
    "actor, expected_status",
    [
        ("manager2", 403),
        ("clerk2", 403),
        ("customer", 401),
        ("anon", 401),
        ("terminated", 403),
    ],
)
def test_unauthorized_cancellation_changes_nothing(
    request, db, paid_order, actor, expected_status
):
    client = request.getfixturevalue(actor)
    before = snapshot(db, paid_order)

    response = client.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert response.status_code == expected_status
    assert snapshot(db, paid_order) == before


@pytest.mark.parametrize(
    "status", ["Placed", "Shipped", "Delivered", "Returned"]
)
def test_ineligible_order_status_is_rejected(manager1, db, paid_order, status):
    db.execute(
        "UPDATE customer_order SET order_status = %s WHERE order_id = %s",
        (status, paid_order),
    )

    before = snapshot(db, paid_order)
    response = manager1.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert response.status_code == 409
    assert snapshot(db, paid_order) == before


def test_delivery_activity_blocks_cancellation(manager1, db, paid_order):
    db.execute(
        """
        UPDATE delivery SET delivery_status = 'In Transit'
        WHERE order_id = %s
        """,
        (paid_order,),
    )

    before = snapshot(db, paid_order)
    response = manager1.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert response.status_code == 409
    assert snapshot(db, paid_order) == before


def test_stock_failure_rolls_back_all_changes(manager1, db, paid_order):
    # Part 1 restores first; missing part 3 must roll that restoration back.
    db.execute(
        "DELETE FROM inventory WHERE store_id = 1 AND part_id = 3"
    )

    before = snapshot(db, paid_order)
    response = manager1.post(
        f"/api/admin/orders/{paid_order}/cancel",
        json={},
    )

    assert response.status_code == 409, response.get_json()
    assert snapshot(db, paid_order) == before


def test_simultaneous_cancellations_restore_stock_once(app, db, paid_order):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    before_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    start = Barrier(2)

    def cancel():
        with app.test_client() as client:
            with client.session_transaction() as session:
                session["account_type"] = "employee"
                session["employee_id"] = 1
                session["role"] = "Manager"
                session["store_id"] = 1

            start.wait(timeout=10)

            response = client.post(
                f"/api/admin/orders/{paid_order}/cancel",
                json={},
            )
            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(cancel) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]

    assert all(status == 200 for status, _ in results), results
    assert sorted(
        data["already_cancelled"] for _, data in results
    ) == [False, True]

    after_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    assert after_stock[1] == before_stock[1] + 2
    assert after_stock[3] == before_stock[3] + 1