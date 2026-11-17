# A4 supplier purchase orders and A5 receiving

LINE = {"part_id": 1, "quantity_ordered": 5, "unit_cost": "30.00"}  # part 1 -> supplier 1


def new_order(client, **over):
    body = {"store_id": 1, "supplier_id": 1, "lines": [LINE], **over}
    return client.post("/api/store-orders", json=body)


def receive(client, order_id, lines):
    return client.post(f"/api/store-orders/{order_id}/receive", json={"lines": lines})


def qty(db, store, part):
    return db.execute(
        "SELECT quantity_on_hand FROM inventory WHERE store_id=%s AND part_id=%s",
        (store, part)).fetchone()[0]


def line_state(db, order_id, part):
    return db.execute(
        "SELECT quantity_received FROM store_order_line WHERE store_order_id=%s AND part_id=%s",
        (order_id, part)).fetchone()[0]


def status(db, order_id):
    return db.execute(
        "SELECT store_order_status FROM store_order WHERE store_order_id=%s",
        (order_id,)).fetchone()[0]


def submit(client, order_id):
    return client.patch(f"/api/store-orders/{order_id}/status", json={"status": "Submitted"})


# ---- creation ----
def test_create_persists_lines_and_status(manager1):
    r = new_order(manager1)
    assert r.status_code == 201
    detail = manager1.get(f"/api/store-orders/{r.get_json()['store_order_id']}").get_json()
    assert detail["store_order_status"] == "Open"
    assert [(l["part_id"], l["quantity_ordered"]) for l in detail["lines"]] == [(1, 5)]


def test_empty_order(manager1):
    assert new_order(manager1, lines=[]).status_code == 400


def test_wrong_supplier_for_part(manager1):
    assert new_order(manager1, supplier_id=2).status_code == 400


def test_duplicate_part_lines(manager1):
    assert new_order(manager1, lines=[LINE, LINE]).status_code == 400


def test_bad_quantity_or_cost(manager1):
    assert new_order(manager1, lines=[{**LINE, "quantity_ordered": 0}]).status_code == 400
    assert new_order(manager1, lines=[{**LINE, "unit_cost": "-1"}]).status_code == 400


def test_unauthorized_store(manager1, admin):
    assert new_order(manager1, store_id=2).status_code == 403
    assert new_order(admin, store_id=2).status_code == 201


def test_clerk_and_anonymous_cannot_create(clerk1, anon, customer):
    assert new_order(clerk1).status_code == 403
    assert new_order(anon).status_code == 401
    assert new_order(customer).status_code == 401


def test_order_scoped_to_store(manager1, manager2):
    oid = new_order(manager1).get_json()["store_order_id"]
    assert manager2.get(f"/api/store-orders/{oid}").status_code == 404


# ---- status ----
def test_status_transitions(manager1, db):
    oid = new_order(manager1).get_json()["store_order_id"]
    assert manager1.patch(f"/api/store-orders/{oid}/status", json={"status": "Received"}).status_code == 409
    assert submit(manager1, oid).status_code == 200
    stop = manager1.patch(f"/api/store-orders/{oid}/status", json={"status": "Stopped"})
    assert stop.status_code == 200 and status(db, oid) == "Stopped"
    assert submit(manager1, oid).status_code == 200  # resume


def test_cancel_blocked_after_receipt(manager1):
    r = receive(manager1, 4, [{"part_id": 9, "quantity_received_now": 1, "expected_received_so_far": 6}])
    assert r.status_code == 200
    manager1.patch("/api/store-orders/4/status", json={"status": "Stopped"})
    assert manager1.patch("/api/store-orders/4/status", json={"status": "Cancelled"}).status_code == 409


# ---- receiving ----
def test_partial_receipt_raises_stock(manager1, db):
    oid = new_order(manager1).get_json()["store_order_id"]
    submit(manager1, oid)
    before = qty(db, 1, 1)
    r = receive(manager1, oid, [{"part_id": 1, "quantity_received_now": 2, "expected_received_so_far": 0}])
    assert r.status_code == 200
    assert r.get_json()["store_order_status"] == "Partially Received"
    assert qty(db, 1, 1) == before + 2 and line_state(db, oid, 1) == 2
    r = receive(manager1, oid, [{"part_id": 1, "quantity_received_now": 3, "expected_received_so_far": 2}])
    assert r.get_json()["store_order_status"] == "Received"
    assert qty(db, 1, 1) == before + 5


