"""Transactional administrative audit with a verifiable ordered hash chain.

External append-only retention remains a deployment responsibility; this is not
protection against a database/OS administrator rewriting the whole chain.
"""
from datetime import datetime, timezone
import hashlib
import json
from pymongo import ReturnDocument


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def append_audit(db, actor, action, target, details, session):
    if not verify_audit(db, session):
        raise RuntimeError('Administrative audit integrity failed; mutation refused')
    state = db.account_state.find_one_and_update({'_id': 'audit_sequence'},
        {'$inc': {'sequence': 1}}, upsert=True, return_document=ReturnDocument.AFTER, session=session)
    record = {'sequence': state['sequence'], 'previous_hash': state.get('last_hash', ''),
              'at': datetime.now(timezone.utc).isoformat(), 'actor': str(actor),
              'action': action, 'target': str(target), 'details': details}
    record['hash'] = hashlib.sha256(canonical(record).encode()).hexdigest()
    db.admin_audit.insert_one(dict(record), session=session)
    db.account_state.update_one({'_id': 'audit_sequence'}, {'$set': {'last_hash': record['hash']}}, session=session)
    return record


def verify_audit(db, session=None):
    previous, sequence = '', 0
    for stored in db.admin_audit.find(session=session).sort('sequence', 1):
        record = {k: v for k, v in stored.items() if k not in ('_id', 'hash')}
        sequence += 1
        if record['sequence'] != sequence or record['previous_hash'] != previous:
            return False
        expected = hashlib.sha256(canonical(record).encode()).hexdigest()
        if expected != stored['hash']:
            return False
        previous = expected
    state = db.account_state.find_one({'_id': 'audit_sequence'}, session=session)
    return not state if sequence == 0 else bool(state and state['sequence'] == sequence and state['last_hash'] == previous)
