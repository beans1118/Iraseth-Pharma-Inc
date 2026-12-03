"""Read-only production preflight; runtime identities may never manage roles/DDL.

An independently authorized operator must prepare collections and indexes using
separate migration credentials. Nothing here creates users, roles or indexes.
"""

CONTROL = {
    'admin_audit': {'find', 'insert'},
    'account_state': {'find', 'insert', 'update'},
    'developer_credentials': {'find', 'insert', 'update'},
    'developer_sessions': {'find', 'insert', 'update'},
    'developer_challenges': {'find', 'insert', 'update'},
    'developer_rate_limits': {'find', 'insert', 'update'},
    'account_requests': {'find', 'insert', 'update'},
    'developer_principals': {'find', 'insert', 'update'},
    'developer_capabilities': {'find', 'insert', 'update'},
    'used_authorizations': {'find', 'insert'},
    'maintenance_notices': {'find', 'insert'},
    'gateway_assertions': {'insert'},
    'developer_password_resets': {'find', 'insert', 'update'},
    'developer_mail_jobs': {'find', 'insert', 'update'},
    'technical_events': {'find', 'insert'},
    'monitoring_state': {'find', 'insert', 'update'},
    'monitoring_checks': {'find', 'insert'},
    'technical_incidents': {'find', 'insert', 'update'},
}
COMPANY = {
    'admin_audit': {'find', 'insert'},
    'account_state': {'find', 'insert', 'update'},
    'users': {'find', 'insert', 'update'},
    'sessions': {'find', 'update'},
    'account_invitations': {'find', 'insert', 'update'},
    'account_provisioning': {'find', 'insert', 'update'},
    'technical_events': {'find'},
}


def validate_privileges(auth, settings):
    """Validate expanded effective grants, including inherited/wildcard grants."""
    if len(auth.get('authenticatedUsers', [])) != 1:
        raise ValueError('One dedicated authenticated developer database identity is required')
    policy = {settings.control_db: CONTROL, settings.company_db: COMPANY}
    granted = {}
    for privilege in auth.get('authenticatedUserPrivileges', []):
        resource, actions = privilege.get('resource', {}), set(privilege.get('actions', []))
        if not actions:
            continue
        db, collection = resource.get('db'), resource.get('collection')
        if set(resource) != {'db', 'collection'} or db not in policy:
            raise ValueError('Developer database identity has privileges outside the approved databases')
        if collection == '' and actions <= {'listCollections'}:
            continue
        permitted = policy[db].get(collection)
        if permitted is None or not actions <= permitted | {'listIndexes'}:
            raise ValueError('Developer database identity exceeds collection-level least privilege')
        granted.setdefault((db, collection), set()).update(actions)
    for db, collections in policy.items():
        for collection, required in collections.items():
            if not required | {'listIndexes'} <= granted.get((db, collection), set()):
                raise ValueError('Developer database identity is missing required scoped privileges')


def validate_database_access(client, settings):
    if settings.profile == 'production':
        validate_privileges(client.admin.command('connectionStatus', showPrivileges=True)['authInfo'], settings)


def verify_indexes(service):
    """Fail closed on missing schema; all checks are reads."""
    expected = {
        (service.company.name, 'users'): [('email', True, None)],
        (service.company.name, 'account_invitations'): [('id', True, None), ('token_digest', True, None), ('expires_at', False, 0)],
        (service.company.name, 'account_provisioning'): [('invitation_id', True, None)],
        (service.control.name, 'developer_credentials'): [('credential_id', True, None)],
        (service.control.name, 'developer_sessions'): [('expires_at', False, 0)],
        (service.control.name, 'developer_challenges'): [('expires_at', False, 0)],
        (service.control.name, 'developer_rate_limits'): [('expires_at', False, 0)],
        (service.control.name, 'gateway_assertions'): [('expires_at', False, 0)],
        (service.control.name, 'account_requests'): [('idempotency_key', True, None)],
        (service.control.name, 'developer_password_resets'): [('expires_at', False, 0)],
        (service.control.name, 'developer_mail_jobs'): [('expires_at', False, 0)],
        (service.control.name, 'monitoring_checks'): [('expires_at', False, 0)],
        (service.control.name, 'technical_incidents'): [('expires_at', False, 0)],
    }
    username_indexes = list(service.control.developer_principals.list_indexes())
    if not any(list(index['key'].items()) == [('username',1)] and index.get('unique')
            and index.get('partialFilterExpression') == {'username':{'$type':'string'}}
            and not index.get('sparse') for index in username_indexes):
        raise ValueError('The unique developer username security index must be prepared explicitly')
    for db in (service.control, service.company):
        expected[(db.name, 'admin_audit')] = [('sequence', True, None)]
        expected[(db.name, 'technical_events')] = [('expires_at', False, 0)]
    for db, policy in ((service.control, CONTROL), (service.company, COMPANY)):
        for name in policy:
            indexes = list(db[name].list_indexes())
            if not indexes:
                raise ValueError('Production collections must be prepared by an authorized migration operator')
            for field, unique, ttl in expected.get((db.name, name), []):
                if not any(list(index['key'].items()) == [(field, 1)]
                    and bool(index.get('unique')) == unique and index.get('expireAfterSeconds') == ttl
                    and not index.get('partialFilterExpression') and not index.get('sparse')
                    and index.get('collation', {}).get('locale', 'simple') == 'simple' for index in indexes):
                    raise ValueError('Required production security index is missing or incompatible')
            if name in ('account_provisioning', 'admin_audit', 'account_requests') and any('expireAfterSeconds' in index for index in indexes):
                raise ValueError('Durable administrative history must not have TTL indexes')
