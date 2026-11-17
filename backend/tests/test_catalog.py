# A1 catalog search/detail and A2 part maintenance

NEW_PART = {
    "part_number": "TST-0001", "part_name": "Test Wiper", "category": "Wipers",
    "condition": "New", "list_price": "9.99", "supplier_id": 1,
}


def names(resp):
    return [p["part_number"] for p in resp.get_json()]


def test_exact_part_number_ranked_first(anon):
    assert names(anon.get("/api/parts?q=BRK-1042"))[0] == "BRK-1042"


def test_search_is_case_insensitive(anon):
    assert "BRK-1042" in names(anon.get("/api/parts?q=brk-1042"))
    assert "BRK-1042" in names(anon.get("/api/parts?q=CERAMIC"))


def test_search_wildcards_are_literal(anon):
    assert anon.get("/api/parts?q=%25").get_json() == []


def test_same_part_different_store_counts(anon):
    s1 = {p["part_id"]: p for p in anon.get("/api/parts?store_id=1").get_json()}
    s2 = {p["part_id"]: p for p in anon.get("/api/parts?store_id=2").get_json()}
    assert s1[1]["quantity_on_hand"] != s2[1]["quantity_on_hand"]


def test_unstocked_differs_from_zero(anon):
    s2 = {p["part_id"]: p for p in anon.get("/api/parts?store_id=2").get_json()}
    assert s2[6]["stocked"] is False and s2[6]["quantity_on_hand"] is None
    assert s2[5]["stocked"] is True and s2[5]["quantity_on_hand"] == 0


def test_discontinued_hidden_from_public_visible_to_staff(anon, manager1):
    assert "11" not in [str(p["part_id"]) for p in anon.get("/api/parts").get_json()]
    assert anon.get("/api/parts/11").status_code == 404
    staff = manager1.get("/api/parts?include_discontinued=1").get_json()
    assert any(p["part_id"] == 11 and p["is_discontinued"] for p in staff)
    assert manager1.get("/api/parts/11").status_code == 200


def test_detail_lists_all_stores(anon):
    stock = anon.get("/api/parts/6").get_json()["stock"]
    assert len(stock) == 2
    assert {s["stocked"] for s in stock} == {True, False}
    assert all(s["shelf_location"] is None for s in stock)  # staff-only


def test_create_part(manager1):
    r = manager1.post("/api/parts", json=NEW_PART)
    assert r.status_code == 201
    assert manager1.get(f"/api/parts/{r.get_json()['part_id']}").status_code == 200


def test_duplicate_part_number(manager1):
    assert manager1.post("/api/parts", json={**NEW_PART, "part_number": "BRK-1042"}).status_code == 409


def test_nonpositive_price(manager1):
    for bad in ("0", "-5", "abc", None):
        assert manager1.post("/api/parts", json={**NEW_PART, "list_price": bad}).status_code == 400


def test_missing_or_bad_supplier(manager1):
    no_sup = {k: v for k, v in NEW_PART.items() if k != "supplier_id"}
    assert manager1.post("/api/parts", json=no_sup).status_code == 400
    assert manager1.post("/api/parts", json={**NEW_PART, "supplier_id": 999}).status_code == 400


def test_bad_condition(manager1):
    assert manager1.post("/api/parts", json={**NEW_PART, "condition": "Used"}).status_code == 400


def test_unauthorized_edit(anon, customer, clerk1):
    for client, code in ((anon, 401), (customer, 401), (clerk1, 403)):
        assert client.post("/api/parts", json=NEW_PART).status_code == code
        assert client.patch("/api/parts/1", json={"list_price": "1.00"}).status_code == code


def test_price_change_keeps_old_order_price(manager1, db):
    before = db.execute(
        "SELECT unit_price FROM order_line ORDER BY order_id, part_id LIMIT 1"
    ).fetchone()[0]
    part_id = db.execute(
        "SELECT part_id FROM order_line ORDER BY order_id, part_id LIMIT 1"
    ).fetchone()[0]
    assert manager1.patch(f"/api/parts/{part_id}", json={"list_price": "999.00"}).status_code == 200
    after = db.execute(
        "SELECT unit_price FROM order_line ORDER BY order_id, part_id LIMIT 1"
    ).fetchone()[0]
    assert before == after


def test_discontinue_does_not_delete(manager1, db):
    assert manager1.patch("/api/parts/1", json={"is_discontinued": True}).status_code == 200
    assert db.execute("SELECT is_discontinued FROM part WHERE part_id = 1").fetchone()[0] is True
