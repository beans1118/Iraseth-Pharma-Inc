"""Prepare synthetic browser integration ONLY on a verified task-owned 27028.

No historical imports or reset tool. Runtime secrets/capabilities go to private
ignored output; stdout contains no credentials, links or identity payloads.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.fernet import Fernet
from webauthn.helpers import bytes_to_base64url
from pymongo import MongoClient
from modules.accounts.audit import canonical
from modules.accounts.transport import private_output
from tools.setup_local_empty import run

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(os.environ.get('IRASETH_DEVELOPER_QA_OUTPUT', ROOT / 'test-results/developer-admin-implementation')).resolve()
if not FOLDER.is_relative_to(ROOT / 'test-results'):
    raise ValueError('Synthetic QA output must be inside ignored test-results')


def main():
    if os.environ.get('IRASETH_DEVELOPER_QA') != '1':
        raise ValueError('Explicit disposable developer QA authorization flag required')
    info = json.loads((FOLDER / 'instance.json').read_text(encoding='utf-8-sig'))
    marker = uuid4().hex[:10]
    from utils.disposable_mongo import DISPOSABLE_PORTS
    port = info.get('port', 27028)
    assert port in DISPOSABLE_PORTS
    uri = f'mongodb://127.0.0.1:{port}/?replicaSet=rs0'
    company, control = 'iraseth_local_developer_browser_' + marker, 'iraseth_control_local_browser_' + marker
    with MongoClient(uri, directConnection=True) as client:
        assert client.address == ('127.0.0.1', port)
        parsed = client.admin.command('getCmdLineOpts')['parsed']
        assert Path(parsed['storage']['dbPath']).resolve() == Path(info['path']).resolve()
        assert client.admin.command('hello')['hosts'] == [f'127.0.0.1:{port}']
        assert not client[company].list_collection_names()
        assert run(client[company], uri, apply=True)['status'] == 'empty-initialized'
    mailbox = FOLDER / ('mailbox-' + marker)
    mailbox.mkdir()
    keys = {name: Ed25519PrivateKey.generate() for name in ('synthetic-manager-a', 'synthetic-manager-b')}
    public = {name: key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex() for name, key in keys.items()}
    environment = 'browser_' + marker
    env = {'DEVELOPER_PROFILE': 'local', 'DEVELOPER_MONGO_URI': uri, 'DEVELOPER_CONTROL_DB': control,
        'DEVELOPER_COMPANY_DB': company, 'DEVELOPER_ENVIRONMENT': environment,
        'DEVELOPER_ORIGIN': 'http://localhost:5180', 'DEVELOPER_RP_ID': 'localhost',
        'DEVELOPER_OPERATOR_SUBJECT': 'synthetic-operator-' + marker + '@example.invalid',
        'DEVELOPER_GATEWAY_SUBJECT': 'synthetic-private-gateway', 'DEVELOPER_GATEWAY_ISSUER': 'synthetic-local-gateway',
        'DEVELOPER_GATEWAY_KEY': secrets.token_urlsafe(32), 'DEVELOPER_CSRF_KEY': secrets.token_urlsafe(32),
        'DEVELOPER_ACTIVATION_ORIGIN': 'http://localhost:5174', 'DEVELOPER_LOCAL_MAILBOX': str(mailbox),
        'DEVELOPER_INVITATION_TRANSPORT': 'local-mailbox',
        'DEVELOPER_MANAGEMENT_CONTACTS': json.dumps(['synthetic-management-contact']),
        'DEVELOPER_APPROVAL_PUBLIC_KEYS': json.dumps(public), 'DEVELOPER_PORT': '5020',
        'DEVELOPER_BACKEND_ORIGIN': 'http://127.0.0.1:5015', 'DEVELOPER_RELEASE': 'local-browser-verification',
        'MONGO_URI': uri, 'MONGO_DB_NAME': company, 'APP_ENV': 'testing', 'DEPLOYMENT_ENVIRONMENT': '',
        'BATCH_MODE': 'true', 'FLASK_DEBUG': 'false', 'FLASK_PORT': '5015',
        'JWT_SECRET': secrets.token_urlsafe(48), 'SOCKET_AUTH_REQUIRED': 'true',
        'SMTP_HOST': '', 'SMTP_USER': '', 'SMTP_PASSWORD': '', 'EMAIL_ASYNC': 'false',
        'CORS_ORIGINS': 'http://localhost:5174,http://127.0.0.1:5174,http://localhost:3105',
        'RATE_LIMIT_LOGIN_PER_MINUTE': '10000', 'ACCOUNT_ENVIRONMENT': environment,
        'ACCOUNT_ACTIVATION_ORIGIN': 'http://localhost:5174', 'ACCOUNT_INVITATION_TRANSPORT': 'local-mailbox',
        'ACCOUNT_LOCAL_MAILBOX': str(mailbox), 'VITE_API_BASE_URL': '', 'VITE_DEV_API_TARGET': 'http://127.0.0.1:5015',
        'CATALOG_API_BASE_URL': 'http://127.0.0.1:5015', 'NEXT_PUBLIC_STAFF_LOGIN_URL': 'http://localhost:5174'}
    if port != 27028:
        # Dedicated task ports preserve the existing interactive UAT completely.
        env = {k: v.replace(':5180', ':5182').replace(':5174', ':5176').replace(':5015', ':5017').replace(':3105', ':3107') for k,v in env.items()}
        env['DEVELOPER_PORT'] = '5022'
        env['FLASK_PORT'] = '5017'
        env['DEVELOPER_API_TARGET'] = 'http://127.0.0.1:5022'
    env['DEVELOPER_MFA_ENCRYPTION_KEYS'] = json.dumps([Fernet.generate_key().decode()])
    env['TECHNICAL_REPORTING_KEY'] = secrets.token_urlsafe(48)
    env['DEVELOPER_MONITORING_ORIGINS'] = json.dumps({'portal':env['DEVELOPER_ORIGIN'],
        'developer_api':'http://127.0.0.1:'+env['DEVELOPER_PORT'], 'inventory':env['DEVELOPER_ACTIVATION_ORIGIN'],
        'company_api':env['DEVELOPER_BACKEND_ORIGIN'], 'storefront':'http://localhost:3107' if port != 27028 else 'http://localhost:3105'})
    env['DEVELOPER_MONITORING_RELEASES'] = json.dumps({'portal':'final-local-refinement','developer_api':'final-local-refinement'})
    def approval(recover=False, signatures=1):
        current = datetime.now(timezone.utc)
        payload = {'purpose': 'developer_recovery' if recover else 'developer_bootstrap', 'environment': environment,
            'control_db': control, 'company_db': company, 'authorization_reference': 'SYNTHETIC-BROWSER-TEST-ONLY',
            'nonce': uuid4().hex, 'subject': env['DEVELOPER_OPERATOR_SUBJECT'],
            'issued_at_utc': current.isoformat(), 'expires_at_utc': (current + timedelta(minutes=45)).isoformat()}
        if os.environ.get('IRASETH_DEVELOPER_PASSWORD_QA') == '1':
            payload.update(authentication_method='password_totp',name='Synthetic Developer',username='synthetic.'+marker,
                recovery_email='developer-'+marker+'@example.invalid',recovery_email_verified=True)
        return {'payload': payload, 'signatures': [{'signer': name, 'signature': bytes_to_base64url(key.sign(canonical(payload).encode()))}
                                                 for name, key in list(keys.items())[:signatures]]}
    approval_path = FOLDER / ('bootstrap-approval-' + marker + '.json')
    recovery_path = FOLDER / ('recovery-approval-' + marker + '.json')
    refused_path = FOLDER / ('recovery-one-signature-' + marker + '.json')
    enrollment = FOLDER / ('enrollment-' + marker + '.json')
    for path, value in ((approval_path, approval()), (recovery_path, approval(True, 2)), (refused_path, approval(True, 1))):
        private_output(path, json.dumps(value))
    args = [sys.executable, '-B', str(ROOT / 'backend/tools/bootstrap_developer_access.py'),
            '--approval-file', str(approval_path), '--output', str(enrollment), '--apply', '--confirm-environment', environment]
    result = subprocess.run(args, env={**os.environ, **env}, cwd=ROOT / 'backend', capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError('Synthetic bootstrap CLI failed: ' + result.stderr.decode(errors='replace'))
    runtime = {'marker': marker, 'environment': env, 'mailbox': str(mailbox),
        'enrollment_file': str(enrollment), 'approval_file': str(approval_path),
        'recovery_file': str(recovery_path), 'refused_recovery_file': str(refused_path),
        'recovery_output': str(FOLDER / ('recovery-enrollment-' + marker + '.json')),
        'company_super_email': 'company-super-' + marker + '@example.invalid',
        'board_email': 'board-' + marker + '@example.invalid', 'sub_email': 'sub-' + marker + '@example.invalid'}
    path = FOLDER / 'browser-runtime.json'
    if path.exists():
        raise ValueError('Existing runtime retained; use its metadata rather than overwrite credentials')
    private_output(path, json.dumps(runtime))
    print('Synthetic browser runtime prepared using the real signed bootstrap CLI. No real account created.')


if __name__ == '__main__':
    main()
