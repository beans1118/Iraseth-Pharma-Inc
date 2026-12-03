"""Developer sessions, requests and narrowly scoped provisioning service."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
import time
from uuid import uuid4
from contextlib import contextmanager
from contextvars import ContextVar

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from webauthn import (generate_registration_options, generate_authentication_options,
                      verify_registration_response, verify_authentication_response)
from webauthn.helpers import options_to_json, bytes_to_base64url, base64url_to_bytes
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, UserVerificationRequirement,
                                      PublicKeyCredentialDescriptor, ResidentKeyRequirement)

from modules.accounts.audit import append_audit, canonical, verify_audit
from modules.accounts.service import AccountService, AccountProblem, clean_identity, public_user
from modules.accounts.transport import InvitationTransport
from utils.account_status import account_active


class DeveloperProblem(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


def token_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class DeveloperService:
    def __init__(self, client, settings):
        self.client, self.settings = client, settings
        self.control, self.company = client[settings.control_db], client[settings.company_db]
        self._authorization = ContextVar('developer_authorization', default=None)
        from .password_auth import DeveloperPasswordAuth
        self.password_auth = DeveloperPasswordAuth(self)
        self.accounts = AccountService(self.company, settings.environment, InvitationTransport(
            self.company, settings.environment, settings.activation_origin, settings.invitation_transport,
            settings.mailbox, {k: __import__('os').environ.get('ACCOUNT_SMTP_' + k.upper(), '')
                               for k in ('host', 'port', 'sender', 'username', 'password')}))
        self.employee_accounts = AccountService(self.company, settings.environment, self.accounts.transport,
            mutation_authorizer=self.authorize_employee_mutation, transaction_runner=self.transaction)
        from .monitoring import SystemMonitor
        self.monitor = SystemMonitor(self)

    def authorize_employee_mutation(self, actor, session):
        authorization = self._authorization.get()
        if not authorization or not authorization[1]:
            raise DeveloperProblem('Fresh developer authorization is required.', 403)
        self.session(authorization[0], authenticated=True, fresh=True, db_session=session, touch=False)
        principal = self.principal(session)
        if actor != principal['subject']:
            raise DeveloperProblem('Developer identity changed.', 403)
        return principal

    def initialize_indexes(self):
        if self.settings.profile == 'production':
            from .database_boundary import verify_indexes
            verify_indexes(self)
            return
        for db in (self.control, self.company):
            db.admin_audit.create_index('sequence', unique=True)
            db.account_state.create_index('revision')
        self.company.users.create_index('email', unique=True)
        self.company.account_invitations.create_index('id', unique=True)
        self.company.account_invitations.create_index('token_digest', unique=True)
        self.company.account_invitations.create_index('expires_at', expireAfterSeconds=0)
        self.company.account_provisioning.create_index('invitation_id', unique=True)
        self.company.account_provisioning.create_index([('user_id', 1), ('environment', 1)])
        self.control.developer_credentials.create_index('credential_id', unique=True)
        self.control.developer_sessions.create_index('expires_at', expireAfterSeconds=0)
        self.control.developer_challenges.create_index('expires_at', expireAfterSeconds=0)
        self.control.developer_rate_limits.create_index('expires_at', expireAfterSeconds=0)
        self.control.gateway_assertions.create_index('expires_at', expireAfterSeconds=0)
        self.control.account_requests.create_index('idempotency_key', unique=True)
        self.control.developer_password_resets.create_index('expires_at', expireAfterSeconds=0)
        self.control.developer_mail_jobs.create_index('expires_at', expireAfterSeconds=0)
        self.control.developer_principals.create_index('username', unique=True, partialFilterExpression={'username': {'$type': 'string'}})
        for db in (self.company, self.control):
            db.technical_events.create_index('expires_at', expireAfterSeconds=0)
            db.technical_events.create_index([('at', -1), ('service', 1)])
        self.control.monitoring_checks.create_index('expires_at', expireAfterSeconds=0)
        self.control.technical_incidents.create_index('expires_at', expireAfterSeconds=0)
        # Provisioning/recovery collections exist before multi-document transactions.
        for name in ('developer_principals', 'developer_capabilities', 'used_authorizations', 'maintenance_notices', 'monitoring_state'):
            if name not in self.control.list_collection_names():
                self.control.create_collection(name)

    def transaction(self, callback):
        def guarded(session):
            authorization = self._authorization.get()
            if authorization:
                self.lock(session)
                self.session(authorization[0], authenticated=True, fresh=authorization[1], db_session=session, touch=False)
            return callback(session)
        try:
            with self.client.start_session() as session:
                return session.with_transaction(guarded, read_concern=ReadConcern('snapshot'),
                                                write_concern=WriteConcern('majority'))
        except DuplicateKeyError:
            raise DeveloperProblem('Duplicate identity, request or already-consumed operation.', 409) from None

    @contextmanager
    def authorized(self, raw, fresh=True):
        token = self._authorization.set((raw, fresh))
        try:
            yield
        finally:
            self._authorization.reset(token)

    def lock(self, session):
        self.control.account_state.find_one_and_update({'_id': 'developer_lifecycle'}, {'$inc': {'revision': 1}},
                                                       upsert=True, session=session)

    def audit(self, actor, action, target='', details=None):
        self.transaction(lambda s: append_audit(self.control, actor, action, target, details or {}, s))

    def limited(self, scope, principal, limit=None):
        bucket = int(time.time()) // 60
        key = token_digest(scope + ':' + principal + ':' + str(bucket))
        row = self.control.developer_rate_limits.find_one_and_update({'_id': key},
            {'$inc': {'count': 1}, '$setOnInsert': {'expires_at': now() + timedelta(minutes=2)}},
            upsert=True, return_document=ReturnDocument.AFTER)
        if row['count'] > (limit or self.settings.rate_limit):
            raise DeveloperProblem('Too many attempts. Try again after the current minute.', 429)

    def principal(self, session=None, active=True):
        principal = self.control.developer_principals.find_one({'_id': 'sole_operator'}, session=session)
        if (not principal or (active and principal.get('status') != 'active')
                or (principal.get('temporary_until', 0) and principal['temporary_until'] < time.time())):
            raise DeveloperProblem('Developer identity is unavailable.', 401)
        return principal

    def session(self, raw, authenticated=False, fresh=False, db_session=None, touch=True):
        record = self.control.developer_sessions.find_one({'_id': token_digest(raw or ''), 'revoked': False}, session=db_session)
        if not record or record['expires_epoch'] <= time.time() or record['idle_epoch'] <= time.time():
            raise DeveloperProblem('Developer session is unavailable or expired.', 401)
        if authenticated:
            p = self.principal(db_session)
            if (not record.get('authenticated') or record.get('generation') != p['generation']
                    or record.get('auth_version', 0) != p.get('auth_version', 0)):
                raise DeveloperProblem('Separate developer authentication is required.', 401)
            if fresh and record.get('fresh_at', 0) < time.time() - self.settings.fresh_seconds:
                raise DeveloperProblem('Verify your identity again before this sensitive action.', 428)
        if touch:
            updated = self.control.developer_sessions.update_one({'_id': record['_id'], 'revoked': False,
                'expires_epoch': {'$gt': time.time()}, 'idle_epoch': {'$gt': time.time()}},
                {'$max': {'idle_epoch': min(time.time() + self.settings.idle_seconds, record['expires_epoch'])}}, session=db_session)
            if updated.matched_count != 1:
                raise DeveloperProblem('Developer session was revoked during validation.', 401)
        return record

    def new_session(self, authenticated=False, generation=None, session=None, absolute_deadline=None):
        raw = secrets.token_urlsafe(32)
        expiry = time.time() + (self.settings.session_seconds if authenticated else 600)
        if absolute_deadline is not None:
            expiry = min(expiry, absolute_deadline)
        principal = self.principal(session, active=authenticated) if generation is not None else None
        if principal and principal.get('temporary_until'):
            expiry = min(expiry, principal['temporary_until'])
        self.control.developer_sessions.insert_one({'_id': token_digest(raw), 'authenticated': authenticated,
            'generation': generation, 'revoked': False, 'created_at': now().isoformat(),
            'auth_version': principal.get('auth_version', 0) if principal else 0,
            'fresh_at': time.time() if authenticated else 0, 'expires_epoch': expiry,
            'idle_epoch': min(time.time() + self.settings.idle_seconds, expiry),
            'expires_at': datetime.fromtimestamp(expiry, timezone.utc)}, session=session)
        return raw

    def csrf(self, raw):
        return hmac.new(self.settings.csrf_key.encode(), raw.encode(), hashlib.sha256).hexdigest()

    def capability(self, raw, session=None):
        if not isinstance(raw, str) or len(raw) < 32:
            raise DeveloperProblem('Enrollment capability is unavailable.', 403)
        cap = self.control.developer_capabilities.find_one({'_id': token_digest(raw), 'used': False,
              'environment': self.settings.environment, 'expires_epoch': {'$gt': time.time()}}, session=session)
        if not cap:
            raise DeveloperProblem('Enrollment capability expired, revoked or already consumed.', 403)
        p = self.principal(session, active=False)
        if p['status'] != 'pending' or cap['generation'] != p['generation']:
            raise DeveloperProblem('Enrollment is not available.', 403)
        return cap, p

    def challenge(self, raw_session, purpose, capability=None, label='Security key'):
        session_record = self.session(raw_session, authenticated=purpose in ('stepup', 'key-add'), fresh=purpose == 'key-add')
        if purpose == 'enroll':
            _, principal = self.capability(capability)
            if principal.get('authentication_method', 'webauthn') != 'webauthn':
                raise DeveloperProblem('Complete the authorized password and authenticator setup invitation.', 403)
        else:
            principal = self.principal()
        credentials = list(self.control.developer_credentials.find({'revoked': False, 'generation': principal['generation']}))
        descriptors = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(c['credential_id'])) for c in credentials]
        if purpose in ('enroll', 'key-add'):
            options = generate_registration_options(rp_id=self.settings.rp_id, rp_name='Iraseth Developer Administration',
                user_name=principal['subject'], user_id=principal['handle'], exclude_credentials=descriptors,
                authenticator_selection=AuthenticatorSelectionCriteria(user_verification=UserVerificationRequirement.REQUIRED,
                                                                       resident_key=ResidentKeyRequirement.PREFERRED))
        elif purpose in ('login', 'stepup'):
            options = generate_authentication_options(rp_id=self.settings.rp_id, allow_credentials=descriptors,
                                                     user_verification=UserVerificationRequirement.REQUIRED)
        else:
            raise DeveloperProblem('Unsupported authentication ceremony.')
        challenge_id = uuid4().hex
        self.control.developer_challenges.insert_one({'_id': challenge_id, 'challenge': options.challenge,
            'purpose': purpose, 'session_id': session_record['_id'], 'generation': principal['generation'],
            'capability_digest': token_digest(capability) if purpose == 'enroll' else None,
            'label': str(label)[:80], 'used': False, 'expires_at': now() + timedelta(seconds=self.settings.challenge_seconds)})
        return {'challenge_id': challenge_id, 'options': json.loads(options_to_json(options))}

    def finish(self, raw_session, challenge_id, credential, capability=None):
        if (not isinstance(challenge_id, str) or len(challenge_id) != 32 or not isinstance(credential, dict)
                or not isinstance(credential.get('id'), str) or len(credential['id']) > 2048):
            raise DeveloperProblem('Invalid passkey ceremony payload.')
        self.session(raw_session)
        challenge = self.control.developer_challenges.find_one_and_update({'_id': challenge_id,
            'session_id': token_digest(raw_session), 'used': False, 'expires_at': {'$gt': now()}}, {'$set': {'used': True}})
        if not challenge:
            raise DeveloperProblem('Ceremony expired or already used.', 400)
        purpose = challenge['purpose']
        try:
            client_data = json.loads(base64url_to_bytes(credential['response']['clientDataJSON']))
            if (client_data.get('crossOrigin', False) is not False
                    or client_data.get('topOrigin', self.settings.origin) != self.settings.origin):
                raise DeveloperProblem('Cross-origin passkey ceremonies are not permitted.', 403)
            if purpose in ('enroll', 'key-add'):
                if purpose == 'enroll':
                    _, p = self.capability(capability)
                    if challenge['capability_digest'] != token_digest(capability):
                        raise DeveloperProblem('Wrong enrollment capability.', 403)
                else:
                    self.session(raw_session, authenticated=True, fresh=True)
                    p = self.principal()
                verified = verify_registration_response(credential=credential, expected_challenge=challenge['challenge'],
                    expected_rp_id=self.settings.rp_id, expected_origin=self.settings.origin, require_user_verification=True)
                def register(s):
                    self.lock(s)
                    self.session(raw_session, authenticated=purpose == 'key-add', fresh=purpose == 'key-add', db_session=s, touch=False)
                    if challenge['expires_at'].replace(tzinfo=timezone.utc) <= now():
                        raise DeveloperProblem('Ceremony expired during verification.', 400)
                    current = self.principal(s, active=purpose == 'key-add')
                    if current['generation'] != challenge['generation']:
                        raise DeveloperProblem('Enrollment generation changed.', 409)
                    if purpose == 'enroll':
                        self.capability(capability, s)
                    self.control.developer_credentials.insert_one({'credential_id': bytes_to_base64url(verified.credential_id),
                        'public_key': verified.credential_public_key, 'sign_count': verified.sign_count,
                        'generation': current['generation'], 'label': challenge['label'], 'revoked': False,
                        'created_at': now().isoformat()}, session=s)
                    count = self.control.developer_credentials.count_documents({'generation': current['generation'], 'revoked': False}, session=s)
                    if purpose == 'enroll' and count >= 2:
                        self.control.developer_principals.update_one({'_id': 'sole_operator'}, {'$set': {'status': 'active'}}, session=s)
                        self.control.developer_capabilities.update_many({'used': False}, {'$set': {'used': True}}, session=s)
                    if purpose == 'key-add':
                        self.control.developer_sessions.update_many({'authenticated': True}, {'$set': {'revoked': True}}, session=s)
                    append_audit(self.control, current['subject'], 'developer.key-enrolled', 'sole_operator',
                                 {'label': challenge['label'], 'key_count': count}, s)
                    return count
                count = self.transaction(register)
                return {'enrolled_keys': count, 'ready': count >= 2}, None
            self.session(raw_session, authenticated=purpose == 'stepup')
            p = self.principal()
            user_handle = credential.get('response', {}).get('userHandle')
            if user_handle is not None and base64url_to_bytes(user_handle) != p['handle']:
                raise DeveloperProblem('Passkey user identity does not match.', 401)
            stored = self.control.developer_credentials.find_one({'credential_id': credential.get('id'),
                        'generation': p['generation'], 'revoked': False})
            if not stored or challenge['generation'] != p['generation']:
                raise DeveloperProblem('Unknown or revoked credential.', 401)
            verified = verify_authentication_response(credential=credential, expected_challenge=challenge['challenge'],
                expected_rp_id=self.settings.rp_id, expected_origin=self.settings.origin,
                credential_public_key=stored['public_key'], credential_current_sign_count=stored['sign_count'],
                require_user_verification=True)
            def authenticate(s):
                self.lock(s)
                source_session = self.session(raw_session, authenticated=purpose == 'stepup', db_session=s, touch=False)
                if challenge['expires_at'].replace(tzinfo=timezone.utc) <= now():
                    raise DeveloperProblem('Ceremony expired during verification.', 400)
                current = self.principal(s)
                record = self.control.developer_credentials.find_one({'_id': stored['_id'], 'revoked': False}, session=s)
                if (not record or record['sign_count'] != stored['sign_count'] or current['generation'] != p['generation']
                        or current.get('auth_version', 0) != p.get('auth_version', 0)):
                    raise DeveloperProblem('Credential changed during verification.', 409)
                self.control.developer_credentials.update_one({'_id': stored['_id']},
                    {'$set': {'sign_count': verified.new_sign_count, 'last_used_at': now().isoformat()}}, session=s)
                self.control.developer_sessions.update_one({'_id': token_digest(raw_session)}, {'$set': {'revoked': True}}, session=s)
                new_raw = self.new_session(True, current['generation'], s,
                    absolute_deadline=source_session['expires_epoch'] if purpose == 'stepup' else None)
                append_audit(self.control, current['subject'], 'developer.' + purpose, 'sole_operator', {}, s)
                return new_raw
            raw = self.transaction(authenticate)
            return {'authenticated': True, 'csrf_token': self.csrf(raw)}, raw
        except DeveloperProblem:
            raise
        except Exception as exc:
            self.audit('authentication', 'developer.ceremony-rejected', challenge_id, {'error_type': type(exc).__name__})
            raise DeveloperProblem('Passkey verification failed.', 400) from None

    def create_request(self, actor, data):
        email, name = clean_identity(data)
        kind = data.get('kind', 'initial_superadmin')
        if kind not in ('initial_superadmin', 'additional_superadmin', 'privileged_recovery'):
            raise DeveloperProblem('Unsupported request type.')
        required = ('requester', 'authorization_reference', 'idempotency_key')
        if any(not isinstance(data.get(k), str) or not 1 <= len(data[k].strip()) <= 300 for k in required):
            raise DeveloperProblem('Requester, authorization reference and idempotency key are required.')
        request_id = uuid4().hex
        row = {'_id': request_id, 'email': email, 'name': name, 'kind': kind, 'status': 'pending_verification',
               **{k: data[k].strip() for k in required}, 'version': 1, 'environment': self.settings.environment,
               'created_at': now().isoformat(), 'updated_at': now().isoformat()}
        def write(s):
            self.lock(s)
            self.control.account_requests.insert_one(dict(row), session=s)
            append_audit(self.control, actor, 'request.recorded', request_id, {'kind': kind, 'recipient': email}, s)
        self.transaction(write)
        return row

    def decide_request(self, actor, request_id, action, data):
        if action not in ('verify', 'approve', 'reject'):
            raise DeveloperProblem('Unsupported decision.')
        if not isinstance(data.get('reason'), str) or not 1 <= len(data['reason'].strip()) <= 500:
            raise DeveloperProblem('Record the verification/decision reason.')
        if action == 'verify' and data.get('company_contact_id') not in self.settings.management_contacts:
            raise DeveloperProblem('An independently established configured company contact is required.', 403)
        def write(s):
            self.lock(s)
            row = self.control.account_requests.find_one({'_id': request_id, 'environment': self.settings.environment}, session=s)
            allowed = ('pending_verification',) if action == 'verify' else (('verified',) if action == 'approve' else ('pending_verification', 'verified'))
            if not row or row['status'] not in allowed or data.get('version') != row['version']:
                raise DeveloperProblem('Request state/version changed or decision is not allowed.', 409)
            updates = {'status': {'verify': 'verified', 'approve': 'approved', 'reject': 'rejected'}[action],
                       'updated_at': now().isoformat(), 'decision_reason': data['reason'].strip()}
            if action == 'verify':
                updates.update(company_contact_id=data['company_contact_id'], verified_by=actor)
            self.control.account_requests.update_one({'_id': request_id}, {'$set': updates, '$inc': {'version': 1}}, session=s)
            append_audit(self.control, actor, 'request.' + action, request_id,
                         {'reason': updates['decision_reason'], 'company_contact_id': row.get('company_contact_id', data.get('company_contact_id'))}, s)
            return {**row, **updates, 'version': row['version'] + 1}
        return self.transaction(write)

    def provision(self, actor, request_id):
        self.accounts.transport.validate()
        def write(s):
            self.lock(s)
            self.accounts.lock(s)
            row = self.control.account_requests.find_one({'_id': request_id, 'status': 'approved',
                'environment': self.settings.environment}, session=s)
            if not row or row.get('company_contact_id') not in self.settings.management_contacts:
                raise DeveloperProblem('Verified, approved company authorization required.', 409)
            user = self.company.users.find_one({'email': row['email']}, session=s)
            before = public_user(user) if user else None
            if row['kind'] == 'initial_superadmin':
                if self.company.users.count_documents({'role': 'superadmin'}, session=s):
                    raise DeveloperProblem('Initial company Superadmin already exists.', 409)
                self.company.account_state.insert_one({'_id': 'initial_superadmin_provisioned', 'request_id': request_id}, session=s)
            if row['kind'] == 'privileged_recovery':
                if not user or user['role'] != 'superadmin' or user.get('status') == 'deleted' or user.get('deleted') or user.get('deleted_at'):
                    raise DeveloperProblem('An eligible company Superadmin is required for privileged recovery.', 409)
                # Deliberate company-authorized recovery suspends compromised
                # credentials, including the last Superadmin, until activation.
                self.accounts.revoke(user, s)
                self.company.users.update_one({'_id': user['_id']}, {'$set': {'status': 'pending', 'is_active': False, 'disabled': False},
                                               '$unset': {'password_hash': ''}}, session=s)
                user.update(status='pending', is_active=False, disabled=False)
                self.company.users.update_one({'_id': user['_id']}, {'$set': {'privileged_approval_id': request_id}}, session=s)
                user['privileged_approval_id'] = request_id
                purpose = 'recovery'
            else:
                if row['kind'] == 'additional_superadmin' and not any(account_active(u) or u.get('status') == 'pending'
                        for u in self.company.users.find({'role': 'superadmin'}, session=s)):
                    raise DeveloperProblem('Initial company provisioning must precede additional Superadmin access.', 409)
                if user:
                    if row['kind'] != 'additional_superadmin' or user['role'] == 'superadmin' or user.get('status') == 'deleted' or user.get('deleted') or user.get('deleted_at'):
                        raise DeveloperProblem('Recipient identity already exists; use the controlled recovery workflow.', 409)
                    self.accounts.revoke(user, s)
                    updates = {'role': 'superadmin', 'status': 'pending', 'is_active': False, 'disabled': False,
                               'privileged_approval_id': request_id, 'updated_at': now().isoformat()}
                    self.company.users.update_one({'_id': user['_id']}, {'$set': updates, '$unset': {'password_hash': ''}}, session=s)
                    user.update(updates)
                else:
                    timestamp = now().isoformat()
                    user = {'email': row['email'], 'name': row['name'], 'role': 'superadmin', 'status': 'pending',
                            'is_active': False, 'created_at': timestamp, 'updated_at': timestamp,
                            'privileged_approval_id': request_id}
                    self.company.users.insert_one(user, session=s)
                purpose = 'activation'
            append_audit(self.company, actor, 'account.privileged-prepared', user['email'],
                         {'request_id': request_id, 'kind': row['kind'], 'before': before, 'after': public_user(user)}, s)
            self.company.account_provisioning.insert_one({'_id': request_id, 'user_id': user['_id'],
                'email': user['email'], 'environment': self.settings.environment, 'kind': row['kind'],
                'status': 'pending', 'purpose': purpose, 'authorization_reference': row['authorization_reference'],
                'company_contact_id': row['company_contact_id'], 'created_at': now().isoformat()}, session=s)
            invitation = self.accounts.invitation(user, purpose, actor, s, provisioning_id=request_id)
            self.control.account_requests.update_one({'_id': request_id}, {'$set': {'status': 'invited',
                'invitation_id': invitation['id'], 'updated_at': now().isoformat()}, '$inc': {'version': 1}}, session=s)
            append_audit(self.control, actor, 'request.provisioned', request_id, {'recipient': row['email'], 'kind': row['kind']}, s)
            return invitation
        return self.accounts.deliver(self.transaction(write))

    def invitation_action(self, actor, invitation_id, action):
        if action not in ('resend', 'revoke'):
            raise DeveloperProblem('Unsupported invitation action.')
        if action == 'resend':
            self.accounts.transport.validate()
        def write(s):
            self.lock(s)
            self.accounts.lock(s)
            history = self.company.account_provisioning.find_one({'invitation_id': invitation_id,
                'environment': self.settings.environment}, session=s)
            if not history:
                # Upgrade pre-hardening pending requests using durable verified
                # approval/audit evidence, even after their invitation TTL ran.
                legacy = self.control.account_requests.find_one({'invitation_id': invitation_id,
                    'environment': self.settings.environment, 'status': 'invited'}, session=s)
                if legacy and legacy.get('company_contact_id') in self.settings.management_contacts:
                    recipient = self.company.users.find_one({'email': legacy['email']}, session=s)
                    prepared = self.company.admin_audit.find_one({'action': 'account.privileged-prepared',
                        'target': legacy['email']}, sort=[('sequence', -1)], session=s)
                    completed = self.company.admin_audit.find_one({'action': {'$in': ['account.activated', 'account.password-recovered']},
                        'details.invitation_id': invitation_id, 'target': legacy['email']}, session=s)
                    if (recipient and recipient.get('role') == 'superadmin' and recipient.get('status') == 'pending'
                            and prepared and prepared['details'].get('request_id') == legacy['_id'] and not completed
                            and verify_audit(self.control, s) and verify_audit(self.company, s)):
                        history = {'_id': legacy['_id'], 'user_id': recipient['_id'], 'email': legacy['email'],
                            'environment': self.settings.environment, 'kind': legacy['kind'], 'status': 'pending',
                            'purpose': 'recovery' if legacy['kind'] == 'privileged_recovery' else 'activation',
                            'authorization_reference': legacy['authorization_reference'], 'company_contact_id': legacy['company_contact_id'],
                            'created_at': legacy['created_at'], 'invitation_id': invitation_id, 'invitation_ids': [invitation_id],
                            'expires_at': now().isoformat(), 'invitation_status': 'legacy-unavailable'}
                        self.company.account_provisioning.insert_one(dict(history), session=s)
                        self.company.users.update_one({'_id': recipient['_id']},
                            {'$set': {'privileged_approval_id': legacy['_id']}}, session=s)
                        append_audit(self.company, actor, 'account.provisioning-history-retained', legacy['email'],
                            {'request_id': legacy['_id'], 'invitation_id': invitation_id}, s)
            row = self.company.account_invitations.find_one({'id': invitation_id, 'environment': self.settings.environment}, session=s)
            if history:
                if history['status'] != 'pending':
                    raise DeveloperProblem('Provisioning has already completed.', 409)
                row = history
            elif not row or row.get('used') or row.get('revoked'):
                raise DeveloperProblem('Invitation is not available.', 409)
            user = self.company.users.find_one({'_id': row['user_id']}, session=s)
            if not user or user.get('status') in ('deleted', 'inactive'):
                raise DeveloperProblem('Account is unavailable.', 409)
            if user['role'] == 'superadmin' and (not history or user.get('status') != 'pending'
                    or user.get('privileged_approval_id') != history['_id']):
                raise DeveloperProblem('Current company-authorized pending provisioning is required.', 409)
            if action == 'resend':
                invitation = self.accounts.invitation(user, row['purpose'], actor, s,
                                                     provisioning_id=history['_id'] if history else None)
                self.control.account_requests.update_many({'invitation_id': invitation_id},
                                                         {'$set': {'invitation_id': invitation['id']}}, session=s)
            else:
                self.company.account_invitations.update_one({'id': invitation_id}, {'$set': {'revoked': True}}, session=s)
                if history:
                    self.company.account_provisioning.update_one({'_id': history['_id']},
                        {'$set': {'invitation_status': 'revoked'}}, session=s)
                invitation = None
            append_audit(self.control, actor, 'invitation.' + action, invitation_id, {'recipient': user['email']}, s)
            return invitation
        invitation = self.transaction(write)
        return self.accounts.deliver(invitation) if invitation else {'status': 'revoked'}
