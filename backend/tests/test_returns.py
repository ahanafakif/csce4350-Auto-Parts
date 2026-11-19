from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest


@pytest.fixture
def returned_order(customer, manager1, db):
    """Create a real paid order, then mark it delivered."""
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
            "name": "Return Test",
            "street": "123 Test Street",
            "city": "Denton",
            "state": "TX",
            "postal": "76201",
        },
        "items": [
            {"part_id": 1, "quantity": 3},
            {"part_id": 3, "quantity": 1},
        ],
    })
    assert response.status_code == 201, response.get_json()
    order_id = response.get_json()["order_id"]

    delivered = manager1.put(
        f"/api/admin/orders/{order_id}/delivery",
        json={
            "delivery_method": "Store Pickup",
            "delivery_status": "Delivered",
            "delivery_date": date.today().isoformat(),
        },
    )
    assert delivered.status_code == 200, delivered.get_json()
    return order_id


def payload(part_id=1, quantity=1, expected=0, restock=True):
    return {
        "part_id": part_id,
        "quantity_returned": quantity,
        "expected_committed_quantity": expected,
        "reason": "Customer returned the purchased part.",
        "restock": restock,
    }


def create(client, order_id, **kwargs):
    response = client.post(
        f"/api/admin/orders/{order_id}/returns",
        json=payload(**kwargs),
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["return_id"]


def change(client, return_id, status):
    return client.patch(
        f"/api/admin/returns/{return_id}/status",
        json={"return_status": status},
    )


def approve(client, return_id):
    response = change(client, return_id, "Approved")
    assert response.status_code == 200, response.get_json()


def stock(db, part_id=1):
    return db.execute(
        """
        SELECT quantity_on_hand FROM inventory
        WHERE store_id = 1 AND part_id = %s
        """,
        (part_id,),
    ).fetchone()[0]


def snapshot(db, order_id):
    result = {}
    for table in ("customer_order", "payment", "delivery", "order_line"):
        result[table] = db.execute(
            f"SELECT * FROM {table} WHERE order_id = %s",
            (order_id,),
        ).fetchall()

    result["returns"] = db.execute(
        """
        SELECT * FROM part_return
        WHERE order_id = %s ORDER BY return_id
        """,
        (order_id,),
    ).fetchall()
    result["inventory"] = db.execute(
        "SELECT * FROM inventory ORDER BY store_id, part_id"
    ).fetchall()
    return result


def order_and_payment(db, order_id):
    return db.execute(
        """
        SELECT o.order_status, p.payment_status
        FROM customer_order o
        JOIN payment p ON p.order_id = o.order_id
        WHERE o.order_id = %s
        """,
        (order_id,),
    ).fetchone()


@pytest.mark.parametrize("actor", ["manager1", "clerk1", "admin"])
def test_partial_refund_restocks_once(request, db, returned_order, actor):
    client = request.getfixturevalue(actor)
    before_stock = stock(db)
    original_price = db.execute(
        """
        SELECT unit_price FROM order_line
        WHERE order_id = %s AND part_id = 1
        """,
        (returned_order,),
    ).fetchone()[0]

    return_id = create(client, returned_order)
    assert stock(db) == before_stock

    lookup = client.get(
        f"/api/admin/orders/{returned_order}/return-items"
    )
    assert lookup.status_code == 200
    item = next(
        item for item in lookup.get_json()["items"]
        if item["part_id"] == 1
    )
    assert item["committed_return_quantity"] == 1
    assert item["returnable_quantity"] == 2

    approve(client, return_id)
    assert stock(db) == before_stock

    approved = snapshot(db, returned_order)
    repeated_approval = change(client, return_id, "Approved")
    assert repeated_approval.status_code == 200
    assert repeated_approval.get_json()["already_processed"] is True
    assert snapshot(db, returned_order) == approved

    # Changing today's catalog price must not change the refund.
    db.execute("UPDATE part SET list_price = 999 WHERE part_id = 1")

    response = change(client, return_id, "Refunded")
    assert response.status_code == 200, response.get_json()
    assert Decimal(response.get_json()["refund_amount"]) == original_price
    assert stock(db) == before_stock + 1
    assert order_and_payment(db, returned_order) == ("Delivered", "Captured")

    after = snapshot(db, returned_order)
    repeated = change(client, return_id, "Refunded")
    assert repeated.status_code == 200
    assert repeated.get_json()["already_processed"] is True
    assert snapshot(db, returned_order) == after


def test_full_return_updates_order_and_payment(manager1, db, returned_order):
    original_stock = {part: stock(db, part) for part in (1, 3)}

    for part_id, quantity in [(1, 3), (3, 1)]:
        return_id = create(
            manager1, returned_order, part_id=part_id, quantity=quantity
        )
        approve(manager1, return_id)
        response = change(manager1, return_id, "Refunded")
        assert response.status_code == 200, response.get_json()

    assert order_and_payment(db, returned_order) == ("Returned", "Refunded")
    assert stock(db, 1) == original_stock[1] + 3
    assert stock(db, 3) == original_stock[3] + 1

    total_refunded = db.execute(
        """
        SELECT SUM(refund_amount) FROM part_return
        WHERE order_id = %s AND return_status = 'Refunded'
        """,
        (returned_order,),
    ).fetchone()[0]
    payment_amount = db.execute(
        "SELECT amount FROM payment WHERE order_id = %s",
        (returned_order,),
    ).fetchone()[0]
    assert total_refunded == payment_amount

    after = snapshot(db, returned_order)
    repeated = change(manager1, return_id, "Refunded")
    assert repeated.status_code == 200
    assert snapshot(db, returned_order) == after


@pytest.mark.parametrize("approve_first", [False, True])
def test_rejection_releases_quantity(manager1, db, returned_order, approve_first):
    before_stock = stock(db)
    return_id = create(manager1, returned_order, quantity=3)

    if approve_first:
        approve(manager1, return_id)

    response = change(manager1, return_id, "Rejected")
    assert response.status_code == 200
    assert stock(db) == before_stock

    # All three purchased units can be requested again.
    create(manager1, returned_order, quantity=3, expected=0)

    before = snapshot(db, returned_order)
    blocked = change(manager1, return_id, "Approved")
    assert blocked.status_code == 409
    assert snapshot(db, returned_order) == before


def test_non_restock_refund_leaves_inventory_unchanged(
    manager1, db, returned_order
):
    before_stock = stock(db)
    return_id = create(manager1, returned_order, restock=False)
    approve(manager1, return_id)

    response = change(manager1, return_id, "Refunded")
    assert response.status_code == 200, response.get_json()
    assert Decimal(response.get_json()["refund_amount"]) > 0
    assert stock(db) == before_stock


@pytest.mark.parametrize(
    "changes, expected_status",
    [
        ({"quantity_returned": 0}, 400),
        ({"quantity_returned": -1}, 400),
        ({"quantity_returned": True}, 400),
        ({"quantity_returned": 4}, 409),
        ({"part_id": 4}, 404),
        ({"expected_committed_quantity": 1}, 409),
        ({"reason": " "}, 400),
        ({"restock": "yes"}, 400),
    ],
)
def test_invalid_requests_change_nothing(
    manager1, db, returned_order, changes, expected_status
):
    data = payload()
    data.update(changes)
    before = snapshot(db, returned_order)

    response = manager1.post(
        f"/api/admin/orders/{returned_order}/returns", json=data
    )
    assert response.status_code == expected_status, response.get_json()
    assert snapshot(db, returned_order) == before


def test_stale_request_and_cumulative_over_return_are_blocked(
    manager1, db, returned_order
):
    create(manager1, returned_order, quantity=2)
    before = snapshot(db, returned_order)

    # Same request again uses the old committed quantity.
    stale = manager1.post(
        f"/api/admin/orders/{returned_order}/returns",
        json=payload(quantity=2, expected=0),
    )
    assert stale.status_code == 409

    # Even a fresh lookup cannot authorize more than was purchased.
    excessive = manager1.post(
        f"/api/admin/orders/{returned_order}/returns",
        json=payload(quantity=2, expected=2),
    )
    assert excessive.status_code == 409
    assert snapshot(db, returned_order) == before


def test_refund_requires_approval(manager1, db, returned_order):
    return_id = create(manager1, returned_order)
    before = snapshot(db, returned_order)

    response = change(manager1, return_id, "Refunded")
    assert response.status_code == 409
    assert snapshot(db, returned_order) == before


@pytest.mark.parametrize("status", ["Paid", "Shipped", "Cancelled", "Returned"])
def test_ineligible_order_rejects_return(manager1, db, returned_order, status):
    # Deliberately prepare an ineligible status for validation testing.
    db.execute(
        "UPDATE customer_order SET order_status = %s WHERE order_id = %s",
        (status, returned_order),
    )
    before = snapshot(db, returned_order)

    response = manager1.post(
        f"/api/admin/orders/{returned_order}/returns", json=payload()
    )
    assert response.status_code == 409
    assert snapshot(db, returned_order) == before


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
def test_permissions_protect_lookup_create_and_refund(
    request, manager1, db, returned_order, actor, expected
):
    return_id = create(manager1, returned_order)
    approve(manager1, return_id)
    client = request.getfixturevalue(actor)
    before = snapshot(db, returned_order)

    responses = [
        client.get(f"/api/admin/orders/{returned_order}/return-items"),
        client.post(
            f"/api/admin/orders/{returned_order}/returns",
            json=payload(expected=1),
        ),
        change(client, return_id, "Refunded"),
    ]
    expected_codes = (
        [403, 401, 401]
        if actor == "terminated"
        else [expected] * 3
    )
    assert [r.status_code for r in responses] == expected_codes
    assert snapshot(db, returned_order) == before


def test_refund_failure_rolls_back_stock_and_return(
    manager1, db, returned_order, monkeypatch
):
    import importlib
    module = importlib.import_module("routes.returns")
    real_adjust = module.adjust_stock

    def fail_after_stock_change(conn, store_id, part_id, delta):
        real_adjust(conn, store_id, part_id, delta)
        raise module.StockError("Injected failure after stock update")

    return_id = create(manager1, returned_order)
    approve(manager1, return_id)
    before = snapshot(db, returned_order)

    monkeypatch.setattr(module, "adjust_stock", fail_after_stock_change)
    response = change(manager1, return_id, "Refunded")

    assert response.status_code == 409
    assert snapshot(db, returned_order) == before


def test_discount_rounding_preserves_exact_line_total(
    manager1, db, returned_order
):
    # Prepare a discounted purchase: three units total $29.99.
    db.execute(
        """
        UPDATE order_line
        SET unit_price = 10, line_discount = 0.01
        WHERE order_id = %s AND part_id = 1
        """,
        (returned_order,),
    )
    db.execute(
        """
        UPDATE payment
        SET amount = (
            SELECT order_total FROM customer_order WHERE order_id = %s
        )
        WHERE order_id = %s
        """,
        (returned_order, returned_order),
    )

    amounts = []
    for committed in range(3):
        return_id = create(manager1, returned_order, expected=committed)
        approve(manager1, return_id)
        response = change(manager1, return_id, "Refunded")
        assert response.status_code == 200, response.get_json()
        amounts.append(Decimal(response.get_json()["refund_amount"]))

    assert amounts == [Decimal("10.00"), Decimal("9.99"), Decimal("10.00")]
    assert sum(amounts) == Decimal("29.99")


def test_concurrent_refunds_restore_stock_once(app, manager1, db, returned_order):
    return_id = create(manager1, returned_order)
    approve(manager1, return_id)
    before_stock = stock(db)
    barrier = Barrier(2)

    def refund():
        with app.test_client() as client:
            with client.session_transaction() as session:
                session["account_type"] = "employee"
                session["employee_id"] = 1
                session["role"] = "Manager"
                session["store_id"] = 1

            barrier.wait(timeout=10)
            response = change(client, return_id, "Refunded")
            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(refund) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]

    assert all(code == 200 for code, _ in results), results
    assert sorted(data["already_processed"] for _, data in results) == [
        False, True
    ]
    assert stock(db) == before_stock + 1

    recorded = db.execute(
        """
        SELECT return_status, refund_amount
        FROM part_return WHERE return_id = %s
        """,
        (return_id,),
    ).fetchone()
    assert recorded[0] == "Refunded"
    assert recorded[1] > 0