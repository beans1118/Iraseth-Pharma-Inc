"""Reference-only tracking never exposes customer, line, pricing, staff or order IDs."""
import re

from flask import Blueprint, jsonify, request

from extensions import db
from modules.quotations import ALLOWED_STATUS, OPEN_STATUS
from api.company.orders import VALID_STATUSES
from modules.inventory.service import ORDER_STATUSES
from utils.security import client_rate_limit

bp = Blueprint('tracking', __name__, url_prefix='/api/public/tracking')
REF = re.compile(r'RFQ-[A-F0-9]{12}')


def reference(value):
    if not isinstance(value, str) or not REF.fullmatch(value.strip().upper()):
        raise ValueError('Enter an RFQ reference such as RFQ-012345ABCDEF.')
    return value.strip().upper()


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('A JSON object is required.')
    return data


@bp.before_request
def protect():
    if request.method == 'OPTIONS':
        return None
    if request.content_length and request.content_length > 8000:
        return jsonify(error='Request too large.'), 413
    blocked = client_rate_limit('rfq-tracking', 30)
    if blocked is not None:
        return blocked
    return client_rate_limit('rfq-tracking-hour', 300, 3600)


@bp.after_request
def private_cache(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@bp.errorhandler(ValueError)
def invalid(exc):
    return jsonify(error=str(exc)), 400


def public_state(inquiry, order):
    """Translate only statuses supported by the actual inquiry/order workflows."""
    current = inquiry.get('status')
    inquiry_labels = {'New': 'Inquiry Received', 'In Review': 'Under Review',
                      'Declined': 'Inquiry Declined', 'Responded': 'Response Recorded', 'Closed': 'Inquiry Closed'}
    if current != 'Accepted':
        if current not in set(ALLOWED_STATUS) | set(OPEN_STATUS):
            raise ValueError('Status awaiting staff review.')
        return inquiry_labels.get(current, 'Status awaiting staff review.')
    if not order:
        raise ValueError('Linked order status is temporarily unavailable. Please contact our team.')
    status = order.get('status')
    if status not in set(VALID_STATUSES) | set(ORDER_STATUSES):
        raise ValueError('Order status awaiting staff review.')
    return {'Pending': 'Pending Order', 'Approved': 'Approved / Processing',
            'Processing': 'Approved / Processing', 'Fulfilled': 'Fulfilled / Completed',
            'Cancelled': 'Cancelled'}[status]


def linked_order(inquiry):
    if inquiry.get('status') != 'Accepted':
        return None
    # The atomic acceptance flow owns this unique link. Never create an order here.
    order = db.orders.find_one({'source_inquiry_id': inquiry['id']},
        {'id': 1, 'status': 1, 'approved_at': 1, 'fulfilled_at': 1, 'cancelled_at': 1})
    if order and inquiry.get('order_id') == order['id']:
        return order
    return None


def result(inquiry):
    order = linked_order(inquiry)
    status = public_state(inquiry, order)
    milestones = [{'status': 'Inquiry Received', 'at': inquiry.get('created_at')}]
    # Observed events only: no simulated/future progress steps or private notes.
    for event in db.quotation_events.find({'reference': inquiry['id']}, {'to': 1, 'at': 1}).sort('at', 1):
        label = {'In Review': 'Under Review', 'Accepted': 'Pending Order', 'Declined': 'Inquiry Declined'}.get(event.get('to'))
        if label:
            milestones.append({'status': label, 'at': event.get('at')})
    if order:
        for key, label in [('approved_at', 'Approved / Processing'), ('fulfilled_at', 'Fulfilled / Completed'), ('cancelled_at', 'Cancelled')]:
            if order.get(key):
                milestones.append({'status': label, 'at': order[key]})
    if milestones[-1]['status'] != status:
        milestones.append({'status': status, 'at': None})
    return {'reference': inquiry['id'], 'status': status, 'milestones': milestones}


@bp.post('')
def track():
    data = body()
    ref = reference(data.get('reference'))
    inquiry = db.quotations.find_one({'id': ref}, {'id': 1, 'status': 1, 'created_at': 1, 'order_id': 1})
    if not inquiry:
        return jsonify(error='Reference unavailable. Check the code or contact our team.'), 404
    try:
        return jsonify(result(inquiry))
    except ValueError as exc:
        return jsonify(error=str(exc)), 503
