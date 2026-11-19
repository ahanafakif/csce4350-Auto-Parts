# Test fixtures: a throwaway PostgreSQL database rebuilt from the Phase II
# SQL scripts. NEVER points at the dev database "autoparts".
#
# Needs DB_PASSWORD (env or backend/.env). Override with TEST_DB_NAME.

import os
import sys
from pathlib import Path

import psycopg
import pytest
from flask.testing import FlaskClient
from dotenv import load_dotenv

class CSRFClient(FlaskClient):
    def open(self, *args, **kwargs):
        method = kwargs.get("method", "GET").upper()

        if method not in ("GET", "HEAD", "OPTIONS"):
            token_response = super().open(
                "/api/csrf-token", method="GET"
            )
            assert token_response.status_code == 200

            headers = dict(kwargs.get("headers") or {})
            headers.setdefault(
                "X-CSRF-Token",
                token_response.get_json()["csrf_token"],
            )
            kwargs["headers"] = headers

        return super().open(*args, **kwargs)

BACKEND = Path(__file__).resolve().parents[1]
DATABASE = BACKEND.parent / "database"
sys.path.insert(0, str(BACKEND))

load_dotenv(BACKEND / ".env")
TEST_DB = os.getenv("TEST_DB_NAME", "autoparts_test")
if TEST_DB == "autoparts":
    raise RuntimeError("Refusing to run tests against the dev database")

os.environ["DB_NAME"] = TEST_DB
os.environ.setdefault("SECRET_KEY", "test-secret")


def _connect(dbname, autocommit=False):
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        dbname=dbname,
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        autocommit=autocommit,
    )


@pytest.fixture(scope="session", autouse=True)
def database():
    try:
        admin = _connect("postgres", autocommit=True)
    except Exception as exc:
        pytest.skip(f"PostgreSQL not reachable (set DB_PASSWORD): {exc}")
    with admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}"')
        admin.execute(
            f"CREATE DATABASE \"{TEST_DB}\" TEMPLATE template0 ENCODING 'UTF8'"
        )
    with _connect(TEST_DB, autocommit=True) as conn:
        conn.execute((DATABASE / "schema.sql").read_text())

        for migration in sorted((DATABASE / "migrations").glob("*.sql")):
            conn.execute(migration.read_text())

    yield


@pytest.fixture(autouse=True)
def reset_data(database):
    # sample_data.sql truncates then reloads every table
    with _connect(TEST_DB, autocommit=True) as conn:
        conn.execute((DATABASE / "sample_data.sql").read_text())


@pytest.fixture
def db():
    with _connect(TEST_DB, autocommit=True) as conn:
        yield conn


@pytest.fixture
def app():
    import app as app_module
    app_module.app.config["TESTING"] = True
    app_module.app.test_client_class = CSRFClient
    return app_module.app


def _login_as(client, employee_id, role, store_id):
    with client.session_transaction() as s:
        s.clear()
        s["account_type"] = "employee"
        s["employee_id"] = employee_id
        s["role"] = role
        s["store_id"] = store_id
    return client


@pytest.fixture
def anon(app):
    return app.test_client()


@pytest.fixture
def customer(app):
    client = app.test_client()
    with client.session_transaction() as s:
        s["account_type"] = "customer"
        s["customer_id"] = 1
    return client


# Sample employees: 1 Manager@1, 2 Clerk@1, 4 Manager@2, 5 Clerk@2,
# 6 Terminated@2, 7 Admin@1
@pytest.fixture
def manager1(app):
    return _login_as(app.test_client(), 1, "Manager", 1)


@pytest.fixture
def clerk1(app):
    return _login_as(app.test_client(), 2, "Clerk", 1)


@pytest.fixture
def manager2(app):
    return _login_as(app.test_client(), 4, "Manager", 2)


@pytest.fixture
def clerk2(app):
    return _login_as(app.test_client(), 5, "Clerk", 2)


@pytest.fixture
def admin(app):
    return _login_as(app.test_client(), 7, "Admin", 1)


@pytest.fixture
def terminated(app):
    return _login_as(app.test_client(), 6, "Clerk", 2)
