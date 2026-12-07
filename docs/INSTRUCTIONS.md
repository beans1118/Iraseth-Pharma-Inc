# Instructions

Use Windows 10/11, **Python 3.12.x** with pip/venv, **Node.js 24.x** with npm, **MongoDB Community Server 7+**, and **Git for Windows**. Put `mongod.exe` on PATH or install it under Program Files. The shared MongoDB Windows service is not used by local setup.

Repository: [beans1118/Iraseth-Pharma-Inc](https://github.com/beans1118/Iraseth-Pharma-Inc).

```powershell
git clone https://github.com/beans1118/Iraseth-Pharma-Inc.git
cd Iraseth-Pharma-Inc
git pull --ff-only origin main
.\scripts\local\Setup-System.cmd
.\scripts\local\Start-System.cmd
```

For an existing clone, open the repository root, preserve uncommitted work and pull before setup. The three CMD files now live in `scripts/local/` as optional utilities. They can be double-clicked from there; run them in a terminal when diagnosing errors. The setup script can also be invoked directly: `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\local\Setup-System.ps1`.

Setup installs production Python dependencies and the application lockfiles, builds all three interfaces, generates independent private configuration, and initializes a unique company/control database pair on a checkout-owned MongoDB replica set. It never resets data, creates accounts/products, imports historical catalog data or writes original `iraseth`/`iraseth_dev` databases. Stop applications before repeating setup to rebuild updates.

| Application/service | URL |
| --- | --- |
| Original Storefront | http://localhost:3107 |
| Inventory Dashboard | http://localhost:5176 |
| Developer Portal | http://localhost:5182/login |
| Private Company API health | http://localhost:5018/api/health |
| Private Developer API liveness | http://localhost:5022/health/live |

Services bind to `127.0.0.1`. Use **localhost** in the browser for the portal's secure cookies. The portal supplies its local gateway assertion; direct administrative requests to the Developer API are rejected. MongoDB selects a free isolated port from 27032–27039. Its exact port, database names and storage live in private `.local-system/runtime.json`.

## Manual local startup

Complete setup once before starting individual services; it installs dependencies, prepares the replica set and generates private settings. Existing installations keep their data and credentials. Do not rerun setup merely to start the system.

Use **seven separate PowerShell terminals**. Start each terminal in the repository root (for example, `Set-Location 'C:\path\to\Iraseth-Pharma-Inc'`). Run MongoDB first, then the APIs, worker and interfaces below. Each code block starts from that root; directory changes are explicit. If Windows restricts scripts, launch a PowerShell session with `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned`; keep the organization's execution policy.

**MongoDB - repository root:**

```powershell
& '.\backend\.venv\Scripts\python.exe' -B .\scripts\local\local_system.py mongo
```

This starts only the checkout-owned `mongod.exe` in the background, verifies its storage, loopback binding and single-member `rs0` replica set, then returns. It uses the exact executable, storage and free port recorded by setup in `.local-system/runtime.json` (27032-27039), with `--dbpath`, `--bind_ip 127.0.0.1`, `--port`, `--replSet rs0`, `--logpath` and `--logappend`. Do not substitute the shared Windows MongoDB service or an unrecorded bare `mongod` process: provisioning verifies checkout ownership. MongoDB logs are in `.local-system/logs/mongo-server.log`.

**Company API - repository root:**

```powershell
. .\scripts\local\Use-LocalEnvironment.ps1
& '.\backend\.venv\Scripts\python.exe' -B .\scripts\local\local_system.py company
```

**Developer API - repository root:**

```powershell
. .\scripts\local\Use-LocalEnvironment.ps1
& '.\backend\.venv\Scripts\python.exe' -B -m api.developer.app
```

**Developer recovery/monitor worker - repository root:**

```powershell
. .\scripts\local\Use-LocalEnvironment.ps1
& '.\backend\.venv\Scripts\python.exe' -B .\scripts\workers\developer_worker.py
```

**Inventory Dashboard - `frontend/`:**

```powershell
Set-Location .\frontend
. ..\scripts\local\Use-LocalEnvironment.ps1
npm.cmd run dev -- --port 5176 --strictPort
```

**Developer Portal - `developer-admin/`:**

```powershell
Set-Location .\developer-admin
. ..\scripts\local\Use-LocalEnvironment.ps1
npm.cmd run dev -- --port 5182 --strictPort
```

**Storefront - `storefront/`:**

```powershell
Set-Location .\storefront
. ..\scripts\local\Use-LocalEnvironment.ps1
npm.cmd run dev -- --hostname 127.0.0.1 --port 3107
```

`Use-LocalEnvironment.ps1` validates this checkout's local profile, database scope and private configuration, filters inherited production/legacy variables using the same rules as the launcher, and imports settings into the current terminal without printing secrets. It preserves the private signed local gateway, MFA, account provisioning and mailbox settings. Do not display/export the runtime or use these terminals for production. It does not start services, build, seed or create accounts. Manual Storefront startup uses development mode so current source is served without requiring a production rebuild.

The API/worker/UI commands run in the foreground. Stop them with **Ctrl+C in their own terminals**, in reverse order; then run `.\scripts\local\Stop-System.cmd` from the repository root to stop the recorded MongoDB process. The utility manages only processes it recorded; it does not stop manually started API/worker/UI processes. Do not mix manual and full `Start-System.cmd` startup on occupied ports. For full optional utility operation use `.\scripts\local\Start-System.cmd` and `.\scripts\local\Stop-System.cmd`; Start serves the last built Storefront, so after Storefront source changes build it from `storefront/` with the local environment imported (`npm.cmd run build`) before using that utility. It does not rebuild automatically.

Accounts/data survive restart and repeat setup. Existing private `.env` files are preserved. Do not copy `.local-system` between checkouts: it is tied to an exact checkout path. No Customer Messages inbox, customer chat/contact form or tracking communication request is available. Quotation requests (including quotation notes), My Order, reference status/milestones, order handling and company phone/address/map links remain available. Historical messaging records remain in MongoDB; no collection, document or index is dropped. Startup no longer creates/requires messaging-only indexes.

## Authorized developer provisioning

The existing model permits **one individually named routine operator per environment**. Do not share that identity. Setup grants no developer access, and no public registration/access-request mechanism exists.

Run setup/start. An authorized operator independently verifies the intended developer's recovery email and records an approval reference. From the repository root, replace these synthetic example values with the approved identity:

```powershell
& '.\scripts\provisioning\Provision-Local-Developer.cmd' --authorize-local --email-verified --name 'Synthetic Developer' --username synthetic.developer --email synthetic.developer@example.invalid --reference LOCAL-APPROVAL-001
```

The local utility verifies the exact checkout, local profile, database scope, replica membership, MongoDB storage/process and named enrollment authorization. It signs with the private local approval key and refuses duplicate initial enrollment or production targets. The printed `.local-system/initial-credentials-*.json` location is protected; securely deliver its username and initial password to the intended recipient. Never put credentials in Git, ordinary email, tickets or reports. Dispose of the handover file after confirmed delivery under your credential policy.

First login:

1. Open the portal and enter the assigned username/initial password within **ten minutes**. It works once.
2. Choose a different, unique permanent password of **14–128 characters**.
3. Scan the QR code in an authenticator app or enter the secret manually; submit its current six-digit code. No physical security key is required.
4. Save the ten one-time recovery codes privately. They appear once. Enrollment creates no fully authenticated session.
5. Sign in again with the permanent password and a fresh authenticator code. Enrollment consumes its TOTP time step, so wait for the next code if needed. Each recovery code works once as a substitute second factor.

**Forgot Password** queues a generic-response, one-use 15-minute reset link. Password reset retains MFA and revokes sessions. Local mail goes only to `.local-system/mailbox`; actual delivery is disabled. The background worker processes developer recovery. Security settings support password changes, authenticator replacement, code regeneration, session revocation and optional passkeys with fresh verification.

Expired/consumed initial credentials, interrupted enrollment or loss of every recovery factor require **two distinct company approvals** through the exceptional recovery process in DEPLOYMENT. Local setup generates one approval key; a separately controlled second approver is required for exceptional recovery. Never reset the database or weaken the approval threshold to replace an operator. A new disposable checkout can be used for a separate demonstration.

## Employee accounts and business access

Developer and employee identities are separate. Use **Account Management** for employee invitations, edits, activation, recovery and disablement. Employees set their own passwords through one-use activation links. The first and subsequent Superadmins use **Privileged Requests**: record the company request, independently verify it, approve with evidence, then provision. Ordinary employee creation cannot bypass this approval.

| Employee role | Permissions |
| --- | --- |
| Superadmin | Employee administration and all permitted operational actions |
| Admin / Board Admin | Read-only oversight; no product or stock mutation |
| Sub-Admin | Authorized operational product, stock and inquiry/order work; no privileged account administration |

The backend enforces role, active-account, last-Superadmin and session safeguards. Products start with zero stock; genuine SKU/unit confirmation and approved batch readiness remain necessary for stock operations. Use the existing product, inventory, inquiry/order and invoice screens; do not seed or reset the database to populate the catalog.

**System Monitoring** shows fixed service checks and sanitized incidents; observed-check availability is not continuous uptime. **System Activity** shows audit records. **Maintenance** records notices and diagnostics and does not authorize destructive work or deployment.

## Configuration and maintenance

The sole `.env.example` is a sanitized deployment reference. Normal local setup generates private service settings automatically; no manual multi-file environment setup is required. Browser variables contain public origins only. Production secrets are independently injected per service; see DEPLOYMENT. Legacy actual private files are retained in place and ignored, but unified local operation uses its own runtime.

Production Python dependencies are in `backend/requirements.txt`. Optional offline PDF maintenance uses `scripts/brochure/requirements.txt`. Application manifests/lockfiles retain TypeScript/Vite/Next build dependencies. Test source, fixtures, test-only manifests and historical evidence are held in the protected external test archive with a restoration guide; the handover runtime does not depend on them.

For a local backup, stop the system, copy `.local-system` to protected storage and verify hashes. Never commit it or copy live WiredTiger files as a consistent backup. Restore to the same checkout path while stopped, retain ownership, then verify saved data/MFA. Preserve existing `backend/backups` and original database backups. Production backup/retention and restoration procedures are in DEPLOYMENT.

Common troubleshooting:

- **Missing software:** install the versions above. Setup tries `py -3.12` and the standard per-user Python 3.12 path. An incompatible existing virtual environment is preserved; use a new clone.
- **Port conflict:** resolve it or stop the other checkout through its own launcher. No unrelated process is killed.
- **Blocked download:** allow npm/PyPI access and repeat setup; lockfiles are retained.
- **Service unavailable:** inspect `.local-system/logs`, correct the cause and run Start again. Never delete database storage to repair startup.
- **Moved checkout:** preserve the old runtime/backups and use a fresh clone/setup at the new path.
- **Production/staging shell:** local launchers refuse those profiles; use a separate local terminal.
- **Account unavailable:** use authorized recovery. Setup never overwrites an identity.

A person controlling local source code/database can modify that local environment. Local identities/keys are never trusted as production identities.
