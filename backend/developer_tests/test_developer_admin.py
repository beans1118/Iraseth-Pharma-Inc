"""Real WebAuthn protocol and lifecycle tests on an explicit isolated fixture.

Synthetic authenticator responses are cryptographically signed and verified by
the installed WebAuthn library. No verifier or authentication guard is bypassed.
"""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import struct
import sys
import time
from uuid import uuid4

import cbor2
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives import hashes, serialization
import jwt
from pymongo import MongoClient
import pytest
from webauthn.helpers import bytes_to_base64url as encoded

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from developer_config import DeveloperSettings
from developer_app import create_developer_app, COOKIE
from modules.accounts.audit import canonical, verify_audit
from modules.accounts.service import AccountProblem
from modules.developer_admin.bootstrap import bootstrap, verify_authorization
from modules.developer_admin.service import DeveloperProblem, token_digest


class Authenticator:
    def __init__(self):
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = secrets.token_bytes(32)
        self.counter = 0

    def registration(self, ceremony, origin='http://localhost:5180', rp='localhost', uv=True, cross_origin=False):
        challenge = ceremony['options']['challenge']
        public = self.private.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: public.x.to_bytes(32, 'big'), -3: public.y.to_bytes(32, 'big')})
        auth = hashlib.sha256(rp.encode()).digest() + bytes([0x45 if uv else 0x41]) + struct.pack('>I', self.counter)
        auth += b'\0' * 16 + struct.pack('>H', len(self.credential_id)) + self.credential_id + cose
        client = json.dumps({'type': 'webauthn.create', 'challenge': challenge, 'origin': origin, 'crossOrigin': cross_origin}).encode()
        return {'id': encoded(self.credential_id), 'rawId': encoded(self.credential_id), 'type': 'public-key',
            'response': {'clientDataJSON': encoded(client), 'attestationObject': encoded(cbor2.dumps({'fmt': 'none', 'attStmt': {}, 'authData': auth})), 'transports': ['usb']}}

    def assertion(self, ceremony, origin='http://localhost:5180', rp='localhost', uv=True, bad_signature=False, cross_origin=False):
        self.counter += 1
        auth = hashlib.sha256(rp.encode()).digest() + bytes([0x05 if uv else 0x01]) + struct.pack('>I', self.counter)
        client = json.dumps({'type': 'webauthn.get', 'challenge': ceremony['options']['challenge'], 'origin': origin, 'crossOrigin': cross_origin}).encode()
        signature = self.private.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        if bad_signature:
            signature = b'invalid-signature'
        return {'id': encoded(self.credential_id), 'rawId': encoded(self.credential_id), 'type': 'public-key',
            'response': {'clientDataJSON': encoded(client), 'authenticatorData': encoded(auth), 'signature': encoded(signature), 'userHandle': None}}


def envelope(settings, keys, recovery=False, subject=None, count=1):
    current = datetime.now(timezone.utc)
    payload = {'purpose': 'developer_recovery' if recovery else 'developer_bootstrap',
        'environment': settings.environment, 'control_db': settings.control_db, 'company_db': settings.company_db,
        'authorization_reference': 'Synthetic company authorization for disposable tests only',
        'nonce': uuid4().hex, 'subject': subject or settings.operator_subject,
        'issued_at_utc': current.isoformat(), 'expires_at_utc': (current + timedelta(minutes=30)).isoformat()}
    if subject and subject != settings.operator_subject:
        payload['temporary_until'] = time.time() + 3600
    return {'payload': payload, 'signatures': [{'signer': name, 'signature': encoded(key.sign(canonical(payload).encode()))}
                                             for name, key in list(keys.items())[:count]]}


