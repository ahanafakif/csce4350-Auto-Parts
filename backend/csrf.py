import secrets

from flask import jsonify, request, session


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def init_csrf(app):
    @app.get("/api/csrf-token")
    def csrf_token():
        token = session.get("_csrf_token")

        if not token:
            token = secrets.token_urlsafe(32)
            session["_csrf_token"] = token

        response = jsonify(csrf_token=token)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.before_request
    def check_csrf():
        if not request.path.startswith("/api/"):
            return None

        if request.method in SAFE_METHODS:
            return None

        expected = session.get("_csrf_token")
        supplied = request.headers.get("X-CSRF-Token", "")

        if (
            not isinstance(expected, str)
            or not supplied
            or not secrets.compare_digest(
                expected.encode("utf-8"),
                supplied.encode("utf-8"),
            )
        ):
            return jsonify(
                error="Security token missing or expired. Please try again.",
                code="csrf_failed",
            ), 403

        return None