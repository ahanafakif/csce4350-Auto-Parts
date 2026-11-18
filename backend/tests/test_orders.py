from decimal import Decimal
from uuid import uuid4
import pytest


def checkout_request():
    return {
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
    }


def snapshot(db):
    """Capture records and stock to detect partial changes."""
    return {
        "orders": db.execute(
            "SELECT * FROM customer_order ORDER BY order_id"
        ).fetchall(),
        "lines": db.execute(
            "SELECT * FROM order_line ORDER BY order_id, part_id"
        ).fetchall(),
        "payments": db.execute(
            "SELECT * FROM payment ORDER BY payment_id"
        ).fetchall(),
        "inventory": db.execute(
            "SELECT * FROM inventory ORDER BY store_id, part_id"
        ).fetchall(),
    }


def test_successful_order(customer, db):
    payload = checkout_request()

    # Ensure this test does not depend on the calendar date.
    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    prices = dict(db.execute(
        "SELECT part_id, list_price FROM part WHERE part_id IN (1, 3)"
    ).fetchall())

    expected = prices[1] * 2 + prices[3]

    before_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    before_orders = db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0]

    response = customer.post("/api/orders", json=payload)

    assert response.status_code == 201, response.get_json()
    result = response.get_json()
    order_id = result["order_id"]

    assert Decimal(result["order_total"]) == expected
    assert result["order_status"] == "Paid"
    assert result["simulated"] is True

    order = db.execute(
        """
        SELECT customer_id, store_id, order_status, order_total
        FROM customer_order WHERE order_id = %s
        """,
        (order_id,),
    ).fetchone()

    assert order == (1, 1, "Paid", expected)

    lines = db.execute(
        """
        SELECT part_id, quantity, unit_price, line_total
        FROM order_line
        WHERE order_id = %s
        ORDER BY part_id
        """,
        (order_id,),
    ).fetchall()

    assert lines == [
        (1, 2, prices[1], prices[1] * 2),
        (3, 1, prices[3], prices[3]),
    ]

    payment = db.execute(
        """
        SELECT payment_method_id, amount, payment_status,
               authorization_code
        FROM payment WHERE order_id = %s
        """,
        (order_id,),
    ).fetchone()

    assert payment[:3] == (1, expected, "Captured")
    assert payment[3].startswith("SIM-")

    after_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    assert after_stock[1] == before_stock[1] - 2
    assert after_stock[3] == before_stock[3] - 1

    assert db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0] == before_orders + 1


@pytest.mark.parametrize(
    "scenario, expected_status",
    [
        ("declined", 409),
        ("insufficient_stock", 409),
        ("other_customer_card", 404),
        ("expired_card", 400),
        ("missing_inventory", 409),
        ("duplicate_part", 400),
    ],
)
def test_rejected_order_changes_nothing(
    customer, db, scenario, expected_status
):
    payload = checkout_request()

    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    if scenario == "declined":
        payload["payment"] = "decline"

    elif scenario == "insufficient_stock":
        # Part 1 is deducted first; failure on part 3 must undo it.
        db.execute(
            """
            UPDATE inventory SET quantity_on_hand = 0
            WHERE store_id = 1 AND part_id = 3
            """
        )

    elif scenario == "other_customer_card":
        payload["payment_method_id"] = db.execute(
            """
            SELECT payment_method_id
            FROM customer_payment_method
            WHERE customer_id <> 1
            ORDER BY payment_method_id
            LIMIT 1
            """
        ).fetchone()[0]

    elif scenario == "expired_card":
        db.execute(
            """
            UPDATE customer_payment_method
            SET exp_year = 2026, exp_month = 1
            WHERE payment_method_id = 1
            """
        )

    elif scenario == "missing_inventory":
        payload["store_id"] = 2
        payload["items"] = [
            {"part_id": 1, "quantity": 1},
            {"part_id": 6, "quantity": 1},
        ]

    elif scenario == "duplicate_part":
        payload["items"].append({"part_id": 1, "quantity": 1})

    before = snapshot(db)
    response = customer.post("/api/orders", json=payload)

    assert response.status_code == expected_status, response.get_json()
    assert "error" in response.get_json()
    assert snapshot(db) == before


def test_anonymous_order_rejected(anon, db):
    before = snapshot(db)

    response = anon.post("/api/orders", json=checkout_request())

    assert response.status_code == 401
    assert snapshot(db) == before


