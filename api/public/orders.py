from datetime import datetime, timezone
from modules.product_metadata import identity_pending, IDENTITY_REQUIRED
import re
from flask import Blueprint, request, jsonify, g, make_response
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from config import Config
from extensions import db
from utils.security import require_role
from utils.email import order_confirmation_email, order_status_email
from realtime import emit_stock_update, emit_inventory_log
from api.company.products import _serialize as serialize_product

from api.company.orders import _next_order_id, _serialize

bp = Blueprint("public_legacy_orders", __name__, url_prefix="/api/orders")

@bp.post("")
def create_order():
    """Public checkout. Prices are always recalculated from the catalog."""
    data = request.get_json(silent=True) or {}
    client = (data.get("client") or "").strip()
    email = (data.get("email") or "").strip()
    facility = (data.get("facility") or "").strip()
    raw_lines = data.get("lines") or []

    if not client or not email or not facility:
        return jsonify({"error": "client, email, and facility are required."}), 400
    if not raw_lines:
        return jsonify({"error": "Order must include at least one line item."}), 400

    if len(raw_lines) > Config.MAX_ORDER_LINES:
        return jsonify({
            "error": f"Order cannot contain more than {Config.MAX_ORDER_LINES} line items."
        }), 400

    # Validate quantities first and collect unique product IDs.
    validated = []
    product_ids = set()
    for raw in raw_lines:
        product_id = raw.get("id")
        if not product_id:
            return jsonify({"error": "Every line item requires a product id."}), 400
        try:
            qty = max(1, int(raw.get("qty", 1)))
        except (TypeError, ValueError):
            return jsonify({"error": f"Invalid quantity for {product_id}"}), 400
        validated.append((product_id, qty))
        product_ids.add(product_id)

    # Phase 3: one MongoDB query for the whole cart instead of one query per
    # order line. This removes the N+1 checkout query pattern.
    products = {
        p["id"]: p
        for p in db.products.find({"id": {"$in": list(product_ids)}})
    }

    missing_ids = [pid for pid in product_ids if pid not in products]
    if missing_ids:
        return jsonify({"error": f"Unknown product id: {missing_ids[0]}"}), 400

    lines = []
    total = 0.0
    for product_id, qty in validated:
        product = products[product_id]
        if identity_pending(product):return jsonify(error=IDENTITY_REQUIRED),409
        price=product.get('price',0)
        line_total = None if price is None else round(price * qty, 2)
        total = None if total is None or line_total is None else total + line_total
        lines.append({
            "id": product["id"],
            "name": product["name"],
            "unit": product["unit"],
            "price": product.get("price", 0),
            "qty": qty,
            "lineTotal": line_total,
        })

    order = {
        "id": _next_order_id(),
        "client": client,
        "email": email,
        "facility": facility,
        "lines": lines,
        "total": None if total is None else round(total, 2),
        "status": "Pending",
        "notes": [],
        "date": datetime.now(timezone.utc).isoformat(),
    }

    try:
        db.orders.insert_one(order)
    except DuplicateKeyError:
        order["id"] = _next_order_id()
        db.orders.insert_one(order)

    order_confirmation_email(order)
    return jsonify(_serialize(order)), 201
