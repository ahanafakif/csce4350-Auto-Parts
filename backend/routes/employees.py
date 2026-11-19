from flask import Blueprint, jsonify, request, session
from werkzeug.security import generate_password_hash
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from datetime import date
from db import get_db_connection
from auth_helpers import employee_required, can_access_store

employees = Blueprint("employees", __name__)


# Retrieve employee records for managers and admins
@employees.get("/api/employees")
@employee_required(["Manager", "Admin"])
def get_employees():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT employee_id, store_id, first_name,
                           last_name, job_title, department,
                           email, phone, hire_date,
                           employment_status, role, username
                    FROM employee
                    WHERE (%s OR store_id = %s)
                    ORDER BY employee_id
                """, (
                    session["role"] == "Admin",
                    session["store_id"],
                ))

                rows = cur.fetchall()

        employee_list = [
            {
                "employee_id": row[0],
                "store_id": row[1],
                "first_name": row[2],
                "last_name": row[3],
                "job_title": row[4],
                "department": row[5],
                "email": row[6],
                "phone": row[7],
                "hire_date": row[8].isoformat(),
                "employment_status": row[9],
                "role": row[10],
                "username": row[11]
            }
            for row in rows
        ]

        return jsonify(employee_list)

    except Exception:
        return jsonify({"error": "Unable to retrieve employees"}), 500


# Add a new employee account
@employees.post("/api/employees")
@employee_required(["Manager", "Admin"])
def add_employee():
    data = request.get_json(silent=True) or {}

    fields = [
        "first_name", "last_name", "job_title",
        "department", "username", "password"
    ]

    # Check required fields
    if any(not isinstance(data.get(field), str) or
           not data[field].strip() for field in fields):
        return jsonify({"error": "Required fields are missing"}), 400

    # Validate field lengths against the database schema
    limits = {
        "first_name": 50,
        "last_name": 50,
        "job_title": 60,
        "department": 60,
        "username": 50
    }

    for field, limit in limits.items():
        if len(data[field].strip()) > limit:
            return jsonify({"error": f"{field} is too long"}), 400

    email = data.get("email", "")
    phone = data.get("phone", "")

    if not isinstance(email, str) or not isinstance(phone, str):
        return jsonify({"error": "Invalid contact information"}), 400

    email = email.strip()
    phone = phone.strip()

    if len(email) > 100 or len(phone) > 20:
        return jsonify({"error": "Contact information is too long"}), 400

    if email and ("@" not in email or "." not in email.split("@")[-1]):
        return jsonify({"error": "Invalid email address"}), 400

    if len(data["password"]) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    role = data.get("role", "Clerk")
    if role not in ["Clerk", "Manager", "Admin"]:
        return jsonify({"error": "Invalid employee role"}), 400

    # Only Admins can create Admin accounts
    if role == "Admin" and session["role"] != "Admin":
        return jsonify({"error": "Admin permission required"}), 403

    store_id = data.get("store_id")
    if type(store_id) is not int or store_id <= 0:
        return jsonify({"error": "Invalid store ID"}), 400

    if not can_access_store(store_id):
        return jsonify({
            "error": "You cannot create employees for another store."
        }), 403

    # Hash the password before inserting the employee.
    password_hash = generate_password_hash(
        data["password"],
        method="pbkdf2:sha256:1000000",
    )

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO employee (
                        store_id, first_name, last_name,
                        job_title, department, email, phone,
                        hire_date, employment_status, role,
                        username, password_hash
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, 'Active', %s, %s, %s
                    )
                    RETURNING employee_id
                """, (
                    store_id,
                    data["first_name"].strip(),
                    data["last_name"].strip(),
                    data["job_title"].strip(),
                    data["department"].strip(),
                    email or None,
                    phone or None,
                    date.today(),
                    role,
                    data["username"].strip(),
                    password_hash
                ))

                new_id = cur.fetchone()[0]

        return jsonify({
            "message": "Employee created successfully",
            "employee_id": new_id
        }), 201

    except UniqueViolation:
        return jsonify({"error": "Username or email already exists"}), 409

    except ForeignKeyViolation:
        return jsonify({"error": "Selected store does not exist"}), 400

    except Exception:
        return jsonify({"error": "Unable to create employee"}), 500


