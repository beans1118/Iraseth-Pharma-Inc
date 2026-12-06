"""Check local MongoDB; explicitly approve batch readiness only in an empty DB.

No products, users, stock or import records are created. Existing databases are
read-only, including iraseth_dev. Does not import Flask or load private dotenv.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))
from scripts.local.database_target import DEFAULT_DATABASE, DEFAULT_URI, validate_target


def run(database, uri, apply=False):
    validate_target(database.name, uri)
    hello = database.client.admin.command('hello')
    hosts = hello.get('hosts', [])
    if (hello.get('setName') != 'rs0' or not hello.get('isWritablePrimary') or not hosts
            or any(urlsplit('mongodb://' + host).hostname not in ('localhost', '127.0.0.1', '::1') for host in hosts)):
        raise ValueError('A writable, local-only rs0 replica set is required; no automatic reconfiguration.')
    names = database.list_collection_names()
    counts = {name: database[name].count_documents({}) for name in sorted(names)}
    marker = database.system_metadata.find_one({'_id': 'batch_mode_ready', 'approved': True})
    report = {'database': database.name, 'products': counts.get('products', 0),
              'collection_counts': counts, 'products_created': 0}
    if database.name == 'iraseth_dev':
        return {**report, 'status': 'legacy-read-only'}
    if any(counts.values()):
        return {**report, 'status': 'already-initialized' if marker else 'existing-data-skipped'}
    # Verify transactions with reads only before allowing explicit initialization.
    with database.client.start_session() as session:
        with session.start_transaction():
            database.products.find_one({}, session=session)
    if not apply:
        return {**report, 'status': 'empty-ready-for-initialization',
                'message': 'No writes. Use -Apply once to approve empty batch inventory; add products manually afterward.'}
    # Collection creation is schema work, behind explicit apply on a checked empty target.
    if 'system_metadata' not in names:
        database.create_collection('system_metadata')
    names = database.list_collection_names()
    with database.client.start_session() as session:
        with session.start_transaction():
            for name in names:
                if database[name].find_one({}, session=session):
                    raise ValueError('Database changed during initialization; nothing overwritten.')
            database.system_metadata.insert_one({'_id': 'batch_mode_ready', 'approved': True,
                'approved_at': datetime.now(timezone.utc).isoformat(),
                'scope': 'explicit empty local inventory initialization; manual product entry'}, session=session)
    return {**report, 'status': 'empty-initialized', 'message': 'Batch readiness approved. Zero products; create staff accounts, then use Add product.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', default=DEFAULT_DATABASE)
    parser.add_argument('--uri', default=DEFAULT_URI)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--confirm-database')
    args = parser.parse_args()
    try:
        validate_target(args.database, args.uri)
        if args.apply and args.confirm_database != args.database:
            raise ValueError('--apply requires a matching --confirm-database.')
        from pymongo import MongoClient
        with MongoClient(args.uri, serverSelectionTimeoutMS=5000) as client:
            print(json.dumps(run(client[args.database], args.uri, args.apply), indent=2))
        return 0
    except ValueError as exc:
        print('Local setup stopped: ' + str(exc), file=sys.stderr)
    except Exception as exc:
        print('Local setup failed (' + type(exc).__name__ + '). Check MongoDB/rs0; no target fallback.', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
