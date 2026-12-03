"""
Superadmin-only: create staff accounts, change roles, remove accounts.
This is the only place roles get assigned — nobody can promote themselves.
"""
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, make_response, g

from config import Config
from extensions import db
from utils.security import require_role, hash_password
from modules.accounts.service import from_config, public_user, AccountProblem

bp = Blueprint("users", __name__, url_prefix="/api/users")


def _serialize(u: dict) -> dict:
    return public_user(u)


@bp.errorhandler(AccountProblem)
def account_error(exc):
    return jsonify(error=str(exc)), exc.status


@bp.errorhandler(ValueError)
def configuration_error(exc):
    return jsonify(error='Account invitations are not configured for this environment.'), 503


@bp.get("")
@require_role("superadmin")
def list_users():
    if "page" not in request.args and "limit" not in request.args:
        return jsonify([_serialize(u) for u in db.users.find().sort("email", 1)])

    try:
        page = max(1, int(request.args.get("page", 1)))
        limit = max(1, min(int(request.args.get("limit", 50)), 200))
    except (TypeError, ValueError):
        return jsonify({"error": "page and limit must be whole numbers."}), 400

    total = db.users.count_documents({})
    cursor = db.users.find().sort("email", 1).skip((page - 1) * limit).limit(limit)
    response = make_response(jsonify([_serialize(u) for u in cursor]))
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(limit)
    return response


@bp.post("")
@require_role("superadmin")
def create_user():
    return jsonify(from_config(db, Config).create_employee(g.user['email'], request.get_json(silent=True) or {})), 201


@bp.patch("/<email>")
@require_role("superadmin")
def update_user(email):
    return jsonify(from_config(db, Config).edit(g.user['email'], email.strip().lower(), request.get_json(silent=True) or {}))


@bp.delete("/<email>")
@require_role("superadmin")
def delete_user(email):
    from_config(db, Config).edit(g.user['email'], email.strip().lower(), request.get_json(silent=True) or {}, delete=True)
    return jsonify({"deleted": email})


@bp.post('/<email>/recovery')
@require_role('superadmin')
def recover_user(email):
    return jsonify(from_config(db, Config).request_recovery(g.user['email'], email.strip().lower()))


@bp.post('/<email>/revoke-sessions')
@require_role('superadmin')
def revoke_user_sessions(email):
    from_config(db, Config).revoke_sessions(g.user['email'], email.strip().lower())
    return jsonify(ok=True)


@bp.get('/activity')
@require_role('superadmin')
def account_activity():
    rows = list(db.admin_audit.find({}, {'_id': 0}).sort('sequence', -1).limit(100))
    return jsonify(rows)
