# A3 inventory + A5 low-stock report + shared stock helper

import threading

import pytest

from inventory_helpers import (
    InsufficientStock, NoInventoryRecord, adjust_stock, adjust_stock_many)


def qty(db, store, part):
    return db.execute(
        "SELECT quantity_on_hand FROM inventory WHERE store_id=%s AND part_id=%s",
        (store, part)).fetchone()[0]


def adjust(client, store, part, delta):
    return client.post("/api/inventory/adjustments",
                       json={"store_id": store, "part_id": part, "delta": delta})


def test_two_stores_update_independently(clerk1, clerk2, db):
    a, b = qty(db, 1, 1), qty(db, 2, 1)
    assert adjust(clerk1, 1, 1, 3).status_code == 200
    assert qty(db, 1, 1) == a + 3 and qty(db, 2, 1) == b
    assert adjust(clerk2, 2, 1, -1).status_code == 200
    assert qty(db, 2, 1) == b - 1


def test_zero_allowed_negative_rejected(clerk2, db):
    assert adjust(clerk2, 2, 5, 0).status_code == 400  # zero delta is a no-op
    start = qty(db, 2, 1)
    assert adjust(clerk2, 2, 1, -start).status_code == 200 and qty(db, 2, 1) == 0
    assert adjust(clerk2, 2, 1, -1).status_code == 409 and qty(db, 2, 1) == 0


def test_nonexistent_pair(clerk2):
    assert adjust(clerk2, 2, 6, 1).status_code == 404  # part 6 not stocked at store 2


def test_clerk_cannot_touch_other_store(clerk1, admin, db):
    assert adjust(clerk1, 2, 1, 1).status_code == 403
    assert clerk1.get("/api/inventory?store_id=2").status_code == 403
    assert adjust(admin, 2, 1, 1).status_code == 200


def test_unauthenticated(anon, customer):
    for c in (anon, customer):
        assert c.get("/api/inventory").status_code == 401
        assert adjust(c, 1, 1, 1).status_code == 401


def test_terminated_employee_blocked(terminated):
    assert terminated.get("/api/inventory").status_code == 403


def test_create_record_vs_adjust(manager2, db):
    r = manager2.post("/api/inventory", json={"store_id": 2, "part_id": 6, "quantity_on_hand": 4})
    assert r.status_code == 201 and qty(db, 2, 6) == 4
    assert manager2.post("/api/inventory", json={"store_id": 2, "part_id": 6}).status_code == 409


def test_clerk_cannot_create_record(clerk2):
    assert clerk2.post("/api/inventory", json={"store_id": 2, "part_id": 6}).status_code == 403


def test_update_details(manager1, db):
    r = manager1.patch("/api/inventory/1/1", json={"reorder_level": 50, "shelf_location": "Z-1"})
    assert r.status_code == 200
    assert manager1.patch("/api/inventory/1/1", json={"reorder_level": -1}).status_code == 400
    assert manager1.patch("/api/inventory/1/6001", json={"reorder_level": 1}).status_code == 404


def test_listing_scoped_to_store(clerk1):
    rows = clerk1.get("/api/inventory").get_json()
    assert rows and {r["store_id"] for r in rows} == {1}


def test_concurrent_adjustments_never_oversell(db):
    import os
    import psycopg
    start = qty(db, 1, 3)
    errors, ok = [], []

    def worker():
        try:
            with psycopg.connect(
                host=os.getenv("DB_HOST", "localhost"),
                dbname=os.environ["DB_NAME"],
                user=os.getenv("DB_USER", "postgres"),
                password=os.getenv("DB_PASSWORD")) as conn:
                adjust_stock(conn, 1, 3, -1)
                ok.append(1)
        except InsufficientStock:
            errors.append(1)

    threads = [threading.Thread(target=worker) for _ in range(start + 10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(ok) == start and len(errors) == 10 and qty(db, 1, 3) == 0


def test_helper_many_is_all_or_nothing(db):
    before = (qty(db, 1, 1), qty(db, 1, 2))
    with pytest.raises(InsufficientStock):
        with db.transaction():  # caller owns the transaction
            adjust_stock_many(db, 1, [(1, -1), (2, -10**6)])
    assert (qty(db, 1, 1), qty(db, 1, 2)) == before
    with pytest.raises(NoInventoryRecord):
        adjust_stock(db, 2, 6, 1)


def test_low_stock_report(clerk1):
    items = clerk1.get("/api/reports/low-stock").get_json()["items"]
    ids = {i["part_id"] for i in items}
    assert {5, 6} <= ids  # 4<=5 and 3<=4 at store 1
    assert all(i["quantity_on_hand"] <= i["reorder_level"] for i in items)
    assert 11 not in ids  # discontinued parts are not reordered
