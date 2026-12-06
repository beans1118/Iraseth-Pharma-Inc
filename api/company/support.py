import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Blueprint, g, jsonify, request
from pymongo import ReturnDocument
from config import Config
from extensions import db
from utils.email import send_email
from utils.security import require_role

from api.public.support import utcnow, serialize, valid_text, MAX_MESSAGE, MAX_HISTORY

bp = Blueprint("staff_support", __name__, url_prefix="/api/v2/support")
log = logging.getLogger(__name__)

@bp.get('/staff/threads')
@require_role()
def staff_threads():
    threads = list(db.support_threads.find({}, {'_id': 0}).sort('updated_at', -1).limit(100))
    # Authorized staff can see order metadata in the inbox; do not expose private email in customer APIs.
    orders = {o['id']: o for o in db.orders.find({'id': {'$in': [t['order_id'] for t in threads]}},
                                                   {'_id': 0, 'id': 1, 'client': 1, 'facility': 1, 'status': 1})}
    return jsonify([{**t, 'order': orders.get(t['order_id'])} for t in threads])


@bp.get('/staff/threads/<order_id>/messages')
@require_role()
def staff_messages(order_id):
    if not db.support_threads.find_one({'order_id': order_id}):
        return jsonify(error='Conversation not found.'), 404
    messages = list(db.support_messages.find({'order_id': order_id}, {'_id': 0}).sort('at', -1).limit(MAX_HISTORY))
    return jsonify(list(reversed(messages)))


@bp.post('/staff/threads/<order_id>/messages')
@require_role("superadmin", "subadmin")
def staff_reply(order_id):
    if not db.support_threads.find_one({'order_id': order_id}):
        return jsonify(error='Conversation not found.'), 404
    body = (request.get_json(silent=True) or {}).get('body')
    if not valid_text(body, MAX_MESSAGE):
        return jsonify(error='Message must be between 1 and 2000 characters.'), 400
    message = {'id': secrets.token_hex(16), 'order_id': order_id, 'sender': 'staff',
               'sender_email': g.user['email'], 'body': body.strip(), 'at': utcnow().isoformat()}
    db.support_messages.insert_one(message)
    db.support_threads.update_one({'order_id': order_id}, {'$set': {'updated_at': message['at'], 'last_message': body.strip()[:160]}})
    return jsonify(serialize(message)), 201

@bp.post('/staff/threads')
@require_role("superadmin", "subadmin")
def staff_create_message():
    """Start a staff message attached to an existing order.

    This does not email the customer or grant access. Customers still use
    their order email and a valid OTP to access the order conversation.
    """
    data = request.get_json(silent=True) or {}
    supplied_id = str(data.get('order_id') or '').strip()
    body = data.get('body')
    if not valid_text(supplied_id, 64) or not valid_text(body, MAX_MESSAGE):
        return jsonify(error='Select an existing order and enter a message (1–2000 characters).'), 400
    order = db.orders.find_one({'id': {'$regex': '^' + re.escape(supplied_id) + '$', '$options': 'i'}}, {'id': 1, 'email': 1})
    if not order or not order.get('email'):
        return jsonify(error='An order with a registered customer email is required.'), 404
    order_id = order['id']
    now = utcnow().isoformat()
    message = {'id': secrets.token_hex(16), 'order_id': order_id, 'sender': 'staff',
               'sender_email': g.user['email'], 'body': body.strip(), 'at': now}
    db.support_threads.update_one({'order_id': order_id},
                                  {'$set': {'updated_at': now, 'last_message': body.strip()[:160]},
                                   '$setOnInsert': {'order_id': order_id, 'status': 'open'}},
                                  upsert=True)
    db.support_messages.insert_one(message)
    return jsonify(serialize(message)), 201
