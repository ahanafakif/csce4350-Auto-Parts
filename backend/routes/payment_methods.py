
from flask import Blueprint, jsonify, request, session
from datetime import datetime
from uuid import uuid4
from db import get_db_connection

payment_methods = Blueprint("payment_methods", __name__)


# Retrieve saved payment methods for the logged-in customer
@payment_methods.get("/api/payment-methods")
def get_payment_methods():
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    customer_id = session["customer_id"]

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT payment_method_id, card_brand,
                           card_last_four, exp_month, exp_year,
                           billing_postal_code, is_default
                    FROM customer_payment_method
                    WHERE customer_id = %s
                    ORDER BY is_default DESC, payment_method_id
                """, (customer_id,))

                rows = cur.fetchall()

        methods = [
            {
                "payment_method_id": row[0],
                "card_brand": row[1],
                "card_last_four": row[2].strip(),
                "exp_month": row[3],
                "exp_year": row[4],
                "billing_postal_code": row[5],
                "is_default": row[6]
            }
            for row in rows
        ]

        return jsonify(methods)

    except Exception:
        return jsonify({"error": "Unable to retrieve payment methods"}), 500



# Add a simulated payment method
@payment_methods.post("/api/payment-methods")
def add_payment_method():
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    data = request.get_json(silent=True) or {}

    brand = data.get("card_brand")
    last_four = data.get("card_last_four")
    postal_code = data.get("billing_postal_code")
    month = data.get("exp_month")
    year = data.get("exp_year")
    is_default = data.get("is_default", False)

    # Validate card information
    if brand not in ["Visa", "Mastercard", "Amex", "Discover"]:
        return jsonify({"error": "Invalid card brand"}), 400

    if not isinstance(last_four, str) or \
       len(last_four) != 4 or not last_four.isascii() or \
       not last_four.isdigit():
        return jsonify({"error": "Last four digits must be numeric"}), 400

    if not isinstance(postal_code, str) or \
       not postal_code.strip() or len(postal_code.strip()) > 10:
        return jsonify({"error": "Invalid billing ZIP code"}), 400

    if type(month) is not int or type(year) is not int:
        return jsonify({"error": "Invalid expiration date"}), 400

    today = datetime.now()

    if not 1 <= month <= 12 or \
       (year, month) < (today.year, today.month) or year > 9999:
        return jsonify({"error": "Card is expired or invalid"}), 400

    if type(is_default) is not bool:
        return jsonify({"error": "Invalid default setting"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Clear existing default when choosing a new one
                if is_default:
                    cur.execute("""
                        UPDATE customer_payment_method
                        SET is_default = FALSE
                        WHERE customer_id = %s
                    """, (session["customer_id"],))

                cur.execute("""
                    INSERT INTO customer_payment_method
                    (customer_id, card_brand, card_last_four,
                     card_token, exp_month, exp_year,
                     billing_postal_code, is_default)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING payment_method_id
                """, (
                    session["customer_id"],
                    brand,
                    last_four,
                    "SIM-" + uuid4().hex,
                    month,
                    year,
                    postal_code.strip(),
                    is_default
                ))

                new_id = cur.fetchone()[0]

        return jsonify({
            "message": "Payment method added successfully",
            "payment_method_id": new_id
        }), 201

    except Exception:
        return jsonify({"error": "Unable to add payment method"}), 500



# Update an existing saved payment method
@payment_methods.patch("/api/payment-methods/<int:method_id>")
def update_payment_method(method_id):
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    data = request.get_json(silent=True) or {}

    brand = data.get("card_brand")
    last_four = data.get("card_last_four")
    month = data.get("exp_month")
    year = data.get("exp_year")
    postal_code = data.get("billing_postal_code")
    is_default = data.get("is_default")

    # Validate updated card details
    if brand not in ["Visa", "Mastercard", "Amex", "Discover"]:
        return jsonify({"error": "Invalid card brand"}), 400

    if not isinstance(last_four, str) or \
       len(last_four) != 4 or not last_four.isascii() or \
       not last_four.isdigit():
        return jsonify({"error": "Invalid last four digits"}), 400

    if type(month) is not int or type(year) is not int:
        return jsonify({"error": "Invalid expiration date"}), 400

    today = datetime.now()

    if not 1 <= month <= 12 or \
       (year, month) < (today.year, today.month) or year > 9999:
        return jsonify({"error": "Invalid or expired card"}), 400

    if not isinstance(postal_code, str) or \
       not postal_code.strip() or len(postal_code.strip()) > 10:
        return jsonify({"error": "Invalid billing ZIP code"}), 400

    if type(is_default) is not bool:
        return jsonify({"error": "Invalid default setting"}), 400

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:

                # Confirm this card belongs to the customer
                cur.execute("""
                    SELECT payment_method_id
                    FROM customer_payment_method
                    WHERE payment_method_id = %s
                      AND customer_id = %s
                """, (method_id, session["customer_id"]))

                if not cur.fetchone():
                    return jsonify({"error": "Payment method not found"}), 404

                # Clear the old default if necessary
                if is_default:
                    cur.execute("""
                        UPDATE customer_payment_method
                        SET is_default = FALSE
                        WHERE customer_id = %s
                    """, (session["customer_id"],))

                cur.execute("""
                    UPDATE customer_payment_method
                    SET card_brand = %s,
                        card_last_four = %s,
                        exp_month = %s,
                        exp_year = %s,
                        billing_postal_code = %s,
                        is_default = %s
                    WHERE payment_method_id = %s
                      AND customer_id = %s
                """, (
                    brand,
                    last_four,
                    month,
                    year,
                    postal_code.strip(),
                    is_default,
                    method_id,
                    session["customer_id"]
                ))

        return jsonify({"message": "Payment method updated successfully"})

    except Exception:
        return jsonify({"error": "Unable to update payment method"}), 500



# Delete a saved payment method
@payment_methods.delete("/api/payment-methods/<int:method_id>")
def delete_payment_method(method_id):
    if session.get("account_type") != "customer":
        return jsonify({"error": "Customer login required"}), 401

    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    DELETE FROM customer_payment_method
                    WHERE payment_method_id = %s
                      AND customer_id = %s
                    RETURNING payment_method_id
                """, (method_id, session["customer_id"]))

                deleted = cur.fetchone()

        if not deleted:
            return jsonify({"error": "Payment method not found"}), 404

        return jsonify({
            "message": "Payment method deleted successfully"
        })

    except Exception:
        return jsonify({"error": "Unable to delete payment method"}), 500
