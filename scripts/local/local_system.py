"""Windows local-only setup and process ownership. Never loads existing dotenv.

The private runtime is tied to this checkout and exact MongoDB storage. It is
never a production configuration, identity authority, or database migration.
"""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / '.local-system'
CONFIG = PRIVATE / 'runtime.json'
STATE = PRIVATE / 'services.json'
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT))

from pymongo import MongoClient
from modules.accounts.transport import private_output

PORTS = {'company': 5018, 'developer': 5022, 'inventory': 5176, 'portal': 5182, 'storefront': 3107}
URLS = {key: f'http://localhost:{port}' for key, port in PORTS.items()}
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)


def write_json(path, value):
    content = json.dumps(value, indent=2)
    if not path.exists():
        private_output(path, content)
    else:
        path.write_text(content, encoding='utf-8')


def check(condition, message):
    if not condition:
        raise ValueError(message)


def listening(port):
    with socket.socket() as connection:
        connection.settimeout(.25)
        return connection.connect_ex(('127.0.0.1', port)) == 0


def process_handle(pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    handle = kernel.OpenProcess(0x1000 | 1, False, pid)
    return kernel, handle


def handle_identity(kernel, handle):
    created, exited, system, user = [wintypes.FILETIME() for _ in range(4)]
    check(kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(system), ctypes.byref(user)), 'Cannot inspect service creation time.')
    buffer, length = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
    check(kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)), 'Cannot inspect service executable.')
    return {'created': (created.dwHighDateTime << 32) | created.dwLowDateTime, 'executable': buffer.value.lower()}


def live_identity(kernel, handle):
    # Windows can retain an exited process object after its executable is gone.
    def exited():
        code = wintypes.DWORD()
        check(kernel.GetExitCodeProcess(handle, ctypes.byref(code)), 'Cannot inspect service exit status.')
        return code.value != 259
    if exited():
        return None
    try:
        return handle_identity(kernel, handle)
    except ValueError:
        if exited():
            return None
        raise


def identity(pid):
    kernel, handle = process_handle(pid)
    if not handle:
        return None
    try:
        return live_identity(kernel, handle)
    finally:
        kernel.CloseHandle(handle)


def terminate_verified(record):
    # Compare and terminate through the SAME open handle: PID reuse cannot kill another app.
    kernel, handle = process_handle(record['pid'])
    if not handle:
        return
    try:
        actual = live_identity(kernel, handle)
        if actual is None:
            return
        check(actual == record['identity'], 'Service identity changed; no process stopped.')
        exit_code = wintypes.DWORD()
        check(kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code)), 'Cannot inspect service exit status.')
        if exit_code.value == 259 and not kernel.TerminateProcess(handle, 0):
            # A child/launcher can exit between inspection and termination.
            check(kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code)) and exit_code.value != 259,
                  'Cannot stop verified project service.')
    finally:
        kernel.CloseHandle(handle)


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(value):
    write_json(STATE, value)


def launch(name, command, cwd, env, port=None):
    records = state()
    previous = records.get(name)
    if previous and identity(previous['pid']) == previous['identity']:
        if port:
            check(listening(port), name + ' is recorded but not ready; inspect .local-system/logs.')
        return
    check(not port or not listening(port), f'Port {port} is occupied. No unrelated process will be stopped.')
    logs = PRIVATE / 'logs'
    logs.mkdir(exist_ok=True)
    with (logs / (name + '.log')).open('ab') as stream:
        process = subprocess.Popen(list(map(str, command)), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT, creationflags=FLAGS)
    records[name] = {'pid': process.pid, 'identity': identity(process.pid), 'port': port}
    save_state(records)
    for _ in range(240 if name == 'mongo' else 160):
        check(process.poll() is None, name + ' exited; inspect .local-system/logs/' + name + '.log')
        if not port or listening(port):
            return
        time.sleep(.25)
    raise ValueError(name + ' did not become ready; inspect private logs.')


