"""One company lifecycle policy, used by employee APIs and approved provisioning."""
from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from uuid import uuid4

import bcrypt
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from utils.account_status import account_active
from .audit import append_audit


class AccountProblem(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def public_user(user):
    status = user.get('status')
    if status not in ('pending', 'inactive', 'deleted'):
        status = ('deleted' if user.get('deleted') or user.get('deleted_at') else
                  'pending' if user.get('activation_pending') else 'active' if account_active(user) else 'inactive')
    return {'email': user['email'], 'name': user.get('name', ''), 'role': user['role'],
            'status': status,
            'is_active': account_active(user), 'created_at': user.get('created_at'),
            'updated_at': user.get('updated_at')}


def clean_identity(data):
    email, name = data.get('email'), data.get('name')
    if (not isinstance(email, str) or not isinstance(name, str) or not 1 <= len(name.strip()) <= 120
            or len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email.strip())):
        raise AccountProblem('A valid email and name are required.')
    return email.strip().lower(), name.strip()


def password_hash(password):
    if (not isinstance(password, str) or len(password) < 12 or len(password.encode('utf-8')) > 72
            or password.lower().startswith(('change-me', 'replace_with', 'password123'))):
        raise AccountProblem('Use a unique password of at least 12 characters and at most 72 UTF-8 bytes.')
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


