import re

from flask import Blueprint, jsonify, request

checkout = Blueprint("checkout", __name__)


@checkout.post("/api/demo/checkout-preview")
def preview_checkout():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(error="Send a valid JSON object."), 400

    shipping = data.get("shipping")
    items = data.get("items")
    payment = data.get("payment")

    if not isinstance(shipping, dict):
        return jsonify(error="Shipping information is required."), 400

    for field in ("name", "street", "city", "state", "postal"):
        value = shipping.get(field)

        if not isinstance(value, str) or not value.strip():
            return jsonify(error=f"Shipping field '{field}' is required."), 400

        if len(value) > 200:
            return jsonify(error=f"Shipping field '{field}' is too long."), 400

    if not re.fullmatch(r"[0-9]{5}(-[0-9]{4})?", shipping["postal"].strip()):
        return jsonify(error="Enter a valid ZIP code."), 400

    if not isinstance(items, list) or not items or len(items) > 100:
        return jsonify(error="Provide between 1 and 100 cart lines."), 400

    seen_parts = set()

    for item in items:
        if not isinstance(item, dict):
            return jsonify(error="Invalid cart item."), 400

        part_id = item.get("part_id")
        quantity = item.get("quantity")

        if type(part_id) is not int or part_id <= 0:
            return jsonify(error="Each part must have a positive integer ID."), 400

        if type(quantity) is not int or not 1 <= quantity <= 999:
            return jsonify(error="Each quantity must be between 1 and 999."), 400

        if part_id in seen_parts:
            return jsonify(error="Duplicate parts are not allowed."), 400

        seen_parts.add(part_id)

    if payment not in ("success", "decline"):
        return jsonify(error="Choose a valid demo payment option."), 400

    message = (
        "Demo payment declined. No order was created."
        if payment == "decline"
        else "Flask validated your form. No payment was processed or order created."
    )

    return jsonify(
        message=message,
        demo=True,
        order_created=False,
    )