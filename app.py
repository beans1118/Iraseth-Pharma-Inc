"""Vercel-only WSGI entry point shared by two independently configured projects.

The existing local commands and WSGI modules remain the local entry points.
Never import both applications: they have independent settings and DB identities.
"""
import os

if os.environ.get("VERCEL") != "1":
    raise RuntimeError("Use the documented local entry points outside Vercel.")

service = os.environ.get("IRASETH_VERCEL_SERVICE")
if service == "company":
    if os.environ.get("APP_ENV") != "production":
        raise RuntimeError("The Vercel Company API requires APP_ENV=production.")
    from api.company.app import app
elif service == "developer":
    if os.environ.get("DEVELOPER_PROFILE") != "production":
        raise RuntimeError("The Vercel Developer API requires DEVELOPER_PROFILE=production.")
    # Preserve the private-gateway, loopback, MFA and database boundary checks.
    # Packaging this app does not resolve the production gateway release blocker.
    from api.developer.wsgi import app
else:
    raise RuntimeError("Set IRASETH_VERCEL_SERVICE to company or developer in this project.")
