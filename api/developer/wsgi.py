"""Production WSGI entry point; settings come only from injected environment."""
from api.developer.app import create_developer_app
app = create_developer_app()
