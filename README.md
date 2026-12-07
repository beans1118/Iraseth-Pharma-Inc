# Iraseth Pharma

The Original public Storefront, employee Inventory Dashboard and restricted Developer Administration Portal, backed by separate Company and Developer Flask APIs.

Use Windows 10/11, Python 3.12, Node.js 24/npm, MongoDB Community Server 7+ and Git. Manual startup commands are in [Instructions](docs/INSTRUCTIONS.md#manual-local-startup). Optional utilities, from the repository root:

```powershell
.\scripts\local\Setup-System.cmd
.\scripts\local\Start-System.cmd
# Stop this checkout's services:
.\scripts\local\Stop-System.cmd
```

Open the [Storefront](http://localhost:3107), [Inventory Dashboard](http://localhost:5176) or [Developer Portal](http://localhost:5182/login). Customer messaging is removed; quotation requests, My Order, tracking and company contact details remain. Setup prepares an isolated local database and private configuration; it creates no accounts. Developer access requires authorized individual provisioning and MFA.

Applications live in `frontend/`, `storefront/` and `developer-admin/`; HTTP entry points/routes in `api/`; shared business/security services in `backend/`; required assets in `resources/`; supporting utilities in `scripts/`. Actual credentials, database files and backups are private and excluded from Git. Production requires independently authorized HTTPS/private gateway, database roles and managed secrets.

- [Instructions](docs/INSTRUCTIONS.md): clone/pull, setup, account provisioning, operation and troubleshooting.
- [Deployment](docs/DEPLOYMENT.md): Vercel Pro project settings, MongoDB configuration, security and remaining release blockers. The production target uses the existing irasethpharma.com domain and has no Render dependency.
- [Updates](docs/UPDATES.md): final application selection, improvements and repository restructuring.
