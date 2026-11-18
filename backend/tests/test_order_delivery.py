from datetime import date, timedelta
from uuid import uuid4

import pytest


@pytest.fixture
def delivery_order(customer, db):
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
            "name": "Delivery Test",
            "street": "123 Test Street",
            "city": "Denton",
            "state": "TX",
            "postal": "76201",
        },
        "items": [{"part_id": 1, "quantity": 1}],
    })

    assert response.status_code == 201, response.get_json()
    order_id = response.get_json()["order_id"]

    # Use a predictable recent order date for date-validation tests.
    db.execute(
        """
        UPDATE customer_order
        SET order_date = %s
        WHERE order_id = %s
        """,
        (date.today() - timedelta(days=2), order_id),
    )

    return order_id


def delivery_payload(status="Pending", method="Ship"):
    return {
        "delivery_method": method,
        "delivery_status": status,
        "promised_date": date.today().isoformat(),
        "delivery_date": (
            date.today().isoformat() if status == "Delivered" else None
        ),
        "carrier": "Demo Carrier",
        "tracking_number": "TEST-123",
    }


def snapshot(db, order_id):
    return {
        "order": db.execute(
            "SELECT * FROM customer_order WHERE order_id = %s",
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


def test_shipping_progression_and_repeated_update(manager1, db, delivery_order):
    url = f"/api/admin/orders/{delivery_order}/delivery"
    original_stock = snapshot(db, delivery_order)["inventory"]

    for delivery_status, order_status in [
        ("Pending", "Paid"),
        ("In Transit", "Shipped"),
        ("Delivered", "Delivered"),
    ]:
        response = manager1.put(
            url, json=delivery_payload(delivery_status)
        )

        assert response.status_code == 200, response.get_json()

        assert db.execute(
            "SELECT order_status FROM customer_order WHERE order_id = %s",
            (delivery_order,),
        ).fetchone()[0] == order_status

        assert db.execute(
            "SELECT delivery_status FROM delivery WHERE order_id = %s",
            (delivery_order,),
        ).fetchone()[0] == delivery_status

    repeated = manager1.put(url, json=delivery_payload("Delivered"))
    assert repeated.status_code == 200

    assert db.execute(
        "SELECT COUNT(*) FROM delivery WHERE order_id = %s",
        (delivery_order,),
    ).fetchone()[0] == 1

    # Delivery must not deduct inventory again.
    assert snapshot(db, delivery_order)["inventory"] == original_stock


def test_store_pickup_can_be_delivered(manager1, db, delivery_order):
    response = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload("Delivered", "Store Pickup"),
    )

    assert response.status_code == 200, response.get_json()

    row = db.execute(
        """
        SELECT delivery_method, delivery_status, carrier, tracking_number
        FROM delivery WHERE order_id = %s
        """,
        (delivery_order,),
    ).fetchone()

    assert row == ("Store Pickup", "Delivered", None, None)


@pytest.mark.parametrize(
    "problem",
    ["missing_actual", "future_actual", "early_actual", "early_promised"],
)
def test_invalid_dates_change_nothing(
    manager1, db, delivery_order, problem
):
    payload = delivery_payload("Delivered", "Store Pickup")

    if problem == "missing_actual":
        payload["delivery_date"] = None
    elif problem == "future_actual":
        payload["delivery_date"] = (
            date.today() + timedelta(days=1)
        ).isoformat()
    elif problem == "early_actual":
        payload["delivery_date"] = (
            date.today() - timedelta(days=3)
        ).isoformat()
    elif problem == "early_promised":
        payload["promised_date"] = (
            date.today() - timedelta(days=3)
        ).isoformat()

    before = snapshot(db, delivery_order)

    response = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=payload,
    )

    assert response.status_code == 400, response.get_json()
    assert snapshot(db, delivery_order) == before


def test_delivery_cannot_move_backward(manager1, db, delivery_order):
    url = f"/api/admin/orders/{delivery_order}/delivery"

    first = manager1.put(url, json=delivery_payload("In Transit"))
    assert first.status_code == 200

    before = snapshot(db, delivery_order)
    response = manager1.put(url, json=delivery_payload("Pending"))

    assert response.status_code == 409
    assert snapshot(db, delivery_order) == before


@pytest.mark.parametrize(
    "actor, expected",
    [
        ("manager2", 403),
        ("clerk2", 403),
        ("customer", 401),
        ("anon", 401),
        ("terminated", 403),
    ],
)
def test_unauthorized_delivery_update(
    request, db, delivery_order, actor, expected
):
    client = request.getfixturevalue(actor)
    before = snapshot(db, delivery_order)

    response = client.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload(),
    )

    assert response.status_code == expected
    assert snapshot(db, delivery_order) == before


def test_cancelled_order_cannot_be_shipped(manager1, db, delivery_order):
    cancelled = manager1.post(
        f"/api/admin/orders/{delivery_order}/cancel",
        json={},
    )
    assert cancelled.status_code == 200

    before = snapshot(db, delivery_order)

    response = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload("In Transit"),
    )

    assert response.status_code == 409
    assert snapshot(db, delivery_order) == before


def test_shipped_order_cannot_be_cancelled(manager1, db, delivery_order):
    shipped = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload("In Transit"),
    )
    assert shipped.status_code == 200

    before = snapshot(db, delivery_order)

    response = manager1.post(
        f"/api/admin/orders/{delivery_order}/cancel",
        json={},
    )

    assert response.status_code == 409
    assert snapshot(db, delivery_order) == before


def test_shipping_cannot_skip_in_transit(manager1, db, delivery_order):
    before = snapshot(db, delivery_order)

    response = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload("Delivered"),
    )

    assert response.status_code == 409
    assert snapshot(db, delivery_order) == before


def test_pickup_cannot_be_in_transit(manager1, db, delivery_order):
    before = snapshot(db, delivery_order)

    response = manager1.put(
        f"/api/admin/orders/{delivery_order}/delivery",
        json=delivery_payload("In Transit", "Store Pickup"),
    )

    assert response.status_code == 400
    assert snapshot(db, delivery_order) == before