def load():
    check(CONFIG.is_file(), 'Run scripts/local/Setup-System.cmd first.')
    runtime = json.loads(CONFIG.read_text(encoding='utf-8'))
    check(runtime['root'] == str(ROOT), 'Private runtime belongs to another checkout. Use a fresh clone without .local-system.')
    check(runtime['ports'] == PORTS, 'Unexpected local application ports.')
    from developer_config import DeveloperSettings
    settings = DeveloperSettings.from_environment(runtime['environment'])
    check(settings.profile == 'local', 'Local bootstrap refuses production profiles.')
    check(settings.company_db == 'iraseth_local_system_' + runtime['marker'] and
          settings.control_db == 'iraseth_control_local_' + runtime['marker'] and
          settings.environment == 'local_' + runtime['marker'], 'Local database scope mismatch.')
    check(runtime['mongo_port'] in range(27032, 27040) and
          settings.mongo_uri == f"mongodb://127.0.0.1:{runtime['mongo_port']}/?replicaSet=rs0", 'Local endpoint mismatch.')
    storage = Path(runtime['storage']).resolve()
    check(storage == (PRIVATE / 'mongo').resolve(), 'Local MongoDB storage escaped checkout.')
    e = runtime['environment']
    check(e['MONGO_URI'] == settings.mongo_uri and e['MONGO_DB_NAME'] == settings.company_db and
          e['APP_ENV'] == 'testing' and e['ACCOUNT_INVITATION_TRANSPORT'] == 'local-mailbox' and
          not any(e.get(k) for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'ACCOUNT_SMTP_HOST',
                                   'ACCOUNT_SMTP_USERNAME', 'ACCOUNT_SMTP_PASSWORD')), 'Unsafe local company/email settings.')
    return runtime


def environment(runtime):
    # Do not inherit a caller's production or historical UAT settings.
    prefixes = ('DEVELOPER_', 'ACCOUNT_', 'SMTP_', 'MONGO_', 'VITE_', 'NEXT_', 'SEED_', 'RATE_LIMIT_')
    excluded = {'APP_ENV', 'DEPLOYMENT_ENVIRONMENT', 'JWT_SECRET', 'CORS_ORIGINS', 'BATCH_MODE',
                'FLASK_DEBUG', 'FLASK_PORT', 'BACKUP_DIR', 'CATALOG_API_BASE_URL', 'TECHNICAL_REPORTING_KEY'}
    clean = {k: v for k, v in os.environ.items() if not k.startswith(prefixes) and k not in excluded}
    return {**clean, **runtime['environment'], 'PYTHONDONTWRITEBYTECODE': '1', 'NEXT_TELEMETRY_DISABLED': '1',
            'IRASETH_LOCAL_SYSTEM': '1'}


def mongo(runtime, start=True):
    port = runtime['mongo_port']
    record = state().get('mongo')
    if listening(port):
        check(record and identity(record['pid']) == record['identity'], 'MongoDB port is owned by an unrecorded process; preserved.')
    else:
        check(start, 'Start checkout-owned MongoDB with scripts/local/local_system.py mongo before provisioning.')
        Path(runtime['storage']).mkdir(exist_ok=True)
        launch('mongo', [runtime['mongod'], '--dbpath', runtime['storage'], '--bind_ip', '127.0.0.1',
            '--port', port, '--replSet', 'rs0', '--logpath', str(PRIVATE / 'logs/mongo-server.log'), '--logappend'], ROOT, environment(runtime), port)
    client = MongoClient(f'mongodb://127.0.0.1:{port}', directConnection=True, serverSelectionTimeoutMS=3000)
    parsed = client.admin.command('getCmdLineOpts')['parsed']
    check(Path(parsed['storage']['dbPath']).resolve() == Path(runtime['storage']).resolve() and
          parsed['net']['bindIp'] == '127.0.0.1', 'MongoDB storage/bind identity mismatch.')
    hello = client.admin.command('hello')
    if not hello.get('setName'):
        check(start, 'Replica-set initialization requires explicit local setup.')
        client.admin.command('replSetInitiate', {'_id': 'rs0', 'members': [{'_id': 0, 'host': f'127.0.0.1:{port}'}]})
    for _ in range(120):
        hello = client.admin.command('hello')
        if hello.get('isWritablePrimary'):
            break
        time.sleep(.25)
    check(hello.get('isWritablePrimary') and hello.get('hosts') == [f'127.0.0.1:{port}'], 'Unexpected replica-set membership.')
    client.close()
    return MongoClient(runtime['environment']['MONGO_URI'], serverSelectionTimeoutMS=5000)