def test_concurrent_buyers_cannot_oversell(app, db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    # Leave just one unit available in the disposable test database.
    db.execute(
        """
        UPDATE inventory
        SET quantity_on_hand = 1
        WHERE store_id = 1 AND part_id = 1
        """
    )

    # Find one saved card for each of two different customers.
    cards = db.execute(
        """
        SELECT DISTINCT ON (customer_id)
               customer_id, payment_method_id
        FROM customer_payment_method
        ORDER BY customer_id, payment_method_id
        LIMIT 2
        """
    ).fetchall()

    assert len(cards) == 2

    for customer_id, method_id in cards:
        db.execute(
            """
            UPDATE customer_payment_method
            SET exp_year = 9999
            WHERE payment_method_id = %s
            """,
            (method_id,),
        )

    before_orders = db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0]

    before_payments = db.execute(
        "SELECT COUNT(*) FROM payment"
    ).fetchone()[0]

    before_lines = db.execute(
        "SELECT COUNT(*) FROM order_line"
    ).fetchone()[0]

    price = db.execute(
        "SELECT list_price FROM part WHERE part_id = 1"
    ).fetchone()[0]

    start = Barrier(2)

    def buy(card):
        customer_id, method_id = card

        # Each buyer needs an independent client and login session.
        with app.test_client() as client:
            with client.session_transaction() as session:
                session["account_type"] = "customer"
                session["customer_id"] = customer_id

            payload = checkout_request()
            payload["payment_method_id"] = method_id
            payload["items"] = [{"part_id": 1, "quantity": 1}]

            start.wait(timeout=10)

            response = client.post("/api/orders", json=payload)

            return (
                customer_id,
                response.status_code,
                response.get_json(),
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(buy, cards))

    assert sorted(result[1] for result in results) == [201, 409], results

    winner = next(result for result in results if result[1] == 201)
    loser = next(result for result in results if result[1] == 409)

    assert "stock" in loser[2]["error"].lower()

    remaining = db.execute(
        """
        SELECT quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id = 1
        """
    ).fetchone()[0]

    assert remaining == 0

    assert db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0] == before_orders + 1

    assert db.execute(
        "SELECT COUNT(*) FROM payment"
    ).fetchone()[0] == before_payments + 1

    assert db.execute(
        "SELECT COUNT(*) FROM order_line"
    ).fetchone()[0] == before_lines + 1

    order = db.execute(
        """
        SELECT customer_id, order_status, order_total
        FROM customer_order
        WHERE order_id = %s
        """,
        (winner[2]["order_id"],),
    ).fetchone()

    assert order == (winner[0], "Paid", price)

def test_repeated_request_returns_existing_order(customer, db):
    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    payload = checkout_request()

    first = customer.post("/api/orders", json=payload)
    assert first.status_code == 201, first.get_json()

    after_first = snapshot(db)

    second = customer.post("/api/orders", json=payload)

    assert second.status_code == 200, second.get_json()
    assert second.get_json() == first.get_json()
    assert snapshot(db) == after_first

    saved = db.execute(
        """
        SELECT order_id, response_body
        FROM checkout_request
        WHERE customer_id = 1 AND request_id = %s
        """,
        (payload["request_id"],),
    ).fetchone()

    assert saved[0] == first.get_json()["order_id"]
    assert saved[1] == first.get_json()


def test_reused_request_id_with_changed_cart_is_rejected(customer, db):
    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    payload = checkout_request()

    first = customer.post("/api/orders", json=payload)
    assert first.status_code == 201, first.get_json()

    after_first = snapshot(db)

    # Keep the same request ID but change the purchase.
    payload["items"][0]["quantity"] += 1

    second = customer.post("/api/orders", json=payload)

    assert second.status_code == 409, second.get_json()
    assert snapshot(db) == after_first

def test_simultaneous_same_request_creates_one_order(app, db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    db.execute(
        """
        UPDATE customer_payment_method
        SET exp_year = 9999
        WHERE payment_method_id = 1
        """
    )

    # Both requests intentionally use the same request ID and contents.
    payload = checkout_request()

    before_orders = db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0]

    before_payments = db.execute(
        "SELECT COUNT(*) FROM payment"
    ).fetchone()[0]

    before_lines = db.execute(
        "SELECT COUNT(*) FROM order_line"
    ).fetchone()[0]

    before_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    start = Barrier(2)

    def submit():
        with app.test_client() as client:
            with client.session_transaction() as session:
                session["account_type"] = "customer"
                session["customer_id"] = 1

            start.wait(timeout=10)

            response = client.post("/api/orders", json=payload)
            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]

    assert sorted(status for status, _ in results) == [200, 201], results
    assert results[0][1] == results[1][1]

    assert db.execute(
        "SELECT COUNT(*) FROM customer_order"
    ).fetchone()[0] == before_orders + 1

    assert db.execute(
        "SELECT COUNT(*) FROM payment"
    ).fetchone()[0] == before_payments + 1

    assert db.execute(
        "SELECT COUNT(*) FROM order_line"
    ).fetchone()[0] == before_lines + 2

    after_stock = dict(db.execute(
        """
        SELECT part_id, quantity_on_hand
        FROM inventory
        WHERE store_id = 1 AND part_id IN (1, 3)
        """
    ).fetchall())

    assert after_stock[1] == before_stock[1] - 2
    assert after_stock[3] == before_stock[3] - 1

    saved_requests = db.execute(
        """
        SELECT order_id, response_body
        FROM checkout_request
        WHERE customer_id = 1 AND request_id = %s
        """,
        (payload["request_id"],),
    ).fetchall()

    assert len(saved_requests) == 1
    assert saved_requests[0][0] == results[0][1]["order_id"]
    assert saved_requests[0][1] == results[0][1]