"""Deterministic security interleavings, using the disposable company fixture."""
from uuid import uuid4
import json
import pytest
from config import Config
from modules.accounts.service import from_config
from utils.security import hash_password


@pytest.mark.parametrize('change', ['password', 'deactivate-reactivate', 'revoke'])
def test_login_cannot_outlive_security_change(client, accounts, test_db, monkeypatch, change):
    import routes.auth as auth
    account = accounts['subadmin']
    service = from_config(test_db, Config)
    original = auth.check_password
    def interleaved(password, hashed):
        result = original(password, hashed)
        if change == 'password':
            test_db.users.update_one({'email': account['email']}, {'$set': {'password_hash': hash_password('Replacement fixture password 456!')}})
        elif change == 'revoke':
            service.revoke_sessions(accounts['superadmin']['email'], account['email'])
        else:
            service.edit(accounts['superadmin']['email'], account['email'], {'is_active': False})
            service.edit(accounts['superadmin']['email'], account['email'], {'is_active': True})
        return result
    monkeypatch.setattr(auth, 'check_password', interleaved)
    result = client.post('/api/auth/login', json={'email': account['email'], 'password': account['password']})
    assert result.status_code == 401
    assert test_db.sessions.count_documents({'user_email': account['email'], 'logout_at': None}) == 0


def test_revoked_employee_admin_cannot_finish_delayed_mutation(client, auth, accounts, test_db, tmp_path, monkeypatch):
    from modules.accounts.service import AccountService
    headers = auth('superadmin')
    monkeypatch.setenv('ACCOUNT_INVITATION_TRANSPORT', 'local-mailbox')
    monkeypatch.setenv('ACCOUNT_ACTIVATION_ORIGIN', 'http://localhost:5174')
    monkeypatch.setenv('ACCOUNT_LOCAL_MAILBOX', str(tmp_path))
    original = AccountService.create_employee
    def interleaved(self, actor, data):
        self.revoke_sessions(actor, actor)
        return original(self, actor, data)
    monkeypatch.setattr(AccountService, 'create_employee', interleaved)
    result = client.post('/api/users', headers=headers, json={'email':'delayed-'+uuid4().hex+'@example.invalid', 'name':'Synthetic delayed', 'role':'subadmin'})
    assert result.status_code in (401,403)


def test_public_employee_recovery_is_generic_and_excludes_superadmin(client, accounts, test_db, tmp_path, monkeypatch):
    monkeypatch.setenv('ACCOUNT_INVITATION_TRANSPORT', 'local-mailbox')
    monkeypatch.setenv('ACCOUNT_ACTIVATION_ORIGIN', 'http://localhost:5174')
    monkeypatch.setenv('ACCOUNT_LOCAL_MAILBOX', str(tmp_path))
    headers = {'Origin': Config.CORS_ORIGINS[0]}
    responses = []
    for email in (accounts['admin']['email'], accounts['superadmin']['email'], 'unknown@example.invalid'):
        result = client.post('/api/account-activation/forgot-password', headers=headers, json={'email':email})
        assert result.status_code == 202
        responses.append(result.get_json())
    assert responses[0] == responses[1] == responses[2]
    messages = [json.loads(p.read_text()) for p in tmp_path.glob('*.json')]
    assert len(messages) == 1 and messages[0]['recipient'] == accounts['admin']['email']
    token = messages[0]['activation_url'].split('#token=')[1]
    password = 'Employee recovered fixture password 456!'
    assert client.post('/api/account-activation/complete', headers=headers, json={'token':token,'password':password}).status_code == 200
    assert client.post('/api/auth/login', json={'email':accounts['admin']['email'],'password':password}).status_code == 200


def test_employee_production_index_preflight_does_not_perform_ddl(test_db, monkeypatch):
    import extensions
    database = test_db.client['iraseth_local_schema_' + uuid4().hex[:12]]
    monkeypatch.setattr(extensions, 'db', database)
    extensions.ensure_indexes()
    monkeypatch.setattr(Config, 'IS_PRODUCTION', True)
    extensions.ensure_indexes()
    database.account_invitations.drop_index('token_digest_1')
    with pytest.raises(ValueError, match='schema migration'): extensions.ensure_indexes()
    assert 'token_digest_1' not in database.account_invitations.index_information()