def prepare(mongod):
    if not CONFIG.exists():
        from cryptography.fernet import Fernet
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
        check(all(not listening(port) for port in PORTS.values()), 'An application port is occupied. Preserve that process and resolve the conflict first.')
        port = next((p for p in range(27032, 27040) if not listening(p)), None)
        check(port, 'No free isolated MongoDB port in 27032-27039.')
        marker = uuid4().hex[:10]
        key = Ed25519PrivateKey.generate()
        private_key = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex()
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        uri = f'mongodb://127.0.0.1:{port}/?replicaSet=rs0'
        company, control = 'iraseth_local_system_' + marker, 'iraseth_control_local_' + marker
        e = {'APP_ENV': 'testing', 'DEPLOYMENT_ENVIRONMENT': '', 'MONGO_URI': uri, 'MONGO_DB_NAME': company,
            'JWT_SECRET': secrets.token_urlsafe(48), 'BATCH_MODE': 'true', 'FLASK_DEBUG': 'false', 'FLASK_PORT': str(PORTS['company']),
            'SOCKET_AUTH_REQUIRED': 'true', 'CORS_ORIGINS': ','.join(URLS.values()), 'EMAIL_ASYNC': 'false',
            'SMTP_HOST': '', 'SMTP_USER': '', 'SMTP_PASSWORD': '', 'ACCOUNT_SMTP_HOST': '', 'ACCOUNT_SMTP_USERNAME': '', 'ACCOUNT_SMTP_PASSWORD': '',
            'BACKUP_DIR': str(PRIVATE / 'backups'), 'ACCOUNT_ENVIRONMENT': 'local_' + marker,
            'ACCOUNT_ACTIVATION_ORIGIN': URLS['inventory'], 'ACCOUNT_INVITATION_TRANSPORT': 'local-mailbox',
            'ACCOUNT_LOCAL_MAILBOX': str(PRIVATE / 'mailbox'), 'CATALOG_API_BASE_URL': f"http://127.0.0.1:{PORTS['company']}",
            'NEXT_PUBLIC_STAFF_LOGIN_URL': URLS['inventory'], 'VITE_API_BASE_URL': URLS['company'], 'VITE_DEV_API_TARGET': URLS['company'],
            'DEVELOPER_PROFILE': 'local', 'DEVELOPER_MONGO_URI': uri, 'DEVELOPER_CONTROL_DB': control,
            'DEVELOPER_COMPANY_DB': company, 'DEVELOPER_ENVIRONMENT': 'local_' + marker, 'DEVELOPER_ORIGIN': URLS['portal'],
            'DEVELOPER_RP_ID': 'localhost', 'DEVELOPER_OPERATOR_SUBJECT': 'local-authorized-operator-' + marker,
            'DEVELOPER_GATEWAY_SUBJECT': 'local-gateway-' + marker, 'DEVELOPER_GATEWAY_ISSUER': 'local-system',
            'DEVELOPER_GATEWAY_KEY': secrets.token_urlsafe(48), 'DEVELOPER_CSRF_KEY': secrets.token_urlsafe(48),
            'DEVELOPER_ACTIVATION_ORIGIN': URLS['inventory'], 'DEVELOPER_LOCAL_MAILBOX': str(PRIVATE / 'mailbox'),
            'DEVELOPER_INVITATION_TRANSPORT': 'local-mailbox', 'DEVELOPER_MANAGEMENT_CONTACTS': '["local-management"]',
            'DEVELOPER_APPROVAL_PUBLIC_KEYS': json.dumps({'local-operator': public}), 'DEVELOPER_PORT': str(PORTS['developer']),
            'DEVELOPER_API_TARGET': f"http://127.0.0.1:{PORTS['developer']}", 'DEVELOPER_BACKEND_ORIGIN': URLS['company'],
            'DEVELOPER_MFA_ENCRYPTION_KEYS': json.dumps([Fernet.generate_key().decode()]),
            'DEVELOPER_RELEASE': 'local-handover', 'TECHNICAL_REPORTING_KEY': secrets.token_urlsafe(48),
            'DEVELOPER_MONITORING_ORIGINS': json.dumps({'portal': URLS['portal'], 'developer_api': URLS['developer'],
                'company_api': URLS['company'], 'inventory': URLS['inventory'], 'storefront': URLS['storefront']})}
        PRIVATE.mkdir(exist_ok=True)
        private_output(CONFIG, json.dumps({'root': str(ROOT), 'marker': marker, 'ports': PORTS, 'mongo_port': port,
            'storage': str(PRIVATE / 'mongo'), 'mongod': str(Path(mongod).resolve()), 'environment': e,
            'local_approval_private_key': private_key}, indent=2))
    runtime = load()
    with mongo(runtime) as client:
        from scripts.local.initialize_database import run
        result = run(client[runtime['environment']['MONGO_DB_NAME']], runtime['environment']['MONGO_URI'], apply=True)
        check(result['status'] in ('empty-initialized', 'already-initialized'), 'Existing local data lacks initialization marker; retained without changes.')
    run_child('initialize', runtime)
    print('Isolated local configuration and schema ready; existing accounts and data retained. Setup grants no developer privileges.')


