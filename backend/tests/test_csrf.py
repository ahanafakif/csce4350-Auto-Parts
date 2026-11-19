import pytest
from flask.testing import FlaskClient


@pytest.fixture
def raw_client(app):
    # Bypass the automatic-token helper, not the protection itself.
    return FlaskClient(app, use_cookies=True)


def get_token(client):
    response = client.get("/api/csrf-token")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.get_json()["csrf_token"]


def test_token_is_stable_within_session(raw_client):
    first = get_token(raw_client)
    assert first
    assert get_token(raw_client) == first


def test_missing_token_blocks_write(raw_client):
    response = raw_client.post("/api/auth/logout")
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"


def test_wrong_token_blocks_write(raw_client):
    get_token(raw_client)
    response = raw_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": "wrong-token"},
    )
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"


def test_token_from_another_session_is_rejected(app, raw_client):
    other_client = FlaskClient(app, use_cookies=True)
    other_token = get_token(other_client)
    get_token(raw_client)

    response = raw_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": other_token},
    )
    assert response.status_code == 403


def test_valid_token_allows_logout_and_old_token_expires(raw_client):
    token = get_token(raw_client)

    response = raw_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200

    repeated = raw_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": token},
    )
    assert repeated.status_code == 403

    assert get_token(raw_client) != token


def test_failed_csrf_does_not_clear_logged_in_session(raw_client):
    with raw_client.session_transaction() as session:
        session["account_type"] = "customer"
        session["customer_id"] = 1

    response = raw_client.post("/api/auth/logout")
    assert response.status_code == 403

    with raw_client.session_transaction() as session:
        assert session["customer_id"] == 1


@pytest.mark.parametrize(
    "path",
    ["/api/auth/login", "/api/auth/register"],
)
def test_login_and_registration_require_token(raw_client, path):
    blocked = raw_client.post(path, json={})
    assert blocked.status_code == 403
    assert blocked.get_json()["code"] == "csrf_failed"

    token = get_token(raw_client)
    allowed = raw_client.post(
        path,
        json={},
        headers={"X-CSRF-Token": token},
    )
    # Empty input reaches normal validation after passing CSRF.
    assert allowed.status_code == 400


def test_read_request_does_not_require_token(raw_client):
    response = raw_client.get("/api/auth/me")
    # Authentication is required, but CSRF does not block this GET.
    assert response.status_code == 401