def test_duplicate_submission_does_not_double_add(manager1, db):
    oid = new_order(manager1).get_json()["store_order_id"]
    submit(manager1, oid)
    before = qty(db, 1, 1)
    body = [{"part_id": 1, "quantity_received_now": 2, "expected_received_so_far": 0}]
    assert receive(manager1, oid, body).status_code == 200
    assert receive(manager1, oid, body).status_code == 409
    assert qty(db, 1, 1) == before + 2


def test_over_receipt(manager1, db):
    oid = new_order(manager1).get_json()["store_order_id"]
    submit(manager1, oid)
    r = receive(manager1, oid, [{"part_id": 1, "quantity_received_now": 6, "expected_received_so_far": 0}])
    assert r.status_code == 409 and line_state(db, oid, 1) == 0


def test_cannot_receive_stopped_or_open_or_received(manager2, manager1, db):
    body = [{"part_id": 11, "quantity_received_now": 1, "expected_received_so_far": 0}]
    assert receive(manager2, 3, body).status_code == 409       # Stopped
    oid = new_order(manager1).get_json()["store_order_id"]
    assert receive(manager1, oid, [{"part_id": 1, "quantity_received_now": 1,
                                    "expected_received_so_far": 0}]).status_code == 409  # Open
    body = [{"part_id": 5, "quantity_received_now": 1, "expected_received_so_far": 10}]
    assert receive(manager1, 1, body).status_code == 409       # Received


def test_multi_line_rollback_when_one_line_invalid(manager2, db):
    # order 2 (store 2, Submitted): parts 7 and 1
    before = (qty(db, 2, 7), qty(db, 2, 1))
    r = receive(manager2, 2, [
        {"part_id": 7, "quantity_received_now": 3, "expected_received_so_far": 0},
        {"part_id": 1, "quantity_received_now": 999, "expected_received_so_far": 0},
    ])
    assert r.status_code == 409
    assert (qty(db, 2, 7), qty(db, 2, 1)) == before
    assert line_state(db, 2, 7) == 0 and status(db, 2) == "Submitted"


def test_multi_line_receipt(manager2, db):
    r = receive(manager2, 2, [
        {"part_id": 7, "quantity_received_now": 12, "expected_received_so_far": 0},
        {"part_id": 1, "quantity_received_now": 20, "expected_received_so_far": 0},
    ])
    assert r.status_code == 200 and r.get_json()["store_order_status"] == "Received"


def test_receiving_creates_missing_inventory_row(manager1, db):
    # part 7 is supplied by supplier 1; store 1 has it, so use a fresh part
    manager1.post("/api/parts", json={"part_number": "NEW-1", "part_name": "New",
        "category": "Misc", "condition": "New", "list_price": "5", "supplier_id": 1})
    pid = db.execute("SELECT part_id FROM part WHERE part_number='NEW-1'").fetchone()[0]
    oid = new_order(manager1, lines=[{"part_id": pid, "quantity_ordered": 4, "unit_cost": "2"}]).get_json()["store_order_id"]
    submit(manager1, oid)
    assert receive(manager1, oid, [{"part_id": pid, "quantity_received_now": 4, "expected_received_so_far": 0}]).status_code == 200
    assert qty(db, 1, pid) == 4


def test_clerk_can_receive_only_own_store(clerk1, clerk2):
    body = [{"part_id": 9, "quantity_received_now": 1, "expected_received_so_far": 6}]
    assert receive(clerk1, 4, body).status_code == 200
    assert receive(clerk2, 4, body).status_code == 404


def test_low_stock_clears_after_receipt(manager1, db):
    ids = lambda: {i["part_id"] for i in manager1.get("/api/reports/low-stock").get_json()["items"]}
    assert 9 not in ids()
    db.execute("UPDATE inventory SET quantity_on_hand = 1 WHERE store_id=1 AND part_id=9")
    assert 9 in ids()
    assert receive(manager1, 4, [{"part_id": 9, "quantity_received_now": 4,
                                  "expected_received_so_far": 6}]).status_code == 200
    assert 9 not in ids()