def run_child(action, runtime):
    subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), action], cwd=ROOT,
        env=environment(runtime), check=True)


def initialize(runtime):
    os.environ.update(environment(runtime))
    with mongo(runtime) as client:
        from extensions import ensure_indexes
        ensure_indexes()
        from developer_config import DeveloperSettings
        from modules.developer_admin.service import DeveloperService
        DeveloperService(client, DeveloperSettings.from_environment()).initialize_indexes()


def build(runtime):
    # Rebuilding a running Next installation can invalidate its assets.
    check(not any(identity(r['pid']) == r['identity'] for name, r in state().items() if name != 'mongo'),
          'scripts/local/Stop-System.cmd before repeating setup/build; running applications were preserved.')
    env = environment(runtime)
    for folder in ('frontend', 'developer-admin', 'storefront'):
        print('Installing and building ' + folder, flush=True)
        for args in (['ci', '--no-audit', '--no-fund'], ['run', 'build']):
            subprocess.run([shutil.which('npm.cmd'), *args], cwd=ROOT / folder, env=env, check=True)


def ready(url):
    from urllib.request import urlopen
    for _ in range(200):
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.25)
    raise ValueError('Readiness failed: ' + url + '; inspect .local-system/logs.')


def start(runtime):
    # Check ALL conflicts before starting anything.
    records = state()
    for name, port in PORTS.items():
        if listening(port):
            check(name in records and identity(records[name]['pid']) == records[name]['identity'], f'Port {port} is occupied; its process was preserved.')
    with mongo(runtime):
        pass
    env, script = environment(runtime), Path(__file__).resolve()
    launch('company', [sys.executable, '-B', script, 'company'], ROOT, env, PORTS['company'])
    launch('developer', [sys.executable, '-B', '-m', 'api.developer.app'], ROOT, env, PORTS['developer'])
    for name, folder in (('inventory', 'frontend'), ('portal', 'developer-admin')):
        launch(name, [shutil.which('node.exe'), ROOT / folder / 'node_modules/vite/bin/vite.js', '--host', '127.0.0.1',
            '--port', PORTS[name], '--strictPort'], ROOT / folder, env, PORTS[name])
    check((ROOT / 'storefront/.next/BUILD_ID').is_file(), 'Build the Storefront from storefront/ with the local environment imported before using Start-System.cmd.')
    launch('storefront', [shutil.which('node.exe'), ROOT / 'storefront/node_modules/next/dist/bin/next', 'start',
        '--hostname', '127.0.0.1', '--port', PORTS['storefront']], ROOT / 'storefront', env, PORTS['storefront'])
    launch('worker', [sys.executable, '-B', ROOT / 'scripts/workers/developer_worker.py'], ROOT, env)
    for url in (URLS['company'] + '/api/ready', URLS['developer'] + '/health/live',
                URLS['inventory'], URLS['portal'], URLS['storefront'] + '/products'):
        ready(url)
    print('Original Storefront: ' + URLS['storefront'])
    print('Inventory Dashboard: ' + URLS['inventory'])
    print('Developer Portal: ' + URLS['portal'] + '/login')
    print('Private Company API: ' + URLS['company'] + '; Private Developer API: ' + URLS['developer'])
    print('Local demonstration only. No actual email delivery. Logs/mailbox: .local-system')


