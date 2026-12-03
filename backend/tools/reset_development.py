"""Controlled iraseth_dev retirement. Default: read-only preflight; no dotenv/Flask.

Apply requires separate owner authorization AND database-enforced exclusive write
access. Never configures authentication, changes roles, drops collections, or
falls back to another target. An unauthenticated server is deliberately blocked.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import argparse
import getpass
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

from bson import BSON, decode_file_iter
from bson.json_util import dumps
from pymongo import MongoClient
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

ROOT = Path(__file__).resolve().parents[2]
BACKUP = Path(r'C:\Users\JEdgie\Documents\Iraseth-Pharma-Backups\iraseth_dev-precleanup-20261129-205457')
MANIFEST_HASH = '6d82b0c7b4c70b67aee3f89aab9c34aba68671b21dfb616dceeaee69d4420fc4'
LEDGER_HASH = 'eb137c0d4e30bc6072f572cf7c6b14ad2b9ce8872722de595f284a2fa07e3776'
PHRASE = 'RETIRE ONLY THE VERIFIED 297 RECORDS IN LOCAL IRASETH_DEV'
COUNTS = {'backups': 0, 'brochure_imports': 0, 'catalog_events': 130,
          'communication_requests': 0, 'counters': 1, 'inventory_adjustments': 0,
          'inventory_batches': 4, 'inventory_logs': 0, 'inventory_operations': 7,
          'invoice_events': 0, 'invoices': 0, 'orders': 2, 'products': 128,
          'quotation_events': 7, 'quotations': 2, 'rate_limits': 0, 'sessions': 8,
          'stock_movements': 5, 'stock_reservations': 1, 'support_challenges': 0,
          'support_messages': 0, 'support_rate_limits': 0, 'support_sessions': 0,
          'support_threads': 0, 'system_metadata': 1, 'tracking_challenges': 0, 'users': 1}
READ_ACTIONS = {'find', 'listCollections', 'listIndexes', 'collStats', 'dbStats'}
INSPECT_ACTIONS = {'getCmdLineOpts', 'replSetGetConfig', 'inprog', 'viewUser'}
OWN_ACTIONS = READ_ACTIONS | INSPECT_ACTIONS | {'insert', 'remove'}
USER_ADMIN_ACTIONS = {'createUser', 'dropUser', 'grantRole', 'revokeRole', 'createRole',
                      'updateRole', 'dropRole', 'changePassword', 'changeOwnPassword',
                      'changeCustomData', 'changeOwnCustomData', 'setAuthenticationRestriction',
                      'invalidateUserCache', 'restore', 'applyOps', 'anyAction'}
APP_NAME = 'iraseth-controlled-reset'


class Refused(RuntimeError):
    """No apply permitted, or maintenance must remain closed after an error."""


def require(condition, message):
    if not condition:
        raise Refused(message)


def digest(value):
    return hashlib.sha256(dumps(value, sort_keys=True).encode()).hexdigest()


def collection_state(db, session=None, indexes=None):
    names = sorted(db.list_collection_names()) if indexes is None else sorted(indexes)
    result = {}
    for name in names:
        docs = list(db[name].find(session=session).sort('_id', 1))
        ix = sorted(list(db[name].list_indexes()), key=lambda x: x['name']) if indexes is None else indexes[name]
        result[name] = {'count': len(docs), 'sha256': digest({'documents': docs, 'indexes': ix})}
    return result


def schema(db):
    return {row['name']: {'collection': row,
                         'indexes': sorted(list(db[row['name']].list_indexes()), key=lambda x: x['name'])}
            for row in db.list_collections()}


@dataclass(frozen=True)
class Profile:
    database: str
    port: int
    storage_path: str
    replica_id: str
    expected: dict
    definitions: dict
    handover_database: str
    handover: dict
    backup_hash: str
    ledger_hash: str
    version: str = '9.0.4'
    fixture: bool = False


def validate_profile(p):
    if p.fixture:
        require(p.port == 27028 and p.database.startswith('iraseth_reset_executor_test_')
                and p.handover_database == 'iraseth_reset_executor_handover', 'Unsafe fixture target')
        require(Path(p.storage_path).resolve().is_relative_to(ROOT / 'test-results' / 'development-reset-executor'),
                'Fixture storage must be task-owned')
    else:
        require(p.database == 'iraseth_dev' and p.port == 27017 and p.handover_database == 'iraseth',
                'Only the fixed local development target is allowed')
        require(Path(p.storage_path) == Path(r'C:\Program Files\MongoDB\Server\9.0\data'), 'Source storage changed')
        require(p.backup_hash == MANIFEST_HASH and p.ledger_hash == LEDGER_HASH, 'Unreviewed backup')
    require({n: v['count'] for n, v in p.expected.items()} == COUNTS, 'Expected scope must be exactly 27 collections/297 records')
    require(set(p.definitions) == set(COUNTS), 'Missing collection definitions')


def verify_backup(folder=BACKUP, manifest_hash=MANIFEST_HASH, ledger_hash=LEDGER_HASH):
    folder = folder.resolve()
    require(not folder.is_relative_to(ROOT), 'Original backup must remain outside repository')
    def pinned(name, expected):
        content = (folder / name).read_bytes()
        require(hashlib.sha256(content).hexdigest() == expected, 'Backup manifest/ledger changed')
        return json.loads(content)
    manifest = pinned('manifest.json', manifest_hash)
    ledger = pinned('FINAL-INTEGRITY-LEDGER.json', ledger_hash)
    require(manifest['format'] == 'iraseth-raw-bson-snapshot-v1', 'Unsupported backup format')
    require(len(manifest['files']) == 56 and len(ledger['files']) == 62, 'Incomplete backup ledger')
    for listing in (manifest['files'], ledger['files']):
        for name, item in listing.items():
            path = (folder / name).resolve()
            require(path.is_relative_to(folder), 'Backup path escapes protected directory')
            content = path.read_bytes()
            require(len(content) == item['bytes'] and hashlib.sha256(content).hexdigest() == item['sha256'],
                    'Backup payload/report/tool hash mismatch')
    definitions = {}
    for name, item in manifest['collections'].items():
        with (folder / f'collections/{name}.bson').open('rb') as stream:
            docs = list(decode_file_iter(stream))
        meta = BSON((folder / f'collections/{name}.metadata.bson').read_bytes()).decode()
        indexes = sorted(meta['indexes'], key=lambda x: x['name'])
        require(len(docs) == item['count'] and digest({'documents': docs, 'indexes': indexes}) == item['sha256'],
                'Backup BSON/count/index fingerprint mismatch')
        require(meta['collection']['type'] == 'collection' and not meta['collection'].get('options'),
                'Unsupported source collection definition')
        definitions[name] = {'collection': meta['collection'], 'indexes': indexes}
    for name in ('iraseth_dev_restore_verified-restoration-report.json',
                 'recovery-iraseth_dev_recovery_verified-verification.json'):
        report = json.loads((folder / name).read_text())
        require(report['status'] == 'passed' and report['collections'] == 27 and report['products'] == 128,
                'Existing restoration evidence is incomplete')
    return manifest, definitions


def live_profile():
    manifest, definitions = verify_backup()
    ident = manifest['identity']
    require({k: ident[k] for k in ('database', 'host', 'port', 'replica_set', 'server_version')} ==
            dict(database='iraseth_dev', host='127.0.0.1', port=27017, replica_set='rs0', server_version='9.0.4'),
            'Backup target identity mismatch')
    # Historical clean handover baseline is pinned, not re-created from current data.
    baseline = json.loads((ROOT / 'test-results/developer-admin-planning/preservation-before.json').read_text())
    handover = baseline['databases']['iraseth']
    require(digest(handover) == HANDOVER_HASH, 'Historical handover baseline changed')
    return Profile('iraseth_dev', 27017, r'C:\Program Files\MongoDB\Server\9.0\data',
                   ident['replica_set_id'], manifest['collections'], definitions,
                   'iraseth', handover, MANIFEST_HASH, LEDGER_HASH)


def identity(client, p):
    validate_profile(p)
    hello = client.admin.command('hello')
    require(client.address == ('127.0.0.1', p.port), 'Wrong actual server')
    require(hello.get('setName') == 'rs0' and hello.get('hosts') == [f'127.0.0.1:{p.port}']
            and hello.get('isWritablePrimary'), 'Replica-set topology changed')
    require(client.server_info()['version'] == p.version, 'MongoDB version changed')
    config = client.admin.command('replSetGetConfig')['config']
    require(str(config['settings']['replicaSetId']) == p.replica_id, 'Replica-set identity changed')
    require(len(config['members']) == 1 and config['members'][0]['host'] == f'127.0.0.1:{p.port}',
            'Replica-set membership changed')
    parsed = client.admin.command('getCmdLineOpts')['parsed']
    require(parsed['net'].get('port', 27017) == p.port and parsed['net'].get('bindIp') == '127.0.0.1',
            'Server must bind only to the expected loopback endpoint')
    require(Path(parsed['storage']['dbPath']).resolve() == Path(p.storage_path).resolve(), 'Server storage identity changed')
    require(not parsed.get('security', {}).get('transitionToAuth'), 'Transition-to-auth is not enforced isolation')
    return parsed.get('security', {}).get('authorization') == 'enabled'


def touches(resource, database):
    return resource.get('anyResource') is True or ('db' in resource and resource['db'] in ('', database))


def isolation(client, p, auth_enabled):
    require(auth_enabled, 'WRITER ISOLATION BLOCKED: MongoDB authorization is disabled; no apply is possible')
    auth = client.admin.command('connectionStatus')['authInfo']['authenticatedUsers']
    require(len(auth) == 1, 'A dedicated authenticated executor principal is required')
    principal = (auth[0]['db'], auth[0]['user'])
    identities = client.admin.command('usersInfo', {'forAllDBs': True}, showCustomData=False)['users']
    selectors = [{'db': u['db'], 'user': u['user']} for u in identities]
    require(bool(selectors), 'Cannot enumerate all database principals')
    users = client.admin.command('usersInfo', selectors, showPrivileges=True,
                                 showCredentials=False, showCustomData=False)['users']
    require({(u['db'], u['user']) for u in users} == {(u['db'], u['user']) for u in identities},
            'Principal enumeration changed during inspection')
    require(any((u['db'], u['user']) == principal for u in users), 'Executor principal not found')
    own_writes = set()
    for user in users:
        own = (user['db'], user['user']) == principal
        for privilege in user.get('inheritedPrivileges', []):
            actions = set(privilege['actions'])
            resource = privilege['resource']
            require(not actions & USER_ADMIN_ACTIONS, 'User/role administration or escalation authority remains enabled')
            if own:
                require(actions <= OWN_ACTIONS, 'Executor principal has excessive privileges')
                if actions & {'insert', 'remove'}:
                    require(resource == {'db': p.database, 'collection': ''}, 'Executor writes must be confined to development DB')
                    own_writes |= actions & {'insert', 'remove'}
            elif touches(resource, p.database):
                require(actions <= READ_ACTIONS | INSPECT_ACTIONS, 'Another principal can mutate the development database')
            if not own and resource.get('cluster'):
                require(actions <= INSPECT_ACTIONS, 'Another principal retains cluster control authority')
    require(own_writes == {'insert', 'remove'}, 'Executor is missing scoped retirement/initialization privileges')
    operations = client.admin.command('currentOp', **{'$all': True, 'idleSessions': True}).get('inprog', [])
    for op in operations:
        if op.get('appName') == APP_NAME:
            continue
        ns = op.get('ns', '')
        command = op.get('command', {})
        require(not op.get('transaction') and not (op.get('active') and
                (ns.startswith(p.database + '.') or command.get('$db') == p.database)),
                'Other in-flight development operation or transaction remains; drain before reset')
    # Stable, secret-free privilege snapshot; rechecked before delete and commit.
    return digest(sorted([{'db': u['db'], 'user': u['user'], 'privileges': u.get('inheritedPrivileges', [])}
                          for u in users], key=lambda x: (x['db'], x['user'])))


def preflight(client, p):
    auth_enabled = identity(client, p)
    db = client[p.database]
    require(collection_state(db) == p.expected, 'Source document/index baseline changed')
    require(digest(schema(db)) == digest(p.definitions), 'Source UUID/options/index definitions changed')
    require(collection_state(client[p.handover_database]) == p.handover, 'Handover database fingerprint changed')
    require(sum(x.get('on_hand', 0) for x in db.inventory_batches.find()) == 2109, 'Stock baseline changed')
    blockers = []
    acl_hash = None
    try:
        acl_hash = isolation(client, p, auth_enabled)
    except Refused as exc:
        blockers.append(str(exc))
    return {'baseline_verified': True, 'collections': 27, 'records': 297, 'products': 128,
            'stock_units': 2109, 'backup_manifest_sha256': p.backup_hash,
            'backup_ledger_sha256': p.ledger_hash, 'source_identity_sha256': digest({
                'database': p.database, 'port': p.port, 'storage': p.storage_path, 'replica': p.replica_id}),
            'source_schema_sha256': digest(p.definitions), 'handover_sha256': digest(p.handover),
            'executor_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'isolation_privileges_sha256': acl_hash, 'apply_ready': not blockers, 'blockers': blockers}


def review_template(report, p):
    return {'approved': False, 'owner': '', 'approval_reference': '', 'approved_at_utc': '',
            'expires_at_utc': '', 'operation_id': uuid4().hex, 'confirmation': '',
            'database': p.database, 'port': p.port, 'review': report}


def authorize(ticket, report, p, confirmation):
    require(report['apply_ready'], 'Writer isolation is not established')
    require(ticket.get('approved') is True and ticket.get('confirmation') == PHRASE and confirmation == PHRASE,
            'Separate explicit owner authorization and exact confirmation required')
    require(bool(ticket.get('owner', '').strip()) and bool(ticket.get('approval_reference', '').strip()),
            'Owner and explicit approval reference required')
    require(ticket.get('database') == p.database and ticket.get('port') == p.port and ticket.get('review') == report,
            'Authorization does not match this exact reviewed executor/baseline/isolation')
    require(isinstance(ticket.get('operation_id'), str) and len(ticket['operation_id']) == 32
            and all(x in '0123456789abcdef' for x in ticket['operation_id']), 'Invalid operation identity')
    try:
        approved = datetime.fromisoformat(ticket['approved_at_utc'])
        expires = datetime.fromisoformat(ticket['expires_at_utc'])
        now = datetime.now(timezone.utc)
        require(approved.tzinfo is not None and expires.tzinfo is not None and
                approved <= now < expires <= approved + timedelta(hours=1), 'Authorization expired/not yet valid')
    except (KeyError, ValueError, TypeError):
        raise Refused('Authorization requires valid timezone-aware timestamps') from None


def execute(client, p, ticket, confirmation, *, before_commit=None):
    """Same implementation used by strict disposable integration tests and live CLI."""
    if not p.fixture:
        require(p == live_profile(), 'Protected backup/profile changed before apply')
    report = preflight(client, p)
    authorize(ticket, report, p, confirmation)
    db = client[p.database]
    handover_schema = digest(schema(client[p.handover_database]))
    indexes = {n: item['indexes'] for n, item in p.definitions.items()}
    marker = {'_id': 'batch_mode_ready', 'approved': True,
              'approved_at': datetime.now(timezone.utc).isoformat(),
              'scope': 'explicit complete disposable development retirement; manual product entry',
              'reset_operation_id': ticket['operation_id']}
    require(isolation(client, p, identity(client, p)) == report['isolation_privileges_sha256'], 'Isolation changed')
    with client.start_session() as session:
        # No with_transaction retry: a failure never silently re-runs retirement.
        with session.start_transaction(read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority')):
            require(collection_state(db, session, indexes) == p.expected, 'Transaction baseline changed')
            for name, expected in sorted(COUNTS.items()):
                require(db[name].delete_many({}, session=session).deleted_count == expected,
                        'Unexpected retirement count; transaction aborted')
            for name in COUNTS:
                require(db[name].find_one({}, session=session) is None, 'Nonempty collection before initialization')
            db.system_metadata.insert_one(marker, session=session)
            if before_commit is not None:
                require(p.fixture, 'Test hooks are forbidden on the original database')
                before_commit(db, session)
            require(isolation(client, p, identity(client, p)) == report['isolation_privileges_sha256'], 'Isolation changed before commit')
            require(digest(schema(db)) == digest(p.definitions), 'Source schema changed before commit')
            require(collection_state(client[p.handover_database]) == p.handover and
                    digest(schema(client[p.handover_database])) == handover_schema, 'Handover changed before commit')
    # Any exception/ambiguous commit propagates: keep isolation and reconcile; no automatic restore/retry.
    require(identity(client, p), 'Authorization enforcement changed after commit')
    require(isolation(client, p, True) == report['isolation_privileges_sha256'], 'Isolation changed after commit')
    require(digest(schema(db)) == digest(p.definitions), 'Schema changed after commit')
    for name in COUNTS:
        require(db[name].count_documents({}) == (1 if name == 'system_metadata' else 0), 'Post-reset records unexpected')
    require(db.system_metadata.find_one({'_id': 'batch_mode_ready'}) == marker, 'Unexpected initialization marker')
    require(collection_state(client[p.handover_database]) == p.handover and
            digest(schema(client[p.handover_database])) == handover_schema, 'Handover changed after commit')
    return {'status': 'reset-verified', 'operation_id': ticket['operation_id'], 'deleted': COUNTS,
            'remaining_records': 1, 'products': 0, 'stock': 0, 'business_records': 0,
            'users': 0, 'sessions': 0, 'schema_preserved': True, 'handover_unchanged': True,
            'isolation': 'retained; no automatic privilege restoration'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--authorization-file', type=Path)
    parser.add_argument('--confirm-database')
    parser.add_argument('--username', help='Dedicated MongoDB executor principal; password prompted privately')
    parser.add_argument('--review-output', type=Path, help='Create a new secret-free pending review JSON; never overwrites')
    args = parser.parse_args()
    try:
        if args.apply:
            require(args.confirm_database == 'iraseth_dev' and args.authorization_file is not None,
                    '--apply requires exact database confirmation and owner authorization file')
            require(not args.authorization_file.resolve().is_relative_to(ROOT), 'Authorization must be outside repository')
        p = live_profile()
        credentials = {}
        if args.username:
            credentials = dict(username=args.username, password=getpass.getpass('MongoDB executor password: '), authSource='admin')
        with MongoClient('mongodb://127.0.0.1:27017/?replicaSet=rs0', directConnection=True,
                         appname=APP_NAME, serverSelectionTimeoutMS=5000, retryWrites=False, **credentials) as client:
            report = preflight(client, p)
            if args.review_output:
                with args.review_output.open('x', encoding='utf-8') as stream:
                    json.dump(review_template(report, p), stream, indent=2)
            if not args.apply:
                print(json.dumps({'mode': 'dry-run', 'database_writes': 0, **report}, indent=2))
                return 0 if report['apply_ready'] else 3
            ticket = json.loads(args.authorization_file.read_text(encoding='utf-8-sig'))
            confirmation = getpass.getpass('Type the exact owner-approved retirement phrase (hidden): ')
            # Reserve a local receipt before any database write; ambiguous/failing attempts stay reserved.
            receipt = args.authorization_file.with_name(args.authorization_file.name + '.' + ticket.get('operation_id', '') + '.receipt.json')
            authorize(ticket, report, p, confirmation)
            with receipt.open('x', encoding='utf-8') as stream:
                json.dump({'status': 'started; reconcile before any retry', 'review': report}, stream, indent=2)
            result = execute(client, p, ticket, confirmation)
            receipt.write_text(json.dumps(result, indent=2), encoding='utf-8')
            print(json.dumps(result, indent=2))
        return 0
    except Refused as exc:
        print('REFUSED: ' + str(exc), file=sys.stderr)
    except Exception as exc:
        print('STOP (' + type(exc).__name__ + '): keep isolation; reconcile transaction outcome before retry. No fallback.', file=sys.stderr)
    return 2


# Filled from the already-verified historical clean handover snapshot, not live data.
HANDOVER_HASH = '6867490129a55591ddb800bab73195c4fa9ed7a97bf8b39aba66dcc20007be82'

if __name__ == '__main__':
    raise SystemExit(main())
