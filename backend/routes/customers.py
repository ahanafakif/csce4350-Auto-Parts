
from flask import Blueprint, jsonify, request, session
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from db import get_db_connection

customers = Blueprint("customers", __name__)


# Retrieve the currently logged-in customer's profile
@customers.get("/api/customers/me")
def get_profile():
    # Only customers can access customer profiles
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    customer_id = session["customer_id"]

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT customer_id, first_name, last_name,
                           email, phone, street_address, city,
                           state, postal_code, username,
                           preferred_store_id
                    FROM customer
                    WHERE customer_id = %s
                """, (customer_id,))

                customer = cur.fetchone()

        if not customer:
            return jsonify({"error": "Customer not found"}), 404

        return jsonify({
            "customer_id": customer[0],
            "first_name": customer[1],
            "last_name": customer[2],
            "email": customer[3],
            "phone": customer[4],
            "street_address": customer[5],
            "city": customer[6],
            "state": customer[7].strip(),
            "postal_code": customer[8],
            "username": customer[9],
            "preferred_store_id": customer[10]
        })

    except Exception:
        return jsonify({"error": "Unable to retrieve profile"}), 500


# Update the logged-in customer's profile
@customers.patch("/api/customers/me")
def update_profile():
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    data = request.get_json(silent=True) or {}

    fields = [
        "first_name", "last_name", "email", "phone",
        "street_address", "city", "state", "postal_code"
    ]

    # Check that all required fields have values
    if any(not isinstance(data.get(field), str) or
           not data[field].strip() for field in fields):
        return jsonify({"error": "All profile fields are required"}), 400

    # Basic validation
    if len(data["state"].strip()) != 2 or not data["state"].strip().isalpha():
        return jsonify({"error": "State must be a two-letter abbreviation"}), 400

    if "@" not in data["email"] or "." not in data["email"].split("@")[-1]:
        return jsonify({"error": "Invalid email address"}), 400

    store_id = data.get("preferred_store_id")

    # A customer can have no preferred store
    if store_id == "":
        store_id = None

    if store_id is not None and (type(store_id) is not int or store_id <= 0):
        return jsonify({"error": "Invalid store ID"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE customer
                    SET first_name = %s,
                        last_name = %s,
                        email = %s,
                        phone = %s,
                        street_address = %s,
                        city = %s,
                        state = %s,
                        postal_code = %s,
                        preferred_store_id = %s
                    WHERE customer_id = %s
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
                    store_id,
                    session["customer_id"]
                ))

                updated = cur.fetchone()

        if not updated:
            return jsonify({"error": "Customer not found"}), 404

        return jsonify({"message": "Profile updated successfully"})

    except UniqueViolation:
        return jsonify({"error": "Email already in use"}), 409

    except ForeignKeyViolation:
        return jsonify({"error": "Selected store does not exist"}), 400

    except Exception:
        return jsonify({"error": "Unable to update profile"}), 500


# Return active stores for the preferred store dropdown
@customers.get("/api/stores")
def get_stores():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT store_id, store_name, city, state
                    FROM store
                    WHERE is_active = TRUE
                    ORDER BY store_name
                """)

                rows = cur.fetchall()

        stores = [
            {
                "store_id": row[0],
                "store_name": row[1],
                "city": row[2],
                "state": row[3].strip()
            }
            for row in rows
        ]

        return jsonify(stores)

    except Exception:
        return jsonify({"error": "Unable to load stores"}), 500
