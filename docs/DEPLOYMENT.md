# Deployment

No production infrastructure is configured by setup or this repository handover. Obtain deployment authorization and complete the prerequisites below.

The production target is **Vercel Pro for all interfaces and both APIs, MongoDB hosting, and the existing irasethpharma.com domain**. There is no Render dependency. This repository prepares compatible packaging; it does not certify the unresolved gateway, realtime or worker architecture for release. No paid service or change to the security boundary is authorized by these settings.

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

## Vercel projects and settings

Create/configure projects only after deployment authorization. Keep automatic Production and Preview deployments disabled until the release blockers below are resolved. Hostnames below are proposed assignments under the existing domain, not provisioned DNS records. Keep the existing registrar and email MX/SPF/DKIM/DMARC records.

| Project | Root Directory | Framework/build/output | Proposed production domain |
| --- | --- | --- | --- |
| Storefront | `storefront` | Next.js; `npm ci`; `npm run build`; framework default output | `irasethpharma.com` (optionally redirect `www`) |
| Inventory | `frontend` | Vite; `npm ci`; `npm run build`; `dist` | `inventory.irasethpharma.com` |
| Developer Portal | `developer-admin` | Vite; `npm ci`; `npm run build`; `dist` | `developer.irasethpharma.com` |
| Company API | repository root | Flask; Python install/build/output defaults; `app.py:app` | `api.irasethpharma.com` |
| Developer API | repository root, separate project | Flask; same defaults; `app.py:app` | No public application origin approved; gateway routing unresolved |

Use Node **24.x** (pinned in each UI manifest/lock) and Python **3.12** (root `.python-version`). The root `requirements.txt` includes the existing backend requirements, keeping one runtime dependency source. Do not run a root npm build or a Gunicorn/Flask development-server start command on Vercel. The Flask preset turns the selected app into one Fluid function. Root `vercel.json` uses a standard 300-second duration with no beta settings, external rewrites, paid add-ons, Cron jobs or Daemons. UI configurations are read from their own roots.

Set **`IRASETH_VERCEL_SERVICE=company`** in the Company project and **`IRASETH_VERCEL_SERVICE=developer`** in the Developer API project. The root selector rejects missing/unknown services and non-production profiles; it imports only the assigned API. Existing API paths and all authentication/database checks remain in those applications. Do not select services with browser headers, URL paths or a request parameter. Neither API is embedded into the Storefront or portal.

Root `.vercelignore` and function bundle exclusions omit private dotenv, local runtime/data, keys, backups, dependencies, reports and UI sources while retaining `api/`, `backend/` and `resources/brochure/`. Each UI also excludes its private dotenv and generated dependencies/builds from CLI uploads. Use clean source builds; never upload local private files. Python packages are installed by the builder. The retained Gunicorn dependency supports existing standalone/local workflows; it is not the Vercel supervisor. Do not install the optional offline PDF renderer in runtime functions.

### Production environment assignment

Use `.env.example` only as a sanitized reference. Enter values as project-scoped settings/secrets; never copy it wholesale into every project. Enable Vercel's automatic system environment variables so its `VERCEL=1` marker is present; Company configuration skips dotenv loading there. Do not set `IRASETH_LOCAL_SYSTEM` in hosting. Configure Preview with independent isolated credentials/databases and approved origins; never connect automatic preview builds to production data or use local/bootstrap credentials in production.

| Project | Settings to inject |
| --- | --- |
| Company API | selector `company`; `APP_ENV=production`, explicit deployment/account environment, authenticated TLS `MONGO_URI` and explicit DB name; exact inventory CORS/activation origins; JWT, independent legacy seed guard values; SMTP/account SMTP; batch readiness, socket auth and existing rate/security settings; Company telemetry key |
| Developer API | Service selector: `developer`; `DEVELOPER_PROFILE=production`; independent TLS database connection, scoped database permissions, operator and gateway identities, issuer, public verification material, CSRF and MFA settings, approval configuration, verified origins, RP ID, management contacts, dedicated SMTP and monitoring configuration. |
| Storefront | server-only `CATALOG_API_BASE_URL=https://api.irasethpharma.com` and `TECHNICAL_REPORTING_KEY`; public `NEXT_PUBLIC_STAFF_LOGIN_URL=https://inventory.irasethpharma.com`; `NEXT_TELEMETRY_DISABLED=1` |
| Inventory | public build-time `VITE_API_BASE_URL=https://api.irasethpharma.com`; no API secrets |
| Developer Portal | no backend credentials or signing keys in the build; same-origin `/developer-api` remains the required API path |

The template proposes pool maxima of 10/minima of 0 for each API. Developer pool settings are optional and retain the old local defaults (100/0) when omitted. Size Atlas connection capacity for **all** function instances, projects and the worker; a pool limit is per instance, not global. Select a function region close to MongoDB after confirming availability/cost. Do not migrate schema or create accounts during build/startup. Prepare roles/indexes/readiness separately with independently authorized credentials.

