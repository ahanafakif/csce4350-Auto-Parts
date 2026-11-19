from collections import Counter
from uuid import uuid4

import pytest


def employee_snapshot(db):
    return db.execute(
        "SELECT * FROM employee ORDER BY employee_id"
    ).fetchall()


def employee_payload(db, employee_id):
    row = db.execute(
        """
        SELECT first_name, last_name, job_title, department,
               username, email, phone, store_id, role
        FROM employee
        WHERE employee_id = %s
        """,
        (employee_id,),
    ).fetchone()

    keys = [
        "first_name", "last_name", "job_title", "department",
        "username", "email", "phone", "store_id", "role",
    ]
    data = dict(zip(keys, row))
    data["email"] = data["email"] or ""
    data["phone"] = data["phone"] or ""
    return data


def new_employee(store_id, role="Clerk"):
    unique = uuid4().hex[:12]
    return {
        "first_name": "Permission",
        "last_name": "Test",
        "job_title": "Sales Associate",
        "department": "Sales",
        "username": f"test_{unique}",
        "password": "TestPassword123!",
        "email": f"{unique}@example.com",
        "phone": "",
        "store_id": store_id,
        "role": role,
    }


@pytest.mark.parametrize(
    "actor, store_id",
    [("manager1", 1), ("manager2", 2), ("admin", None)],
)
def test_employee_list_respects_store_scope(request, db, actor, store_id):
    client = request.getfixturevalue(actor)
    response = client.get("/api/employees")
    assert response.status_code == 200, response.get_json()

    rows = response.get_json()
    expected_ids = {
        row[0]
        for row in db.execute(
            """
            SELECT employee_id FROM employee
            WHERE (%s OR store_id = %s)
            """,
            (store_id is None, store_id),
        ).fetchall()
    }

    assert {row["employee_id"] for row in rows} == expected_ids
    assert all("password_hash" not in row for row in rows)


@pytest.mark.parametrize(
    "actor, store_id",
    [("manager1", 1), ("manager2", 2), ("admin", None)],
)
def test_employee_report_respects_store_scope(request, db, actor, store_id):
    client = request.getfixturevalue(actor)
    response = client.get("/api/employees/status-report")
    assert response.status_code == 200, response.get_json()

    expected = Counter(
        db.execute(
            """
            SELECT store_id, employment_status
            FROM employee
            WHERE (%s OR store_id = %s)
            """,
            (store_id is None, store_id),
        ).fetchall()
    )
    actual = {
        (row["store_id"], row["employment_status"]): row["employee_count"]
        for row in response.get_json()
    }
    assert actual == dict(expected)


@pytest.mark.parametrize("actor, store_id", [("manager1", 1), ("manager2", 2)])
def test_manager_can_create_employee_in_own_store(request, db, actor, store_id):
    client = request.getfixturevalue(actor)
    response = client.post("/api/employees", json=new_employee(store_id))
    assert response.status_code == 201, response.get_json()

    row = db.execute(
        "SELECT store_id, role FROM employee WHERE employee_id = %s",
        (response.get_json()["employee_id"],),
    ).fetchone()
    assert row == (store_id, "Clerk")


@pytest.mark.parametrize("actor, other_store", [("manager1", 2), ("manager2", 1)])
def test_manager_cannot_create_employee_in_other_store(
    request, db, actor, other_store
):
    client = request.getfixturevalue(actor)
    before = employee_snapshot(db)

    response = client.post("/api/employees", json=new_employee(other_store))
    assert response.status_code == 403
    assert employee_snapshot(db) == before


@pytest.mark.parametrize("store_id", [1, 2])
def test_admin_can_create_employee_in_either_store(admin, db, store_id):
    response = admin.post("/api/employees", json=new_employee(store_id))
    assert response.status_code == 201, response.get_json()

    assert db.execute(
        "SELECT store_id FROM employee WHERE employee_id = %s",
        (response.get_json()["employee_id"],),
    ).fetchone()[0] == store_id


@pytest.mark.parametrize("actor, employee_id", [("manager1", 2), ("manager2", 5)])
def test_manager_can_edit_own_store_employee(request, db, actor, employee_id):
    client = request.getfixturevalue(actor)
    data = employee_payload(db, employee_id)
    data["job_title"] = "Updated Sales Associate"

    response = client.patch(f"/api/employees/{employee_id}", json=data)
    assert response.status_code == 200, response.get_json()

    assert db.execute(
        "SELECT job_title FROM employee WHERE employee_id = %s",
        (employee_id,),
    ).fetchone()[0] == "Updated Sales Associate"


