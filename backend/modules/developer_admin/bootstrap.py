"""Offline, signed company-authorized enrollment/recovery. No master identity."""
from datetime import datetime, timezone
import hashlib
import time
import secrets
import re
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from webauthn.helpers import base64url_to_bytes

from modules.accounts.audit import append_audit, canonical
from .service import DeveloperProblem


def verify_authorization(settings, envelope, purpose):
    payload, signatures = envelope.get('payload'), envelope.get('signatures')
    if not isinstance(payload, dict) or not isinstance(signatures, list):
        raise DeveloperProblem('Signed company authorization is required.', 403)
    if (payload.get('purpose') != purpose or payload.get('environment') != settings.environment
            or payload.get('control_db') != settings.control_db or payload.get('company_db') != settings.company_db
            or not isinstance(payload.get('authorization_reference'), str) or not payload['authorization_reference'].strip()
            or not isinstance(payload.get('nonce'), str) or len(payload['nonce']) != 32
            or not isinstance(payload.get('subject'), str) or not payload['subject'].strip()):
        raise DeveloperProblem('Authorization scope does not match this exact environment.', 403)
    try:
        expires = datetime.fromisoformat(payload['expires_at_utc'])
        issued = datetime.fromisoformat(payload['issued_at_utc'])
        current = datetime.now(timezone.utc)
        if issued.tzinfo is None or expires.tzinfo is None or not issued <= current < expires or (expires - issued).total_seconds() > 3600:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise DeveloperProblem('Authorization expired or has invalid timestamps.', 403) from None
    signers, signing_keys = set(), set()
    for signature in signatures:
        if not isinstance(signature, dict):
            raise DeveloperProblem('Invalid company authorization signature.', 403)
        signer = signature.get('signer')
        if signer not in settings.approval_keys or signer in signers:
            continue
        try:
            key_bytes = bytes.fromhex(settings.approval_keys[signer])
            if key_bytes in signing_keys:
                continue
            key = Ed25519PublicKey.from_public_bytes(key_bytes)
            key.verify(base64url_to_bytes(signature['signature']), canonical(payload).encode())
            signers.add(signer)
            signing_keys.add(key_bytes)
        except Exception:
            raise DeveloperProblem('Invalid company authorization signature.', 403) from None
    if len(signers) < (2 if purpose == 'developer_recovery' else 1):
        raise DeveloperProblem('Two distinct configured company approvals are required for recovery; bootstrap needs one.', 403)
    if purpose == 'developer_bootstrap' and payload['subject'] != settings.operator_subject:
        raise DeveloperProblem('Initial enrollment must match the configured sole routine operator.', 403)
    method = payload.get('authentication_method', 'webauthn')
    if method not in ('webauthn', 'password_totp'):
        raise DeveloperProblem('Unsupported authorized developer authentication method.', 403)
    if method == 'password_totp':
        if (not isinstance(payload.get('name'), str) or not 1 <= len(payload['name'].strip()) <= 120
                or not isinstance(payload.get('username'), str) or not re.fullmatch(r'[a-z][a-z0-9._-]{2,63}', payload['username'])
                or not isinstance(payload.get('recovery_email'), str) or len(payload['recovery_email']) > 254
                or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', payload['recovery_email'])
                or payload.get('recovery_email_verified') is not True):
            raise DeveloperProblem('Named identity, unique username and independently verified recovery email are required.', 403)
        if not settings.mfa_encryption_keys:
            raise DeveloperProblem('Independent developer MFA encryption is not configured.', 503)
    temporary_until = payload.get('temporary_until', 0)
    if (not isinstance(temporary_until, (int, float)) or temporary_until and
            not time.time() < temporary_until <= time.time() + 86400):
        raise DeveloperProblem('Recovery authority expiry is invalid.', 403)
    if payload['subject'] != settings.operator_subject and (not isinstance(temporary_until, (int, float))
            or not time.time() < temporary_until <= time.time() + 86400):
        raise DeveloperProblem('Replacement recovery authority must be named and expire within 24 hours.', 403)
    return payload, sorted(signers)


