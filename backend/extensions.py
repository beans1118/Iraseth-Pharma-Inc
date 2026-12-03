"""
Shared MongoDB connection. Import `db` anywhere you need a collection:
    from extensions import db
    db.products.find(...)
"""
from pymongo import ASCENDING, DESCENDING, MongoClient
from config import Config

_client = MongoClient(
    Config.MONGO_URI,
    maxPoolSize=Config.MONGO_MAX_POOL_SIZE,
    minPoolSize=Config.MONGO_MIN_POOL_SIZE,
    serverSelectionTimeoutMS=Config.MONGO_SERVER_SELECTION_TIMEOUT_MS,
    connectTimeoutMS=Config.MONGO_CONNECT_TIMEOUT_MS,
    socketTimeoutMS=Config.MONGO_SOCKET_TIMEOUT_MS,
)
db = _client[Config.MONGO_DB_NAME]


def _index(collection, keys, **options):
    """Production startup verifies prepared schema without granting runtime DDL."""
    if not Config.IS_PRODUCTION:
        return collection.create_index(keys, **options)
    expected = [(keys, ASCENDING)] if isinstance(keys, str) else list(keys)
    for index in collection.list_indexes():
        if list(index['key'].items()) != expected:
            continue
        if any(index.get(key, False) != options.get(key, False) for key in ('unique', 'sparse')):
            continue
        if any(index.get(key) != options.get(key) for key in ('expireAfterSeconds', 'partialFilterExpression')):
            continue
        if index.get('collation', {}).get('locale', 'simple') != 'simple':
            continue
        if 'name' in options and index['name'] != options['name']:
            continue
        return index['name']
    raise ValueError('Required production index is missing; an authorized schema migration is required')


