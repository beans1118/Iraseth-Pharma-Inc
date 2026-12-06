"""Recipient-controlled developer password + TOTP, independent of employee auth.

All factor consumption and authenticated session issuance share the existing
developer lifecycle transaction lock. Outbox processing is deliberately outside
the generic forgotten-password request path.
"""
from datetime import datetime, timedelta, timezone
from io import BytesIO
import hashlib
import hmac
import json
import secrets
import time
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from cryptography.fernet import Fernet, MultiFernet
from pymongo import ReturnDocument
import pyotp
import qrcode
import qrcode.image.svg

from modules.accounts.audit import append_audit
from .service import DeveloperProblem, now, token_digest

GENERIC = 'Developer authentication failed.'
RECOVERY_MESSAGE = 'If the account is eligible, recovery instructions will be sent.'
HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))

def hash_password(password):
    if not isinstance(password, str) or not 14 <= len(password) <= 128 or len(password.encode()) > 512:
        raise DeveloperProblem('Use a unique developer password of 14 to 128 characters.')
    return HASHER.hash(password)

def matches(hashed, password):
    supplied = password if isinstance(password, str) and len(password) <= 128 else ''
    try:
        return HASHER.verify(hashed or DUMMY_HASH, supplied)
    except (VerificationError, InvalidHashError):
        return False

def code_digest(code):
    value = code.replace('-', '').replace(' ', '').lower() if isinstance(code, str) else ''
    return hashlib.sha256(value.encode()).hexdigest()

