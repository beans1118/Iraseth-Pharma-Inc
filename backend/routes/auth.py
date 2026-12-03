from flask import Blueprint, request, jsonify, g

from extensions import db
from utils.account_status import account_active
from modules.accounts.service import AccountProblem
from utils.security import (
    check_password, issue_token, close_session, require_role,
)

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('email'), str) or not isinstance(data.get('password'), str):
        return jsonify(error='Email and password are required.'), 400
    email = data['email'].strip().lower()
    password = data['password']

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user = db.users.find_one({"email": email})
    if not account_active(user) or not check_password(password, user.get("password_hash", "")):
        return jsonify({"error": "Incorrect email or password."}), 401

    try:
        token, jti = issue_token(user)
    except AccountProblem as exc:
        return jsonify(error=str(exc)), exc.status
    return jsonify({
        "token": token,
        "user": {
            "email": user["email"],
            "name": user.get("name", ""),
            "role": user["role"],
        },
    })


@bp.post("/logout")
@require_role()
def logout():
    """Stamps the matching session log with logout_at + duration."""
    close_session(g.user["jti"])
    return jsonify({"ok": True})


@bp.get("/me")
@require_role()
def me():
    return jsonify({
        "email": g.user["email"],
        "name": g.user.get("name", ""),
        "role": g.user["role"],
    })
