from flask import Flask, jsonify

from routes.checkout import checkout

app = Flask(__name__)
app.register_blueprint(checkout)


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "message": "Flask is running",
        "database_connected": False,
    })