class DeveloperPasswordAuth:
    def __init__(self, service):
        self.service = service
        self.control = service.control

    def cipher(self):
        if not self.service.settings.mfa_encryption_keys:
            raise DeveloperProblem('Developer password/MFA recovery is not configured.', 503)
        return MultiFernet([Fernet(value.encode()) for value in self.service.settings.mfa_encryption_keys])

    def encrypt(self, value):
        return self.cipher().encrypt(value.encode()).decode()

    def decrypt(self, value):
        return self.cipher().decrypt(value.encode()).decode()

    def recovery_codes(self):
        raw = [secrets.token_hex(16) for _ in range(10)]
        codes = ['-'.join(value[i:i+8] for i in range(0, 32, 8)) for value in raw]
        return codes, [code_digest(value) for value in codes]

    def factor(self, principal, code, session):
        """Consume a monotonically increasing TOTP step or one recovery hash."""
        if not isinstance(code, str) or len(code) > 80:
            raise DeveloperProblem(GENERIC, 401)
        digest = code_digest(code)
        found = next((value for value in principal.get('recovery_hashes', []) if hmac.compare_digest(value, digest)), None)
        if found:
            self.control.developer_principals.update_one({'_id': principal['_id']}, {'$pull': {'recovery_hashes': found}}, session=session)
            return 'recovery-code'
        counter = self.totp_counter(self.decrypt(principal.get('totp_encrypted', '')), code)
        if counter is None or counter <= principal.get('totp_last_counter', -1):
            raise DeveloperProblem(GENERIC, 401)
        self.control.developer_principals.update_one({'_id': principal['_id']}, {'$set': {'totp_last_counter': counter}}, session=session)
        return 'totp'

    @staticmethod
    def totp_counter(secret, code):
        if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
            return None
        current = int(time.time()) // 30
        totp = pyotp.TOTP(secret)
        for counter in (current, current - 1, current + 1):
            if hmac.compare_digest(totp.at(counter * 30), code):
                return counter
        return None

    def setup_begin(self, raw, capability):
        self.cipher()
        secret = pyotp.random_base32()
        encrypted = self.encrypt(secret)
        def write(s):
            self.service.lock(s)
            self.service.session(raw, db_session=s, touch=False)
            _, p = self.service.capability(capability, s)
            if p.get('authentication_method') != 'password_totp' or not p.get('recovery_email_authorized'):
                raise DeveloperProblem('Password and authenticator setup is not authorized.', 403)
            self.control.developer_sessions.update_one({'_id': token_digest(raw)}, {'$set': {'mfa_setup': {
                'secret': encrypted, 'generation': p['generation'], 'capability': token_digest(capability),
                'expires': time.time() + 300}}}, session=s)
            return p
        p = self.service.transaction(write)
        uri = pyotp.TOTP(secret).provisioning_uri(name=p['username'], issuer_name='Iraseth Developer Administration')
        image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)
        output = BytesIO(); image.save(output)
        return {'name': p['name'], 'username': p['username'], 'recovery_email': p['recovery_email'],
                'totp_secret': secret, 'totp_uri': uri, 'qr_svg': output.getvalue().decode()}

    def setup_complete(self, raw, capability, password, code):
        hashed = hash_password(password)
        codes, hashes = self.recovery_codes()
        def write(s):
            self.service.lock(s)
            record = self.service.session(raw, db_session=s, touch=False)
            _, p = self.service.capability(capability, s)
            if p.get('temporary_password_hash') and matches(p['temporary_password_hash'], password):
                raise DeveloperProblem('Choose a permanent password different from the initial password.')
            setup = record.get('mfa_setup', {})
            if (p.get('authentication_method') != 'password_totp' or setup.get('generation') != p['generation']
                    or setup.get('capability') != token_digest(capability) or setup.get('expires', 0) <= time.time()):
                raise DeveloperProblem('Setup invitation is unavailable or expired.', 403)
            counter = self.totp_counter(self.decrypt(setup['secret']), code)
            if counter is None:
                raise DeveloperProblem(GENERIC, 401)
            self.control.developer_principals.update_one({'_id': p['_id']}, {'$set': {
                'password_hash': hashed, 'totp_encrypted': setup['secret'], 'totp_last_counter': counter,
                'recovery_hashes': hashes, 'status': 'active', 'email_verified': True,
                'email_verified_at': now().isoformat(), 'password_changed_at': time.time()},
                '$unset': {'temporary_password_hash': '', 'temporary_password_expires': '',
                           'temporary_password_used': ''}}, session=s)
            self.control.developer_capabilities.update_many({}, {'$set': {'used': True}}, session=s)
            self.control.developer_sessions.update_many({}, {'$set': {'revoked': True}, '$unset': {'mfa_setup': '', 'mfa_pending': ''}}, session=s)
            self.control.developer_password_resets.update_many({}, {'$set': {'used': True}}, session=s)
            append_audit(self.control, p['subject'], 'developer.password-totp-enrolled', 'sole_operator', {'method': 'password_totp'}, s)
        self.service.transaction(write)
        # Setup does not issue a fully authenticated session. Explicit sign-in follows.
        return {'ready': True, 'recovery_codes': codes}

    def begin(self, raw, identifier, password, purpose='login'):
        if purpose not in ('login', 'stepup'):
            raise DeveloperProblem(GENERIC, 401)
        identity = identifier.strip().lower() if isinstance(identifier, str) and len(identifier) <= 254 else ''
        p = self.control.developer_principals.find_one({'_id': 'sole_operator'})
        if p and p.get('status') == 'pending' and p.get('temporary_password_hash'):
            return self.initial_password(raw, identity, password, p, purpose)
        verified = matches((p or {}).get('password_hash'), password)
        eligible = (p and p.get('status') == 'active' and p.get('email_verified') and p.get('totp_encrypted')
                    and p.get('authentication_method') == 'password_totp' and identity in (p.get('username'), p.get('recovery_email')))
        if not verified or not eligible:
            self.service.audit('authentication', 'developer.login-rejected', 'sole_operator', {'result': 'denied'})
            raise DeveloperProblem(GENERIC, 401)
        def write(s):
            self.service.lock(s)
            self.service.session(raw, authenticated=purpose == 'stepup', db_session=s, touch=False)
            current = self.service.principal(s)
            if (current['generation'] != p['generation'] or current.get('auth_version', 0) != p.get('auth_version', 0)
                    or current.get('password_hash') != p.get('password_hash')):
                raise DeveloperProblem(GENERIC, 401)
            self.control.developer_sessions.update_one({'_id': token_digest(raw)}, {'$set': {'mfa_pending': {
                'generation': p['generation'], 'auth_version': p.get('auth_version', 0),
                'purpose': purpose, 'expires': time.time() + 120}}}, session=s)
        self.service.transaction(write)
        return {'mfa_required': True}

    def initial_password(self, raw, identity, password, principal, purpose):
        verified = matches(principal.get('temporary_password_hash'), password)
        if (not verified or purpose != 'login' or identity != principal.get('username')
                or principal.get('temporary_password_used')
                or principal.get('temporary_password_expires', 0) <= time.time()):
            self.service.audit('authentication', 'developer.login-rejected', 'sole_operator', {'result': 'denied'})
            raise DeveloperProblem(GENERIC, 401)
        capability = secrets.token_urlsafe(32)
        def write(s):
            self.service.lock(s)
            self.service.session(raw, db_session=s, touch=False)
            p = self.service.principal(s, active=False)
            if (p['generation'] != principal['generation'] or p.get('status') != 'pending'
                    or p.get('temporary_password_used') or p.get('temporary_password_expires', 0) <= time.time()
                    or p.get('temporary_password_hash') != principal['temporary_password_hash']):
                raise DeveloperProblem(GENERIC, 401)
            self.control.developer_principals.update_one({'_id': p['_id']},
                {'$set': {'temporary_password_used': True}}, session=s)
            self.control.developer_capabilities.insert_one({'_id': token_digest(capability),
                'generation': p['generation'], 'environment': self.service.settings.environment,
                'used': False, 'expires_epoch': min(time.time() + 600, p['temporary_password_expires'])}, session=s)
            append_audit(self.control, p['subject'], 'developer.initial-password-consumed', 'sole_operator', {}, s)
        self.service.transaction(write)
        return {'setup_required': True, 'capability': capability}

    def complete(self, raw, code):
        def write(s):
            self.service.lock(s)
            record = self.service.session(raw, db_session=s, touch=False)
            p = self.service.principal(s)
            pending = record.get('mfa_pending', {})
            if (pending.get('expires', 0) <= time.time() or pending.get('generation') != p['generation']
                    or pending.get('auth_version') != p.get('auth_version', 0)):
                raise DeveloperProblem(GENERIC, 401)
            if pending['purpose'] == 'stepup':
                self.service.session(raw, authenticated=True, db_session=s, touch=False)
            method = self.factor(p, code, s)
            self.control.developer_sessions.update_one({'_id': record['_id']}, {'$set': {'revoked': True}, '$unset': {'mfa_pending': ''}}, session=s)
            new_raw = self.service.new_session(True, p['generation'], s,
                absolute_deadline=record['expires_epoch'] if pending['purpose']=='stepup' else None)
            self.control.developer_sessions.update_one({'_id': token_digest(new_raw)}, {'$set': {'authentication_method': 'password_totp'}}, session=s)
            append_audit(self.control, p['subject'], 'developer.' + pending['purpose'], 'sole_operator', {'method': method, 'result': 'success'}, s)
            return new_raw
        try:
            return self.service.transaction(write)
        except DeveloperProblem:
            self.service.audit('authentication', 'developer.mfa-rejected', 'sole_operator', {'result': 'denied'})
            raise DeveloperProblem(GENERIC, 401) from None

    def queue_reset(self, identifier):
        # Every valid public request has the same encrypted insertion path.
        identity = identifier.strip().lower() if isinstance(identifier, str) and len(identifier) <= 254 else ''
        if self.service.settings.profile == 'production':
            from .recovery_transport import DeveloperRecoveryTransport
            DeveloperRecoveryTransport(self.service).validate()
            heartbeat = self.control.monitoring_state.find_one({'_id':'recovery-worker'})
            if not heartbeat or heartbeat.get('last_epoch',0)<time.time()-120:
                raise DeveloperProblem('Developer recovery delivery is temporarily unavailable.',503)
        encrypted = self.encrypt(identity)
        self.control.developer_mail_jobs.insert_one({'_id': uuid4().hex, 'identifier': encrypted,
            'state': 'pending', 'created_epoch': time.time(), 'expires_at': now() + timedelta(minutes=30)})
        return {'message': RECOVERY_MESSAGE}

    def process_mail_job(self):
        """Bounded worker operation; no account eligibility work in HTTP response."""
        job = self.control.developer_mail_jobs.find_one_and_update({'$or':[{'state':'pending'},
            {'state':'processing','lease_epoch':{'$lt':time.time()}}], 'expires_at': {'$gt': now()}},
            {'$set': {'state': 'processing','lease_epoch':time.time()+60}}, sort=[('created_epoch', 1)], return_document=ReturnDocument.AFTER)
        if not job:
            return False
        try:
            identifier = self.decrypt(job['identifier'])
            raw = secrets.token_urlsafe(32)
            def write(s):
                self.service.lock(s)
                p = self.control.developer_principals.find_one({'_id': 'sole_operator', 'status': 'active',
                    'email_verified': True, 'authentication_method': 'password_totp'}, session=s)
                if (not p or identifier not in (p.get('username'), p.get('recovery_email'))
                        or job['created_epoch'] <= p.get('password_changed_at', 0)):
                    return None
                self.control.developer_password_resets.update_many({'used': False}, {'$set': {'used': True}}, session=s)
                self.control.developer_password_resets.insert_one({'_id': token_digest(raw), 'generation': p['generation'],
                    'auth_version': p.get('auth_version', 0), 'used': False,
                    'expires_at': now() + timedelta(minutes=15)}, session=s)
                append_audit(self.control, 'recipient-recovery', 'developer.password-reset-requested', 'sole_operator', {}, s)
                return p['recovery_email']
            recipient = self.service.transaction(write)
            if recipient:
                from .recovery_transport import DeveloperRecoveryTransport
                DeveloperRecoveryTransport(self.service).send(recipient, job['_id'], raw)
                self.service.audit('recovery-transport', 'developer.recovery-delivered', 'sole_operator', {'result': 'success'})
            self.control.developer_mail_jobs.update_one({'_id': job['_id']}, {'$set': {'state': 'completed'}, '$unset': {'identifier': ''}})
        except Exception:
            self.control.developer_mail_jobs.update_one({'_id': job['_id']}, {'$set': {'state': 'failed'}, '$unset': {'identifier': ''}})
            self.service.audit('recovery-transport', 'developer.recovery-delivery-failed', 'sole_operator', {'result': 'failed'})
        return True

    def reset_password(self, token, password):
        hashed = hash_password(password)
        if not isinstance(token, str) or not 32 <= len(token) <= 200:
            raise DeveloperProblem('Password reset is invalid or unavailable.', 400)
        def write(s):
            self.service.lock(s)
            p = self.service.principal(s)
            cap = self.control.developer_password_resets.find_one({'_id': token_digest(token), 'used': False,
                'expires_at': {'$gt': now()}, 'generation': p['generation'], 'auth_version': p.get('auth_version', 0)}, session=s)
            if not cap or p.get('authentication_method') != 'password_totp':
                raise DeveloperProblem('Password reset is invalid or unavailable.', 400)
            self.control.developer_principals.update_one({'_id': p['_id']}, {'$set': {'password_hash': hashed,
                'password_changed_at': time.time()}, '$inc': {'auth_version': 1}}, session=s)
            self.invalidate(s)
            append_audit(self.control, p['subject'], 'developer.password-reset', 'sole_operator', {'mfa_retained': True}, s)
        self.service.transaction(write)
        return {'ok': True, 'message': 'Password changed. Sign in with your password and authenticator.'}

    def invalidate(self, s):
        self.control.developer_sessions.update_many({}, {'$set': {'revoked': True}, '$unset': {'mfa_pending': '', 'mfa_setup': '', 'mfa_replacement': ''}}, session=s)
        self.control.developer_password_resets.update_many({}, {'$set': {'used': True}}, session=s)
        self.control.developer_capabilities.update_many({}, {'$set': {'used': True}}, session=s)

    def security_change(self, raw, action, data):
        if action not in ('change-password', 'regenerate-codes', 'replace-totp-begin', 'replace-totp-complete'):
            raise DeveloperProblem('Unsupported developer security change.')
        new_hash = hash_password(data.get('new_password')) if action == 'change-password' else None
        p = self.service.principal()
        if not matches(p.get('password_hash'), data.get('current_password')):
            raise DeveloperProblem(GENERIC, 401)
        codes, hashes = self.recovery_codes()
        secret = pyotp.random_base32()
        encrypted = self.encrypt(secret)
        def write(s):
            self.service.lock(s)
            self.service.session(raw, authenticated=True, fresh=True, db_session=s, touch=False)
            current = self.service.principal(s)
            if current.get('password_hash') != p.get('password_hash') or current['generation'] != p['generation']:
                raise DeveloperProblem(GENERIC, 401)
            updates = {}
            if action == 'replace-totp-complete':
                record = self.service.session(raw, authenticated=True, fresh=True, db_session=s, touch=False)
                pending = record.get('mfa_replacement', {})
                if pending.get('expires', 0) <= time.time() or pending.get('generation') != current['generation']:
                    raise DeveloperProblem('Authenticator replacement is unavailable.', 403)
                counter = self.totp_counter(self.decrypt(pending['secret']), data.get('code'))
                if counter is None:
                    raise DeveloperProblem(GENERIC, 401)
                updates.update(totp_encrypted=pending['secret'], totp_last_counter=counter, recovery_hashes=hashes)
            else:
                self.factor(current, data.get('code'), s)
            if action == 'replace-totp-begin':
                self.control.developer_sessions.update_one({'_id': token_digest(raw)}, {'$set': {'mfa_replacement': {
                    'secret': encrypted, 'generation': current['generation'], 'expires': time.time() + 300}}}, session=s)
                append_audit(self.control, current['subject'], 'developer.authenticator-replacement-started', 'sole_operator', {}, s)
                return {'totp_secret': secret, 'totp_uri': pyotp.TOTP(secret).provisioning_uri(name=current['username'], issuer_name='Iraseth Developer Administration')}
            if action == 'change-password':
                updates.update(password_hash=new_hash, password_changed_at=time.time())
            if action == 'regenerate-codes':
                updates['recovery_hashes'] = hashes
            self.control.developer_principals.update_one({'_id': current['_id']}, {'$set': updates, '$inc': {'auth_version': 1}}, session=s)
            self.invalidate(s)
            append_audit(self.control, current['subject'], 'developer.' + action, 'sole_operator', {'result': 'success'}, s)
            return {'ok': True, 'reauthenticate': True, **({'recovery_codes': codes} if action != 'change-password' else {})}
        return self.service.transaction(write)
