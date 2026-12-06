# Updates

## Handover — 2026-12-07

### Added
- Separate `api/company`, `api/developer` and `api/public` HTTP boundaries, preserving existing URLs and responses.
- One sanitized root environment reference and root setup/start/stop launchers.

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

The Original Storefront design and business workflows are unchanged. No production deployment, real account creation, Git history rewrite, commit or push is part of this handover cleanup.
