# Deployment

No production infrastructure is configured by setup or this repository handover. Obtain deployment authorization and complete the prerequisites below.

## Architecture and required files

| Service | Entry/build | Required source |
| --- | --- | --- |
| Company API | `api.company.app:app` | api, backend, resources/brochure, production requirements |
| Developer API | `api.developer.wsgi:app` | api, backend, independent developer settings/DB role |
| Developer recovery/monitor worker | `scripts/workers/developer_worker.py` | scripts, api, backend, developer environment |
| Inventory Dashboard | frontend; `npm ci`, `npm run build`; serve dist | frontend manifest, lockfile and source |
| Developer Portal | developer-admin; `npm ci`, `npm run build`; serve dist behind private gateway | portal manifest, lockfile/source, gateway |
| Original Storefront | storefront; `npm ci`, `npm run build`, `npm start` | Storefront source, public assets, manifest/lockfile |

`api/company` owns employee/product/inventory/order/invoice and authorized business request handling. `api/public` contains only deliberately public catalog, quotation, reference-only tracking and legacy customer-order handlers, registered on the Company API. `api/developer` is a separate process; its database identity has no inventory/order/product access. Backend retains shared business, authentication, authorization, lifecycle, encryption, database, migration and validation services.

Retained endpoint URLs/formats and auth/rate-limit checks are preserved. The Customer Messages/support and communication-request APIs, including tracking email-code/request submission, are removed. Historical messaging collections/documents/indexes are retained; no cleanup migration or database deletion is required. Next.js route handlers remain under `storefront/app/api` as required by the framework. Merely importing a public route module does not register staff blueprints. At the network edge allow only approved public methods/paths; never broadly expose staff paths or use an anonymous `/api/` forwarding rule. Employee paths still require employee JWT/session/role checks.

## Local operation after restructuring

