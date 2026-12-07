"""Separate developer Flask entry point. No company Flask/config globals imported."""
from functools import wraps
import hmac
import json
import time
from urllib.request import build_opener, HTTPRedirectHandler, Request

from flask import Flask, request, jsonify, g
import jwt
from pymongo import MongoClient
from werkzeug.exceptions import HTTPException

from developer_config import DeveloperSettings
from modules.accounts.service import AccountProblem, public_user
from modules.accounts.audit import append_audit, verify_audit
from modules.developer_admin.service import DeveloperService, DeveloperProblem, token_digest
from modules.developer_admin.database_boundary import validate_database_access

COOKIE = '__Host-iraseth_developer'


def create_developer_app(settings=None, client=None):
    settings = settings or DeveloperSettings.from_environment()
    settings.validate()
    client = client or MongoClient(settings.mongo_uri, appname='iraseth-developer-administration',
        serverSelectionTimeoutMS=5000, maxPoolSize=settings.mongo_max_pool_size,
        minPoolSize=settings.mongo_min_pool_size)
    client.admin.command('ping')
    if settings.profile == 'local':
        from utils.disposable_mongo import disposable_endpoint
        endpoint = disposable_endpoint(settings.mongo_uri)
        if client.address != endpoint or client.admin.command('hello').get('hosts') != [f'{endpoint[0]}:{endpoint[1]}']:
            raise ValueError('Refusing non-isolated local developer service target')
    validate_database_access(client, settings)
    service = DeveloperService(client, settings)
    service.initialize_indexes()
    principal = service.control.developer_principals.find_one({'_id':'sole_operator'})
    if principal and principal.get('authentication_method') == 'password_totp':
        service.password_auth.cipher()
        if principal.get('totp_encrypted'):
            service.password_auth.decrypt(principal['totp_encrypted'])
    app = Flask('iraseth_developer')
    app.config['MAX_CONTENT_LENGTH'] = 65536
    app.extensions['developer_service'] = service
    from modules.technical_events import TechnicalReporter
    reporter = TechnicalReporter(service.control)
    app.extensions['technical_reporter'] = reporter

    def set_cookie(response, raw):
        response.set_cookie(COOKIE, raw, secure=True, httponly=True, samesite='Strict', path='/',
                            max_age=settings.session_seconds)
        return response

    def protected(fresh=False):
        def decorate(fn):
            @wraps(fn)
            def wrapper(*args, **kwargs):
                raw = request.cookies.get(COOKIE)
                g.developer_session = service.session(raw, authenticated=True, fresh=fresh)
                g.developer = service.principal()
                with service.authorized(raw, fresh=fresh or (request.method not in ('GET', 'HEAD') and fn.__name__ != 'logout')):
                    return fn(*args, **kwargs)
            return wrapper
        return decorate

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise DeveloperProblem('A JSON object is required.')
        return data

    @app.before_request
    def boundary():
        # Minimal loopback liveness only; no identity, version, DB or session data.
        if request.path == '/health/live' and request.method == 'GET' and request.remote_addr in ('127.0.0.1', '::1'):
            return jsonify(status='ok')
        if request.remote_addr not in ('127.0.0.1', '::1'):
            raise DeveloperProblem('Private gateway access required.', 403)
        try:
            claims = jwt.decode(request.headers.get('X-Iraseth-Gateway', ''), settings.gateway_key,
                algorithms=[settings.gateway_algorithm], audience=settings.gateway_audience, issuer=settings.gateway_issuer,
                options={'require': ['sub', 'iat', 'exp', 'jti']})
            if (claims['sub'] != settings.gateway_subject or type(claims['iat']) is not int
                    or type(claims['exp']) is not int or not 0 < claims['exp'] - claims['iat'] <= 60
                    or not isinstance(claims['jti'], str) or not 16 <= len(claims['jti']) <= 200):
                raise ValueError()
            if settings.profile == 'production' and (claims.get('method') != request.method or claims.get('path') != request.path):
                raise ValueError()
            service.control.gateway_assertions.insert_one({'_id': token_digest(claims['jti']),
                'expires_at': __import__('datetime').datetime.fromtimestamp(claims['exp'], __import__('datetime').timezone.utc)})
        except Exception:
            service.limited('gateway-failure', request.remote_addr, 10)
            service.audit('unverified-gateway', 'security.gateway-rejected', request.path)
            raise DeveloperProblem('A valid private gateway assertion is required.', 403) from None
        origin = request.headers.get('Origin')
        if origin and origin != settings.origin or request.method not in ('GET', 'HEAD') and origin != settings.origin:
            service.audit('gateway', 'security.origin-rejected', request.path)
            raise DeveloperProblem('Untrusted developer origin.', 403)
        service.limited('request', request.remote_addr, 600)
        if request.method not in ('GET', 'HEAD'):
            raw = request.cookies.get(COOKIE, '')
            service.session(raw)
            if not hmac.compare_digest(request.headers.get('X-CSRF-Token', ''), service.csrf(raw)):
                service.audit('gateway', 'security.csrf-rejected', request.path)
                raise DeveloperProblem('Invalid CSRF protection.', 403)

    @app.after_request
    def secure(response):
        response.headers.update({'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"})
        if settings.profile == 'production':
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        if response.status_code >= 500:
            reporter.report('developer_api', 'http.5xx')
        elif response.status_code == 404 and request.url_rule is None and request.path.startswith('/developer-api/'):
            reporter.report('developer_api', 'http.404')
        return response

    @app.errorhandler(DeveloperProblem)
    @app.errorhandler(AccountProblem)
    def refused(exc):
        return jsonify(error=str(exc)), exc.status

    @app.errorhandler(Exception)
    def failed(exc):
        if isinstance(exc, HTTPException):
            return jsonify(error='Administrative endpoint unavailable.'), exc.code
        # Never expose database exceptions, credentials, request bodies or capabilities.
        app.logger.error('Developer operation failed (%s)', type(exc).__name__)
        return jsonify(error='The administrative operation could not be completed safely.'), 500

    @app.get('/developer-api/auth/context')
    def context():
        raw = request.cookies.get(COOKIE, '')
        authenticated = False
        try:
            record = service.session(raw)
            if record.get('authenticated'):
                service.session(raw, authenticated=True)
                authenticated = True
        except DeveloperProblem:
            raw = service.new_session()
        result = {'authenticated': authenticated, 'csrf_token': service.csrf(raw), 'environment': settings.environment,
                  'profile': settings.profile}
        if authenticated:
            principal = service.principal()
            result.update(subject=principal['subject'], name=principal.get('name', ''), username=principal.get('username', ''),
                          authentication_method=principal.get('authentication_method', 'webauthn'))
        return set_cookie(jsonify(result), raw)

    @app.post('/developer-api/auth/options')
    def options():
        service.limited('passkey', request.remote_addr)
        data = body()
        return jsonify(service.challenge(request.cookies.get(COOKIE), data.get('purpose', 'login'),
                                         data.get('capability'), data.get('label', 'Security key')))

    @app.post('/developer-api/auth/verify')
    def verify():
        service.limited('passkey', request.remote_addr)
        data = body()
        result, raw = service.finish(request.cookies.get(COOKIE), data.get('challenge_id'), data.get('credential'), data.get('capability'))
        response = jsonify(result)
        return set_cookie(response, raw) if raw else response

    @app.post('/developer-api/auth/setup/begin')
    def password_setup_begin():
        service.limited('developer-setup', request.remote_addr, 10)
        return jsonify(service.password_auth.setup_begin(request.cookies.get(COOKIE), body().get('capability')))

    @app.post('/developer-api/auth/setup/complete')
    def password_setup_complete():
        service.limited('developer-setup', request.remote_addr, 10)
        data = body()
        return jsonify(service.password_auth.setup_complete(request.cookies.get(COOKIE), data.get('capability'), data.get('password'), data.get('code')))

    @app.post('/developer-api/auth/password')
    def password_begin():
        data = body()
        service.limited('developer-password-ip', request.remote_addr, 10)
        identifier = data.get('identifier', '')
        identity = identifier.strip().lower() if isinstance(identifier, str) and len(identifier) <= 254 else ''
        service.limited('developer-password-identity', identity, 5)
        return jsonify(service.password_auth.begin(request.cookies.get(COOKIE), identity, data.get('password'), data.get('purpose', 'login')))

    @app.post('/developer-api/auth/mfa')
    def password_complete():
        service.limited('developer-mfa', request.remote_addr, 10)
        raw = service.password_auth.complete(request.cookies.get(COOKIE), body().get('code'))
        return set_cookie(jsonify(authenticated=True, csrf_token=service.csrf(raw)), raw)

    @app.post('/developer-api/auth/forgot-password')
    def developer_forgot_password():
        data = body()
        service.limited('developer-recovery-ip', request.remote_addr, 5)
        return jsonify(service.password_auth.queue_reset(data.get('identifier'))), 202

    @app.post('/developer-api/auth/reset-password')
    def developer_reset_password():
        service.limited('developer-reset', request.remote_addr, 5)
        data = body()
        return jsonify(service.password_auth.reset_password(data.get('token'), data.get('password')))

    @app.post('/developer-api/security/<action>')
    @protected(fresh=True)
    def password_security_change(action):
        service.limited('developer-security-change', request.remote_addr, 10)
        return jsonify(service.password_auth.security_change(request.cookies.get(COOKIE), action, body()))

    @app.get('/developer-api/profile')
    @protected()
    def developer_profile():
        p = g.developer
        return jsonify(name=p.get('name', ''), username=p.get('username', ''),
            recovery_email=p.get('recovery_email', ''), email_verified=bool(p.get('email_verified')),
            authentication_method=p.get('authentication_method', 'webauthn'))

    @app.get('/developer-api/monitoring')
    @protected()
    def monitoring():
        return jsonify(service.monitor.snapshot())

    @app.post('/developer-api/technical-events')
    @protected()
    def portal_technical_signal():
        data=body()
        if set(data) != {'code'} or data.get('code') not in ('ui.error','api.unavailable'):
            raise DeveloperProblem('Unsupported technical signal.')
        service.limited('portal-technical-signal',request.remote_addr,5)
        reporter.report('portal',data['code'])
        return jsonify(accepted=True),202

    @app.post('/developer-api/monitoring/check')
    @protected(fresh=True)
    def monitoring_check():
        service.limited('monitor-check', g.developer['subject'], 2)
        service.monitor.check_once()
        return jsonify(service.monitor.snapshot())

    @app.post('/developer-api/auth/logout')
    @protected()
    def logout():
        def write(s):
            service.lock(s)
            service.control.developer_sessions.update_one({'_id': g.developer_session['_id']}, {'$set': {'revoked': True}}, session=s)
            append_audit(service.control, g.developer['subject'], 'developer.logout', 'sole_operator', {}, s)
        service.transaction(write)
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite='Strict', path='/')
        return response

    @app.get('/developer-api/status')
    @protected()
    def status():
        connected = bool(client.admin.command('ping')['ok'])
        backend = 'not-configured'
        if settings.backend_origin:
            from urllib.parse import urlsplit
            target = urlsplit(settings.backend_origin)
            allowed = target.scheme == 'https' or settings.profile == 'local' and target.scheme == 'http' and target.hostname in ('localhost', '127.0.0.1')
            if allowed and not target.username and not target.password and target.path in ('', '/'):
                class NoRedirect(HTTPRedirectHandler):
                    def redirect_request(self, *args):
                        return None
                try:
                    with build_opener(NoRedirect).open(Request(settings.backend_origin.rstrip('/') + '/api/health'), timeout=2) as response:
                        backend = 'available' if response.status == 200 else 'unavailable'
                except Exception:
                    backend = 'unavailable'
        return jsonify(database_connected=connected, backend=backend, developer_service='available',
            release=settings.release, environment=settings.environment,
            pending_requests=service.control.account_requests.count_documents({'status': {'$in': ['pending_verification', 'verified']}}),
            warnings=['Local signed gateway and virtual keys do not validate a production deployment.'] if settings.profile == 'local' else [])

    @app.route('/developer-api/requests', methods=['GET', 'POST'])
    @protected(fresh=False)
    def requests():
        if request.method == 'GET':
            rows = list(service.control.account_requests.find({'environment': settings.environment}).sort('created_at', -1).limit(200))
            for row in rows:
                history = service.company.account_provisioning.find_one({'_id': row['_id'], 'environment': settings.environment})
                if history:
                    row['status'] = 'activated' if history['status'] == 'activated' else row['status']
                    row['invitation_status'] = history.get('invitation_status')
                    row['delivery_status'] = history.get('delivery_status')
                    row['activated_at'] = history.get('activated_at')
                elif row['status'] == 'invited':
                    # Legacy activation already has permanent audit evidence.
                    event = service.company.admin_audit.find_one({'target': row['email'],
                        'action': {'$in': ['account.activated', 'account.password-recovered']},
                        'details.invitation_id': row.get('invitation_id')})
                    if event:
                        row['status'], row['activated_at'] = 'activated', event['at']
            return jsonify(rows)
        service.session(request.cookies.get(COOKIE), authenticated=True, fresh=True)
        return jsonify(service.create_request(g.developer['subject'], body())), 201

    @app.post('/developer-api/requests/<request_id>/<action>')
    @protected(fresh=True)
    def request_action(request_id, action):
        if action == 'provision':
            service.limited('provision', g.developer['subject'], 10)
            return jsonify(service.provision(g.developer['subject'], request_id))
        return jsonify(service.decide_request(g.developer['subject'], request_id, action, body()))

    @app.get('/developer-api/access')
    @protected()
    def access():
        return jsonify([public_user(u) for u in service.company.users.find().sort('email', 1).limit(200)])

    @app.route('/developer-api/accounts', methods=['GET', 'POST'])
    @protected()
    def account_management():
        if request.method == 'GET':
            from modules.developer_admin.directory import account_directory
            return jsonify(account_directory(service, request.args))
        service.session(request.cookies.get(COOKIE), authenticated=True, fresh=True)
        return jsonify(service.employee_accounts.create_employee(g.developer['subject'], body())), 201

    @app.patch('/developer-api/accounts/<path:email>')
    @protected(fresh=True)
    def edit_employee(email):
        return jsonify(service.employee_accounts.edit(g.developer['subject'], email.strip().lower(), body()))

    @app.post('/developer-api/accounts/<path:email>/recovery')
    @protected(fresh=True)
    def recover_employee(email):
        return jsonify(service.employee_accounts.request_recovery(g.developer['subject'], email.strip().lower()))

    @app.get('/developer-api/invitations')
    @protected()
    def invitations():
        rows = list(service.company.account_invitations.find({'environment': settings.environment}, {'_id': 0, 'token_digest': 0, 'user_id': 0}).sort('expires_at', -1).limit(200))
        for row in rows:
            row['expires_at'] = row['expires_at'].replace(tzinfo=__import__('datetime').timezone.utc).isoformat()
            history = service.company.account_provisioning.find_one({'invitation_id': row['id'], 'environment': settings.environment, 'status': 'pending'})
            row['reissuable'] = bool(history) or (not row['used'] and not row['revoked'])
        existing = {row['id'] for row in rows}
        for history in service.company.account_provisioning.find({'environment': settings.environment, 'status': 'pending'}).limit(200):
            if history['invitation_id'] not in existing:
                rows.append({'id': history['invitation_id'], 'email': history['email'], 'purpose': history['purpose'],
                    'expires_at': history['expires_at'], 'used': False, 'revoked': history.get('invitation_status') == 'revoked', 'reissuable': True})
        return jsonify(rows)

    @app.post('/developer-api/invitations/<invitation_id>/<action>')
    @protected(fresh=True)
    def invitation_action(invitation_id, action):
        service.limited('invitation-change', g.developer['subject'], 10)
        return jsonify(service.invitation_action(g.developer['subject'], invitation_id, action))

    @app.get('/developer-api/activity')
    @protected()
    def activity():
        from modules.developer_admin.directory import activity_directory
        return jsonify(activity_directory(service, request.args))

    @app.route('/developer-api/maintenance', methods=['GET', 'POST'])
    @protected()
    def maintenance():
        if request.method == 'GET':
            return jsonify(release=settings.release, environment=settings.environment,
                           notices=list(service.control.maintenance_notices.find({}, {'_id': 0}).sort('at', -1).limit(100)),
                           diagnostics=service.monitor.snapshot())
        service.session(request.cookies.get(COOKIE), authenticated=True, fresh=True)
        data = body()
        if not isinstance(data.get('message'), str) or not 1 <= len(data['message'].strip()) <= 500 or not data.get('approval_reference'):
            raise DeveloperProblem('A bounded notice and approval reference are required.')
        def write(s):
            service.lock(s)
            notice = {'message': data['message'].strip(), 'approval_reference': str(data['approval_reference'])[:200],
                      'at': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
            for key in ('planned_at','ends_at'):
                if data.get(key):
                    try:
                        notice[key] = __import__('datetime').datetime.fromisoformat(data[key]).isoformat()
                    except (ValueError,TypeError):
                        raise DeveloperProblem('Use valid maintenance dates.') from None
            if notice.get('ends_at') and (not notice.get('planned_at') or notice['ends_at'] <= notice['planned_at']):
                raise DeveloperProblem('Maintenance end must follow the planned start.')
            service.control.maintenance_notices.insert_one(notice, session=s)
            append_audit(service.control, g.developer['subject'], 'maintenance.notice', 'notice',
                         {'approval_reference': notice['approval_reference']}, s)
        service.transaction(write)
        return jsonify(ok=True)

    @app.get('/developer-api/security')
    @protected()
    def security():
        p = g.developer
        return jsonify(subject=p['subject'], temporary_until=p.get('temporary_until', 0),
            authentication_method=p.get('authentication_method', 'webauthn'),
            totp_enabled=bool(p.get('totp_encrypted')), recovery_codes_remaining=len(p.get('recovery_hashes', [])),
            credentials=list(service.control.developer_credentials.find({'generation': p['generation'], 'revoked': False},
                {'_id': 0, 'public_key': 0, 'generation': 0})),
            sessions=[{'id': s['_id'], 'created_at': s['created_at'], 'expires_epoch': s['expires_epoch'],
                       'current': s['_id'] == g.developer_session['_id']}
                      for s in service.control.developer_sessions.find({'authenticated': True, 'revoked': False,
                                                                       'generation': p['generation']}).limit(50)])

    @app.post('/developer-api/security/revoke-session')
    @protected(fresh=True)
    def revoke_session():
        session_id = body().get('session_id')
        if not isinstance(session_id, str):
            raise DeveloperProblem('Session identity required.')
        def write(s):
            service.lock(s)
            service.control.developer_sessions.update_one({'_id': session_id, 'generation': g.developer['generation']},
                                                          {'$set': {'revoked': True}}, session=s)
            append_audit(service.control, g.developer['subject'], 'developer.session-revoked', session_id[:12], {}, s)
        service.transaction(write)
        return jsonify(ok=True)

    @app.post('/developer-api/security/revoke-key')
    @protected(fresh=True)
    def revoke_key():
        credential_id = body().get('credential_id')
        if not isinstance(credential_id, str):
            raise DeveloperProblem('Credential identity required.')
        def write(s):
            service.lock(s)
            generation = g.developer['generation']
            keys = service.control.developer_credentials.count_documents({'generation': generation, 'revoked': False}, session=s)
            key = service.control.developer_credentials.find_one({'credential_id': credential_id, 'generation': generation, 'revoked': False}, session=s)
            if not key or (keys <= 2 and not g.developer.get('totp_encrypted')):
                raise DeveloperProblem('Enroll a replacement first; at least two active credentials must remain.', 409)
            service.control.developer_credentials.update_one({'_id': key['_id']}, {'$set': {'revoked': True}}, session=s)
            service.control.developer_sessions.update_many({}, {'$set': {'revoked': True}}, session=s)
            append_audit(service.control, g.developer['subject'], 'developer.key-revoked', credential_id[:12], {}, s)
        service.transaction(write)
        return jsonify(ok=True, reauthenticate=True)

    return app


if __name__ == '__main__':
    create_developer_app().run(host='127.0.0.1', port=int(__import__('os').environ.get('DEVELOPER_PORT', '5020')), debug=False)
