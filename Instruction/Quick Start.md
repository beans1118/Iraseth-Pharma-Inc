# Iraseth Pharma — Quick Start

## Requirements
Windows, Git, Python 3.12 (with `py` launcher), Node.js 24 with npm, and MongoDB Community Server 9.0 installed at its standard Windows location. Access to the private repository is required.

## Download
Open PowerShell:
```powershell
git clone https://github.com/beans1118/Iraseth-Pharma-Inc.git
cd Iraseth-Pharma-Inc
```

## Setup and launch
Use a fresh clone without private `.env` files. In the `Setup and Launch Scripts` folder, run `Setup-Storefront-Versions.cmd` once. It installs dependencies, prepares a separate synthetic database on port 27031 and builds the Inventory Dashboard and three Storefronts. Allow setup to finish. If Windows blocks a reviewed downloaded script, run the PowerShell setup from the repository root using:
```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ".\Setup and Launch Scripts\Setup-Storefront-Versions.ps1" -InitializeNewSynthetic
```
On subsequent runs, double-click `Open-Storefront-Versions.cmd`. If any required port is already occupied by another process, setup stops; do not terminate unrelated services.

| Application | URL |
| --- | --- |
| Original Storefront | http://localhost:3117 |
| Storefront 1.0 | http://localhost:3108 |
| Storefront 2.0 | http://localhost:3109 |
| Inventory Dashboard | http://localhost:5178 |

The setup generates synthetic staff accounts. Their local sign-in details are in `.iraseth-review/private/runtime.json` (the `accounts` and `password` fields). Keep this file private. No real email delivery is configured.

To stop the five review application processes, double-click `Stop-Storefront-Versions.cmd`. The isolated MongoDB stays running; the launcher verifies its storage on reopening. Never delete an existing database or change a shared MongoDB service to resolve a setup conflict.

## Developer Administration Portal
The source is in `developer-admin/` and `backend/`. It requires separate protected developer configuration, company-authorized enrollment and MFA; the presentation launcher does not provision or start it. See `docs/developer-admin/production-prerequisites.md` and the developer configuration examples there for the security requirements.

## Update
With no conflicting local changes:
```powershell
git switch main
git pull --ff-only origin main
```
Run `Setup-Storefront-Versions.cmd` again to rebuild the demo after an update. An existing completed demo fixture is preserved.

## What's new
- Developer Administration Portal with MFA, account recovery, account management, system activity and monitoring.
- Improved employee activation, access controls and session security.
- Two new Storefront designs, while retaining the original.
- Improved catalog presentation, customer assistance, responsiveness and accessibility.

See `CHANGELOG.md` for the summary.

## Notes
This is a local presentation environment, not production. Git distributes source code, not original databases, backups or actual accounts. The portable launcher was adapted from the previously verified local launcher; fresh Windows installation and reopening must be confirmed before it is treated as a verified handover. No data reset is authorized if setup fails.