Exact Windows commands for MongoDB, Company API, Developer API, the recovery/monitor worker and all three interfaces are in [INSTRUCTIONS - Manual local startup](INSTRUCTIONS.md#manual-local-startup). The API/worker commands run from the repository root; each interface runs from its own application directory after importing `scripts/local/Use-LocalEnvironment.ps1` using the documented relative path. The MongoDB command retains process/storage ownership required by provisioning.

The optional CMD utilities live only in `scripts/local/`; their paths resolve from their own location, so double-clicking and calls from another working directory work. Setup still delegates to `Setup-System.ps1`, preserves private configuration/data and creates no accounts. Start uses a built Storefront; manual development mode serves current source. These local utilities and the signed Vite gateway are not production supervisors.

## Production build and startup

Use Node 24 and Python 3.12. On Linux, from repository root with a managed virtual environment:

```sh
python -m pip install -r backend/requirements.txt
gunicorn --config backend/gunicorn.conf.py api.company.app:app
gunicorn --bind 127.0.0.1:5022 --workers 1 --threads 8 api.developer.wsgi:app
python scripts/workers/developer_worker.py
```

Supervise each process independently. Company Gunicorn changes to repository root and keeps the backend import path available through the API package. It uses one gthread worker/eight threads, creates MongoClient after fork and does not preload. Socket.IO rooms remain process-local: additional workers/instances require a reviewed shared queue. Flask development servers and the local signed Vite gateway are local only.

Build each UI in its own directory with `npm ci` and `npm run build`. Serve dashboard/portal dist using SPA fallback. Serve the portal through the approved private gateway; [gateway configuration outline](../config/deployment/private-gateway.conf.example) requires provider-specific implementation. Run the Storefront as a Next.js server/default output; static export is unsupported because SSR/proxy handlers are required. Respect font/license notices and verify source-content/publication rights and company claims before release.

Keep the full required backend/API/resource tree in API deployment packages. Exclude `.local-system`, private dotenv, backups, caches, installed dependencies, archived tests, historical reports and local evidence. Install dependencies at build time from retained manifests/locks. Offline PDF maintenance optionally uses `python -m pip install -r scripts/brochure/requirements.txt`; normal API operation does not require the PDF renderer.

## Environment, databases and network boundaries

Use the root `.env.example` as the single sanitized settings reference. Inject only each service's settings via an approved secret manager; never load production values into local runtime storage or expose backend secrets through `VITE_`/`NEXT_PUBLIC_` variables. Existing private service files are preservation exceptions and are ignored by Git; the Developer API intentionally never loads company dotenv. Existing Company production validation also requires independent replacements for legacy `SEED_*_PASSWORD` defaults; this does not create accounts. Actual seed-account names/emails are relevant only to the separately authorized empty-staging utility, not ordinary employee provisioning.

Use separate HTTPS origins for the public Storefront, protected inventory interface and private Developer Portal. Set exact CORS origins, RP hostname and activation/recovery origins. Browser build settings contain only public URLs; Storefront `CATALOG_API_BASE_URL` and telemetry signing key remain server-only. Synchronize clocks.

Use authenticated TLS MongoDB replica-set access with explicit company/control database names and separate runtime/migration/backup/provisioning identities. Production startup verifies schema/indexes; authorized migrations must prepare them beforehand. Do not give runtimes DDL or user/role administration. The strict Developer API collection allowlist and effective-grant validation are in `backend/modules/developer_admin/database_boundary.py`; database-wide readWrite is forbidden for that identity. Independently review Company API privileges needed for business operations.

Preserve durable account requests/provisioning/audit history without TTL. Temporary session/invitation/challenge/rate-limit/gateway assertion records have TTL cleanup and explicit expiry checks. Preserve approved batch readiness and existing stock; do not run destructive seed/reset or local demo utilities against production. `scripts/maintenance/initialize_staging.py` remains explicit, scoped and empty-target-only; it is not a production migration or ordinary account provisioning path.

The private gateway authenticates the configured named operator, strips client-supplied gateway headers and signs one-use RS256 assertions with issuer/subject/audience, integer iat/exp separated by at most 60 seconds, fresh 16–200 character jti, exact method and URL path. Retries need new assertions. Keep its private signing key outside the API; the API holds a public RSA key of at least 2048 bits and binds to loopback behind the gateway. Deny direct network access. Use secure HttpOnly/SameSite=Strict host cookies, exact Origin/CSRF checks, HSTS, CSP/frame restrictions and rate limiting. Never log assertions, session cookies, credentials or enrollment/recovery fragments.

## Developer and employee account security

Retain one named routine developer per environment; do not share it. Passwords use Argon2id with mandatory authenticator MFA or a one-time recovery code. Optional user-verified passkeys remain supported. Independent Fernet keys protect TOTP secrets and recovery jobs; the first encrypts and retained keys decrypt. Removing keys requires a reviewed re-encryption/re-enrollment procedure. Keep company JWT, developer CSRF, gateway, MFA and telemetry keys independent. Local identities, keys and bootstrap authorizations are never production authority.

An authorized operator prepares an Ed25519-signed authorization containing exact environment/company/control scope, configured operator subject, unique nonce, approval reference, issue time and expiry within one hour. Password enrollment explicitly includes `authentication_method=password_totp`, name, username, independently verified recovery email and `recovery_email_verified=true`. Sign canonical payloads using `backend/modules/accounts/audit.py`; only approved public keys are configured in the API. Private approval keys remain under independent custody.

Review, then apply with an exact approved environment and a new private output path outside the repository:

```powershell
& '.\backend\.venv\Scripts\python.exe' -B scripts/provisioning/bootstrap_developer_access.py --approval-file C:\SecureHandover\approval.json --temporary-credentials
& '.\backend\.venv\Scripts\python.exe' -B scripts/provisioning/bootstrap_developer_access.py --approval-file C:\SecureHandover\approval.json --temporary-credentials --apply --confirm-environment APPROVED_ENVIRONMENT --output C:\SecureHandover\initial-credentials.json
```

Replace illustrative paths/environment with approved values. Permissions are established before output. Securely deliver the assigned username/initial password within ten minutes. It works once and grants enrollment capability only. The recipient chooses a different permanent password, verifies an authenticator, saves recovery codes and signs in separately. Setup and ordinary downloads create no privileged identity.

Exceptional recovery uses `--recover` with **two distinct configured approvers** and explicit password/TOTP scope. A replacement subject requires an expiry within 24 hours. It revokes prior factors/sessions. Ordinary password recovery preserves MFA and revokes sessions. Privileged employee/Superadmin creation still requires the verified request/approval lifecycle. Employee roles, active-status, session and last-Superadmin checks remain enforced; see INSTRUCTIONS for role permissions.

## Email, monitoring and recovery

Configure authenticated SMTP/TLS and verified senders separately for Company notifications, employee invitations/recovery and `DEVELOPER_SMTP_*` developer recovery. Supervise the worker and monitor its heartbeat. Developer forgot-password uses generic responses and encrypted queued identifiers; reset links are single-use/15-minute. Failed delivery requires a new request or explicit invitation reissue; guaranteed automatic retry is not claimed. Local mailbox transport is refused in production. Employee recovery remains synchronous and retains its existing potential timing difference.

Retain audit events/checkpoints in independently controlled append-only storage. The transactional hash chain cannot defend against an administrator replacing the entire database and checkpoint. Full-chain verification cost grows with history. Account/security mutations revalidate authority transactionally; already authorized ordinary business requests may finish after revocation.

Configure only approved fixed monitoring origins/releases. Checks/events have bounded retention and sanitized signals. Observed-check success requires 20 checks spanning an hour and is not continuous uptime. Backup verification remains unknown until independently configured. Monitor gateway rejections, schema/privilege failures, rate limits, recovery delivery and worker health without collecting arbitrary browser error payloads.

Use consistent authenticated MongoDB snapshots/backups, encryption, off-host retention and restoration drills. Keep encryption/approval keys separately under approved custody. A database backup without decryption keys cannot recover encrypted authenticator secrets. Test restoration in an isolated environment and verify inventory, orders, indexes, audit continuity and account recovery. Assign retention and incident ownership. Preserve existing verified backups; do not copy live WiredTiger files as a consistent backup.

## Release checklist / remaining prerequisites

Before deployment approve real domains/TLS, hosting/network access, private gateway policy, exact database roles/schema, independent secret custody/approvers, recovery email delivery, worker supervision, role/MFA workflows, audit/log retention, backup restoration and incident ownership. Validate actual Linux/provider/TLS/email behavior after infrastructure authorization. Local builds and acceptance do not certify a production gateway, real email delivery or penetration testing, and do not authorize deployment.