def bootstrap(service, envelope, recovery=False, apply=False, temporary_password=None):
    purpose = 'developer_recovery' if recovery else 'developer_bootstrap'
    payload, signers = verify_authorization(service.settings, envelope, purpose)
    temporary_hash = None
    if temporary_password is not None:
        if payload.get('authentication_method') != 'password_totp':
            raise DeveloperProblem('Initial credentials require authorized password/TOTP enrollment.', 403)
        from .password_auth import hash_password
        temporary_hash = hash_password(temporary_password)
    existing = service.control.developer_principals.find_one({'_id': 'sole_operator'})
    if (not recovery and existing) or (recovery and not existing):
        raise DeveloperProblem('Duplicate initial enrollment or unavailable recovery target.', 409)
    authorization_id = hashlib.sha256(canonical(payload).encode()).hexdigest()
    if service.control.used_authorizations.find_one({'_id': authorization_id}):
        raise DeveloperProblem('This authorization has already been used.', 409)
    if not apply:
        return {'status': 'reviewed-no-writes', 'purpose': purpose, 'subject': payload['subject'], 'signers': signers}
    raw, generation = secrets.token_urlsafe(32), uuid4().hex
    def write(session):
        service.lock(session)
        current = service.control.developer_principals.find_one({'_id': 'sole_operator'}, session=session)
        if (not recovery and current) or (recovery and not current):
            raise DeveloperProblem('Developer identity changed during bootstrap.', 409)
        service.control.used_authorizations.insert_one({'_id': authorization_id, 'purpose': purpose,
            'reference': payload['authorization_reference'], 'used_at': datetime.now(timezone.utc).isoformat()}, session=session)
        if recovery:
            service.control.developer_sessions.update_many({}, {'$set': {'revoked': True}}, session=session)
            service.control.developer_credentials.update_many({}, {'$set': {'revoked': True}}, session=session)
            service.control.developer_capabilities.update_many({}, {'$set': {'used': True}}, session=session)
        principal = {'_id': 'sole_operator', 'subject': payload['subject'], 'handle': secrets.token_bytes(32),
            'generation': generation, 'status': 'pending', 'temporary_until': payload.get('temporary_until', 0),
            'authorization_reference': payload['authorization_reference']}
        method = payload.get('authentication_method', 'webauthn')
        if recovery and current and current.get('authentication_method') == 'password_totp' and method != 'password_totp':
            raise DeveloperProblem('Password/TOTP recovery requires explicit signed identity and MFA setup scope.', 403)
        principal['authentication_method'] = method
        if method == 'password_totp':
            principal.update(name=payload['name'].strip(), username=payload['username'],
                recovery_email=payload['recovery_email'].lower(), recovery_email_authorized=True,
                email_verified=False, auth_version=(current or {}).get('auth_version', 0) + 1)
            if temporary_hash:
                principal.update(temporary_password_hash=temporary_hash,
                    temporary_password_expires=time.time() + 600, temporary_password_used=False)
        service.control.developer_principals.replace_one({'_id': 'sole_operator'}, principal, upsert=True, session=session)
        if not temporary_hash:
            service.control.developer_capabilities.insert_one({'_id': hashlib.sha256(raw.encode()).hexdigest(),
                'generation': generation, 'environment': service.settings.environment, 'used': False,
                'expires_epoch': time.time() + 600}, session=session)
        append_audit(service.control, 'company-authorized-cli', purpose, 'sole_operator',
                     {'subject': payload['subject'], 'signers': signers, 'reference': payload['authorization_reference']}, session)
    service.transaction(write)
    if temporary_hash:
        return {'status': 'pending-initial-password', 'expires_in_seconds': 600,
                'login_url': service.settings.origin + '/login', 'username': payload['username']}
    password_setup = payload.get('authentication_method') == 'password_totp'
    return {'status': 'pending-password-totp-setup' if password_setup else 'pending-two-key-enrollment',
            'enrollment_url': service.settings.origin + ('/login#setup=' if password_setup else '/#enroll=') + raw,
            'expires_in_seconds': 600, 'purpose': purpose}