def ensure_indexes():
    _index(db.technical_events, 'expires_at', expireAfterSeconds=0)
    _index(db.technical_events, [('at', -1), ('service', 1)])
    """Call once on startup. Safe to call repeatedly."""
    if Config.IS_PRODUCTION:
        for name in ('admin_audit', 'account_provisioning'):
            if any('expireAfterSeconds' in index for index in db[name].list_indexes()):
                raise ValueError('Durable administrative history must not have TTL indexes')
    _index(db.account_invitations, 'id', unique=True)
    _index(db.account_invitations, 'token_digest', unique=True)
    _index(db.account_invitations, 'expires_at', expireAfterSeconds=0)
    _index(db.admin_audit, 'sequence', unique=True)
    _index(db.account_state, 'revision')
    _index(db.account_provisioning, 'invitation_id', unique=True)
    _index(db.account_provisioning, [('user_id', 1), ('environment', 1)])
    _index(db.tracking_challenges, 'id', unique=True)
    _index(db.tracking_challenges, 'expires_at', expireAfterSeconds=0)
    _index(db.communication_requests, 'id', unique=True)
    _index(db.communication_requests, 'challenge_id', unique=True)
    _index(db.communication_requests, [('status', 1), ('created_at', -1)])
    _index(db.brochure_imports, 'key', unique=True)
    _index(db.products, '_brochure_identity', unique=True,
        partialFilterExpression={'_brochure_identity': {'$type': 'string'}})
    _index(db.products, '_sku_key', unique=True,
        partialFilterExpression={'_sku_key': {'$type': 'string'}})
    _index(db.invoices, "id", unique=True)
    _index(db.invoices, [("actor_email", 1), ("idempotency_key", 1)], unique=True)
    _index(db.invoices, "created_at")
    _index(db.invoice_events, "id", unique=True)
    _index(db.invoice_events, [("invoice_id", 1), ("at", -1)])
    # Order-support OTPs, temporary customer sessions and chat history.
    _index(db.support_challenges, 'id', unique=True)
    _index(db.support_challenges, 'expires_at', expireAfterSeconds=0)
    _index(db.support_challenges, [('order_id', 1), ('email', 1), ('expires_at', -1)])
    _index(db.support_sessions, 'token_hash', unique=True)
    _index(db.support_sessions, 'expires_at', expireAfterSeconds=0)
    _index(db.support_messages, 'id', unique=True)
    _index(db.support_messages, [('order_id', 1), ('at', -1)])
    _index(db.support_threads, 'order_id', unique=True)
    _index(db.support_threads, 'updated_at')
    _index(db.support_rate_limits, 'expires_at', expireAfterSeconds=0)
    # Batch-mode indexes (created even while feature is disabled).
    _index(db.inventory_batches, 'id', unique=True)
    _index(db.inventory_batches, [('product_id', 1), ('lot', 1),
        ('expires_on', 1), ('condition', 1), ('unverified', 1)], unique=True)
    _index(db.inventory_batches, [('product_id', 1), ('condition', 1), ('expires_on', 1)])
    _index(db.stock_movements, 'id', unique=True)
    _index(db.stock_movements, [('product_id', 1), ('at', -1)])
    _index(db.inventory_operations, 'key', unique=True)
    _index(db.stock_reservations, 'id', unique=True)
    _index(db.stock_reservations, [('order_id', 1), ('status', 1)])
    _index(db.inventory_adjustments, 'id', unique=True)
    _index(db.inventory_adjustments, [('status', 1), ('requested_at', -1)])
    _index(db.quotations, "id", unique=True)
    _index(db.quotations, "idempotency_key", unique=True)
    _index(db.quotations, [("created_at", -1)])
    _index(db.quotation_events, "id", unique=True)
    _index(db.quotation_events, [("reference", 1), ("at", -1)])
    _index(db.products, "id", unique=True)
    _index(db.products, "category")
    # Each storefront price / publication edit has its own audit event.
    _index(db.catalog_events, "id", unique=True)
    _index(db.catalog_events, [("product_id", ASCENDING), ("at", DESCENDING)])
    _index(db.products, "storefront_visible")
    _index(db.catalog_events, "id", unique=True)
    _index(db.catalog_events, [("product_id", 1), ("at", -1)])

    _index(db.orders, "id", unique=True)
    _index(db.orders, "source_inquiry_id", unique=True,
        partialFilterExpression={"source_inquiry_id": {"$type": "string"}})
    _index(db.orders, "status")
    _index(db.orders, "email")
    _index(db.orders, [("status", ASCENDING), ("date", DESCENDING)])

    # Staff accounts (superadmin / admin / subadmin).
    _index(db.users, "email", unique=True)
    _index(db.users, "role")

    # One doc per login. jti ties it back to the JWT.
    _index(db.sessions, "jti", unique=True)
    _index(db.sessions, "user_email")
    _index(db.sessions, "login_at")
    _index(db.sessions, [("user_email", ASCENDING), ("login_at", DESCENDING)])
    _index(db.sessions, [("role", ASCENDING), ("login_at", DESCENDING)])

    # One doc per stock change (release/supply/opening), plus who did it.
    _index(db.inventory_logs, "product_id")
    _index(db.inventory_logs, "at")
    _index(db.inventory_logs, "actor_email")
    _index(db.inventory_logs, "month")
    _index(db.inventory_logs, [("product_id", ASCENDING), ("at", DESCENDING)])
    _index(db.inventory_logs, [("action", ASCENDING), ("at", DESCENDING)])

    # Exactly one beginning-stock snapshot per product per month.
    # The partial index applies only to monthly_opening rows, so ordinary
    # release/supply rows are unaffected.
    _index(db.inventory_logs,
        [("month", ASCENDING), ("product_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"action": "monthly_opening"},
        name="uniq_monthly_opening_per_product",
    )

    _index(db.backups, "created_at")

    # Distributed fixed-window rate-limit buckets. MongoDB automatically
    # removes expired buckets after their window is no longer useful.
    _index(db.rate_limits, "expires_at", expireAfterSeconds=0)
