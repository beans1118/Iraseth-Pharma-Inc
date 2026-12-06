from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from flask import Blueprint, g, jsonify, request
from config import Config
from extensions import db
from api.company.products import _valid_product_image
from utils.security import require_role
from modules.product_metadata import public_metadata, identity_pending

from api.public.catalog import _as_public_price, _visible, _no_store

staff_bp = Blueprint("staff_catalog", __name__, url_prefix="/api/products")

@staff_bp.patch("/<product_id>/storefront")
@require_role("superadmin")
def update_storefront_settings(product_id):
    """Only Superadmin can publish/hide products or change public prices.

    This does not mutate invoice selling prices or any batch/stock field.
    """
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "JSON object required."}), 400
    if not body or any(k not in {"visible", "publicPrice"} for k in body):
        return jsonify({"error": "Only visible and publicPrice may be updated."}), 400
    updates = {}
    if "visible" in body:
        if not isinstance(body["visible"], bool):
            return jsonify({"error": "visible must be true or false."}), 400
        updates["storefront_visible"] = body["visible"]
    if "publicPrice" in body:
        try:
            updates["storefront_price"] = _as_public_price(body["publicPrice"])
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    now = datetime.now(timezone.utc).isoformat()

    product=db.products.find_one({'id':product_id})
    if product and identity_pending(product) and updates.get('storefront_price') is not None:
        return jsonify(error='Confirm the genuine SKU and selling unit before approving a public price.'),409

    def change(session):
        old = db.products.find_one({"id": product_id}, session=session)
        if not old:
            return None
        before = {field: old.get(field, True if field == "storefront_visible" else None)
                  for field in updates}
        result = db.products.update_one({"id": product_id}, {"$set": updates}, session=session)
        if result.matched_count != 1:
            return None
        db.catalog_events.insert_one({"id": uuid4().hex, "product_id": product_id,
            "action": "storefront_settings", "before": before, "after": updates,
            "actor_email": g.user["email"], "at": now}, session=session)
        return db.products.find_one({"id": product_id}, session=session)

    with db.client.start_session() as session:
        updated = session.with_transaction(change)
    if not updated:
        return jsonify({"error": "Product not found."}), 404
    return _no_store(jsonify({"id": product_id,
        "visible": _visible(updated),
        "publicPrice": updated.get("storefront_price")}))
