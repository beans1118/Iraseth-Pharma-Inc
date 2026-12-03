"""Company security foundation, only existing isolated iraseth_test fixtures."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
from uuid import uuid4

import pytest
from modules.accounts.audit import verify_audit
from modules.accounts.service import AccountService, AccountProblem, from_config
from config import Config


@pytest.mark.parametrize('state', [{'is_active': False}, {'status': 'pending'}, {'status': 'inactive'},
                                  {'disabled': True}, {'status': 'deleted'}, {'deleted': True},
                                  {'activation_pending': True}, {'deleted_at': '2026-11-30'}])
def test_nonactive_login_never_issues_token(client, accounts, test_db, state):
    account = accounts['superadmin']
    test_db.users.update_one({'email': account['email']}, {'$set': state})
    before = test_db.sessions.count_documents({'user_email': account['email']})
    response = client.post('/api/auth/login', json={'email': account['email'], 'password': account['password']})
    assert response.status_code == 401 and 'token' not in response.get_json()
    assert test_db.sessions.count_documents({'user_email': account['email']}) == before


def test_revoked_session_flag_denied(client, auth, accounts, test_db):
    headers = auth('subadmin')
    test_db.sessions.update_many({'user_email': accounts['subadmin']['email']}, {'$set': {'revoked': True}})
    assert client.get('/api/auth/me', headers=headers).status_code == 401


def test_account_status_metadata_matches_effective_access():
    from modules.accounts.service import public_user
    user = {'email': 'synthetic@example.invalid', 'name': 'Synthetic fixture', 'role': 'admin', 'status': 'active', 'disabled': True}
    assert public_user(user)['status'] == 'inactive' and public_user(user)['is_active'] is False
    user.update(disabled=False, deleted=True)
    assert public_user(user)['status'] == 'deleted'


@pytest.mark.parametrize('operation', ['delete', 'disable', 'demote'])
def test_last_superadmin_protected(client, auth, accounts, operation):
    headers = auth('superadmin')
    url = '/api/users/' + accounts['superadmin']['email']
    result = client.delete(url, headers=headers) if operation == 'delete' else client.patch(url, headers=headers,
                            json={'is_active': False} if operation == 'disable' else {'role': 'admin'})
    assert result.status_code == 409
    assert client.get('/api/auth/me', headers=headers).status_code == 200


def test_normal_routes_never_grant_superadmin(client, auth, accounts):
    headers = auth('superadmin')
    result = client.post('/api/users', headers=headers, json={'email': 'approval-required@example.invalid',
                         'name': 'Needs authorization', 'role': 'superadmin'})
    assert result.status_code == 403
    result = client.patch('/api/users/' + accounts['subadmin']['email'], headers=headers, json={'role': 'superadmin'})
    assert result.status_code == 403
    assert client.patch('/api/users/' + accounts['admin']['email'], headers=auth('admin'), json={'role': 'superadmin'}).status_code == 403


def test_concurrent_self_demotions_leave_one_active_superadmin(test_db, accounts):
    from modules.accounts.transport import InvitationTransport
    from utils.security import hash_password
    email = 'extra-super-' + uuid4().hex + '@example.invalid'
    test_db.users.insert_one({'email': email, 'name': 'Synthetic second Superadmin', 'role': 'superadmin',
                              'password_hash': hash_password('Synthetic fixture password 123!')})
    service = AccountService(test_db, 'synthetic', InvitationTransport(test_db, 'synthetic', ''))
    def demote(actor):
        try:
            service.edit(actor, actor, {'role': 'admin'})
            return 'changed'
        except AccountProblem:
            return 'refused'
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(demote, [email, accounts['superadmin']['email']]))
        assert sorted(results) == ['changed', 'refused']
        assert test_db.users.count_documents({'email': {'$in': [email, accounts['superadmin']['email']]}, 'role': 'superadmin'}) == 1
    finally:
        test_db.users.delete_one({'email': email})


def test_recipient_invitation_activation_recovery_and_deactivation(client, auth, accounts, test_db, monkeypatch, tmp_path):
    monkeypatch.setenv('ACCOUNT_INVITATION_TRANSPORT', 'local-mailbox')
    monkeypatch.setenv('ACCOUNT_LOCAL_MAILBOX', str(tmp_path))
    monkeypatch.setenv('ACCOUNT_ACTIVATION_ORIGIN', 'http://127.0.0.1:5174')
    headers = auth('superadmin')
    email, password = 'employee-' + uuid4().hex + '@example.invalid', 'Recipient controlled password 123!'
    origin = {'Origin': 'http://127.0.0.1:5174'}
    try:
        response = client.post('/api/users', headers=headers, json={'email': email, 'name': 'Synthetic recipient', 'role': 'subadmin'})
        assert response.status_code == 201, response.get_json()
        assert response.get_json()['invitation']['status'] == 'issued'
        assert 'password_hash' not in response.get_json()
        pending = test_db.users.find_one({'email': email})
        assert pending['status'] == 'pending' and 'password_hash' not in pending
        invitation = json.loads(next(tmp_path.glob('*.json')).read_text())
        token = invitation['activation_url'].split('#token=')[1]
        assert client.post('/api/auth/login', json={'email': email, 'password': password}).status_code == 401
        assert client.patch('/api/users/' + email, headers=headers, json={'is_active': True}).status_code == 409
        assert client.post('/api/account-activation/complete', headers=origin, json={'token': token, 'password': password}).status_code == 200
        assert client.post('/api/account-activation/complete', headers=origin, json={'token': token, 'password': password}).status_code == 400
        login = client.post('/api/auth/login', json={'email': email, 'password': password})
        assert login.status_code == 200
        employee_headers = {'Authorization': 'Bearer ' + login.get_json()['token']}
        assert client.patch('/api/users/' + email, headers=headers, json={'is_active': False}).status_code == 200
        assert client.get('/api/auth/me', headers=employee_headers).status_code == 401
        assert client.post('/api/auth/login', json={'email': email, 'password': password}).status_code == 401
        assert client.patch('/api/users/' + email, headers=headers, json={'is_active': True}).status_code == 200
        recovery = client.post('/api/users/' + email + '/recovery', headers=headers)
        assert recovery.status_code == 200
        recovery_token = json.loads((tmp_path / (recovery.get_json()['id'] + '.json')).read_text())['activation_url'].split('#token=')[1]
        assert client.post('/api/account-activation/complete', headers=origin, json={'token': recovery_token, 'password': 'New recipient password 456!'}).status_code == 200
        assert client.post('/api/auth/login', json={'email': email, 'password': password}).status_code == 401
        assert client.post('/api/auth/login', json={'email': email, 'password': 'New recipient password 456!'}).status_code == 200
        assert verify_audit(test_db)
    finally:
        user = test_db.users.find_one({'email': email})
        if user:
            test_db.account_invitations.delete_many({'user_id': user['_id']})
        test_db.sessions.delete_many({'user_email': email})
        test_db.users.delete_one({'email': email})


@pytest.mark.parametrize('change', ['expired', 'revoked', 'environment', 'used'])
def test_bad_invitation_cannot_authenticate(test_db, accounts, change):
    token = 'Synthetic-capability-' + uuid4().hex
    user = test_db.users.find_one({'email': accounts['subadmin']['email']})
    env = Config.APP_ENV + ':' + test_db.name
    doc = {'id': uuid4().hex, 'token_digest': hashlib.sha256(token.encode()).hexdigest(), 'user_id': user['_id'],
           'email': user['email'], 'purpose': 'recovery', 'environment': env, 'used': False, 'revoked': False,
           'expires_at': datetime.now(timezone.utc) + timedelta(minutes=10)}
    if change == 'expired': doc['expires_at'] = datetime.now(timezone.utc) - timedelta(seconds=1)
    else: doc[{'revoked': 'revoked', 'used': 'used', 'environment': 'environment'}[change]] = 'wrong' if change == 'environment' else True
    test_db.account_invitations.insert_one(doc)
    try:
        with pytest.raises(AccountProblem):
            from_config(test_db, Config).activate(token, 'Recipient fixture password 123!')
    finally:
        test_db.account_invitations.delete_one({'id': doc['id']})
