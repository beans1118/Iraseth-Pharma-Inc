from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_compress import Compress
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from extensions import db, ensure_indexes
from routes.auth import bp as auth_bp
from modules.accounts.routes import bp as account_activation_bp
from routes.products import bp as products_bp
from routes.orders import bp as orders_bp
from routes.inventory import bp as inventory_bp
from routes.users import bp as users_bp
from routes.logs import bp as logs_bp
from routes.backup import bp as backup_bp
from realtime import socketio
from modules.inventory.routes import bp as batch_inventory_bp
from modules.orders.routes import bp as batch_orders_bp
from modules.support.routes import bp as order_support_bp
from modules.invoices.routes import bp as invoices_bp
from modules.analytics.routes import bp as analytics_bp
from modules.alerts.routes import bp as alerts_bp
from modules.public_catalog.routes import bp as public_catalog_bp, staff_bp as staff_catalog_bp
from modules.quotations.routes import public_bp as public_quotations_bp, staff_bp as staff_quotations_bp
from utils.security import client_rate_limit
from modules.tracking.routes import bp as tracking_bp, staff_bp as communication_bp
from modules.brochure.routes import bp as brochure_bp


def create_app() -> Flask:
    Config.validate_production()

    app = Flask(__name__)
    from modules.technical_events import TechnicalReporter
    technical_reporter = TechnicalReporter(db)
    app.extensions['technical_reporter'] = technical_reporter
    app.config["COMPRESS_MIN_SIZE"] = Config.COMPRESS_MIN_SIZE
    app.config["COMPRESS_MIMETYPES"] = [
        "application/json",
        "text/html",
        "text/css",
        "application/javascript",
        "text/javascript",
    ]
    Compress(app)

    if Config.TRUST_PROXY_COUNT > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=Config.TRUST_PROXY_COUNT,
            x_proto=Config.TRUST_PROXY_COUNT,
            x_host=Config.TRUST_PROXY_COUNT,
        )

    CORS(
        app,
        origins=Config.CORS_ORIGINS or "*",
        supports_credentials=False,
    )

    ensure_indexes()
    if Config.BATCH_MODE:
        from modules.inventory.readiness import check_ready
        check_ready(db, require_marker=True)

    app.register_blueprint(auth_bp)
    app.register_blueprint(account_activation_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(logs_bp)
    app.register_blueprint(backup_bp)
    app.register_blueprint(batch_inventory_bp)
    app.register_blueprint(batch_orders_bp)
    app.register_blueprint(order_support_bp)
    app.register_blueprint(invoices_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(public_catalog_bp)
    app.register_blueprint(staff_catalog_bp)
    app.register_blueprint(public_quotations_bp)
    app.register_blueprint(staff_quotations_bp)
    app.register_blueprint(tracking_bp)
    app.register_blueprint(communication_bp)
    app.register_blueprint(brochure_bp)

    @app.before_request
    def phase2_rate_limits():
        """Protect the highest-risk API entry points without changing routes."""
        if request.method == "OPTIONS":
            return None

        path = request.path
        if request.method == "POST" and path == "/api/public/quotations":
            return client_rate_limit("public-quotation", 6)
        # Never allow legacy product-level stock writes once batch mode is active.
        # Old GET inventory also reports obsolete product.quantity in batch mode.
        if Config.BATCH_MODE:
            legacy_inventory = path == '/api/inventory' or (
                path.startswith('/api/inventory/') and request.method == 'POST')
            legacy_products = path.startswith('/api/products/') and request.method == 'DELETE'
            legacy_order_mutation = (path.startswith('/api/orders/') and request.method == 'PATCH')
            legacy_inventory_log = path == '/api/logs/inventory'
            legacy_backup = path == '/api/backup/run'
            if legacy_inventory or legacy_products or legacy_order_mutation or legacy_inventory_log or legacy_backup:
                return jsonify({'error': 'Legacy inventory APIs disabled in batch mode; use /api/v2.'}), 409
        method = request.method

        if method == "POST" and path == "/api/auth/login":
            return client_rate_limit(
                "auth-login",
                Config.RATE_LIMIT_LOGIN_PER_MINUTE,
            )

        if method == "POST" and path == "/api/orders":
            return client_rate_limit(
                "public-order",
                Config.RATE_LIMIT_PUBLIC_ORDERS_PER_MINUTE,
            )

        if method == "POST" and path.startswith("/api/inventory/"):
            return client_rate_limit(
                "inventory-write",
                Config.RATE_LIMIT_INVENTORY_WRITES_PER_MINUTE,
            )

        if method == "POST" and path.startswith("/api/backup"):
            return client_rate_limit(
                "backup",
                Config.RATE_LIMIT_BACKUP_PER_MINUTE,
            )

        return None

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        # This CSP is intentionally narrow so it hardens framing/base behavior
        # without changing the current frontend's scripts/styles.
        response.headers.setdefault(
            "Content-Security-Policy",
            "frame-ancestors 'none'; base-uri 'self'",
        )
        if Config.IS_PRODUCTION:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        if request.path.startswith("/api/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        if response.status_code >= 500:
            technical_reporter.report('company_api', 'http.5xx')
        elif response.status_code == 404 and request.url_rule is None and request.path.startswith('/api/'):
            technical_reporter.report('company_api', 'http.404')
        return response

    @app.post('/api/technical-events')
    def technical_signal():
        import hmac
        import os
        limit = client_rate_limit('technical-signals', 10)
        if limit:
            return limit
        data = request.get_json(silent=True)
        if (request.content_length and request.content_length > 512 or not isinstance(data, dict)
                or set(data) != {'service', 'code'} or not isinstance(data.get('service'), str) or not isinstance(data.get('code'), str)):
            return jsonify(error='Unsupported technical signal.'), 400
        allowed = {('inventory', 'ui.error'), ('inventory', 'api.unavailable'),
                   ('storefront', 'ui.error'), ('storefront', 'catalog.unavailable')}
        if (data.get('service'), data.get('code')) not in allowed:
            return jsonify(error='Unsupported technical signal.'), 400
        key = os.environ.get('TECHNICAL_REPORTING_KEY', '')
        signed = len(key) >= 32 and hmac.compare_digest(request.headers.get('X-Iraseth-Telemetry', ''), key)
        if not signed and request.headers.get('Origin') not in Config.CORS_ORIGINS:
            return jsonify(error='Untrusted technical signal origin.'), 403
        technical_reporter.report(data['service'], data['code'])
        return jsonify(accepted=True), 202

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/ready")
    def ready():
        try:
            db.command("ping")
            return jsonify({"status": "ready", "database": "ok"})
        except Exception:
            technical_reporter.report('mongodb', 'database.unavailable')
            app.logger.exception("Readiness database check failed")
            return jsonify({"status": "not-ready", "database": "unavailable"}), 503

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(500)
    def server_error(e):
        app.logger.exception(e)
        return jsonify({"error": "Internal server error."}), 500

    socketio.init_app(
        app,
        cors_allowed_origins=Config.CORS_ORIGINS or "*",
    )
    from realtime import register_socket_handlers
    register_socket_handlers()

    return app


app = create_app()

if __name__ == "__main__":
    socketio.run(app, port=Config.FLASK_PORT, debug=Config.FLASK_DEBUG)
