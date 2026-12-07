# Updates

## Handover — 2026-12-07

### Added
- Separate `api/company`, `api/developer` and `api/public` HTTP boundaries, preserving existing URLs and responses.
- One sanitized root environment reference and optional setup/start/stop launchers under `scripts/local/`.

### Improved
- Original Storefront renamed to `storefront`; Inventory Dashboard and Developer Portal remain `frontend` and `developer-admin`.
- Business/security services remain in backend. Required brochure/company assets are under resources; provisioning, workers and maintenance utilities are under scripts.
- Instructions consolidated into INSTRUCTIONS and DEPLOYMENT. Historical documentation/resources and verified automated tests are archived outside the handover source.

### Security
- Preserved independent developer/employee identities, one named routine developer per environment, signed operator-controlled provisioning, Argon2id, mandatory password MFA, encrypted secrets, recovery codes, optional passkeys, audit logging and rate limits.
- Initial developer passwords expire after ten minutes, work once, and require a different permanent password plus authenticator enrollment before full sign-in. Setup creates no accounts.
- Local MongoDB remains isolated and loopback-only; production requires separate credentials, authenticated TLS database roles and a private HTTPS gateway. Actual local email delivery is disabled.

### Fixed
- Updated API imports, WSGI entry points, resource paths, launcher paths and deployment commands for the final structure.
- Verified process ownership and Windows process-exit handling for safe stop/restart.

### Removed
- Alternative Storefronts, comparison launchers, duplicated instructions, obsolete environment examples, test-only dependency declarations and generated development output from handover files, with verified external preservation where required.
- Unused eventlet; the retained Socket.IO implementation explicitly uses threading.

## Final adjustments - 2026-12-07

- Removed Customer Messages navigation/inbox and the obsolete customer-support entry from the Inventory Dashboard, plus their components/styles.
- Removed Storefront chat, contact message form and tracking communication forms/buttons. Quotation requests/notes, My Order, reference tracking, company contact information and unrelated customer workflows remain.
- Removed dedicated customer/staff support and communication-request API routes and messaging-only index declarations. Existing database records, collections and indexes are not deleted.
- Moved the three root CMD launchers to `scripts/local/`, updated their relative paths, and documented separate manual commands for all seven services. Added a validated local environment importer and a MongoDB-only startup action to retain provisioning's process ownership checks.
- Fixed retained Windows process handles being mistaken for running services after exit; live process identity mismatches still refuse termination.
- Preserved security, private configuration and developer/employee account provisioning. Commit `9afcb6781dc3ffbbfb978e83f42b9a6fec6cd43a` remains in history; these adjustments stop before a new commit or push.

Targeted verification covers both affected interfaces' TypeScript checks, removed messaging APIs/UI, retained tracking/privacy and quotation validation, employee/private-gateway checks, all seven manual startup commands, and live/exited/mismatched process ownership. Only the affected Storefront is rebuilt for the optional Start utility. Existing messaging records and private configuration are compared without modification. Previous full regression/build/archive results are reused; no full regression, all-application build, archive verification, production deployment or real account creation is part of these adjustments.
