# Supplier lookup for part and purchase-order forms.
# (/api/stores is served by routes/customers.py.)

from flask import Blueprint, jsonify
from db import get_db_connection
from auth_helpers import employee_required

suppliers = Blueprint("suppliers", __name__)


@suppliers.get("/api/suppliers")
@employee_required()
def list_suppliers():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT supplier_id, supplier_name, contact_name, phone
                    FROM supplier
                    ORDER BY supplier_name
                """)
                rows = cur.fetchall()
    except Exception:
        return jsonify({"error": "Unable to load suppliers"}), 503

    keys = ["supplier_id", "supplier_name", "contact_name", "phone"]
    return jsonify([dict(zip(keys, row)) for row in rows])
