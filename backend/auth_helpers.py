from functools import wraps
from flask import session, jsonify
from db import get_db_connection

# Checks employee login, employment status, and permissions
def employee_required(allowed_roles=None):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if session.get("account_type") != "employee":
                return jsonify({"error": "Employee login required"}), 401

            try:
                with get_db_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("""
                            SELECT role, employment_status, store_id
                            FROM employee
                            WHERE employee_id = %s
                        """, (session["employee_id"],))

                        employee = cur.fetchone()

            except Exception:
                return jsonify({"error": "Unable to verify permissions"}), 503

            if not employee or employee[1] != "Active":
                session.clear()
                return jsonify({"error": "Employee account is inactive"}), 403

            role, status, store_id = employee

            if allowed_roles and role not in allowed_roles:
                return jsonify({"error": "Access denied"}), 403

            session["role"] = role
            session["store_id"] = store_id

            return function(*args, **kwargs)

        return wrapper
    return decorator


# Admin may act on any store; everyone else only on their own store.
def can_access_store(store_id):
    return session.get("role") == "Admin" or session.get("store_id") == store_id
