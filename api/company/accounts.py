"""Recipient-only activation/recovery: no employee session or public signup."""
from flask import Blueprint, request, jsonify
from config import Config
from extensions import db
from utils.security import client_rate_limit
from modules.accounts.service import from_config, AccountProblem

bp = Blueprint('account_activation', __name__, url_prefix='/api/account-activation')


@bp.before_request
def protect():
    if request.method == 'OPTIONS':
        return None
    if request.headers.get('Origin') not in Config.CORS_ORIGINS:
        return jsonify(error='Untrusted activation origin.'), 403
    return client_rate_limit('account-activation', 20)


@bp.errorhandler(AccountProblem)
def problem(exc):
    return jsonify(error=str(exc)), exc.status


@bp.errorhandler(ValueError)
def unavailable(exc):
    return jsonify(error='Account recovery is not configured for this environment.'), 503


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise AccountProblem('A JSON object is required.')
    return data


@bp.post('/forgot-password')
def forgot_password():
    data = body()
    from utils.security import check_rate_limit
    email = data.get('email')
    if not isinstance(email, str) or len(email) > 254:
        raise AccountProblem('A valid email is required.')
    allowed, _ = check_rate_limit('employee-recovery', 3, 900, email.strip().lower())
    generic = {'message': 'If this account is eligible, recovery instructions will be sent. Superadmin recovery requires company authorization.'}
    return jsonify(from_config(db, Config).forgotten_password(email) if allowed else generic), 202


@bp.post('/inspect')
def inspect():
    data = body()
    invitation, user = from_config(db, Config).token_record(data.get('token'))
    return jsonify(email=user['email'], name=user.get('name', ''), purpose=invitation['purpose'])


@bp.post('/complete')
def complete():
    data = body()
    return jsonify(from_config(db, Config).activate(data.get('token'), data.get('password')))
