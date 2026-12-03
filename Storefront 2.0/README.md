# Storefront 2.0

Independent Iraseth Pharma design alternative for owner review. Preserves the existing Flask public catalog, quotation, tracking and support contracts. No integration or deployment is authorized.

Local URL: http://localhost:3109

Use the workspace `Open-Storefront-Versions.cmd` to run all three versions with the same isolated synthetic catalog. See `Instructions/LOCAL-REVIEW.md` for setup and stopping. This application requires Node.js, its lockfile dependencies and the unchanged Company API; it is not a static HTML export.

For an already configured local environment: `npm ci`, `npm test`, `npm run build`, then `npm start -- --hostname 127.0.0.1 --port 3109`. Environment variables must be set before the build; use the review setup script to avoid accidentally targeting original services. Do not copy private runtime settings into source control.

Company content, logo and CEO image remain from the preserved source. Other healthcare photographs are illustrative licensed stock images. Locally hosted variable fonts include their OFL notices under `public/fonts`. See `Instructions/ASSETS-AND-LICENSES.md`.