### Unresolved production release requirements

- **Developer gateway:** portal SPA routes and security headers are prepared, but `/developer-api` deliberately does not fall back to HTML or forward anonymously. No production signer or loopback bypass is implemented. Vercel Authentication with **All Deployments** protects production and generated URLs at no additional protection charge, but its access gate is not a verified named-operator identity for the application. Shared links, exceptions and automation bypasses must not become operator authority. An approved identity-verifying server gateway must preserve one-use RS256 assertions and key separation. Replacing the Developer API's loopback-only ingress with service-to-service HTTPS is a material security decision requiring owner approval. Keep MFA, CSRF/Origin/cookies, replay checks and exact DB allowlists. Protect all portal/API deployment aliases, not only custom domains. Monitoring currently cannot authenticate to private hosted targets and must be addressed with the gateway, without exposing sensitive health data.
- **Socket.IO:** the Flask-SocketIO implementation remains intact and Vercel now supports it. Rooms/broadcasts are process-local; a single project/function is not a single guaranteed instance. A reviewed shared pub/sub service and authenticated client reconnect/rejoin/state refresh are required; WebSocket transport is needed. Connections end at the function duration limit. No broker, new charges, polling replacement or disabled authorization has been introduced.
- **Workers/email/telemetry:** the recovery worker still polls every second, processes encrypted queued identifiers and maintains the heartbeat required for recovery availability. It cannot be replaced by a once-per-minute Cron job without changing timing/heartbeat behavior. Vercel Daemons are public beta and bill allocated memory even while idle; no Daemon or separate paid host is configured. Thread-pool email and the in-memory telemetry thread are not durable after a function responds. An approved execution/outbox design must preserve async response semantics, encrypted recovery and DB restrictions; increasing function duration alone does not solve this. No startup/scheduled job has been added that could send mail or touch production data.
- **Large responses/backups:** the 14.2 MB brochure stays a staff-authorized Flask `send_file` response, which already uses file iteration. Vercel Python supports streaming; verify end-to-end download streaming/headers on the authorized hosted environment before release (buffered responses are limited to 4.5 MB). Keep large JSON pages within that bound; the public catalog already paginates. Do not publish protected PDFs in a public directory or silently truncate results. Filesystem backup creation/download cannot rely on ephemeral function storage. Batch mode already blocks legacy backup creation; retained downloads and independent backup/restore still need approved protected durable storage.
- **Networking/cost:** confirm trusted proxy hops/header sanitization before retaining `TRUST_PROXY_COUNT=1`; test real client-IP rate-limit behavior. Atlas IP restrictions need reviewed egress for both APIs and the worker. Vercel Static IPs currently cost $100/project/month plus transfer; coverage for the worker must be confirmed. Do not replace allowlisting with unrestricted Atlas access. Shared pub/sub, durable storage, SMTP and any continuous worker may add costs; obtain owner approval before enabling them. Vercel Pro and MongoDB alone do not resolve these requirements.

Sources checked December 7, 2026: [Flask](https://vercel.com/docs/frameworks/backend/flask), [Python packaging/streaming](https://vercel.com/docs/functions/runtimes/python), [function limits](https://vercel.com/docs/functions/limitations), [WebSockets](https://vercel.com/docs/functions/websockets), [deployment protection pricing](https://vercel.com/docs/deployment-protection/usage-and-pricing), [Passport identity](https://vercel.com/kb/guide/vercel-passport), [Daemons limits](https://vercel.com/docs/daemons/limits), [Static IPs](https://vercel.com/docs/networking/static-ips). Pricing/availability must be reconfirmed before purchase.

For targeted offline verification of this preparation only, run `backend\.venv\Scripts\python.exe -B scripts/verification/check_vercel_preparation.py`, then `node scripts/verification/check_vercel_packaging.cjs` (uses the existing frontend install), and the Developer Portal build with `npm run build` in `developer-admin/`. The selector checks use fake application modules and no database/network. These checks do not replace authorized hosted ingress, realtime, streaming, SMTP or worker verification.

## Standalone runtime reference (not Vercel launch commands)

Use Node 24 and Python 3.12. On Linux, from repository root with a managed virtual environment:

```sh
python -m pip install -r backend/requirements.txt
gunicorn --config backend/gunicorn.conf.py api.company.app:app
gunicorn --bind 127.0.0.1:5022 --workers 1 --threads 8 api.developer.wsgi:app
python scripts/workers/developer_worker.py
```

These retained commands describe the existing process model; they do not configure another production provider or resolve the Vercel release blockers. Standalone processes need independent supervision. Company Gunicorn changes to repository root and keeps the backend import path available through the API package. It uses one gthread worker/eight threads, creates MongoClient after fork and does not preload. Socket.IO rooms remain process-local: additional workers/instances require a reviewed shared queue. Flask development servers and the local signed Vite gateway are local only.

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
