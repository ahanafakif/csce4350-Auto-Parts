# Defines API routes for user login and registration

from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from psycopg.errors import UniqueViolation
from db import get_db_connection

auth = Blueprint("auth", __name__)


@auth.post("/api/auth/register")
def register():
    # Get the information sent by the registration form
    data = request.get_json(silent=True) or {}

    fields = [
        "first_name", "last_name", "email", "phone",
        "street_address", "city", "state",
        "postal_code", "username", "password"
    ]

    # Make sure all required fields are filled in
    if any(not isinstance(data.get(field), str) or
           not data[field].strip() for field in fields):
        return jsonify({"error": "All fields are required"}), 400

    if len(data["password"]) < 8:
        return jsonify({"error": "Password must have at least 8 characters"}), 400

    # Hash the password before storing it
    password_hash = generate_password_hash(
    data["password"],
    method="pbkdf2:sha256:1000000"
)

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO customer (
                        first_name, last_name, email, phone,
                        street_address, city, state, postal_code,
                        username, password_hash
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING customer_id
                """, (
                    data["first_name"].strip(),
                    data["last_name"].strip(),
                    data["email"].strip(),
                    data["phone"].strip(),
                    data["street_address"].strip(),
                    data["city"].strip(),
                    data["state"].strip().upper(),
                    data["postal_code"].strip(),
                    data["username"].strip(),
                    password_hash
                ))

                customer_id = cur.fetchone()[0]

        return jsonify({
            "message": "Customer registered successfully",
            "customer_id": customer_id
        }), 201

    except UniqueViolation:
        return jsonify({"error": "Username or email already exists"}), 409

    except Exception:
        return jsonify({"error": "Registration failed"}), 500




@auth.post("/api/auth/login")
def login():
    # Get login information and determine the account type
    data = request.get_json(silent=True) or {}
    username = data.get("username", "")
    password = data.get("password", "")
    account_type = data.get("account_type", "customer")

    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    if account_type not in ("customer", "employee"):
        return jsonify({"error": "Invalid account type"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:

                if account_type == "customer":
                    cur.execute("""
                        SELECT customer_id, username, password_hash
                        FROM customer
                        WHERE username = %s
                    """, (username,))
                else:
                    cur.execute("""
                        SELECT employee_id, username, password_hash,
                               role, employment_status, store_id
                        FROM employee
                        WHERE username = %s
                    """, (username,))

                user = cur.fetchone()

        # Verify username and password
        if not user or not check_password_hash(user[2], password):
            return jsonify({"error": "Invalid username or password"}), 401

        # Prevent inactive employees from logging in
        if account_type == "employee" and user[4] != "Active":
            return jsonify({"error": "Employee account is inactive"}), 403

        session.clear()
        session["account_type"] = account_type

        if account_type == "customer":
            session["customer_id"] = user[0]
        else:
            session["employee_id"] = user[0]
            session["role"] = user[3]
            session["store_id"] = user[5]

        return jsonify({
            "message": "Login successful",
            "account_type": account_type,
            "username": user[1],
            "role": user[3] if account_type == "employee" else None
        })

    except Exception:
        return jsonify({"error": "Login failed"}), 500




# Check who is currently logged in
@auth.get("/api/auth/me")
def current_user():
    if "customer_id" in session:
        return jsonify({
            "account_type": "customer",
            "customer_id": session["customer_id"]
        })

    if "employee_id" in session:
        return jsonify({
            "account_type": "employee",
            "employee_id": session["employee_id"],
            "role": session["role"],
            "store_id": session["store_id"]
        })

    return jsonify({"error": "Not logged in"}), 401



# Log out the current user
@auth.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"message": "Logged out successfully"})