def descendants(pid):
    # Snapshot before stopping the parent. Descendants are accepted only while
    # the recorded root remains alive with the exact original creation identity.
    script = 'Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId | ConvertTo-Json -Compress'
    rows = json.loads(subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', script], creationflags=FLAGS))
    found = []
    def visit(parent, parent_identity):
        for row in rows:
            if row['ParentProcessId'] == parent:
                child = row['ProcessId']
                proof = identity(child)
                if proof and proof['created'] >= parent_identity['created']:
                    visit(child, proof)
                    found.append({'pid': child, 'identity': proof})
    root_identity = identity(pid)
    if root_identity:
        visit(pid, root_identity)
    return found


def stop(runtime):
    records = state()
    for name in ('worker', 'storefront', 'portal', 'inventory', 'developer', 'company'):
        record = records.get(name)
        if not record:
            continue
        actual = identity(record['pid'])
        if actual is None:
            continue
        check(actual == record['identity'], name + ' identity changed; process preserved.')
        children = descendants(record['pid'])
        check(identity(record['pid']) == record['identity'], 'Parent changed while inspecting children; preserved.')
        terminate_verified(record)
        for child in children:
            if identity(child['pid']) == child['identity'] and child['identity']['created'] >= record['identity']['created']:
                terminate_verified(child)
    if listening(runtime['mongo_port']):
        with mongo(runtime, start=False) as client:
            try:
                client.admin.command('shutdown', force=False)
            except __import__('pymongo').errors.AutoReconnect:
                pass
        for _ in range(120):
            if not listening(runtime['mongo_port']) and identity(records['mongo']['pid']) != records['mongo']['identity']:
                break
            time.sleep(.25)
        check(not listening(runtime['mongo_port']), 'MongoDB shutdown still pending; data and process retained.')
    print('Stopped verified checkout-owned services. Local databases and private configuration retained.')


def provision(runtime, args):
    check(args.authorize_local and args.email_verified and args.reference and args.reference.strip(),
          'Explicit --authorize-local --email-verified --reference required. Independently verify the recovery email.')
    check(all((args.name, args.username, args.email)), '--name, --username and --email are required.')
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from webauthn.helpers import bytes_to_base64url
    from developer_config import DeveloperSettings
    from modules.accounts.audit import canonical
    from modules.developer_admin.bootstrap import bootstrap
    from modules.developer_admin.service import DeveloperService
    settings = DeveloperSettings.from_environment(runtime['environment'])
    current = datetime.now(timezone.utc)
    payload = {'purpose': 'developer_bootstrap', 'environment': settings.environment,
        'company_db': settings.company_db, 'control_db': settings.control_db, 'subject': settings.operator_subject,
        'authorization_reference': args.reference, 'nonce': uuid4().hex, 'issued_at_utc': current.isoformat(),
        'expires_at_utc': (current + timedelta(minutes=10)).isoformat(), 'authentication_method': 'password_totp',
        'name': args.name, 'username': args.username, 'recovery_email': args.email, 'recovery_email_verified': True}
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(runtime['local_approval_private_key']))
    envelope = {'payload': payload, 'signatures': [{'signer': 'local-operator',
        'signature': bytes_to_base64url(key.sign(canonical(payload).encode()))}]}
    password = secrets.token_urlsafe(24)
    output = PRIVATE / ('initial-credentials-' + uuid4().hex[:10] + '.json')
    with mongo(runtime, start=False) as client:
        service = DeveloperService(client, settings)
        bootstrap(service, envelope, apply=False, temporary_password=password)
        # Reserve/protect output before a one-use authorization is committed.
        private_output(output, '')
        result = bootstrap(service, envelope, apply=True, temporary_password=password)
        output.write_text(json.dumps({**result, 'initial_password': password}), encoding='utf-8')
    print('Local named developer provisioned. Deliver credentials securely from: ' + str(output))
    print('Initial password expires in ten minutes and works once. No authenticated session granted.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['setup', 'initialize', 'build', 'start', 'stop', 'mongo', 'company', 'provision'])
    parser.add_argument('--mongod')
    parser.add_argument('--authorize-local', action='store_true')
    parser.add_argument('--email-verified', action='store_true')
    for field in ('name', 'username', 'email', 'reference'):
        parser.add_argument('--' + field)
    args = parser.parse_args()
    # An inherited production configuration is always rejected before any local writes.
    check(os.environ.get('DEVELOPER_PROFILE', '').lower() != 'production' and
          os.environ.get('APP_ENV', '').lower() != 'production' and
          os.environ.get('DEPLOYMENT_ENVIRONMENT', '').lower() not in ('staging', 'production'),
          'Local setup refuses production/staging shells. Use a separate local terminal.')
    if args.action == 'setup':
        prepare(args.mongod)
        return
    runtime = load()
    if args.action == 'mongo':
        with mongo(runtime):
            pass
        print('Checkout-owned MongoDB is ready on 127.0.0.1:' + str(runtime['mongo_port']))
    elif args.action == 'company':
        os.environ.update(environment(runtime))
        with mongo(runtime, start=False):
            pass
        from api.company.app import app
        app.run(host='127.0.0.1', port=PORTS['company'], debug=False, use_reloader=False, threaded=True)
    elif args.action == 'initialize': initialize(runtime)
    elif args.action == 'build': build(runtime)
    elif args.action == 'start': start(runtime)
    elif args.action == 'stop': stop(runtime)
    elif args.action == 'provision': provision(runtime, args)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Arguments and exception messages from third-party services may contain secrets.
        if isinstance(exc, ValueError): print('Local system refused: ' + str(exc), file=sys.stderr)
        else: print('Local system failed safely (' + type(exc).__name__ + '); inspect private logs.', file=sys.stderr)
        raise SystemExit(2)
