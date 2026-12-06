import hmac
import re
import secrets
from datetime import timedelta
from flask import Blueprint, g, jsonify, request
from pymongo import ReturnDocument
from config import Config
from extensions import db
from modules.quotations import ALLOWED_STATUS, OPEN_STATUS
from api.company.orders import VALID_STATUSES
from modules.inventory.service import ORDER_STATUSES
from api.public.support import fingerprint, utcnow, throttle, request_context_key, CODE_TTL
from utils.email import send_email
from utils.security import require_role, client_rate_limit

from api.public.tracking import result, private_cache

staff_bp = Blueprint("tracking_requests", __name__, url_prefix="/api/v2/communication-requests")
staff_bp.after_request(private_cache)

@staff_bp.get('')
@require_role()
def requests():
    return jsonify(list(db.communication_requests.find({}, {'_id': 0, 'challenge_id': 0}).sort('created_at', -1).limit(200)))


@staff_bp.post('/<request_id>/<action>')
@require_role('superadmin', 'subadmin')
def resolve(request_id, action):
    if action not in ('close', 'send-update'):
        return jsonify(error='Invalid action.'), 400
    row = db.communication_requests.find_one({'id': request_id})
    if not row:
        return jsonify(error='Request not found.'), 404
    if row['status'] in ('sent', 'closed'):
        return jsonify(status=row['status'])
    now = utcnow().isoformat()
    if action == 'close':
        closed = db.communication_requests.find_one_and_update({'id': request_id, 'status': {'$in': ['queued', 'needs_review']}},
            {'$set': {'status': 'closed', 'resolved_by': g.user['email'], 'resolved_at': now}}, return_document=ReturnDocument.AFTER)
        if not closed:
            return jsonify(error='Request is already being handled. Refresh its status.'), 409
        return jsonify(status='closed')
    inquiry = db.quotations.find_one({'id': row['reference']})
    if not inquiry or row['ownership'] != 'original_email' or str(inquiry.get('email', '')).strip().lower() != row['email']:
        return jsonify(error='This address requires staff ownership review. Private updates are disabled.'), 409
    if not Config.SMTP_HOST:
        return jsonify(error='Email provider is not configured. No update was sent.'), 503
    try:
        status = result(inquiry)['status']
    except ValueError as exc:
        return jsonify(error=str(exc)), 409
    # Claim a send so simultaneous staff clicks cannot send duplicate messages.
    claimed = db.communication_requests.update_one({'id': request_id, 'status': 'queued'}, {'$set': {'status': 'sending'}})
    if not claimed.modified_count:
        return jsonify(error='Request is already being handled. Refresh its status.'), 409
    if not send_email(row['email'], f"Iraseth inquiry {row['reference']} update", f"Reference: {row['reference']}\nCurrent status: {status}\nContact our team for further assistance."):
        db.communication_requests.update_one({'id': request_id, 'status': 'sending'}, {'$set': {'status': 'queued', 'delivery_error_at': now}})
        return jsonify(error='Email delivery failed. Request remains queued.'), 503
    db.communication_requests.update_one({'id': request_id, 'status': 'sending'},
        {'$set': {'status': 'sent', 'resolved_by': g.user['email'], 'resolved_at': now}})
    return jsonify(status='sent')
