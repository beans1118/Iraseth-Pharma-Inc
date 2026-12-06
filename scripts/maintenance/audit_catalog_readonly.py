"""Read-only local catalog audit. Never imports Flask or creates indexes.

Outputs provenance, stock and reference counts without customer/account data.
"""
import hashlib
import json
from pathlib import Path

from bson.json_util import dumps
from dotenv import dotenv_values
from pymongo import MongoClient
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / 'backend'))
sys.path.insert(0, str(ROOT))


def fingerprint(database):
    result = {}
    for name in sorted(database.list_collection_names()):
        collection = database[name]
        documents = list(collection.find().sort('_id', 1))
        indexes = sorted(list(collection.list_indexes()), key=lambda x: x['name'])
        result[name] = {'count': len(documents), 'sha256': hashlib.sha256(
            dumps({'documents': documents, 'indexes': indexes}, sort_keys=True).encode()).hexdigest()}
    return result


def references(value, identities):
    if isinstance(value, dict):
        return any(references(item, identities) for item in value.values())
    if isinstance(value, list):
        return any(references(item, identities) for item in value)
    return str(value) in identities if value is not None else False


def audit(database, manifest):
    # This pure helper loads no application/configuration/database module.
    from modules.brochure.service import identity as source_identity
    source_hash = manifest['source_sha256']
    by_id = {c['candidate_id']: c for c in manifest['candidates']}
    products = list(database.products.find().sort('id', 1))
    collections = {name: list(database[name].find()) for name in database.list_collection_names()
                   if name != 'products'}
    candidates, others, uncertain = [], [], []
    for product in products:
        source = product.get('brochure_source') or {}
        identity = product.get('_brochure_identity', '')
        candidate = by_id.get(source.get('candidate_id'))
        reliable = (source.get('sha256') == source_hash and candidate is not None
                    and identity == source_identity(candidate['name'], candidate.get('documented_brand')))
        identities = {str(product.get('id')), str(product['_id'])}
        refs = {name: sum(references(doc, identities) for doc in documents)
                for name, documents in collections.items()}
        batches = [b for b in collections.get('inventory_batches', [])
                   if b.get('product_id') == product.get('id')]
        row = {'id': product.get('id'), 'name': product.get('name'),
               'quantity': product.get('quantity'), 'baseline_qty': product.get('baseline_qty'),
               'batch_on_hand': sum(b.get('on_hand', 0) for b in batches),
               'batch_reserved': sum(b.get('reserved', 0) for b in batches),
               'references': {k: v for k, v in sorted(refs.items()) if v}}
        if reliable:
            row.update(candidate_id=source['candidate_id'], source_sha256=source_hash,
                       brochure_identity=identity)
            candidates.append(row)
        elif source or identity:
            uncertain.append(row)
        else:
            others.append(row)
    return {'database': database.name, 'mode': 'read-only; no application imports or writes',
            'matching_rule': 'source SHA-256 + manifest candidate ID + normalized source name/brand _brochure_identity',
            'candidate_count': len(candidates), 'candidates': candidates,
            'original_ids': ['MED-001', 'MED-002', 'SMP-001'],
            'original_products': [p for p in others if p['id'] in ('MED-001', 'MED-002', 'SMP-001')],
            'additional_manual_products': [p for p in others if p['id'] not in ('MED-001', 'MED-002', 'SMP-001')],
            'uncertain_products': uncertain, 'fingerprints': fingerprint(database)}


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(ROOT / 'backend'))
    settings = dotenv_values(ROOT / 'backend/.env')
    uri, name = settings.get('MONGO_URI', ''), settings.get('MONGO_DB_NAME', '')
    parsed = urlsplit(uri)
    if (settings.get('APP_ENV') != 'development' or settings.get('DEPLOYMENT_ENVIRONMENT')
            or name not in ('iraseth_dev', 'iraseth') or parsed.scheme != 'mongodb'
            or parsed.hostname not in ('localhost', '127.0.0.1', '::1')
            or parsed.username or parsed.password or ',' in parsed.netloc):
        raise SystemExit('Audit refused: expected the configured credential-free local development database.')
    manifest = json.loads((ROOT / 'resources/brochure/import-manifest.json').read_text(encoding='utf-8'))
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        hello = client.admin.command('hello')
        if any(urlsplit('mongodb://' + host).hostname not in ('localhost', '127.0.0.1', '::1')
               for host in hello.get('hosts', [])):
            raise SystemExit('Audit refused: nonlocal replica member.')
        print(json.dumps(audit(client[name], manifest), indent=2))
