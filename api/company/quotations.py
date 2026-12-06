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

staff_bp = Blueprint("staff_quotations", __name__, url_prefix="/api/v2/quotations")

def clean(doc):
    if doc is None:
        return None
    return {k: v for k, v in doc.items() if k != "_id" and k not in ("idempotency_key", "payload_hash")}



@staff_bp.get("")
@require_role("superadmin", "admin", "subadmin")
def list_quotations():
    docs = list(db.quotations.find({}, {"_id": 0, "payload_hash": 0, "idempotency_key": 0}).sort("created_at", -1).limit(200))
    response = jsonify(docs)
    response.headers["Cache-Control"] = "no-store"
    return response



class InquiryProblem(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status



@staff_bp.errorhandler(InquiryProblem)
def inquiry_error(exc):
    return jsonify({"error": str(exc)}), exc.status



def transition(reference, status):
    actor = g.user["email"]
    now = datetime.now(timezone.utc).isoformat()

    def change(session):
        old = db.quotations.find_one({"id": reference}, session=session)
        if not old:
            raise InquiryProblem("Quotation not found.", 404)
        if old["status"] == status:
            return {"reference": reference, "status": status, "order_id": old.get("order_id")}
        if old["status"] not in OPEN_STATUS:
            raise InquiryProblem("Accepted and declined inquiries cannot be changed.")
        updates = {"status": status, "updated_at": now}
        if status == "Accepted":
            # Use the official Orders pricing policy (current internal catalog price).
            # No inventory reads/writes or reservations are performed here.
            products = {p["id"]: p for p in db.products.find(
                {"id": {"$in": [x["id"] for x in old["items"]]}}, session=session)}
            lines = []
            total = Decimal("0")
            for item in old["items"]:
                product = products.get(item["id"])
                if not product:
                    raise InquiryProblem("A requested product no longer exists.")
                if identity_pending(product):raise InquiryProblem(IDENTITY_REQUIRED)
                try:
                    price = None if product.get('price',0) is None else Decimal(str(product.get("price", 0)))
                    if price is not None and (not price.is_finite() or price < 0):
                        raise ValueError()
                    if price is not None:price = price.quantize(Decimal("0.01"))
                except (InvalidOperation, ValueError):
                    raise InquiryProblem("A requested product has an invalid order price.") from None
                subtotal = None if price is None else price * item["quantity"]
                total = None if total is None or subtotal is None else total + subtotal
                lines.append({"id": item["id"], "name": product["name"],
                              "unit": product.get("unit", "pcs"), "price": None if price is None else float(price),
                              "qty": item["quantity"], "lineTotal": None if subtotal is None else float(subtotal)})
            from api.company.orders import _next_order_id
            order_id = _next_order_id()
            order = {"id": order_id, "source_inquiry_id": reference,
                     "client": old["fullName"], "email": old["email"],
                     "facility": old["company"], "phone": old["phone"],
                     "lines": lines, "total": None if total is None else float(total), "status": "Pending", "date": now,
                     "notes": ([{"text": old["notes"], "author": "customer", "at": old["created_at"]}]
                               if old.get("notes") else []),
                     "created_by": actor}
            db.orders.insert_one(order, session=session)
            updates.update(order_id=order_id, accepted_by=actor, accepted_at=now)
        elif status == "Declined":
            updates.update(declined_by=actor, declined_at=now)
        db.quotations.update_one({"id": reference}, {"$set": updates}, session=session)
        db.quotation_events.insert_one({"id": uuid4().hex, "reference": reference,
            "from": old["status"], "to": status, "actor_email": actor, "at": now,
            "order_id": updates.get("order_id")}, session=session)
        return {"reference": reference, "status": status, "order_id": updates.get("order_id")}

    # Transaction retry handles concurrent accept/decline and ambiguous commits.
    try:
        with db.client.start_session() as session:
            result = session.with_transaction(change)
    except DuplicateKeyError:
        # A concurrent acceptance may have committed the unique source link.
        existing = db.quotations.find_one({"id": reference})
        if status == "Accepted" and existing and existing.get("status") == "Accepted":
            result = {"reference": reference, "status": "Accepted", "order_id": existing["order_id"]}
        else:
            raise InquiryProblem("Inquiry changed concurrently; refresh and retry.") from None
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response



@staff_bp.patch("/<reference>/status")
@require_role("superadmin", "subadmin")
def update_status(reference):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != {"status"} or body["status"] not in ALLOWED_STATUS:
        return jsonify({"error": "Invalid quotation status."}), 400
    return transition(reference, body["status"])



@staff_bp.post("/<reference>/accept")
@require_role("superadmin", "subadmin")
def accept(reference):
    return transition(reference, "Accepted")



@staff_bp.post("/<reference>/decline")
@require_role("superadmin", "subadmin")
def decline(reference):
    return transition(reference, "Declined")

