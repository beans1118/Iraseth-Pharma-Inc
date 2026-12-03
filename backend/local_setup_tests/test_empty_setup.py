"""Company setup against new disposable databases on the isolated test server."""
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from bson.json_util import dumps
from pymongo import MongoClient
import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from tools.setup_local_empty import run

URI = os.environ.get('IRASETH_LOCAL_VERIFY_URI', '')


@pytest.fixture
def empty_db():
    from utils.disposable_mongo import disposable_endpoint
    import json
    endpoint=disposable_endpoint(URI)
    proof=Path(os.environ['IRASETH_DEVELOPER_TEST_INSTANCE']).resolve()
    assert proof.is_relative_to(BACKEND.parent/'test-results')
    info=json.loads(proof.read_text(encoding='utf-8-sig'))
    assert os.environ.get('IRASETH_LOCAL_VERIFY_URI') == URI
    with MongoClient(URI) as client:
        client.admin.command('ping')
        assert client.address == endpoint and info['port']==endpoint[1]
        assert Path(client.admin.command('getCmdLineOpts')['parsed']['storage']['dbPath']).resolve()==Path(info['path']).resolve()
        assert client.admin.command('hello')['hosts']==[f'{endpoint[0]}:{endpoint[1]}']
        database = client['iraseth_local_empty_' + uuid4().hex[:12]]
        assert not database.list_collection_names()
        yield database
        # Retain disposable data on this task-owned instance; never drop a DB.


def fingerprint(database):
    return dumps({name: {'records': list(database[name].find().sort('_id', 1)),
                         'indexes': list(database[name].list_indexes())}
                  for name in sorted(database.list_collection_names())}, sort_keys=True)


def test_empty_setup_preview_apply_repeat_and_real_flask_start(empty_db):
    before = fingerprint(empty_db)
    assert run(empty_db, URI)['status'] == 'empty-ready-for-initialization'
    assert fingerprint(empty_db) == before
    assert run(empty_db, URI, apply=True)['status'] == 'empty-initialized'
    assert empty_db.products.count_documents({}) == 0
    assert empty_db.system_metadata.count_documents({}) == 1
    before = fingerprint(empty_db)
    assert run(empty_db, URI, apply=True)['status'] == 'already-initialized'
    assert fingerprint(empty_db) == before
    script = '''
from app import app
from extensions import db
from utils.disposable_mongo import disposable_endpoint
assert db.client.address == disposable_endpoint(__import__('os').environ['MONGO_URI'])
assert db.products.count_documents({}) == 0
client = app.test_client()
assert client.get('/api/ready').status_code == 200
assert client.get('/api/public/products').get_json()['total'] == 0
assert db.products.count_documents({}) == 0
'''
    result = subprocess.run([sys.executable, '-c', script], cwd=BACKEND,
        env={**os.environ, 'APP_ENV': 'testing', 'DEPLOYMENT_ENVIRONMENT': '',
             'MONGO_URI': URI, 'MONGO_DB_NAME': empty_db.name, 'BATCH_MODE': 'true',
             'SMTP_HOST': '', 'FLASK_DEBUG': 'false'}, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('collection', ['products', 'users', 'orders', 'inventory_batches', 'catalog_events'])
def test_existing_data_and_indexes_are_never_modified(empty_db, collection):
    empty_db[collection].insert_one({'sentinel': uuid4().hex})
    before = fingerprint(empty_db)
    assert run(empty_db, URI, apply=True)['status'] == 'existing-data-skipped'
    assert fingerprint(empty_db) == before


def test_legacy_target_is_read_only_even_with_apply(empty_db):
    legacy = empty_db.client['iraseth_dev']  # The disposable instance, never 27017.
    before = fingerprint(legacy)
    assert run(legacy, URI, apply=True)['status'] == 'legacy-read-only'
    assert fingerprint(legacy) == before


def test_apply_requires_exact_database_confirmation(empty_db):
    before = fingerprint(empty_db)
    result = subprocess.run([sys.executable, 'tools/setup_local_empty.py', '--database', empty_db.name,
                             '--uri', URI, '--apply', '--confirm-database', 'iraseth'],
                            cwd=BACKEND, capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert fingerprint(empty_db) == before
