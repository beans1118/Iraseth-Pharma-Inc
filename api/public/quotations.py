from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from uuid import uuid4
import json
import re
from flask import Blueprint, jsonify, request, g
from pymongo.errors import DuplicateKeyError
from extensions import db
from utils.security import require_role
from api.public.catalog import _availability_map, _as_public_price
from modules.product_metadata import identity_pending, IDENTITY_REQUIRED

from modules.quotations import ALLOWED_STATUS, OPEN_STATUS

public_bp = Blueprint("public_quotations", __name__, url_prefix="/api/public/quotations")

def normalize(payload):
    if not isinstance(payload, dict) or any(key not in {"fullName", "email", "phone", "company", "notes", "items", "website"} for key in payload):
        raise ValueError("Invalid quotation fields.")
    # Honeypot; do not store spam content.
    if payload.get("website"):
        raise ValueError("Invalid quotation request.")
    fields = {}
    for key, maximum in (("fullName", 160), ("email", 254), ("phone", 40), ("company", 180), ("notes", 2000)):
        value = payload.get(key, "")
        if not isinstance(value, str) or len(value.strip()) > maximum:
            raise ValueError("Invalid customer information.")
        fields[key] = value.strip()
    if not all(fields[k] for k in ("fullName", "email", "phone", "company")):
        raise ValueError("Name, email, phone and company are required.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", fields["email"]):
        raise ValueError("Enter a valid email address.")
    rows = payload.get("items")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError("Please select 1–50 products.")
    ids = []
    for item in rows:
        if not isinstance(item, dict) or set(item) != {"id", "quantity"}:
            raise ValueError("Invalid selected product.")
        product_id, qty = item["id"], item["quantity"]
        if not isinstance(product_id, str) or not 1 <= len(product_id) <= 120 or isinstance(qty, bool) or not isinstance(qty, int) or not 1 <= qty <= 1000:
            raise ValueError("Invalid product or quantity.")
        ids.append(product_id)
    if len(set(ids)) != len(ids):
        raise ValueError("Combine duplicate products in the cart.")
    return {**fields, "items": sorted(rows, key=lambda item: item["id"])}



def validate(payload):
    normalized = normalize(payload)
    fields = {k: v for k, v in normalized.items() if k != "items"}
    rows = normalized["items"]
    ids = [item["id"] for item in rows]
    products = {x["id"]: x for x in db.products.find({"id": {"$in": ids}, "storefront_visible": {"$ne": False}})}
    if len(products) != len(ids):
        raise ValueError("A selected product is no longer available.")
    available = _availability_map(ids)
    lines = []
    for item in rows:
        product = products[item["id"]]
        in_stock = (available.get(item["id"], 0) > 0 if available is not None else (product.get("quantity") or 0) > 0)
        if identity_pending(product) or not in_stock:
            raise ValueError("A selected product is out of stock. Please update your cart.")
        try:
            price = _as_public_price(product.get("storefront_price"))
        except ValueError:
            price = None
        lines.append({"id": item["id"], "name": str(product.get("name", "")), "category": str(product.get("category", "")), "quantity": item["quantity"], "public_price_at_inquiry": price})
    return {**fields, "items": lines}



@public_bp.post("")
def submit_quotation():
    body = request.get_json(silent=True)
    key = request.headers.get("Idempotency-Key", "").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,120}", key):
        return jsonify({"error": "Missing or invalid Idempotency-Key."}), 400
    try:
        normalized = normalize(body)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    # Hash only customer intent, never mutable prices, names or availability.
    digest = sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()
    old = db.quotations.find_one({"idempotency_key": key})
    if old:
        # Also recover requests stored before normalized hashes were introduced.
        original = {k: old.get(k, "") for k in ("fullName", "email", "phone", "company", "notes")}
        original["items"] = [{"id": x["id"], "quantity": x["quantity"]} for x in sorted(old["items"], key=lambda item: item["id"])]
        if original != normalized:
            return jsonify({"error": "This request key has already been used."}), 409
        return jsonify({"reference": old["id"], "status": old["status"]}), 200
    try:
        data = validate(normalized)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    now = datetime.now(timezone.utc).isoformat()
    doc = {"id": "RFQ-" + uuid4().hex[:12].upper(), **data, "status": "New", "created_at": now, "updated_at": now, "idempotency_key": key, "payload_hash": digest}
    try:
        db.quotations.insert_one(doc)
    except DuplicateKeyError:
        old = db.quotations.find_one({"idempotency_key": key})
        if old and old.get("payload_hash") == digest:
            return jsonify({"reference": old["id"], "status": old["status"]}), 200
        return jsonify({"error": "Duplicate submission; please retry."}), 409
    return jsonify({"reference": doc["id"], "status": "New"}), 201