# Edit an existing employee
@employees.patch("/api/employees/<int:employee_id>")
@employee_required(["Manager", "Admin"])
def update_employee(employee_id):
    data = request.get_json(silent=True) or {}

    required_fields = [
        "first_name", "last_name", "job_title",
        "department", "username"
    ]

    # Check required information
    if any(not isinstance(data.get(field), str) or
           not data[field].strip() for field in required_fields):
        return jsonify({"error": "Required fields are missing"}), 400

    limits = {
        "first_name": 50,
        "last_name": 50,
        "job_title": 60,
        "department": 60,
        "username": 50
    }

    for field, limit in limits.items():
        if len(data[field].strip()) > limit:
            return jsonify({"error": f"{field} is too long"}), 400

    email = data.get("email", "")
    phone = data.get("phone", "")

    if not isinstance(email, str) or not isinstance(phone, str):
        return jsonify({"error": "Invalid contact information"}), 400

    email = email.strip()
    phone = phone.strip()

    if len(email) > 100 or len(phone) > 20:
        return jsonify({"error": "Contact information is too long"}), 400

    if email and ("@" not in email or "." not in email.split("@")[-1]):
        return jsonify({"error": "Invalid email address"}), 400

    role = data.get("role")
    if role not in ["Clerk", "Manager", "Admin"]:
        return jsonify({"error": "Invalid role"}), 400

    store_id = data.get("store_id")
    if type(store_id) is not int or store_id <= 0:
        return jsonify({"error": "Invalid store ID"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:

                # Get the employee's current role
                cur.execute("""
                    SELECT role, store_id
                    FROM employee
                    WHERE employee_id = %s
                    FOR UPDATE
                """, (employee_id,))

                existing = cur.fetchone()

                if not existing:
                    return jsonify({"error": "Employee not found"}), 404
                if (
                    not can_access_store(existing[1])
                    or not can_access_store(store_id)
                ):
                    return jsonify({
                        "error": "You cannot edit or transfer employees "
                                 "outside your store."
                    }), 403

                # Managers cannot edit Admin accounts or assign Admin roles
                if session["role"] != "Admin":
                    if existing[0] == "Admin" or role == "Admin":
                        return jsonify({"error": "Admin permission required"}), 403

                cur.execute("""
                    UPDATE employee
                    SET first_name = %s,
                        last_name = %s,
                        job_title = %s,
                        department = %s,
                        email = %s,
                        phone = %s,
                        store_id = %s,
                        role = %s,
                        username = %s
                    WHERE employee_id = %s
                """, (
                    data["first_name"].strip(),
                    data["last_name"].strip(),
                    data["job_title"].strip(),
                    data["department"].strip(),
                    email or None,
                    phone or None,
                    store_id,
                    role,
                    data["username"].strip(),
                    employee_id
                ))

        return jsonify({"message": "Employee updated successfully"})

    except UniqueViolation:
        return jsonify({"error": "Username or email already exists"}), 409

    except ForeignKeyViolation:
        return jsonify({"error": "Selected store does not exist"}), 400

    except Exception:
        return jsonify({"error": "Unable to update employee"}), 500


# Change an employee's employment status
@employees.patch("/api/employees/<int:employee_id>/status")
@employee_required(["Manager", "Admin"])
def update_employee_status(employee_id):
    data = request.get_json(silent=True) or {}
    new_status = data.get("employment_status")

    valid_statuses = ["Active", "On Leave", "Terminated"]

    if new_status not in valid_statuses:
        return jsonify({"error": "Invalid employment status"}), 400

    # Prevent managers and admins from disabling their own accounts
    if employee_id == session["employee_id"] and new_status != "Active":
        return jsonify({"error": "Cannot deactivate your own account"}), 403

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Check the employee's existing role
                cur.execute("""
                    SELECT role, store_id
                    FROM employee
                    WHERE employee_id = %s
                    FOR UPDATE
                """, (employee_id,))

                employee = cur.fetchone()

                if not employee:
                    return jsonify({"error": "Employee not found"}), 404
                
                if not can_access_store(employee[1]):
                    return jsonify({
                        "error": "You cannot manage employees from this store."
                    }), 403

                # Only Admins can change Admin account statuses
                if employee[0] == "Admin" and session["role"] != "Admin":
                    return jsonify({"error": "Admin permission required"}), 403

                cur.execute("""
                    UPDATE employee
                    SET employment_status = %s
                    WHERE employee_id = %s
                """, (new_status, employee_id))

        return jsonify({
            "message": "Employment status updated successfully"
        })

    except Exception:
        return jsonify({"error": "Unable to update employment status"}), 500


# Report employee counts by store and employment status
@employees.get("/api/employees/status-report")
@employee_required(["Manager", "Admin"])
def employee_status_report():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT s.store_id, s.store_name,
                           e.employment_status,
                           COUNT(e.employee_id)
                    FROM store s
                    LEFT JOIN employee e
                        ON s.store_id = e.store_id
                    WHERE (%s OR s.store_id = %s)
                    GROUP BY s.store_id, s.store_name,
                             e.employment_status
                    ORDER BY s.store_id, e.employment_status
                """, (
                    session["role"] == "Admin",
                    session["store_id"],
                ))

                rows = cur.fetchall()

        report = [
            {
                "store_id": row[0],
                "store_name": row[1],
                "employment_status": row[2] or "No Employees",
                "employee_count": row[3]
            }
            for row in rows
        ]

        return jsonify(report)

    except Exception:
        return jsonify({"error": "Unable to generate employee report"}), 500