@pytest.mark.parametrize(
    "actor, employee_id, destination_store",
    [
        ("manager1", 5, 2),  # Edit another store's employee.
        ("manager1", 5, 1),  # Move another store's employee into own store.
        ("manager1", 2, 2),  # Move own employee to another store.
        ("manager2", 2, 1),
        ("manager2", 2, 2),
        ("manager2", 5, 1),
    ],
)
def test_manager_cannot_edit_or_transfer_across_stores(
    request, db, actor, employee_id, destination_store
):
    client = request.getfixturevalue(actor)
    data = employee_payload(db, employee_id)
    data["store_id"] = destination_store
    data["job_title"] = "Blocked Change"
    before = employee_snapshot(db)

    response = client.patch(f"/api/employees/{employee_id}", json=data)
    assert response.status_code == 403
    assert employee_snapshot(db) == before


def test_admin_can_transfer_employee_between_stores(admin, db):
    data = employee_payload(db, 2)
    data["store_id"] = 2

    response = admin.patch("/api/employees/2", json=data)
    assert response.status_code == 200, response.get_json()
    assert db.execute(
        "SELECT store_id FROM employee WHERE employee_id = 2"
    ).fetchone()[0] == 2


@pytest.mark.parametrize(
    "actor, employee_id, expected",
    [
        ("manager1", 2, 200),
        ("manager1", 5, 403),
        ("manager2", 5, 200),
        ("manager2", 2, 403),
        ("admin", 2, 200),
        ("admin", 5, 200),
    ],
)
def test_status_changes_respect_store_scope(
    request, db, actor, employee_id, expected
):
    client = request.getfixturevalue(actor)
    before = employee_snapshot(db)

    response = client.patch(
        f"/api/employees/{employee_id}/status",
        json={"employment_status": "On Leave"},
    )
    assert response.status_code == expected, response.get_json()

    if expected == 403:
        assert employee_snapshot(db) == before
    else:
        assert db.execute(
            "SELECT employment_status FROM employee WHERE employee_id = %s",
            (employee_id,),
        ).fetchone()[0] == "On Leave"


@pytest.mark.parametrize(
    "operation", ["create_admin", "promote", "edit_admin", "deactivate_admin"]
)
def test_manager_cannot_manage_admin_accounts(manager1, db, operation):
    before = employee_snapshot(db)

    if operation == "create_admin":
        response = manager1.post(
            "/api/employees", json=new_employee(1, role="Admin")
        )
    elif operation == "promote":
        data = employee_payload(db, 2)
        data["role"] = "Admin"
        response = manager1.patch("/api/employees/2", json=data)
    elif operation == "edit_admin":
        data = employee_payload(db, 7)
        data["job_title"] = "Blocked Change"
        response = manager1.patch("/api/employees/7", json=data)
    else:
        response = manager1.patch(
            "/api/employees/7/status",
            json={"employment_status": "Terminated"},
        )

    assert response.status_code == 403
    assert employee_snapshot(db) == before


@pytest.mark.parametrize("actor, employee_id", [("manager1", 1), ("admin", 7)])
def test_employee_cannot_deactivate_self(request, db, actor, employee_id):
    client = request.getfixturevalue(actor)
    before = employee_snapshot(db)

    response = client.patch(
        f"/api/employees/{employee_id}/status",
        json={"employment_status": "Terminated"},
    )
    assert response.status_code == 403
    assert employee_snapshot(db) == before


@pytest.mark.parametrize(
    "actor, expected",
    [
        ("clerk1", 403),
        ("customer", 401),
        ("anon", 401),
        ("terminated", 403),
    ],
)
@pytest.mark.parametrize("operation", ["list", "report", "create", "edit", "status"])
def test_unauthorized_actors_cannot_manage_employees(
    request, db, actor, expected, operation
):
    # Each parametrized case gets a fresh client/session.
    client = request.getfixturevalue(actor)
    before = employee_snapshot(db)

    if operation == "list":
        response = client.get("/api/employees")
    elif operation == "report":
        response = client.get("/api/employees/status-report")
    elif operation == "create":
        response = client.post("/api/employees", json=new_employee(1))
    elif operation == "edit":
        response = client.patch(
            "/api/employees/2", json=employee_payload(db, 2)
        )
    else:
        response = client.patch(
            "/api/employees/2/status",
            json={"employment_status": "On Leave"},
        )

    assert response.status_code == expected
    assert employee_snapshot(db) == before