"""Executor integration tests. Only an explicitly identified authenticated 27028 fixture.

No tests/conftest.py, application import, dotenv or original database connection.
"""
from dataclasses import asdict, replace
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from uuid import uuid4

from bson import BSON
from bson.json_util import dumps, loads
from pymongo import MongoClient
from pymongo.errors import OperationFailure
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from tools import reset_development as reset

CASES = ('happy', 'rollback', 'missing', 'expired', 'changed', 'drift', 'extra',
         'uuid', 'index', 'privileges', 'handover', 'identity', 'repeat', 'dryrun')


@pytest.fixture(scope='module')
def fixtures():
    path = Path(os.environ['IRASETH_RESET_TEST_INSTANCE']).resolve()
    require_root = (ROOT / 'test-results/development-reset-executor').resolve()
    assert path.is_relative_to(require_root)
    info = json.loads(path.read_text(encoding='utf-8-sig'))
    assert info['port'] == 27028 and Path(info['path']).resolve().is_relative_to(require_root)
    uri = 'mongodb://127.0.0.1:27028/?replicaSet=rs0'
    context_file = path.with_name('fixture-context.json')
    if context_file.exists():
        context = loads(context_file.read_text())
    else:
        with MongoClient(uri, directConnection=True, username='fixture-root',
                         password=info['admin_password'], authSource='admin', retryWrites=False) as admin:
            assert admin.address == ('127.0.0.1', 27028)
            assert Path(admin.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve() == Path(info['path']).resolve()
            assert admin.admin.command('getCmdLineOpts')['parsed']['security']['authorization'] == 'enabled'
            replica_id = str(admin.admin.command('replSetGetConfig')['config']['settings']['replicaSetId'])
            handover = admin['iraseth_reset_executor_handover']
            handover.system_metadata.insert_one({'_id': 'stable', 'stable': True})
            handover_expected = reset.collection_state(handover)
            handover_password = secrets.token_urlsafe(32)
            admin.admin.command('createUser', 'fixture-handover-writer', pwd=handover_password,
                                roles=[{'role': 'readWrite', 'db': handover.name}])
            context = {'cases': {}, 'handover_password': handover_password, 'revoked_password': ''}
            for case in CASES:
                database = admin['iraseth_reset_executor_test_' + case + '_' + uuid4().hex[:8]]
                original_docs = {}
                for name, count in reset.COUNTS.items():
                    database.create_collection(name)
                    database[name].create_index('id', unique=True)
                    docs = []
                    for i in range(count):
                        doc = {'id': f'{name}-{i}', 'synthetic_fixture': True}
                        if name == 'products':
                            doc['quantity'] = [99, 10, 1000, 1000][i] if i < 4 else 0
                        if name == 'inventory_batches':
                            doc.update(product_id=f'products-{i}', on_hand=[99, 10, 1000, 1000][i], reserved=0)
                        if name == 'system_metadata':
                            doc.update(_id='batch_mode_ready', approved=True)
                        docs.append(doc)
                    if docs:
                        database[name].insert_many(docs)
                    original_docs[name] = list(database[name].find().sort('_id', 1))
                expected = reset.collection_state(database)
                definitions = reset.schema(database)
                role = 'fixture-executor-' + case
                privileges = [
                    {'resource': {'db': database.name, 'collection': ''}, 'actions': ['find', 'listCollections', 'listIndexes', 'insert', 'remove']},
                    {'resource': {'db': handover.name, 'collection': ''}, 'actions': ['find', 'listCollections', 'listIndexes']},
                    {'resource': {'cluster': True}, 'actions': ['getCmdLineOpts', 'replSetGetConfig', 'inprog']},
                    {'resource': {'anyResource': True}, 'actions': ['viewUser']}]
                admin.admin.command('createRole', role, privileges=privileges, roles=[])
                username = 'fixture-reset-' + case
                password = secrets.token_urlsafe(32)
                admin.admin.command('createUser', username, pwd=password, roles=[role])
                profile = reset.Profile(database.name, 27028, info['path'], replica_id, expected,
                                        definitions, handover.name, handover_expected, 'synthetic', 'synthetic', fixture=True)
                if case == 'uuid':
                    database.drop_collection('backups')
                    database.create_collection('backups')
                    database.backups.create_index('id', unique=True)
                if case == 'index':
                    database.products.create_index('extra')
                if case == 'extra':
                    database.create_collection('unexpected')
                if case == 'privileges':
                    admin.admin.command('createUser', 'fixture-unblocked-writer', pwd=secrets.token_urlsafe(32),
                                        roles=[{'role': 'readWrite', 'db': database.name}])
                context['cases'][case] = {'profile': asdict(profile), 'username': username,
                                          'password': password, 'documents': original_docs}
            happy = context['cases']['happy']['profile']['database']
            old_password = secrets.token_urlsafe(32)
            admin.admin.command('createUser', 'fixture-revoked-writer', pwd=old_password,
                                roles=[{'role': 'readWrite', 'db': happy}])
            # Establish a live connection BEFORE revoking its development role.
            old_client = MongoClient(uri, directConnection=True, username='fixture-revoked-writer',
                                     password=old_password, authSource='admin')
            old_client[happy].products.find_one()
            admin.admin.command('revokeRolesFromUser', 'fixture-revoked-writer', roles=[{'role': 'readWrite', 'db': happy}])
            for operation in (lambda: old_client[happy].products.insert_one({'id': 'denied-before-reset'}),
                              lambda: old_client[happy].products.update_one({}, {'$set': {'quantity': -1}}),
                              lambda: old_client[happy].products.delete_one({})):
                with pytest.raises(OperationFailure) as exc:
                    operation()
                assert exc.value.code == 13
            context['preconnected_revocation_verified'] = True
            # Administrative access must not survive isolation. No root bypass is ignored.
            admin.admin.command('revokeRolesFromUser', 'fixture-root', roles=[{'role': 'root', 'db': 'admin'}])
            context['revoked_password'] = old_password
            context_file.write_text(dumps(context))
        context['old_client'] = old_client
    assert context.get('preconnected_revocation_verified') is True
    # The optional role probe uses this same *synthetic* handover DB after tests.
    # Restore only that task-owned fixture for a repeat run, never original iraseth.
    with MongoClient(uri, directConnection=True, username='fixture-handover-writer',
                     password=context['handover_password'], authSource='admin') as fixture_client:
        assert fixture_client.address == ('127.0.0.1', 27028)
        handover = fixture_client['iraseth_reset_executor_handover']
        assert 'system_metadata' in handover.list_collection_names()
        for name in handover.list_collection_names():
            if name != 'system_metadata':
                handover.drop_collection(name)
        handover.system_metadata.delete_many({'_id': {'$ne': 'stable'}})
        handover.system_metadata.replace_one({'_id': 'stable'}, {'_id': 'stable', 'stable': True})
    clients = {}
    for case, item in context['cases'].items():
        client = MongoClient(uri, directConnection=True, username=item['username'], password=item['password'],
                             authSource='admin', appname=reset.APP_NAME, retryWrites=False)
        assert client.address == ('127.0.0.1', 27028)
        profile = reset.Profile(**item['profile'])
        # Repeatability is limited to synthetic fixture documents, never a live profile.
        assert profile.fixture and profile.database.startswith('iraseth_reset_executor_test_')
        for name, docs in item['documents'].items():
            client[profile.database][name].delete_many({})
            if docs:
                client[profile.database][name].insert_many(docs)
        clients[case] = (client, profile)
    old = context.get('old_client') or MongoClient(uri, directConnection=True, username='fixture-revoked-writer',
                password=context['revoked_password'], authSource='admin', retryWrites=False)
    handover = MongoClient(uri, directConnection=True, username='fixture-handover-writer',
                          password=context['handover_password'], authSource='admin', retryWrites=False)
    yield clients, old, handover
    for client, _ in clients.values():
        client.close()
    old.close()
    handover.close()


def approval(client, profile):
    report = reset.preflight(client, profile)
    ticket = reset.review_template(report, profile)
    now = datetime.now(timezone.utc)
    ticket.update(approved=True, owner='Synthetic owner', approval_reference='Disposable executor test only',
                  approved_at_utc=now.isoformat(), expires_at_utc=(now + timedelta(minutes=10)).isoformat(),
                  confirmation=reset.PHRASE)
    return ticket


def test_complete_atomic_reset_enforces_writer_isolation_and_preserves_handover(fixtures):
    clients, old, handover = fixtures
    client, profile = clients['happy']
    initial = reset.collection_state(client[profile.database])
    assert reset.preflight(client, profile)['apply_ready']
    for operation in (lambda: old[profile.database].products.insert_one({'id': 'must-not-write'}),
                      lambda: old[profile.database].products.update_one({}, {'$set': {'quantity': 0}}),
                      lambda: old[profile.database].products.delete_one({})):
        with pytest.raises(OperationFailure) as exc:
            operation()
        assert exc.value.code == 13
    assert reset.collection_state(client[profile.database]) == initial
    def simultaneous_handover_write(db, session):
        result = handover[profile.handover_database].system_metadata.update_one({'_id': 'stable'}, {'$set': {'stable': True}})
        assert result.acknowledged and result.matched_count == 1
    result = reset.execute(client, profile, approval(client, profile), reset.PHRASE, before_commit=simultaneous_handover_write)
    assert result['remaining_records'] == 1 and result['schema_preserved'] and result['handover_unchanged']
    assert sum(result['deleted'].values()) == 297 and result['products'] == result['stock'] == 0
    assert reset.schema(client[profile.database]) == profile.definitions


def test_mid_transaction_failure_rolls_everything_back(fixtures):
    client, p = fixtures[0]['rollback']
    def fail(db, session):
        raise RuntimeError('Injected interruption')
    with pytest.raises(RuntimeError, match='Injected'):
        reset.execute(client, p, approval(client, p), reset.PHRASE, before_commit=fail)
    assert reset.collection_state(client[p.database]) == p.expected


@pytest.mark.parametrize('mode', ['missing', 'phrase', 'expired', 'changed', 'code', 'isolation'])
def test_authorization_is_exact_and_fail_closed(fixtures, mode):
    client, p = fixtures[0]['missing']
    ticket = approval(client, p)
    confirmation = reset.PHRASE
    if mode == 'missing': ticket['approved'] = False
    elif mode == 'phrase': confirmation = 'yes'
    elif mode == 'expired': ticket['expires_at_utc'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    elif mode == 'changed': ticket['database'] = 'iraseth'
    elif mode == 'code': ticket['review']['executor_sha256'] = 'changed'
    else: ticket['review']['isolation_privileges_sha256'] = 'changed'
    with pytest.raises(reset.Refused):
        reset.execute(client, p, ticket, confirmation)
    assert reset.collection_state(client[p.database]) == p.expected


def test_source_drift_is_refused(fixtures):
    client, p = fixtures[0]['drift']
    ticket = approval(client, p)
    row = client[p.database].products.insert_one({'id': 'unexpected'})
    with pytest.raises(reset.Refused, match='baseline'):
        reset.execute(client, p, ticket, reset.PHRASE)
    assert client[p.database].products.count_documents({}) == 129
    client[p.database].products.delete_one({'_id': row.inserted_id})


@pytest.mark.parametrize('case', ['uuid', 'index', 'extra'])
def test_schema_or_collection_drift_refused(fixtures, case):
    client, p = fixtures[0][case]
    before = reset.collection_state(client[p.database])
    with pytest.raises(reset.Refused):
        reset.preflight(client, p)
    assert reset.collection_state(client[p.database]) == before


def test_remaining_writer_principal_blocks_apply(fixtures):
    client, p = fixtures[0]['privileges']
    report = reset.preflight(client, p)
    assert not report['apply_ready'] and 'Another principal' in report['blockers'][0]
    with pytest.raises(reset.Refused):
        reset.execute(client, p, approval(client, p), reset.PHRASE)
    assert reset.collection_state(client[p.database]) == p.expected


def test_authorization_disabled_always_blocks(fixtures):
    client, p = fixtures[0]['identity']
    with pytest.raises(reset.Refused, match='authorization is disabled'):
        reset.isolation(client, p, False)


@pytest.mark.parametrize('change', ['port', 'replica', 'storage', 'database', 'handover', 'version'])
def test_wrong_target_identity_never_writes(fixtures, change):
    client, p = fixtures[0]['identity']
    if change == 'port': altered = replace(p, port=27017)
    elif change == 'replica': altered = replace(p, replica_id='wrong')
    elif change == 'storage': altered = replace(p, storage_path=str(ROOT))
    elif change == 'database': altered = replace(p, database='iraseth_dev')
    elif change == 'handover': altered = replace(p, handover_database='iraseth')
    else: altered = replace(p, version='0.0.0')
    with pytest.raises(reset.Refused): reset.preflight(client, altered)
    assert reset.collection_state(client[p.database]) == p.expected


def test_handover_drift_aborts_without_reset(fixtures):
    clients, _, handover = fixtures
    client, p = clients['handover']
    ticket = approval(client, p)
    row = handover[p.handover_database].system_metadata.insert_one({'id': 'unexpected-handover'})
    with pytest.raises(reset.Refused, match='Handover'):
        reset.execute(client, p, ticket, reset.PHRASE)
    assert reset.collection_state(client[p.database]) == p.expected
    handover[p.handover_database].system_metadata.delete_one({'_id': row.inserted_id})


def test_old_approval_cannot_reset_fresh_database(fixtures):
    client, p = fixtures[0]['repeat']
    ticket = approval(client, p)
    reset.execute(client, p, ticket, reset.PHRASE)
    after = reset.collection_state(client[p.database])
    with pytest.raises(reset.Refused): reset.execute(client, p, ticket, reset.PHRASE)
    assert reset.collection_state(client[p.database]) == after


def test_cli_defaults_to_read_only(fixtures, monkeypatch, capsys):
    client, p = fixtures[0]['dryrun']
    monkeypatch.setattr(reset, 'live_profile', lambda: p)
    def connect(uri, **kwargs):
        assert uri == 'mongodb://127.0.0.1:27017/?replicaSet=rs0'
        return nullcontext(client)
    monkeypatch.setattr(reset, 'MongoClient', connect)
    monkeypatch.setattr(sys, 'argv', ['reset_development.py'])
    assert reset.main() == 0
    assert '"mode": "dry-run"' in capsys.readouterr().out
    assert reset.collection_state(client[p.database]) == p.expected


def test_live_profile_has_no_test_or_remote_override():
    source = (ROOT / 'backend/tools/reset_development.py').read_text()
    assert "parser.add_argument('--uri'" not in source and "parser.add_argument('--database'" not in source
    assert 'legacy-read-only' in (ROOT / 'backend/tools/setup_local_empty.py').read_text()


def test_backup_pins_refuse_tampering_before_database_access(tmp_path):
    (tmp_path / 'manifest.json').write_text('{}')
    with pytest.raises(reset.Refused, match='manifest/ledger changed'):
        reset.verify_backup(tmp_path)


def test_live_apply_rechecks_backup_before_database_access(monkeypatch):
    from types import SimpleNamespace
    def corrupted():
        raise reset.Refused('Protected backup changed')
    monkeypatch.setattr(reset, 'live_profile', corrupted)
    with pytest.raises(reset.Refused, match='backup changed'):
        reset.execute(None, SimpleNamespace(fixture=False), {}, reset.PHRASE)


def test_pending_review_does_not_grant_authority(fixtures):
    client, p = fixtures[0]['missing']
    report = reset.preflight(client, p)
    with pytest.raises(reset.Refused):
        reset.authorize(reset.review_template(report, p), report, p, reset.PHRASE)


def test_inflight_transaction_is_not_treated_as_writer_isolation(fixtures):
    from types import SimpleNamespace
    client, p = fixtures[0]['identity']
    class AdminProxy:
        def command(self, name, *args, **kwargs):
            if name == 'currentOp':
                return {'inprog': [{'appName': 'other-client', 'transaction': {'open': True}}]}
            return client.admin.command(name, *args, **kwargs)
    with pytest.raises(reset.Refused, match='in-flight'):
        reset.isolation(SimpleNamespace(admin=AdminProxy()), p, True)


def test_cli_apply_requires_all_guards_and_writes_receipt(fixtures, monkeypatch, tmp_path, capsys):
    client, p = fixtures[0]['changed']
    ticket = approval(client, p)
    auth = tmp_path / 'owner-authorization.json'
    auth.write_text(json.dumps(ticket))
    monkeypatch.setattr(reset, 'live_profile', lambda: p)
    monkeypatch.setattr(reset, 'MongoClient', lambda *a, **kw: nullcontext(client))
    monkeypatch.setattr(reset.getpass, 'getpass', lambda prompt: reset.PHRASE)
    monkeypatch.setattr(sys, 'argv', ['reset_development.py', '--apply', '--confirm-database', 'iraseth_dev',
                                    '--authorization-file', str(auth)])
    assert reset.main() == 0
    receipt = auth.with_name(auth.name + '.' + ticket['operation_id'] + '.receipt.json')
    assert json.loads(receipt.read_text())['status'] == 'reset-verified'
    state = reset.collection_state(client[p.database])
    assert reset.main() == 2  # Old baseline cannot reset the newly empty database.
    assert reset.collection_state(client[p.database]) == state
    capsys.readouterr()


def test_existing_receipt_prevents_any_reset(fixtures, monkeypatch, tmp_path, capsys):
    client, p = fixtures[0]['expired']
    ticket = approval(client, p)
    auth = tmp_path / 'owner-authorization.json'
    auth.write_text(json.dumps(ticket))
    receipt = auth.with_name(auth.name + '.' + ticket['operation_id'] + '.receipt.json')
    receipt.write_text('previous attempt; reconcile')
    monkeypatch.setattr(reset, 'live_profile', lambda: p)
    monkeypatch.setattr(reset, 'MongoClient', lambda *a, **kw: nullcontext(client))
    monkeypatch.setattr(reset.getpass, 'getpass', lambda prompt: reset.PHRASE)
    monkeypatch.setattr(sys, 'argv', ['reset_development.py', '--apply', '--confirm-database', 'iraseth_dev',
                                    '--authorization-file', str(auth)])
    assert reset.main() == 2
    assert reset.collection_state(client[p.database]) == p.expected
    assert receipt.read_text() == 'previous attempt; reconcile'
    capsys.readouterr()


@pytest.mark.parametrize('failure', ['none', 'payload', 'metadata', 'ledger', 'manifest', 'bson'])
def test_complete_backup_verification_on_synthetic_files(tmp_path, failure):
    folder = tmp_path / 'synthetic-backup'
    (folder / 'collections').mkdir(parents=True)
    files, collections = {}, {}
    def write(name, content):
        (folder / name).write_bytes(content)
        files[name] = {'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}
    for name, count in reset.COUNTS.items():
        docs = [{'_id': i, 'fixture': True} for i in range(count)]
        indexes = [{'v': 2, 'key': {'_id': 1}, 'name': '_id_'}]
        meta = {'collection': {'name': name, 'type': 'collection', 'options': {}}, 'indexes': indexes}
        write(f'collections/{name}.bson', b''.join(BSON.encode(d) for d in docs))
        write(f'collections/{name}.metadata.bson', BSON.encode(meta))
        collections[name] = {'count': count, 'sha256': reset.digest({'documents': docs, 'indexes': indexes})}
    write('private-product-relationship-audit.json', b'{}')
    write('snapshot_audit.py', b'# synthetic provenance')
    manifest = {'format': 'iraseth-raw-bson-snapshot-v1', 'files': dict(files), 'collections': collections}
    write('manifest.json', json.dumps(manifest).encode())
    manifest_hash = files['manifest.json']['sha256']
    report = json.dumps({'status': 'passed', 'collections': 27, 'products': 128}).encode()
    write('iraseth_dev_restore_verified-restoration-report.json', report)
    write('recovery-iraseth_dev_recovery_verified-verification.json', report)
    write('restore_backup.py', b'# synthetic recovery')
    write('cleanup-simulation-report.json', b'{}')
    write('other-verification.json', b'{}')
    assert len(files) == 62
    write('FINAL-INTEGRITY-LEDGER.json', json.dumps({'files': dict(files)}).encode())
    ledger_hash = files['FINAL-INTEGRITY-LEDGER.json']['sha256']
    if failure == 'none':
        actual, definitions = reset.verify_backup(folder, manifest_hash, ledger_hash)
        assert len(definitions) == 27 and sum(x['count'] for x in actual['collections'].values()) == 297
        return
    names = {'payload': 'collections/products.bson', 'metadata': 'collections/products.metadata.bson',
             'ledger': 'FINAL-INTEGRITY-LEDGER.json', 'manifest': 'manifest.json',
             'bson': 'collections/backups.bson'}
    (folder / names[failure]).write_bytes(b'corrupted')
    with pytest.raises(reset.Refused):
        reset.verify_backup(folder, manifest_hash, ledger_hash)