@pytest.fixture
def instance(tmp_path):
    path = Path(os.environ['IRASETH_DEVELOPER_TEST_INSTANCE']).resolve()
    assert path.is_relative_to(ROOT / 'test-results')
    info = json.loads(path.read_text(encoding='utf-8-sig'))
    from utils.disposable_mongo import DISPOSABLE_PORTS
    port = info.get('port', 27028)
    assert port in DISPOSABLE_PORTS
    uri = f'mongodb://127.0.0.1:{port}/?replicaSet=rs0'
    client = MongoClient(uri, directConnection=True, serverSelectionTimeoutMS=5000)
    assert client.address == ('127.0.0.1', port)
    assert client.admin.command('hello')['hosts'] == [f'127.0.0.1:{port}']
    assert Path(client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve() == Path(info['path']).resolve()
    marker = uuid4().hex[:12]
    keys = {name: ed25519.Ed25519PrivateKey.generate() for name in ('synthetic-manager-a', 'synthetic-manager-b')}
    public = {name: key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex() for name, key in keys.items()}
    settings = DeveloperSettings('local', uri, 'iraseth_control_local_' + marker,
        'iraseth_local_developer_' + marker, 'synthetic_' + marker, 'http://localhost:5180', 'localhost',
        'synthetic-operator@example.invalid', 'synthetic-gateway', 'synthetic-local-gateway', secrets.token_urlsafe(32),
        secrets.token_urlsafe(32), 'http://localhost:5174', str(tmp_path), 'local-mailbox', ('synthetic-management-contact',), public)
    app = create_developer_app(settings, client)
    app.config['TESTING'] = True
    yield app, app.extensions['developer_service'], settings, keys
    client.close()


def enroll(instance):
    app, service, settings, keys = instance
    result = bootstrap(service, envelope(settings, keys), apply=True)
    cap = result['enrollment_url'].split('#enroll=')[1]
    raw = service.new_session()
    authenticators = [Authenticator(), Authenticator()]
    for number, key in enumerate(authenticators, 1):
        challenge = service.challenge(raw, 'enroll', cap, 'Synthetic key ' + str(number))
        response, _ = service.finish(raw, challenge['challenge_id'], key.registration(challenge), cap)
        assert response['enrolled_keys'] == number
    challenge = service.challenge(raw, 'login')
    _, authenticated = service.finish(raw, challenge['challenge_id'], authenticators[0].assertion(challenge))
    return authenticated, authenticators, cap


def gateway(settings):
    current = int(time.time())
    return jwt.encode({'sub': settings.gateway_subject, 'iss': settings.gateway_issuer, 'aud': settings.gateway_audience,
                       'iat': current, 'exp': current + 30, 'jti': uuid4().hex}, settings.gateway_key, algorithm='HS256')


def browser_client(instance, raw=None):
    app, service, settings, _ = instance
    c = app.test_client()
    if raw:
        c.set_cookie(COOKIE, raw, domain='localhost', secure=True, httponly=True, samesite='Strict')
    def call(path, method='GET', data=None, **overrides):
        headers = {'X-Iraseth-Gateway': gateway(settings), 'Origin': settings.origin}
        if method != 'GET' and raw:
            headers['X-CSRF-Token'] = service.csrf(raw)
        headers.update(overrides)
        return c.open('/developer-api' + path, method=method, json=data,
                      headers=headers, base_url=settings.origin)
    return c, call


def approved_request(service, kind='initial_superadmin', email=None):
    row = service.create_request('synthetic-operator', {'name': 'Synthetic company recipient',
        'email': email or 'recipient-' + uuid4().hex + '@example.invalid', 'kind': kind,
        'requester': 'Synthetic management representative', 'authorization_reference': 'Isolated fixture evidence',
        'idempotency_key': uuid4().hex})
    row = service.decide_request('synthetic-operator', row['_id'], 'verify', {'version': row['version'],
        'reason': 'Synthetic independent verification', 'company_contact_id': 'synthetic-management-contact'})
    return service.decide_request('synthetic-operator', row['_id'], 'approve',
                                  {'version': row['version'], 'reason': 'Synthetic approval'})


def test_real_protocol_two_key_enrollment_login_and_one_use_capability(instance):
    raw, keys, cap = enroll(instance)
    service = instance[1]
    assert service.session(raw, authenticated=True, fresh=True)['authenticated']
    assert len(list(service.control.developer_credentials.find({'revoked': False}))) == 2
    with pytest.raises(DeveloperProblem): service.capability(cap)
    assert verify_audit(service.control)


@pytest.mark.parametrize('failure', ['origin', 'rp', 'uv', 'signature'])
def test_bad_signed_assertion_never_authenticates(instance, failure):
    _, authenticators, _ = enroll(instance)
    service = instance[1]
    anonymous = service.new_session()
    challenge = service.challenge(anonymous, 'login')
    kwargs = {'origin': 'https://evil.invalid'} if failure == 'origin' else {'rp': 'evil.invalid'} if failure == 'rp' else {'uv': False} if failure == 'uv' else {'bad_signature': True}
    with pytest.raises(DeveloperProblem):
        service.finish(anonymous, challenge['challenge_id'], authenticators[0].assertion(challenge, **kwargs))
    with pytest.raises(DeveloperProblem): service.session(anonymous, authenticated=True)


def test_assertion_replay_and_wrong_session_refused(instance):
    _, authenticators, _ = enroll(instance)
    service = instance[1]
    a, b = service.new_session(), service.new_session()
    challenge = service.challenge(a, 'login')
    response = authenticators[0].assertion(challenge)
    with pytest.raises(DeveloperProblem): service.finish(b, challenge['challenge_id'], response)
    service.finish(a, challenge['challenge_id'], response)
    with pytest.raises(DeveloperProblem): service.finish(a, challenge['challenge_id'], response)


@pytest.mark.parametrize('failure', ['expired', 'idle', 'revoked', 'generation'])
def test_developer_session_lifecycle(instance, failure):
    raw, _, _ = enroll(instance)
    service = instance[1]
    field = {'expired': 'expires_epoch', 'idle': 'idle_epoch', 'revoked': 'revoked', 'generation': 'generation'}[failure]
    service.control.developer_sessions.update_one({'_id': token_digest(raw)}, {'$set': {field: True if failure == 'revoked' else 'wrong' if failure == 'generation' else 0}})
    with pytest.raises(DeveloperProblem): service.session(raw, authenticated=True)


def test_gateway_origin_csrf_and_freshness_server_side(instance):
    raw, _, _ = enroll(instance)
    c, call = browser_client(instance, raw)
    assert c.get('/developer-api/status', base_url=instance[2].origin).status_code == 403
    assert call('/status', Origin='https://untrusted.invalid').status_code == 403
    assert call('/requests', 'POST', {}, **{'X-CSRF-Token': 'invalid'}).status_code == 403
    assert call('/status').status_code == 200
    instance[1].control.developer_sessions.update_one({'_id': token_digest(raw)}, {'$set': {'fresh_at': 0}})
    assert call('/requests/invalid/provision', 'POST', {}).status_code == 428
    assert call('/status', Authorization='Bearer a-company-token').status_code == 200  # Cookie, never this token, authenticates.
    _, anonymous = browser_client(instance)
    assert anonymous('/status', Authorization='Bearer a-company-token').status_code == 401


def test_secure_cookie_and_no_secret_metadata(instance):
    _, call = browser_client(instance)
    response = call('/auth/context')
    cookie = response.headers['Set-Cookie']
    assert COOKIE in cookie and all(flag in cookie for flag in ('Secure', 'HttpOnly', 'SameSite=Strict', 'Path=/'))
    assert 'token_digest' not in response.get_data(as_text=True)
    assert response.headers['Cache-Control'] == 'no-store'


def test_rate_limiting_is_real(instance):
    service = instance[1]
    service.limited('fixture', 'same-principal', 1)
    with pytest.raises(DeveloperProblem) as exc: service.limited('fixture', 'same-principal', 1)
    assert exc.value.status == 429


def test_approval_required_and_complete_company_activation(instance):
    _, service, settings, _ = instance
    row = service.create_request('synthetic-operator', {'name': 'Synthetic recipient', 'email': 'first@example.invalid',
        'requester': 'Synthetic requester', 'authorization_reference': 'Fixture reference', 'idempotency_key': uuid4().hex})
    with pytest.raises(DeveloperProblem): service.provision('synthetic-operator', row['_id'])
    with pytest.raises(DeveloperProblem): service.decide_request('synthetic-operator', row['_id'], 'approve', {'version': 1, 'reason': 'Unverified'})
    with pytest.raises(DeveloperProblem): service.decide_request('synthetic-operator', row['_id'], 'verify', {'version': 1, 'reason': 'Unknown authority', 'company_contact_id': 'unknown'})
    row = service.decide_request('synthetic-operator', row['_id'], 'verify', {'version': 1, 'reason': 'Synthetic contact verified', 'company_contact_id': 'synthetic-management-contact'})
    row = service.decide_request('synthetic-operator', row['_id'], 'approve', {'version': row['version'], 'reason': 'Synthetic management approval'})
    result = service.provision('synthetic-operator', row['_id'])
    assert result['status'] == 'issued' and '_token' not in result
    user = service.company.users.find_one({'email': row['email']})
    assert user['role'] == 'superadmin' and user['status'] == 'pending' and 'password_hash' not in user
    invitation = json.loads((Path(settings.mailbox) / (result['id'] + '.json')).read_text())
    token = invitation['activation_url'].split('#token=')[1]
    service.accounts.activate(token, 'Synthetic recipient-owned password 123!')
    assert service.company.users.find_one({'email': row['email']})['is_active'] is True
    with pytest.raises(AccountProblem): service.accounts.activate(token, 'Synthetic recipient-owned password 123!')
    with pytest.raises(DeveloperProblem): service.provision('synthetic-operator', row['_id'])
    assert verify_audit(service.company) and verify_audit(service.control)


def test_rejected_request_never_provisions(instance):
    service = instance[1]
    row = service.create_request('synthetic-operator', {'name': 'Synthetic recipient', 'email': 'rejected@example.invalid',
        'requester': 'Synthetic requester', 'authorization_reference': 'Fixture reference', 'idempotency_key': uuid4().hex})
    service.decide_request('synthetic-operator', row['_id'], 'reject', {'version': 1, 'reason': 'Synthetic denial'})
    with pytest.raises(DeveloperProblem): service.provision('synthetic-operator', row['_id'])
    assert service.company.users.count_documents({}) == 0


def test_concurrent_initial_provisioning_has_one_winner(instance):
    service = instance[1]
    rows = [approved_request(service) for _ in range(2)]
    def attempt(row):
        try: return service.provision('synthetic-operator', row['_id'])['status']
        except (DeveloperProblem, AccountProblem): return 'refused'
    with ThreadPoolExecutor(max_workers=2) as pool: outcomes = list(pool.map(attempt, rows))
    assert outcomes.count('issued') == 1 and outcomes.count('refused') == 1
    assert service.company.users.count_documents({'role': 'superadmin'}) == 1


def test_additional_superadmin_needs_separate_approved_request(instance):
    service = instance[1]
    first, additional = approved_request(service), approved_request(service, 'additional_superadmin')
    service.provision('synthetic-operator', first['_id'])
    assert service.provision('synthetic-operator', additional['_id'])['status'] == 'issued'
    assert service.company.users.count_documents({'role': 'superadmin'}) == 2


def test_invitation_resend_revokes_old_token_and_revoke_blocks_activation(instance):
    service, settings = instance[1], instance[2]
    row = approved_request(service)
    first = service.provision('synthetic-operator', row['_id'])
    token = json.loads((Path(settings.mailbox) / (first['id'] + '.json')).read_text())['activation_url'].split('#token=')[1]
    second = service.invitation_action('synthetic-operator', first['id'], 'resend')
    with pytest.raises(AccountProblem): service.accounts.activate(token, 'Synthetic activation password 123!')
    service.invitation_action('synthetic-operator', second['id'], 'revoke')
    token = json.loads((Path(settings.mailbox) / (second['id'] + '.json')).read_text())['activation_url'].split('#token=')[1]
    with pytest.raises(AccountProblem): service.accounts.activate(token, 'Synthetic activation password 123!')


def test_bootstrap_and_recovery_signature_threshold_and_revocation(instance):
    _, service, settings, keys = instance
    raw, _, _ = enroll(instance)
    with pytest.raises(DeveloperProblem): bootstrap(service, envelope(settings, keys), apply=True)
    with pytest.raises(DeveloperProblem): bootstrap(service, envelope(settings, keys, True, count=1), recovery=True, apply=True)
    approved = envelope(settings, keys, True, subject='temporary-operator@example.invalid', count=2)
    response = bootstrap(service, approved, recovery=True, apply=True)
    assert response['status'] == 'pending-two-key-enrollment'
    with pytest.raises(DeveloperProblem): service.session(raw, authenticated=True)
    assert service.control.developer_credentials.count_documents({'revoked': False}) == 0
    assert service.principal(active=False)['temporary_until'] > time.time()
    with pytest.raises(DeveloperProblem): bootstrap(service, approved, recovery=True, apply=True)


@pytest.mark.parametrize('change', ['signature', 'environment', 'expired', 'subject'])
def test_bootstrap_authorization_fail_closed(instance, change):
    settings, keys = instance[2], instance[3]
    doc = envelope(settings, keys)
    if change == 'signature': doc['signatures'][0]['signature'] = encoded(b'bad')
    else: doc['payload'][{'environment': 'environment', 'expired': 'expires_at_utc', 'subject': 'subject'}[change]] = 'wrong'
    with pytest.raises(DeveloperProblem): verify_authorization(settings, doc, 'developer_bootstrap')


def test_developer_context_never_creates_company_business_user(instance):
    raw, _, _ = enroll(instance)
    _, call = browser_client(instance, raw)
    assert call('/status').status_code == 200
    assert instance[1].company.users.count_documents({}) == 0
    assert call('/access').get_json() == []


def test_audit_write_failure_rolls_back_provisioning(instance, monkeypatch):
    import modules.developer_admin.service as module
    service = instance[1]
    row = approved_request(service)
    def failed(*args, **kwargs): raise RuntimeError('Synthetic audit outage')
    monkeypatch.setattr(module, 'append_audit', failed)
    with pytest.raises(RuntimeError): service.provision('synthetic-operator', row['_id'])
    assert service.company.users.count_documents({}) == 0
    assert service.company.account_invitations.count_documents({}) == 0
    assert service.control.account_requests.find_one({'_id': row['_id']})['status'] == 'approved'


def test_audit_tampering_detected(instance):
    service = instance[1]
    service.audit('synthetic', 'fixture.event')
    assert verify_audit(service.control)
    service.control.admin_audit.update_one({}, {'$set': {'action': 'tampered'}})
    assert not verify_audit(service.control)


@pytest.mark.parametrize('change', ['original', 'port', 'origin', 'rp', 'control'])
def test_developer_configuration_refuses_unsafe_local_targets(instance, change):
    settings = instance[2]
    modified = replace(settings, company_db='iraseth') if change == 'original' else replace(settings,mongo_uri='mongodb://127.0.0.1:27017/?replicaSet=rs0') if change == 'port' else replace(settings,origin='http://untrusted.invalid') if change == 'origin' else replace(settings,rp_id='other.invalid') if change == 'rp' else replace(settings,control_db=settings.company_db)
    with pytest.raises(ValueError): modified.validate()


def test_key_lifecycle_requires_two_remaining_and_freshness(instance):
    raw, _, _ = enroll(instance)
    service = instance[1]
    _, call = browser_client(instance, raw)
    credential = service.control.developer_credentials.find_one({'revoked': False})['credential_id']
    assert call('/security/revoke-key', 'POST', {'credential_id': credential}).status_code == 409
    third = Authenticator()
    challenge = service.challenge(raw, 'key-add', label='Replacement fixture')
    service.finish(raw, challenge['challenge_id'], third.registration(challenge))
    with pytest.raises(DeveloperProblem): service.session(raw, authenticated=True)


def test_approved_promotion_and_inactive_superadmin_recovery(instance):
    service, settings = instance[1], instance[2]
    first = approved_request(service)
    service.provision('synthetic-operator', first['_id'])
    email = 'existing-board@example.invalid'
    service.company.users.insert_one({'email': email, 'name': 'Synthetic Board member', 'role': 'admin', 'status': 'active', 'is_active': True})
    extra = approved_request(service, 'additional_superadmin', email)
    result = service.provision('synthetic-operator', extra['_id'])
    user = service.company.users.find_one({'email': email})
    assert user['role'] == 'superadmin' and user['status'] == 'pending'
    token = json.loads((Path(settings.mailbox) / (result['id'] + '.json')).read_text())['activation_url'].split('#token=')[1]
    service.accounts.activate(token, 'Synthetic promoted account password 123!')
    service.company.users.update_one({'email': email}, {'$set': {'status': 'inactive', 'is_active': False, 'disabled': True}})
    recovery = approved_request(service, 'privileged_recovery', email)
    result = service.provision('synthetic-operator', recovery['_id'])
    token = json.loads((Path(settings.mailbox) / (result['id'] + '.json')).read_text())['activation_url'].split('#token=')[1]
    service.accounts.activate(token, 'Synthetic recovered account password 456!')
    assert service.company.users.find_one({'email': email})['is_active'] is True


def test_additional_provisioning_cannot_skip_initial_bootstrap(instance):
    service = instance[1]
    row = approved_request(service, 'additional_superadmin')
    with pytest.raises(DeveloperProblem): service.provision('synthetic-operator', row['_id'])
    assert service.company.users.count_documents({}) == 0


def test_same_signing_key_cannot_meet_two_approver_threshold(instance):
    settings, keys = instance[2], instance[3]
    one_key = next(iter(keys.values()))
    changed = replace(settings, approval_keys={name: one_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex() for name in keys})
    doc = envelope(changed, {name: one_key for name in keys}, recovery=True, count=2)
    with pytest.raises(DeveloperProblem): verify_authorization(changed, doc, 'developer_recovery')


def test_tampered_audit_blocks_future_mutation(instance):
    service = instance[1]
    service.audit('synthetic', 'fixture.first-event')
    service.control.admin_audit.update_one({}, {'$set': {'action': 'tampered'}})
    before = service.control.account_requests.count_documents({})
    with pytest.raises(RuntimeError, match='integrity'):
        service.create_request('synthetic', {'name': 'Synthetic recipient', 'email': 'no-mutation@example.invalid',
            'requester': 'Synthetic manager', 'authorization_reference': 'Fixture reference', 'idempotency_key': uuid4().hex})
    assert service.control.account_requests.count_documents({}) == before


def test_expired_ceremony_and_temporary_recovery_expiry(instance):
    raw, authenticators, _ = enroll(instance)
    service = instance[1]
    challenge = service.challenge(raw, 'stepup')
    service.control.developer_challenges.update_one({'_id': challenge['challenge_id']},
        {'$set': {'expires_at': datetime.now(timezone.utc) - timedelta(seconds=1)}})
    with pytest.raises(DeveloperProblem): service.finish(raw, challenge['challenge_id'], authenticators[0].assertion(challenge))
    service.control.developer_principals.update_one({'_id': 'sole_operator'}, {'$set': {'temporary_until': time.time() - 1}})
    with pytest.raises(DeveloperProblem): service.session(raw, authenticated=True)


def test_production_configuration_requires_real_rsa_tls_and_independent_approvers(instance):
    from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
    key = generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    settings = replace(instance[2], profile='production', origin='https://developer.example.invalid',
        rp_id='developer.example.invalid', activation_origin='https://staff.example.invalid',
        mongo_uri='mongodb://synthetic-service:synthetic-secret@database.example.invalid/?tls=true&replicaSet=rs0',
        gateway_algorithm='RS256', gateway_key=pem, invitation_transport='smtp')
    settings.validate()  # Configuration validation only; no production connection is attempted.
    for extra in ('&tlsInsecure=TRUE', '&tlsallowinvalidcertificates=true', '&TLSALLOWINVALIDHOSTNAMES=True', '&ssl=false'):
        with pytest.raises(ValueError): replace(settings, mongo_uri=settings.mongo_uri + extra).validate()
    with pytest.raises(ValueError): replace(settings, gateway_algorithm='HS256').validate()
    with pytest.raises(ValueError): replace(settings, mongo_uri=settings.mongo_uri.replace('tls=true', 'tls=false')).validate()


def test_settings_repr_does_not_expose_secrets(instance):
    settings = instance[2]
    assert settings.gateway_key not in repr(settings) and settings.csrf_key not in repr(settings)


@pytest.mark.parametrize('change', ['revoked', 'ttl-deleted', 'expired', 'delivery-failed'])
def test_privileged_invitation_reissue_retains_identity_and_authorization(instance, change, monkeypatch):
    service, settings = instance[1:3]
    row = approved_request(service)
    original_send = service.accounts.transport.send
    if change == 'delivery-failed':
        def failed(*args): raise OSError('Synthetic transport outage')
        monkeypatch.setattr(service.accounts.transport, 'send', failed)
    first = service.provision('synthetic-operator', row['_id'])
    monkeypatch.setattr(service.accounts.transport, 'send', original_send)
    identity = service.company.users.find_one({'email':row['email']})['_id']
    if change == 'ttl-deleted': service.company.account_invitations.delete_one({'id':first['id']})
    elif change == 'revoked': service.invitation_action('synthetic-operator', first['id'], 'revoke')
    elif change == 'expired': service.company.account_invitations.update_one({'id':first['id']}, {'$set':{'expires_at':now_for_test()-timedelta(days=1)}})
    second = service.invitation_action('synthetic-operator', first['id'], 'resend')
    assert second['status'] == 'issued' and second['id'] != first['id']
    assert service.company.users.find_one({'email':row['email']})['_id'] == identity
    assert service.company.users.count_documents({}) == 1
    token = json.loads((Path(settings.mailbox)/(second['id']+'.json')).read_text())['activation_url'].split('#token=')[1]
    service.accounts.activate(token, 'Synthetic recipient password 123!')
    service.company.account_invitations.delete_many({})
    raw, _, _ = enroll(instance)
    _, call = browser_client(instance, raw)
    saved = next(r for r in call('/requests').get_json() if r['_id'] == row['_id'])
    assert saved['status'] == 'activated'
    with pytest.raises(DeveloperProblem): service.invitation_action('synthetic-operator', second['id'], 'resend')


def now_for_test():
    return datetime.now(timezone.utc)


@pytest.mark.parametrize('change', ['session', 'recovery'])
def test_developer_mutation_rechecks_authority_in_transaction(instance, monkeypatch, change):
    raw, _, _ = enroll(instance)
    app, service, settings, keys = instance
    _, call = browser_client(instance, raw)
    original = service.create_request
    def interleaved(actor, data):
        if change == 'session':
            service.control.developer_sessions.update_one({'_id':token_digest(raw)}, {'$set':{'revoked':True}})
        else:
            bootstrap(service, envelope(settings, keys, recovery=True, count=2), recovery=True, apply=True)
        return original(actor, data)
    monkeypatch.setattr(service, 'create_request', interleaved)
    result = call('/requests', 'POST', {'email':'delayed@example.invalid','name':'Delayed synthetic',
        'requester':'Synthetic management','authorization_reference':'Synthetic authorization','idempotency_key':uuid4().hex})
    assert result.status_code == 401
    assert service.control.account_requests.count_documents({}) == 0


def test_passkey_stepup_cannot_resurrect_revoked_session(instance, monkeypatch):
    import modules.developer_admin.service as module
    raw, keys, _ = enroll(instance)
    service = instance[1]
    ceremony = service.challenge(raw, 'stepup')
    original = module.verify_authentication_response
    def interleaved(**kwargs):
        result = original(**kwargs)
        service.control.developer_sessions.update_one({'_id':token_digest(raw)}, {'$set':{'revoked':True}})
        return result
    monkeypatch.setattr(module, 'verify_authentication_response', interleaved)
    with pytest.raises(DeveloperProblem):
        service.finish(raw, ceremony['challenge_id'], keys[0].assertion(ceremony))
    assert service.control.developer_sessions.count_documents({'authenticated':True,'revoked':False}) == 0


def test_gateway_assertion_is_single_use(instance):
    app, service, settings, _ = instance
    assertion = gateway(settings)
    client = app.test_client()
    headers = {'X-Iraseth-Gateway':assertion,'Origin':settings.origin}
    assert client.get('/developer-api/auth/context', headers=headers, base_url=settings.origin).status_code == 200
    assert client.get('/developer-api/auth/context', headers=headers, base_url=settings.origin).status_code == 403


@pytest.mark.parametrize('purpose', ['login', 'enroll'])
def test_cross_origin_signed_passkey_ceremonies_are_rejected(instance, purpose):
    service, settings, keys = instance[1:]
    if purpose == 'login':
        _, authenticators, _ = enroll(instance)
        raw = service.new_session()
        ceremony = service.challenge(raw, 'login')
        credential = authenticators[0].assertion(ceremony, cross_origin=True)
        capability = None
    else:
        capability = bootstrap(service, envelope(settings, keys), apply=True)['enrollment_url'].split('#enroll=')[1]
        raw = service.new_session()
        ceremony = service.challenge(raw, 'enroll', capability)
        credential = Authenticator().registration(ceremony, cross_origin=True)
    with pytest.raises(DeveloperProblem): service.finish(raw, ceremony['challenge_id'], credential, capability)
    assert service.control.developer_sessions.count_documents({'authenticated':True,'revoked':False}) <= (1 if purpose == 'login' else 0)


def test_hex_encoding_alias_cannot_duplicate_a_recovery_approver(instance):
    settings, keys = instance[2:]
    private = next(iter(keys.values()))
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    settings = replace(settings, approval_keys={'synthetic-a':public,'synthetic-b':public.upper()})
    signed = envelope(settings, {'synthetic-a':private,'synthetic-b':private}, recovery=True, count=2)
    with pytest.raises(DeveloperProblem): verify_authorization(settings, signed, 'developer_recovery')


@pytest.mark.parametrize('danger', ['all-databases','database-wide','audit-update','business-write','manage-roles','missing'])
def test_production_effective_privileges_are_scoped_and_append_only(instance, danger):
    from modules.developer_admin.database_boundary import CONTROL, COMPANY, validate_privileges
    settings = instance[2]
    grants = [{'resource':{'db':name,'collection':collection},'actions':sorted(actions|{'listIndexes'})}
        for name,policy in ((settings.control_db,CONTROL),(settings.company_db,COMPANY)) for collection,actions in policy.items()]
    auth = {'authenticatedUsers':[{'user':'synthetic-service','db':'admin'}], 'authenticatedUserPrivileges':grants}
    validate_privileges(auth, settings)
    if danger == 'missing':
        grants.pop()
    else:
        resource, actions = {
            'all-databases':({'anyResource':True},['find']),
            'database-wide':({'db':settings.company_db,'collection':''},['find','update']),
            'audit-update':({'db':settings.company_db,'collection':'admin_audit'},['update']),
            'business-write':({'db':settings.company_db,'collection':'products'},['insert']),
            'manage-roles':({'db':'admin','collection':''},['createRole']),
        }[danger]
        grants.append({'resource':resource,'actions':actions})
    with pytest.raises(ValueError): validate_privileges(auth, settings)


def test_production_schema_preflight_never_creates_missing_indexes(instance):
    from modules.developer_admin.database_boundary import verify_indexes, CONTROL, COMPANY
    service = instance[1]
    for database,policy in ((service.control,CONTROL),(service.company,COMPANY)):
        for name in policy:
            if name not in database.list_collection_names(): database.create_collection(name)
    verify_indexes(service)
    service.company.account_provisioning.drop_index('invitation_id_1')
    with pytest.raises(ValueError): verify_indexes(service)
    assert 'invitation_id_1' not in service.company.account_provisioning.index_information()


def test_durable_history_refuses_ttl_indexes(instance):
    from modules.developer_admin.database_boundary import verify_indexes, CONTROL, COMPANY
    service = instance[1]
    for database,policy in ((service.control,CONTROL),(service.company,COMPANY)):
        for name in policy:
            if name not in database.list_collection_names(): database.create_collection(name)
    service.company.account_provisioning.create_index('created_at', expireAfterSeconds=1)
    with pytest.raises(ValueError): verify_indexes(service)


def test_concurrent_reissue_has_one_current_capability(instance):
    service = instance[1]
    row = approved_request(service)
    invitation = service.provision('synthetic-operator', row['_id'])
    def resend(_):
        try: return service.invitation_action('synthetic-operator', invitation['id'], 'resend')['status']
        except DeveloperProblem: return 'refused'
    with ThreadPoolExecutor(max_workers=2) as pool: results = list(pool.map(resend, range(2)))
    assert results.count('issued') == 1 and results.count('refused') == 1
    assert service.company.account_invitations.count_documents({'used':False,'revoked':False}) == 1


def test_pre_hardening_pending_request_survives_ttl_without_duplicate_identity(instance):
    service = instance[1]
    row = approved_request(service)
    invitation = service.provision('synthetic-operator', row['_id'])
    identity = service.company.users.find_one({'email':row['email']})['_id']
    service.company.account_provisioning.delete_one({'_id':row['_id']})
    service.company.account_invitations.delete_one({'id':invitation['id']})
    result = service.invitation_action('synthetic-operator', invitation['id'], 'resend')
    assert result['status'] == 'issued'
    assert service.company.users.count_documents({}) == 1
    assert service.company.users.find_one({'email':row['email']})['_id'] == identity
    assert service.company.account_provisioning.find_one({'_id':row['_id']})['invitation_id'] == result['id']


def test_real_disposable_mongodb_enforces_runtime_least_privilege(instance):
    """Authenticated second disposable server; never alters shared authorization."""
    import socket
    import subprocess
    import base64
    from modules.accounts.transport import private_output
    from modules.accounts.audit import append_audit
    from modules.developer_admin.service import DeveloperService
    from modules.developer_admin.database_boundary import CONTROL, COMPANY, validate_database_access
    from pymongo.errors import OperationFailure, AutoReconnect
    settings = instance[2]
    evidence = Path(os.environ['IRASETH_DEVELOPER_TEST_INSTANCE']).parent
    storage = evidence / ('mongo-auth-' + uuid4().hex[:12])
    storage.mkdir()
    with socket.socket() as sock:
        assert sock.connect_ex(('127.0.0.1',27029)) != 0, 'Refusing an occupied authentication test port'
    private_output(storage/'replica.key', base64.b64encode(secrets.token_bytes(128)).decode())
    process = subprocess.Popen(['C:/Program Files/MongoDB/Server/9.0/bin/mongod.exe', '--dbpath',str(storage),
        '--port','27029','--bind_ip','127.0.0.1','--replSet','security_test','--auth','--keyFile',str(storage/'replica.key'),
        '--logpath',str(storage/'mongod.log')], stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW)
    admin = None
    try:
        seed = MongoClient('mongodb://127.0.0.1:27029', directConnection=True, serverSelectionTimeoutMS=1000)
        for _ in range(40):
            try: seed.admin.command('ping'); break
            except Exception:
                if process.poll() is not None: pytest.fail('Task-owned authenticated MongoDB failed to start')
                time.sleep(.25)
        seed.admin.command('replSetInitiate', {'_id':'security_test','members':[{'_id':0,'host':'127.0.0.1:27029'}]})
        for _ in range(80):
            if seed.admin.command('hello').get('isWritablePrimary'): break
            time.sleep(.25)
        root_password, service_password = secrets.token_urlsafe(40), secrets.token_urlsafe(40)
        seed.admin.command('createUser','synthetic-fixture-root',pwd=root_password,roles=['root'])
        seed.close()
        admin = MongoClient('mongodb://127.0.0.1:27029',directConnection=True,username='synthetic-fixture-root',
                            password=root_password,authSource='admin',serverSelectionTimeoutMS=3000)
        assert Path(admin.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve() == storage.resolve()
        assert admin.admin.command('serverStatus')['pid'] == process.pid
        owner_service = DeveloperService(admin, settings)
        owner_service.initialize_indexes()
        for database,policy in ((owner_service.control,CONTROL),(owner_service.company,COMPANY)):
            for name in policy:
                if name not in database.list_collection_names(): database.create_collection(name)
        grants = [{'resource':{'db':name,'collection':collection},'actions':sorted(actions|{'listIndexes'})}
            for name,policy in ((settings.control_db,CONTROL),(settings.company_db,COMPANY)) for collection,actions in policy.items()]
        admin.admin.command('createRole','synthetic-developer-runtime',privileges=grants,roles=[])
        admin.admin.command('createUser','synthetic-developer-service',pwd=service_password,roles=['synthetic-developer-runtime'])
        with MongoClient('mongodb://127.0.0.1:27029',directConnection=True,username='synthetic-developer-service',
                         password=service_password,authSource='admin',serverSelectionTimeoutMS=3000) as runtime:
            production = replace(settings, profile='production')
            validate_database_access(runtime, production)
            scoped = DeveloperService(runtime, production)
            scoped.initialize_indexes()  # Reads only; no DDL privilege exists.
            scoped.create_request('synthetic-operator',{'email':'scoped@example.invalid','name':'Synthetic scoped',
                'requester':'Synthetic manager','authorization_reference':'Synthetic test only','idempotency_key':uuid4().hex})
            def atomic(s):
                scoped.lock(s);scoped.accounts.lock(s)
                scoped.company.users.insert_one({'email':'transaction@example.invalid','role':'superadmin','status':'pending'},session=s)
                append_audit(scoped.company,'synthetic','fixture.atomic','transaction',{},s)
                append_audit(scoped.control,'synthetic','fixture.atomic','transaction',{},s)
            scoped.transaction(atomic)
            denied = [lambda: scoped.company.products.find_one(),
                lambda: scoped.company.products.insert_one({'id':'denied'}),
                lambda: scoped.company.admin_audit.update_one({}, {'$set':{'action':'tampered'}}),
                lambda: scoped.company.admin_audit.delete_one({}),
                lambda: scoped.company.users.create_index('name'),
                lambda: runtime.admin.command('createRole','forbidden',privileges=[],roles=[])]
            for operation in denied:
                with pytest.raises(OperationFailure) as exc: operation()
                assert exc.value.code == 13
            assert verify_audit(scoped.company) and verify_audit(scoped.control)
            (storage/'verification.json').write_text(json.dumps({'status':'passed','pid':process.pid,'port':27029,
                'denied_operations':len(denied),'cross_database_transaction':'passed','schema_preflight':'read-only',
                'shared_authorization_changes':0},indent=2))
    finally:
        if admin is not None:
            assert Path(admin.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve() == storage.resolve()
            assert admin.admin.command('serverStatus')['pid'] == process.pid
            try: admin.admin.command('shutdown')
            except AutoReconnect: pass
            admin.close()
        elif process.poll() is None:
            process.terminate()  # Exact process handle created by this fixture.
        process.wait(timeout=30)
