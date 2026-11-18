import pytest


@pytest.mark.parametrize(
    "actor, expected_store",
    [
        ("manager1", 1),
        ("clerk1", 1),
        ("manager2", 2),
        ("clerk2", 2),
    ],
)
def test_employee_sees_only_own_store(request, db, actor, expected_store):
    client = request.getfixturevalue(actor)

    response = client.get("/api/admin/orders")

    assert response.status_code == 200
    data = response.get_json()

    expected_ids = {
        row[0]
        for row in db.execute(
            "SELECT order_id FROM customer_order WHERE store_id = %s",
            (expected_store,),
        ).fetchall()
    }

    assert expected_ids
    assert {order["order_id"] for order in data} == expected_ids
    assert all(order["store_id"] == expected_store for order in data)


@pytest.mark.parametrize("actor", ["manager1", "clerk1"])
def test_employee_cannot_request_another_store(request, actor):
    client = request.getfixturevalue(actor)

    response = client.get("/api/admin/orders?store_id=2")

    assert response.status_code == 403


def test_admin_can_see_all_stores(admin, db):
    response = admin.get("/api/admin/orders")

    assert response.status_code == 200

    expected_ids = {
        row[0]
        for row in db.execute(
            "SELECT order_id FROM customer_order"
        ).fetchall()
    }

    assert {
        order["order_id"] for order in response.get_json()
    } == expected_ids


def test_admin_can_filter_by_store(admin, db):
    response = admin.get("/api/admin/orders?store_id=2")

    assert response.status_code == 200

    expected_ids = {
        row[0]
        for row in db.execute(
            "SELECT order_id FROM customer_order WHERE store_id = 2"
        ).fetchall()
    }

    assert {
        order["order_id"] for order in response.get_json()
    } == expected_ids


def test_status_filter_preserves_store_restriction(manager1, db):
    response = manager1.get("/api/admin/orders?status=Paid")

    assert response.status_code == 200

    expected_ids = {
        row[0]
        for row in db.execute(
            """
            SELECT order_id FROM customer_order
            WHERE store_id = 1 AND order_status = 'Paid'
            """
        ).fetchall()
    }

    assert {
        order["order_id"] for order in response.get_json()
    } == expected_ids


@pytest.mark.parametrize("actor", ["anon", "customer"])
def test_nonemployees_are_rejected(request, actor):
    client = request.getfixturevalue(actor)

    assert client.get("/api/admin/orders").status_code == 401


def test_terminated_employee_is_rejected(terminated):
    assert terminated.get("/api/admin/orders").status_code == 403


@pytest.mark.parametrize(
    "query",
    ["store_id=abc", "store_id=0", "status=Invalid"],
)
def test_invalid_filters_are_rejected(admin, query):
    response = admin.get(f"/api/admin/orders?{query}")

    assert response.status_code == 400