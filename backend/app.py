import os
from dotenv import load_dotenv
from db import get_db_connection
from flask import Flask, jsonify
from routes.auth import auth
from routes.checkout import checkout
from routes.customers import customers
from routes.payment_methods import payment_methods
from routes.employees import employees
from routes.suppliers import suppliers
from routes.parts import parts
from routes.inventory import inventory
from routes.store_orders import store_orders
from routes.orders import orders
from routes.admin_orders import admin_orders
from routes.returns import returns
from routes.reports import reports
from auth_helpers import employee_required
from csrf import init_csrf

app = Flask(__name__)

load_dotenv()

app.secret_key = os.environ["SECRET_KEY"]
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
init_csrf(app)

app.register_blueprint(auth)
app.register_blueprint(checkout)
app.register_blueprint(customers)
app.register_blueprint(payment_methods)
app.register_blueprint(employees)
app.register_blueprint(suppliers)
app.register_blueprint(parts)
app.register_blueprint(inventory)
app.register_blueprint(store_orders)
app.register_blueprint(orders)
app.register_blueprint(admin_orders)
app.register_blueprint(returns)
app.register_blueprint(reports)


@app.get("/api/health")
def health():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")

        return jsonify({
            "status": "ok",
            "database_connected": True
        })

    except Exception:
        return jsonify({
            "status": "error",
            "database_connected": False
        }), 503


@app.get("/api/employee/test")
@employee_required(["Manager", "Admin"])
def employee_test():
    return jsonify({"message": "Employee access granted"})