class AccountService:
    def __init__(self, db, environment, transport, mutation_authorizer=None, transaction_runner=None):
        self.db, self.environment, self.transport = db, environment, transport
        self.mutation_authorizer, self.transaction_runner = mutation_authorizer, transaction_runner

    def transaction(self, callback):
        if self.transaction_runner:
            return self.transaction_runner(callback)
        try:
            with self.db.client.start_session() as session:
                return session.with_transaction(callback, read_concern=ReadConcern('snapshot'),
                                                write_concern=WriteConcern('majority'))
        except DuplicateKeyError:
            raise AccountProblem('This identity or administrative operation already exists.', 409) from None

    def lock(self, session):
        self.db.account_state.find_one_and_update({'_id': 'lifecycle'}, {'$inc': {'revision': 1}},
                                                  upsert=True, session=session)

    def require_employee_admin(self, actor, session):
        if self.mutation_authorizer:
            return self.mutation_authorizer(actor, session)
        from flask import has_request_context, g, request
        if has_request_context() and getattr(g, 'user', None):
            from utils.security import authenticate_token
            payload, error = authenticate_token(request.headers.get('Authorization', '')[7:],
                                                ('superadmin',), mongo_session=session)
            if error or not payload or payload['email'] != actor:
                raise AccountProblem('Company session is no longer authorized.', 401)
        user = self.db.users.find_one({'email': actor}, session=session)
        if not account_active(user) or user.get('role') != 'superadmin':
            raise AccountProblem('Active company Superadmin access required.', 403)
        return user

    def revoke(self, user, session):
        self.db.users.update_one({'_id': user['_id']}, {'$inc': {'auth_version': 1}}, session=session)
        self.db.sessions.update_many({'user_email': user['email'], 'logout_at': None},
            {'$set': {'logout_at': datetime.now(timezone.utc).isoformat()}}, session=session)
        self.db.account_invitations.update_many({'user_id': user['_id'], 'used': False},
            {'$set': {'revoked': True}}, session=session)

    def invitation(self, user, purpose, actor, session, provisioning_id=None):
        self.db.account_invitations.update_many({'user_id': user['_id'], 'used': False},
            {'$set': {'revoked': True}}, session=session)
        token, invitation_id = secrets.token_urlsafe(32), uuid4().hex
        lifetime = timedelta(hours=24) if purpose == 'activation' else timedelta(minutes=30)
        self.db.account_invitations.insert_one({'id': invitation_id,
            'token_digest': hashlib.sha256(token.encode()).hexdigest(), 'user_id': user['_id'],
            'email': user['email'], 'purpose': purpose, 'environment': self.environment,
            'expires_at': datetime.now(timezone.utc) + lifetime, 'used': False, 'revoked': False}, session=session)
        if provisioning_id:
            self.db.account_provisioning.update_one({'_id': provisioning_id, 'environment': self.environment},
                {'$set': {'invitation_id': invitation_id, 'invitation_status': 'issued',
                          'expires_at': (datetime.now(timezone.utc) + lifetime).isoformat()},
                 '$push': {'invitation_ids': invitation_id}}, session=session)
        append_audit(self.db, actor, 'account.invitation-issued', user['email'],
                     {'invitation_id': invitation_id, 'purpose': purpose}, session)
        return {'id': invitation_id, 'recipient': user['email'], 'purpose': purpose, '_token': token}

    def deliver(self, invitation):
        try:
            self.transport.send(invitation['recipient'], invitation['id'], invitation['_token'], invitation['purpose'])
            status = 'issued'
        except Exception:
            status = 'delivery-failed'
            try:
                from flask import current_app, has_app_context
                if has_app_context() and 'technical_reporter' in current_app.extensions:
                    current_app.extensions['technical_reporter'].report('email', 'invitation.failed')
            except Exception:
                pass
        # Token is never returned, printed, audited or stored in the account DB in plaintext.
        def record(s):
            self.lock(s)
            self.db.account_provisioning.update_one({'invitation_id': invitation['id'], 'environment': self.environment},
                {'$set': {'delivery_status': status}}, session=s)
            append_audit(self.db, 'invitation-transport', 'account.invitation-delivery',
                         invitation['recipient'], {'invitation_id': invitation['id'], 'status': status}, s)
        self.transaction(record)
        return {'id': invitation['id'], 'recipient': invitation['recipient'], 'status': status}

    def create_employee(self, actor, data):
        if not isinstance(data, dict) or set(data) - {'email', 'name', 'role'}:
            raise AccountProblem('Use recipient-controlled invitations; only email, name and role are accepted.')
        email, name = clean_identity(data)
        role = data.get('role')
        if role not in ('admin', 'subadmin'):
            raise AccountProblem('Superadmin provisioning requires a verified developer approval workflow.', 403)
        self.transport.validate()
        def write(session):
            self.lock(session)
            self.require_employee_admin(actor, session)
            if self.db.users.find_one({'email': email}, session=session):
                raise AccountProblem('An account with this email already exists.', 409)
            now = datetime.now(timezone.utc).isoformat()
            user = {'email': email, 'name': name, 'role': role, 'status': 'pending',
                    'is_active': False, 'created_at': now, 'updated_at': now}
            self.db.users.insert_one(user, session=session)
            ledger = self.ordinary_history(user, 'activation', actor, session)
            invitation = self.invitation(user, 'activation', actor, session, provisioning_id=ledger)
            append_audit(self.db, actor, 'account.created', email, {'role': role, 'status': 'pending'}, session)
            return user, invitation
        user, invitation = self.transaction(write)
        return {**public_user(user), 'invitation': self.deliver(invitation)}

    def edit(self, actor, email, data, delete=False):
        if not isinstance(data, dict) or set(data) - {'name', 'role', 'is_active', 'reason'}:
            raise AccountProblem('Use a recovery invitation for password changes; unsupported account fields.')
        if not delete and not set(data) & {'name', 'role', 'is_active'}:
            raise AccountProblem('Nothing to update.')
        def write(session):
            self.lock(session)
            self.require_employee_admin(actor, session)
            user = self.db.users.find_one({'email': email}, session=session)
            if not user or user.get('status') == 'deleted' or user.get('deleted') or user.get('deleted_at'):
                raise AccountProblem('User not found.', 404)
            if self.mutation_authorizer and (user.get('role') == 'superadmin' or delete):
                raise AccountProblem('Developer ordinary-account management cannot change Superadmins or delete accounts.', 403)
            updates = {}
            if 'name' in data:
                if not isinstance(data['name'], str) or not 1 <= len(data['name'].strip()) <= 120:
                    raise AccountProblem('Name is required and must be at most 120 characters.')
                updates['name'] = data['name'].strip()
            if 'role' in data:
                if data['role'] not in ('superadmin', 'admin', 'subadmin'):
                    raise AccountProblem('Unknown company role.')
                if data['role'] == 'superadmin' and user['role'] != 'superadmin':
                    raise AccountProblem('Additional Superadmin access requires verified privileged provisioning.', 403)
                updates['role'] = data['role']
            if 'is_active' in data:
                if type(data['is_active']) is not bool:
                    raise AccountProblem('is_active must be a boolean.')
                if user.get('status') == 'pending':
                    raise AccountProblem('Pending accounts must complete their recipient activation invitation.', 409)
                updates.update(is_active=data['is_active'], status='active' if data['is_active'] else 'inactive', disabled=False)
            if delete:
                updates.update(is_active=False, status='deleted', deleted_at=datetime.now(timezone.utc).isoformat())
            after = {**user, **updates}
            if user['role'] == 'superadmin' and account_active(user) and (after['role'] != 'superadmin' or not account_active(after)):
                active = sum(account_active(u) for u in self.db.users.find({'role': 'superadmin'}, session=session))
                if active <= 1:
                    raise AccountProblem('The last active company Superadmin cannot be removed, disabled or demoted.', 409)
            updates['updated_at'] = datetime.now(timezone.utc).isoformat()
            self.db.users.update_one({'_id': user['_id']}, {'$set': updates}, session=session)
            if delete or 'role' in updates or 'is_active' in updates:
                self.revoke(user, session)
            append_audit(self.db, actor, 'account.deleted' if delete else 'account.updated', email,
                         {'before': public_user(user), 'after': public_user(after), 'reason': str(data.get('reason', ''))[:500]}, session)
            return public_user(after)
        return self.transaction(write)

    def request_recovery(self, actor, email):
        self.transport.validate()
        def write(session):
            self.lock(session)
            self.require_employee_admin(actor, session)
            user = self.db.users.find_one({'email': email}, session=session)
            if not user or user.get('status') == 'deleted' or user.get('deleted') or user.get('deleted_at'):
                raise AccountProblem('User not found.', 404)
            if user['role'] == 'superadmin':
                raise AccountProblem('Privileged recovery requires a company-authorized developer request.', 403)
            purpose = 'activation' if user.get('status') == 'pending' else 'recovery'
            if purpose == 'recovery' and not account_active(user):
                raise AccountProblem('Reactivate this account before initiating password recovery.', 409)
            ledger = self.ordinary_history(user, purpose, actor, session)
            return self.invitation(user, purpose, actor, session, provisioning_id=ledger)
        return self.deliver(self.transaction(write))

    def ordinary_history(self, user, purpose, actor, session):
        identifier = 'employee-' + uuid4().hex
        self.db.account_provisioning.update_many({'user_id': user['_id'], 'environment': self.environment,
            'status': 'pending'}, {'$set': {'status': 'superseded'}}, session=session)
        self.db.account_provisioning.insert_one({'_id': identifier, 'user_id': user['_id'], 'email': user['email'],
            'environment': self.environment, 'kind': 'ordinary_employee', 'status': 'pending', 'purpose': purpose,
            'created_by': actor, 'created_at': datetime.now(timezone.utc).isoformat()}, session=session)
        return identifier

    def revoke_sessions(self, actor, email):
        def write(session):
            self.lock(session)
            self.require_employee_admin(actor, session)
            user = self.db.users.find_one({'email': email}, session=session)
            if not user:
                raise AccountProblem('User not found.', 404)
            self.revoke(user, session)
            append_audit(self.db, actor, 'account.sessions-revoked', email, {}, session)
        self.transaction(write)

    def forgotten_password(self, email):
        """Recipient recovery never grants Superadmin or reactivates disabled staff."""
        if not isinstance(email, str) or len(email) > 254:
            raise AccountProblem('A valid email is required.')
        self.transport.validate()
        def write(session):
            self.lock(session)
            user = self.db.users.find_one({'email': email.strip().lower()}, session=session)
            if not account_active(user) or user.get('role') not in ('admin', 'subadmin'):
                return None
            return self.invitation(user, 'recovery', 'recipient-recovery', session)
        invitation = self.transaction(write)
        if invitation:
            self.deliver(invitation)
        return {'message': 'If this account is eligible, recovery instructions will be sent. Superadmin recovery requires company authorization.'}

    def token_record(self, token, session=None):
        if not isinstance(token, str) or not 32 <= len(token) <= 200:
            raise AccountProblem('Invitation is invalid or unavailable.', 400)
        invitation = self.db.account_invitations.find_one({'token_digest': hashlib.sha256(token.encode()).hexdigest(),
            'environment': self.environment, 'used': False, 'revoked': False,
            'expires_at': {'$gt': datetime.now(timezone.utc)}}, session=session)
        if not invitation:
            raise AccountProblem('Invitation is invalid, expired, revoked or already used.', 400)
        user = self.db.users.find_one({'_id': invitation['user_id']}, session=session)
        if (not user or user.get('status') in ('deleted', 'inactive') or user.get('disabled') or user.get('deleted')
                or user.get('deleted_at')):
            raise AccountProblem('Account is not available for activation/recovery.', 400)
        return invitation, user

    def activate(self, token, password):
        hashed = password_hash(password)
        def write(session):
            self.lock(session)
            invitation, user = self.token_record(token, session)
            consumed = self.db.account_invitations.update_one({'_id': invitation['_id'], 'used': False, 'revoked': False},
                                                              {'$set': {'used': True}}, session=session)
            if consumed.modified_count != 1:
                raise AccountProblem('Invitation has already been used.', 409)
            self.db.users.update_one({'_id': user['_id']}, {'$set': {'password_hash': hashed,
                'is_active': True, 'status': 'active', 'disabled': False, 'activation_pending': False,
                'updated_at': datetime.now(timezone.utc).isoformat()}}, session=session)
            self.revoke(user, session)
            self.db.account_provisioning.update_one({'user_id': user['_id'], 'invitation_id': invitation['id'],
                'environment': self.environment, 'status': 'pending'}, {'$set': {'status': 'activated',
                'activated_at': datetime.now(timezone.utc).isoformat(), 'invitation_status': 'used'}}, session=session)
            append_audit(self.db, user['email'], 'account.activated' if invitation['purpose'] == 'activation'
                         else 'account.password-recovered', user['email'], {'invitation_id': invitation['id']}, session)
            return {'email': user['email'], 'status': 'active'}
        return self.transaction(write)


def from_config(db, config):
    from .transport import InvitationTransport
    import os
    environment = os.environ.get('ACCOUNT_ENVIRONMENT', config.APP_ENV + ':' + db.name)
    transport = InvitationTransport(db, environment, os.environ.get('ACCOUNT_ACTIVATION_ORIGIN', ''),
        os.environ.get('ACCOUNT_INVITATION_TRANSPORT', ''), os.environ.get('ACCOUNT_LOCAL_MAILBOX', ''),
        {k: os.environ.get('ACCOUNT_SMTP_' + k.upper(), '') for k in ('host', 'port', 'sender', 'username', 'password')})
    return AccountService(db, environment, transport)
