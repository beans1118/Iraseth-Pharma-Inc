# Final cleanup report

> Current status: owner-authorized legacy retirement is complete locally. All 60 obsolete tracked paths were retired, including preservation of the original ISO graphic under docs/company-source/. Only backend/, frontend/ and storefront-next/ remain as active applications. See [Authorized legacy retirement](#authorized-legacy-retirement) for final measurements and validation. Earlier sections record prior audit decisions and measurements.

29 November 2026, Asia/Manila. Branch **main**; initially clean (398 tracked files; no staged, unstaged or nonignored untracked work). **Local work only: no commit, push, merge, deployment, Git history operation, collection/database drop or existing-database write.**

## Outcome and boundary

Company setup now starts with zero products. Manual Add/Edit Product remains the existing authenticated Inventory Dashboard workflow, backed by Flask and the same MongoDB products collection. Next.js is the only active public storefront.

**Full legacy retirement remains pending.** The prior audit could not establish external static-host ownership. The owner answered "Still hosted or unknown; retain the affected files." This is an explicit retention instruction. Under that instruction and the uncertain-deletion rule, all 61 connected legacy files remain byte-identical; no external host or URL was changed. The repository has no current-app runtime dependency on them (including 20 checked Next build traces), but that does not establish external retirement. This is a bounded safe cleanup, not a claim that all requested folder removal is complete.

## Audit, classifications and exact changes

Reviewed the complete tracked tree, Git index/worktree, nonignored untracked paths and ignored-file inventory; measured all directory/file sizes. Read the prior cleanup audit/report, brochure and existing-product integration reports, developer setup and deployment plan. Traced backend routes/imports, editor fields, public API, CSS/JS/assets, package scripts, tests, deployment roots and documentation links. The initial sandbox-denied pytest cache was subsequently inspected with approved read access (8,429 bytes).

The [complete path classification](FINAL-CLEANUP-FILES.tsv) lists every source file retained or removed and its reason. The ignored full-disk inventory and hashes are local evidence in `test-results/final-cleanup-baseline.json`; no copied checkout or backup was created.

| Classification | Paths / decision |
| --- | --- |
| KEEP | `backend/`, `frontend/`, `storefront-next/`, lockfiles, tests, environment examples, handover/deployment/source evidence; exact paths in the inventory. |
| SAFE TO DELETE | **Removed exactly `backend/seed.py` and `backend/products_seed.json` (8,042 bytes).** No runtime/test consumer; the script deleted all products and replaced them with blank demo placeholders. Both were tracked and unchanged before removal. No seeder was executed. |
| REQUIRES MIGRATION ? resolved | Shared local-target constants/validation moved from brochure reconstruction into `backend/tools/local_target.py`; environment setup and account bootstrap now use the independent helper. The historical importer re-exports it for retained consumers/tests. |
| UNCERTAIN ? retained | `storefront/`, `site/`, root `admin.html`, `js/`, `css/`, `assets/`, `legacy-storefront/data.js`: connected old build/admin/static-host group; owner instructed retention because hosting is still active or unknown; old hash URLs remain unresolved. |

Other reviewed material remains for verified consumers: protected brochure routes/services, approval and provenance tests, offline tools, canonical PDF, manifests, reviewed galleries/source images and historical transaction/import evidence. The optional reconstruction tool remains outside normal setup/startup. No importer test was removed. Historical reports are marked as superseded instructions; current handover links point here.

Legacy logos were checked by SHA-256 against active Next assets; they match byte-for-byte. CEO PNG encodings differ, but decoded RGBA SHA-256 matches (`b546a5d597a1613d083597717de85fa475fdfe90a05d25aca49517811d71c124`). The ISO graphic is legacy-only source evidence and remains with that group. No required media was removed or relocated, so no public asset URL migration was necessary.

## Setup and manual entry

- `scripts/setup-local.ps1` retains Node/Python/dependency checks, missing-environment setup, target validation, status and explicit apply. Normal setup is read-only for MongoDB. `-Apply` now approves only batch readiness in an empty local database, with zero products and no accounts/stock/import events. Repeat apply is a no-op; occupied targets are preserved; `iraseth_dev` is always read-only. No startup command imports products.
- `configure_local.py` and account bootstrap no longer import brochure reconstruction. Existing private environment files remain unchanged. The old reconstruction and existing approval APIs are retained capabilities, not setup requirements or a separate catalog.
- The unchanged product editor supports name, ID/SKU, category, unit, optional brand/manufacturer/model/description, separate feature and specification fields, and up to eight validated/reorderable images. Creation requires no barcode or selling price; images/brand/manufacturer remain optional. New stock starts at zero; public visibility/prices, provisional SKU/unit confirmation, receiving, reservations, employee permissions and invoice pricing retain their existing rules.
- The dashboard now shows **No products yet** for an empty database and distinguishes a search with no matches. The public empty catalog already shows **No products published yet**, without a connection error.
- VS Code now excludes ignored test results, browser reports, coverage and provider output as well as dependencies/caches. Existing `.gitignore` already covers these; no extra ignore change was needed. No node_modules, virtual environment, private settings or existing ignored checkout was deleted.

## Database audit and separate proposal

Configured local database: **iraseth_dev**. Before/after direct read-only audits match **all 27 collections, their index definitions and all 128 complete product records**; see [sanitized preservation evidence](FINAL-CLEANUP-VERIFICATION.json).

The three original IDs `MED-001`, `MED-002`, `SMP-001` and one additional manually created product remain. Exactly **124 brochure candidates** were identified using source hash + manifest candidate ID + matching source identity, with no uncertain provenance records. They have zero stock and no transaction references, but **127 catalog audit events** refer to them. Hard deletion would leave those references and old URLs unresolved. Exact IDs, names, stock and reference counts are in [the candidate CSV](FINAL-DATABASE-CANDIDATES.csv); the [separate database proposal](DATABASE-CLEANUP-PROPOSAL.md) recommends considering audited hiding before physical deletion. **No existing record, publication field, stock, account, order, invoice or audit was modified.**

## Verification

| Check | Baseline | Final |
| --- | --- | --- |
| Backend, isolated `iraseth_test` on disposable rs0 port 27028 | 233 passed, 175.92 s | 233 passed, 174.51 s; none deselected |
| Local setup safety/integration | 30 passed | 38 passed, 6.02 s (adds empty preview/apply/repeat, occupied-data preservation, exact-target confirmation and real Flask startup/public-zero response) |
| Dashboard mapping/deployment checks; TypeScript/Vite build | Passed | Passed; rebuilt after empty-state edit |
| Next npm test, typecheck and production build | Passed | Passed; 20 traces have zero legacy runtime dependencies |
| Current browser UAT | Existing historical evidence reviewed | **15 scenarios passed**, zero issues/runtime errors |
| Fresh empty database / normal local ports | Not previously run in this task | **2 browser check groups passed** on Flask 5000, Vite dev 5173, Next 3000, new disposable `iraseth_local_handover_*` database on 27028 |
| Status and preservation | Clean tree recorded | `-Database iraseth_dev -Status -SkipDependencies` returns legacy-read-only / 128 products; HEAD/index entries, 3 private env files, 61 legacy files unchanged; `git diff --check` passes |

Browser UAT verifies authenticated create/edit, two actual image uploads and primary reorder, structured details, publication, search/categories/brands/stock/pagination, receipts, inquiries and tracking, ownership verification, order approval/reservations/FEFO fulfillment, customer chat, explicit invoice prices/issue/void, cancellation, analytics, roles and mobile layouts. The separate empty run starts with API total zero, verifies both empty screens, creates the first product through a real Sub-Admin login and confirms Inventory/API/Next details with no price/barcode/image/brand/manufacturer inputs. Existing unpriced/zero-stock and provisional identity safeguards remain enabled; real brochure provenance/identity/inventory coverage remains in the full backend suite.

Initial sandbox attempts failed only because esbuild could not access parent directories; approved local reruns passed. The first new setup fixture asserted MongoClient's address before lazy connection; adding a ping corrected the test preflight, then all 38 passed. No application validation or tests were disabled. Browser writes were strengthened to require the separate disposable endpoint and sanitized example settings, never private `.env.test`.

Full local logs/results remain under ignored `test-results/final-cleanup-*`. Browser scenarios used a memory mailbox; **external SMTP, Atlas/cloud hosting/DNS, real staff acceptance and old static-host retirement were not tested**. The older `test:browser` runner targets a superseded screen and was not run; the current `local-uat.mjs` was run instead. Task-owned preview servers and disposable MongoDB were stopped; their disposable data remains ignored on disk, with no database/collection drops.

## Size and remaining work

Initial versioned source: **28,369,128 bytes / 398 files**. Final reviewable source (remaining tracked + nonignored new files): **28,431,966 bytes / 405 files**. Removed obsolete seed inputs: **8,042 bytes**. Net source change: **+62,838 bytes** from the safety tools, tests, exact inventories and reports; **there is no net source-size reduction yet**. The 61-file legacy group (**1,895,373 bytes**) is explicitly retained by the owner while hosting remains active or unknown, rather than being counted as removed.

Initial full local tree including Git, installed dependencies and ignored artifacts: **4,571,638,190 bytes**. Final measured full tree: **4,800,115,297 bytes**; change **+228,477,107 bytes**, primarily generated builds and new disposable regression data. Byte counts are logical file sizes, not allocated disk usage; generated files can vary between runs. The same protected pytest cache was included in both counts after separate read-only inspection.

Large existing ignored test checkouts/database files (`test-results/`, initially 3,660,129,992 bytes), node_modules, virtual environments and caches remain. They were identified separately and excluded from editor/search; no size reduction is claimed from removing working dependencies. Git history was not repacked or modified. Brochure review media and failed/successful historical evidence retain consumers or unresolved retention decisions.

To finish whole-folder simplification, confirm the retired static site's publish roots and hash-URL/bookmark policy, then retire its connected source/admin/output group together and recheck assets/tests. Do not run the old storefront build: it clears/recreates `site/`. Existing brochure approval APIs/tested tooling could be retired only as a separately scoped migration of their consumers and evidence. Current staging guidance remains for a future separately authorized deployment; this task exercised no provider account.

## Complete local Git status

```text
 M .vscode/settings.json
 M DEVELOPER-SETUP.md
 M README.md
 M backend/README.md
 D backend/products_seed.json
 D backend/seed.py
 M backend/tools/browser_qa_server.py
 M backend/tools/configure_local.py
 M backend/tools/create_local_test_accounts.py
 M backend/tools/setup_local_catalog.py
 M docs/GITHUB-REVIEW-CHECKLIST.md
 M docs/LEGACY-CLEANUP-AUDIT.md
 M docs/LOCAL-SETUP-REPORT.md
 M docs/README.md
 M docs/REPOSITORY-CLEANUP-REPORT.md
 M frontend/src/ProductCatalog.tsx
 M scripts/setup-local.ps1
?? backend/local_setup_tests/test_empty_setup.py
?? backend/tools/audit_catalog_readonly.py
?? backend/tools/local_target.py
?? backend/tools/setup_local_empty.py
?? docs/DATABASE-CLEANUP-PROPOSAL.md
?? docs/FINAL-CLEANUP-FILES.tsv
?? docs/FINAL-CLEANUP-REPORT.md
?? docs/FINAL-CLEANUP-VERIFICATION.json
?? docs/FINAL-DATABASE-CANDIDATES.csv
```

The index remains unchanged and nothing is staged. This bounded change is **suitable for a reviewed source commit after owner review**, with the tests and limitations above; **full repository retirement and production readiness are not established**. No commit/push/deployment was performed or is authorized by this report.


## Legacy retirement proposal from the continuation audit

29 November 2026, Asia/Manila. **Proposal only; zero files deleted in this continuation.** The earlier sections describe the first cleanup pass and its measurements. Existing uncommitted source changes and all private settings were preserved. No commit, push, deployment, Git reset/clean/history change, database drop or modification of pre-existing database records occurred.

### Publishing configuration and remaining hosting risk

The live [GitHub repository metadata](https://api.github.com/repos/beans1118/Iraseth-Pharma-Inc) returned `has_pages: false`, `homepage: null`, and default branch `main`. [Actions workflows](https://api.github.com/repos/beans1118/Iraseth-Pharma-Inc/actions/workflows) returned zero; [recorded deployments](https://api.github.com/repos/beans1118/Iraseth-Pharma-Inc/deployments?per_page=20) returned an empty list. [Public branches](https://api.github.com/repos/beans1118/Iraseth-Pharma-Inc/branches?per_page=100) contained only `main` and `review/iraseth-phase7`; remote main matches local HEAD `b48bf84fbcc75d0e8be5c36aef33c76554a349d3`. The Pages settings endpoint and `https://beans1118.github.io/Iraseth-Pharma-Inc/` returned 404. These checks rule out a currently enabled GitHub Pages site on this repository; the 404 alone would not establish that.

No `.github` workflow, `CNAME`, `.nojekyll`, root Vercel/Netlify/Firebase/Render manifest, or Pages deploy script exists in the working source or locally reachable history. Deployment metadata in the ignored source copies also contains only the dashboard/Next Vercel configurations. No Git fetch or remote change was performed. Public API responses are retained locally in `test-results/retirement-public-hosting-checks.json`.

The current deployment configurations independently target `frontend/dist`, the Next framework under `storefront-next`, and Gunicorn in `backend`; the backend's repository-root packaging retains `docs/brochure`, not the legacy website. Neither active client nor Flask imports/serves the old group. All 20 Next file traces resolve without it. The only old-path reference in current executable source is the historical provenance comment in `storefront-next/lib/content.ts`.

**Other hosting remains unresolved.** GitHub metadata cannot establish Netlify/Vercel/Render account settings, manually uploaded static copies, a different repository, company DNS, direct asset consumers, or existing employee bookmarks. No actual legacy domain or provider project was discovered. The owner's instruction to retain affected files therefore remains in force. Authenticated provider settings or a company-host/domain inventory are needed before complete retirement; no new account connection is required for the completed public GitHub checks.

### Complete conditional legacy retirement list

All 61 paths below are independent of the current applications. Their internal dependencies require coordinated retirement; they are not individually cleared for deletion merely because Next.js is independent.

| Directory or file | Files | Bytes | Evidence and retirement condition |
| --- | ---: | ---: | --- |
| `storefront/` | 34 | 480,669 | Old Vite/React/HashRouter implementation. `package.json` runs Vite then `scripts/copy-admin.mjs`; `vite.config.js` uses `base: './'`, `outDir: '../site'`, `emptyOutDir: true`. Retire the external build/publish job and hash URLs first. Its template README is the separately low-risk candidate below. |
| `site/` | 16 | 977,358 | Generated HTML loads the checked-in `static/index-CmN22FRi.js` and `index-CFDRxSQq.css`; copied admin references its own scripts/styles/assets. Keep until the publish directory and direct URLs are retired. Never run the old build during this audit. |
| Root `admin.html` | 1 | 12,569 | Old Header/Footer link to it; the copy script packages it into `site/`. Confirm the real employee-dashboard host and old login/bookmark retirement. |
| `js/` | 4 | 61,637 | Root/copied admin loads config, mock backend, API and admin scripts; copy script copies the directory. Retire both admin entrypoints first. Mock fallback can contain browser-local data; source retirement does not migrate it. |
| `css/` | 1 | 27,519 | Root/copied admin stylesheet and copy input. Keep while either admin entrypoint is supported. |
| `assets/` | 4 | 333,541 | Root admin logo and copy inputs. Next has its own logos/portrait; direct old asset URLs remain unknown. Preserve the unique ISO source graphic as reference evidence before deleting its copies. |
| `legacy-storefront/data.js` | 1 | 2,080 | No active-app import. It retains `fmtPHP`, which old admin uses while loading a missing `js/data.js`. This is an existing broken legacy chain; keep the evidence until that admin is retired or separately repaired. |
| **Total** | **61** | **1,895,373** | **Conditional only; nothing removed.** |

Before the complete list can be approved: confirm every legacy host/publish root; decide old URL/bookmark behavior; update current provenance references; and migrate one canonical ISO graphic to `docs/company-source/iso_logo.png` as reference media. Its SHA-256 must remain `00d2609eb042f906dcbe2316d45697e128524cc4c872955d2fd13c239bb07c41`. This migration is proposed, not performed. Keeping that 38,086-byte original makes the maximum net legacy reduction **1,857,287 bytes**, before documentation changes. Next logos are byte-identical to their old copies; the CEO PNG has identical decoded pixels despite different encoding. Active Next assets stay at their current paths.

Old `/#/catalog`, `/#/mission` and `/#/locations` correspond to `/products`, `/mission-vision` and `/contact`; other company pages have current equivalents. Hash fragments never reach the server, so a server redirect alone cannot translate those bookmarks. Root/site `admin.html` needs the actual employee-app destination, not an invented company URL. Do not change hosting, create redirects, or remove sources as a side effect of approving cache cleanup.

Exact complete conditional list:

```text
admin.html
assets/ceo.png
assets/iso_logo.png
assets/logo-mark.png
assets/logo.png
css/styles.css
js/admin.js
js/api.js
js/config.js
js/mock-backend.js
legacy-storefront/data.js
site/admin.html
site/assets/ceo.png
site/assets/iso_logo.png
site/assets/logo-mark.png
site/assets/logo.png
site/css/styles.css
site/index.html
site/js/admin.js
site/js/api.js
site/js/config.js
site/js/mock-backend.js
site/static/ceo-BVFsIQ7U.png
site/static/index-CFDRxSQq.css
site/static/index-CmN22FRi.js
site/static/iso_logo-DFPdTY5H.png
site/static/logo-mark-CjJmYcjR.png
storefront/.gitignore
storefront/.oxlintrc.json
storefront/README.md
storefront/index.html
storefront/package-lock.json
storefront/package.json
storefront/scripts/copy-admin.mjs
storefront/src/App.jsx
storefront/src/api.js
storefront/src/assets/ceo.png
storefront/src/assets/iso_logo.png
storefront/src/assets/logo-mark.png
storefront/src/assets/logo.png
storefront/src/components/CartDrawer.jsx
storefront/src/components/Footer.jsx
storefront/src/components/Header.jsx
storefront/src/components/Layout.jsx
storefront/src/components/PageHero.jsx
storefront/src/components/Pagination.jsx
storefront/src/components/ProductModal.jsx
storefront/src/config.js
storefront/src/context/AppContext.jsx
storefront/src/data.js
storefront/src/main.jsx
storefront/src/mock-backend.js
storefront/src/pages/About.jsx
storefront/src/pages/Catalog.jsx
storefront/src/pages/Contact.jsx
storefront/src/pages/Home.jsx
storefront/src/pages/Leadership.jsx
storefront/src/pages/Locations.jsx
storefront/src/pages/Mission.jsx
storefront/src/styles.css
storefront/vite.config.js
```

### Additional low-risk source candidate

**`storefront/README.md` - 1,025 bytes.** This is unchanged generic React/Vite template documentation, with no company content, executable consumer, incoming application link, build-copy reference or deployment role. It can be removed after source-cleanup approval independently of the hosting decision. It is included within the 61-file total, so do not count it twice if the full group is later retired. The old `.gitignore`, lint configuration, modules and media still have legacy build/provenance consumers and are not independent cleanup targets.

### Ignored caches and generated output

At the start of this continuation, the full local tree measured **4,800,280,356 logical bytes**, including Git, dependencies and ignored artifacts. The protected pytest cache was separately measured at 8,429 bytes. Counts are logical file sizes, not allocated disk blocks; the fresh disposable verification instance and this audit's evidence add new ignored files after that snapshot.

The following **26 exact ignored paths** contain no tracked source files. They are regenerable candidates after approval and after stopping relevant processes. They preserve application source, `.env` files, installed packages, MongoDB storage and historical evidence. Python regenerates bytecode, pytest regenerates its cache, TypeScript regenerates build metadata, and Vite/Next regenerate their caches. Recheck paths and sizes immediately before any approved deletion; do not use a blanket `node_modules` or `test-results` removal.

| Candidate | Measured bytes |
| --- | ---: |
| `storefront-next/.next/cache` | 192,305,522 |
| `frontend/node_modules/.vite` | 6,699,026 |
| `test-results/company-handover/checkout/storefront-next/.next/cache` | 120,678,685 |
| `test-results/final-setup-commit/checkout/storefront-next/.next/cache` | 120,713,941 |
| `test-results/local-setup/checkout/storefront-next/.next/cache` | 113,097,237 |
| `test-results/local-setup/first-run/storefront-next/.next/cache` | 118,567,008 |
| `backend/local_setup_tests/__pycache__` | 60,524 |
| `backend/modules/alerts/__pycache__` | 9,152 |
| `backend/modules/analytics/__pycache__` | 4,914 |
| `backend/modules/brochure/__pycache__` | 41,523 |
| `backend/modules/inventory/__pycache__` | 46,504 |
| `backend/modules/invoices/__pycache__` | 14,795 |
| `backend/modules/orders/__pycache__` | 3,035 |
| `backend/modules/public_catalog/__pycache__` | 12,070 |
| `backend/modules/quotations/__pycache__` | 17,327 |
| `backend/modules/support/__pycache__` | 17,948 |
| `backend/modules/tracking/__pycache__` | 18,553 |
| `backend/modules/__pycache__` | 10,742 |
| `backend/routes/__pycache__` | 75,543 |
| `backend/tests/__pycache__` | 755,306 |
| `backend/tools/__pycache__` | 67,719 |
| `backend/utils/__pycache__` | 20,907 |
| `backend/__pycache__` | 29,441 |
| `frontend/tsconfig.tsbuildinfo` | 434 |
| `storefront-next/tsconfig.tsbuildinfo` | 102,195 |
| `backend/.pytest_cache` | 8,429 |
| **Cache total** | **673,378,480** |

Cache total is **642.18 MiB**. With the separate template README, the proposed low-risk total is **673,379,505 bytes (642.18 MiB)**. No space has been reclaimed.

Additional regenerable build outputs are `frontend/dist/` (372,029 bytes; exact files `index.html`, `assets/index-DG1LV91b.css`, `assets/index-UCyyYP-t.js`) and the full `storefront-next/.next/` (195,179,657 bytes). Deleting them disables local production preview until the corresponding build completes. The full `.next` figure **already includes** its 192,305,522-byte cache; replacing cache-only cleanup with full Next output removal plus dashboard output adds only **3,246,164 bytes**, not another 195 MB. These optional outputs are excluded from the low-risk total above.

Keep the working app installations: backend virtual environment plus frontend/Next node_modules total **581,753,810 bytes** before cache-only removal. No installed dependency directory is proposed for deletion; the narrow `.vite` child is an optimizer cache, not an installed package.

### Ignored test copies and database storage remain on hold

| Existing ignored copy | Bytes | Source variants not matched to current source or reachable Git history | Private environment files |
| --- | ---: | ---: | ---: |
| `test-results/company-handover/checkout/` | 725,941,758 | 4 | 3 |
| `test-results/final-setup-commit/checkout/` | 725,624,548 | 1 | 3 |
| `test-results/local-setup/checkout/` | 727,696,203 | 7 | 4 |
| `test-results/local-setup/first-run/` | 723,744,372 | 8 | 3 |
| **Total** | **2,903,006,881** | **20 file instances / 12 unique paths** | **13** |

These copies are not cleared for whole-directory deletion. Most source files match the working tree or historical Git blobs, but the unmatched variants include setup scripts/tests and earlier developer guides. Review or explicitly retire those differences and private settings before approving complete copy removal. Do not create another backup copy to resolve that decision. The 473,056,871 bytes of copy-local Next caches are already counted in the cache proposal; do not add them again to potential copy savings. Detailed comparisons, hashes and private **path names only** are in ignored `test-results/retirement-copy-review.json`.

Retain pre-existing MongoDB storage: `test-results/company-handover/mongo-data/`, `test-results/final-setup-commit/mongo-data/`, `test-results/local-setup/mongo-data/`, and `test-results/final-cleanup-mongo-bb26bc883056479995b34a09f5f1fdaf/` total **1,018,368,582 bytes**. They contain database records and are **excluded** from source/cache approval. One existing MongoDB service uses configuration/default arguments whose data path was not established; stopped-looking logs or an ignored directory do not authorize deleting database storage. The newly created `test-results/retirement-mongo-d5cf9ab344cc4853855db0a46a279641/` was used only for this phase's disposable fixtures, then stopped with its data retained. No database/collection was dropped and no database directory was removed.

Historical screenshots, JSON safety/import evidence, reviewed source media and old failure evidence remain on hold for their retention purpose. No blanket cache classification was applied to all ignored files, old checkout sources, documentation, or brochures.

### Documentation and setup review

- `README.md`, `DEVELOPER-SETUP.md` and `scripts/setup-local.ps1` correctly direct developers to the three active applications and an initially empty catalog. Normal setup calls `setup_local_empty.py`; environment setup/account bootstrap use `local_target.py`, with no importer dependency. Neither startup nor normal setup creates brochure products.
- `DEVELOPER-SETUP.md` says "no seeding is needed again"; propose "No seeding is required" to avoid implying an initial seed. Backend README's "Current evidence" link still targets the historical `LOCAL-SETUP-REPORT.md`; point current evidence to this report instead.
- `docs/README.md` presents `LOCAL-UAT-REPORT.md` as a current procedure, but that older report excludes a test and describes private `.env.test` browser settings. Current browser verification requires explicit port 27028 and the sanitized template. Mark that report as historical and link the current checklist for commands; retain its evidence.
- The staging plan's "currently 127 records" and old test counts are historical snapshots; label them as such. Its deleted `seed.py` warning can refer to the retired seeder rather than suggest that it remains available. Empty staging setup and repository-root brochure packaging remain valid.
- `storefront-next/docs/CONTENT_PROVENANCE.md` cites old page/image paths. Before removing them, map current content to `lib/content.ts`, current Next pages and `public/brand/`; retain historical source attribution to the existing Git revision. Do not erase provenance or publish unverified certification claims to simplify paths.
- Historical 124-product reconstruction reports are already marked superseded. Keep the canonical brochure and tested import/review evidence: `backend/app.py` still registers protected brochure routes, tests consume manifests/images, frontend deployment tests read `BrochureReview.tsx`, and mapping tests consume review data. Unmounted navigation does not establish that those files are unused. Retiring that capability requires a separate consumer/test migration; manual setup does not require it.

These are proposed documentation changes, not silent rewrites of the pre-existing uncommitted guides. Only this report receives the continuation findings.

### Fresh workflow verification and preservation

- **2 empty-catalog browser groups passed** on Flask 5000, Vite dev 5173 and Next 3000. A new database on the separate rs0 port 27028 started with zero products, showed both proper empty states, accepted a real authenticated Sub-Admin Add Product submission, and displayed that record in Inventory and the API-driven storefront. Structured description/features/specifications survived without required barcode, selling price, brand, manufacturer or images.
- **All 15 current browser scenarios passed**, with zero issues/runtime errors. Includes manual creation/editing, actual image uploads/reordering/galleries, public updates, search/categories/brands/pagination, receipts, inquiry/order/approval/reservation/FEFO fulfillment, tracking, chat, invoices, roles and mobile layout. No brochure import was requested by these scenarios. Disposable SMTP used an in-memory mailbox.
- Dashboard mapping/deployment checks passed. Next `npm test` and typecheck passed. Existing build assets/traces were used; no application implementation changed, so production builds and the full backend/setup suites were not rerun in this audit. The first pass's 233 backend/38 setup test results remain historical evidence, not new run counts.
- Before/after read-only development audits match all **128 products, 27 collections and index definitions**. All private environment files and pre-existing source bytes were unchanged before this append; all 61 legacy paths remain unchanged. Git HEAD and index entries match the continuation baseline. Only newly created disposable databases received test writes.
- Test servers and this phase's disposable MongoDB were stopped. Nothing was committed, pushed, deployed, reset, cleaned or deleted. Current evidence is local under `test-results/retirement-*`; the prior test artifacts were preserved.

**Decision requested for later cleanup:** the 26 cache paths and the 1,025-byte template README form a concrete low-risk proposal. Complete legacy retirement, whole test-copy deletion and any database-storage cleanup remain separate holds. Approval of one group does not authorize the others.


## Approved safe cleanup execution

Completed locally on 29 November 2026, Asia/Manila. The interrupted execution was resumed for read-only verification and this report; **no cleanup was restarted, no additional files were deleted, and no regression suite was rerun during resumption**. Prior successful checks remain valid because runtime source, test inputs, dependency lockfiles and configuration have not changed since those runs.

### Exact removals and net space

The approved removal deleted **226 cache files across exactly 26 paths**, followed by the unchanged **`storefront/README.md` (1,025 bytes)**. That README is the only additional tracked source file removed in the approved continuation. The existing deletions of `backend/seed.py` and `backend/products_seed.json` belong to the earlier cleanup and were neither repeated nor changed.

All candidates passed checks for Git ignore status, absence of tracked source, database/private-environment files, custom preferences, reparse points and hardlinks. Next's generated preview/encryption/developer metadata was traced to its installed regeneration code; developer preferences were empty. No application servers were running at removal. Files were removed individually with literal, workspace-checked paths; directory removal was limited to then-empty approved cache directories. No recursive delete, parent-checkout removal, Git clean/reset/restore, backup copy or dependency reinstall was used.

| Exact cache path removed | Files removed | Logical bytes removed | State after validation |
| --- | ---: | ---: | --- |
| `storefront-next/.next/cache` | 71 | 192,305,522 | Regenerated |
| `frontend/node_modules/.vite` | 18 | 6,699,026 | Regenerated |
| `test-results/company-handover/checkout/storefront-next/.next/cache` | 10 | 120,678,685 | Absent |
| `test-results/final-setup-commit/checkout/storefront-next/.next/cache` | 9 | 120,713,941 | Absent |
| `test-results/local-setup/checkout/storefront-next/.next/cache` | 10 | 113,097,237 | Absent |
| `test-results/local-setup/first-run/storefront-next/.next/cache` | 9 | 118,567,008 | Absent |
| `backend/local_setup_tests/__pycache__` | 2 | 60,524 | Regenerated |
| `backend/modules/alerts/__pycache__` | 2 | 9,152 | Regenerated |
| `backend/modules/analytics/__pycache__` | 2 | 4,914 | Regenerated |
| `backend/modules/brochure/__pycache__` | 5 | 41,523 | Regenerated |
| `backend/modules/inventory/__pycache__` | 4 | 46,504 | Regenerated |
| `backend/modules/invoices/__pycache__` | 2 | 14,795 | Regenerated |
| `backend/modules/orders/__pycache__` | 2 | 3,035 | Regenerated |
| `backend/modules/public_catalog/__pycache__` | 2 | 12,070 | Regenerated |
| `backend/modules/quotations/__pycache__` | 2 | 17,327 | Regenerated |
| `backend/modules/support/__pycache__` | 2 | 17,948 | Regenerated |
| `backend/modules/tracking/__pycache__` | 2 | 18,553 | Regenerated |
| `backend/modules/__pycache__` | 2 | 10,742 | Regenerated |
| `backend/routes/__pycache__` | 8 | 75,543 | Regenerated |
| `backend/tests/__pycache__` | 37 | 755,306 | Regenerated |
| `backend/tools/__pycache__` | 8 | 67,719 | Regenerated |
| `backend/utils/__pycache__` | 6 | 20,907 | Regenerated |
| `backend/__pycache__` | 4 | 29,441 | Regenerated |
| `frontend/tsconfig.tsbuildinfo` | 1 | 434 | Regenerated |
| `storefront-next/tsconfig.tsbuildinfo` | 1 | 102,195 | Regenerated |
| `backend/.pytest_cache` | 5 | 8,429 | Absent |
| **Total** | **226** | **673,378,480** | **21 paths regenerated; 5 remain absent** |

Space accounting counts each approved directory once and never adds its parent `.next`, node_modules or checkout size:

| Measurement | Bytes | Meaning |
| --- | ---: | --- |
| Cache file contents removed | 673,378,480 | Sum of the exact audited cache files |
| README contents removed | 1,025 | Generic template only |
| File allocation released initially | **673,775,488** | Caches + README, measured with Windows FileStandardInfo; **642.56 MiB** |
| Observed volume free-space increase during removal | 673,845,248 | Also affected by directory metadata and unrelated filesystem activity; not counted again |
| Cache contents regenerated by validation | 82,760,624 | Next cache 74,755,741; Vite cache 6,699,026; Python bytecode/TypeScript metadata 1,305,857 |
| File allocation used by regenerated caches | 82,981,120 | Subtracted once from initial released allocation |
| **Net reduction within approved cache targets and README** | **590,794,368 allocated bytes / 590,618,881 logical bytes** | **563.43 MiB of allocated space remains released** |

The four old-checkout Next cache directories and `backend/.pytest_cache` remain absent. Validation regenerated the working Next/Vite caches, 17 Python bytecode directories and two TypeScript metadata files. They were retained after successful validation; deleting them again is not part of this resumption.

The net figure above is scoped to approved targets, **not a whole-repository or whole-volume net figure**. Required validation also created and retained the fresh disposable MongoDB directory `test-results/approved-cleanup-mongo-5d692db93d9c42a09c7a6f28b565ef49/` (243,904,296 logical / 243,912,984 allocated bytes), logs and audit evidence; documentation size also changed. Those additions are separate from cache regeneration. An exact total-workspace allocation change cannot be established from the available pre-cleanup snapshot, so none is claimed.

Per-path checksums/allocation sizes, the removal journal and post-validation measurements remain in ignored `test-results/approved-cleanup-preflight.json`, `approved-cleanup-removal-journal.jsonl`, `approved-cleanup-removals.json`, and `approved-cleanup-post-validation-space.json`. No source-code backup was created.

### Documentation corrections

| File | Applied correction |
| --- | --- |
| `DEVELOPER-SETUP.md` | Explicitly states that no seeding is required; fresh databases start empty and products are entered manually. |
| `backend/README.md` | Current verification points to this report; the former reconstruction report is explicitly historical. |
| `docs/README.md` | Current setup/testing links use the current checklist/report; old release/UAT reports are identified as historical. |
| `docs/LOCAL-UAT-REPORT.md` | Adds a historical notice without erasing earlier results or exclusions; current browser testing uses the separate port 27028 and sanitized configuration. |
| `docs/STAGING-DEPLOYMENT-PLAN.md` | Old product/test counts are historical snapshots; current results link here; the deleted destructive seeder is described as retired. |
| `storefront-next/docs/CONTENT_PROVENANCE.md` | Maps current Next content/assets to verified equivalents while retaining historical attribution at Git revision `b48bf84fbcc75d0e8be5c36aef33c76554a349d3`. Image rights/company claims remain subject to approval. |
| `docs/FINAL-CLEANUP-FILES.tsv` | Records the approved template README removal; other legacy files retain their hosting hold. |

Earlier report sections remain historical evidence. This section and the notice at the top provide the final state, superseding prior pending-approval/no-removal statements.

### Validation and preservation

| Check after approved cleanup | Result |
| --- | --- |
| Backend regression, fresh disposable rs0 on port 27028 | **233 passed**, 161.14 seconds; none deselected |
| Local setup safety tests | **38 passed**, 9.14 seconds |
| Dashboard mapping/deployment checks and TypeScript/Vite production build | **Passed** |
| Next npm tests, typecheck and production build | **Passed** |
| Current browser workflow suite | **15 passed**, zero issues/runtime errors |
| Empty database and manual Add Product to Inventory to Next storefront | **2 browser check groups passed** on ports 5000/5173/3000 |
| Images and product details | Real multiple-image uploads, primary reorder, galleries, native image optimization, structured descriptions/features/specifications and public edits passed in browser checks |
| Manual-entry requirements and safeguards | No required barcode/selling price/images/brand/manufacturer; zero initial stock; existing roles, identity confirmation, approval, receiving, reservation, fulfillment and invoice rules preserved |
| Read-only `iraseth_dev` comparison, repeated on resumption | **128 products, 27 collections, all documents and index fingerprints match the starting snapshot**, including stock, orders and audits |
| Legacy source/assets | **All 60 remaining paths match their recorded SHA-256 values**; no additional legacy deletion |
| Old checkout sources/media | **All 1,587 audited files match their recorded SHA-256 values**; four checkout parents and 13 private environment files remain present |
| Installed dependencies | **103,288 inventoried files remain present with unchanged sizes**, excluding the explicitly approved Vite optimizer cache; lockfiles unchanged |
| Private settings | **All 3 working-copy environment hashes match**; no real environment file was rewritten |
| Older MongoDB storage | **All 1,554 inventoried files remain present with unchanged sizes**; later retirement/approved-validation database directories are also retained |
| References | Current documentation links and dashboard built assets resolve; all **20 Next traces** have zero legacy runtime dependencies |
| Git and whitespace | HEAD and index entries unchanged, no staged changes; `git diff --check` passes |

No application/regression failures remain. The conservative preflight initially paused on generated Next metadata; its purpose/regeneration was verified before deletion. Dashboard config tests intentionally reject invalid origins and print expected config-load failures; their checks and production build succeeded. External SMTP/Atlas/cloud hosting and independent staff acceptance were not exercised by these local tests; the browser mailbox was simulated.

All task-owned preview servers and the disposable MongoDB on port 27028 are stopped. Ports 5000/5011/5173/5174/3000/3101/27028 are closed. The unrelated pre-existing MongoDB service (PID 4852, port 27017) remains running and was not stopped or reconfigured. Existing development database inspection used only the standalone read-only auditor, never Flask startup/index creation.

### Remaining holds and future commit

The remaining **60 legacy files (1,894,348 bytes)** still cover `storefront/`, `site/`, root admin/scripts/styles/assets and `legacy-storefront/data.js`, except the approved README. The earlier GitHub checks found Pages disabled for this repository, but other provider accounts, copied static deployments, company DNS, direct asset consumers and old hash/login URLs remain unresolved. No hosting file, domain or deployment was changed. The proposed ISO reference-media migration has not been performed.

The four old checkout source trees remain on hold for unmatched historical source variants and private settings; only their four approved Next cache directories were removed. Every MongoDB storage directory remains on its separate hold, including the disposable data retained by this validation. Historical source brochures, media, import/review evidence, tests and earlier reports remain. This resumption authorizes no further deletion.

The bounded local changes are **suitable for a future reviewed source commit**. Review the entire working tree, including earlier cleanup changes and required untracked tools/tests/docs. Production deployment readiness and complete legacy retirement are not established. **Nothing was committed, pushed, deployed, reset, restored or cleaned.**

Current complete Git status:

```text
 M .vscode/settings.json
 M DEVELOPER-SETUP.md
 M README.md
 M backend/README.md
 D backend/products_seed.json
 D backend/seed.py
 M backend/tools/browser_qa_server.py
 M backend/tools/configure_local.py
 M backend/tools/create_local_test_accounts.py
 M backend/tools/setup_local_catalog.py
 M docs/GITHUB-REVIEW-CHECKLIST.md
 M docs/LEGACY-CLEANUP-AUDIT.md
 M docs/LOCAL-SETUP-REPORT.md
 M docs/LOCAL-UAT-REPORT.md
 M docs/README.md
 M docs/REPOSITORY-CLEANUP-REPORT.md
 M docs/STAGING-DEPLOYMENT-PLAN.md
 M frontend/src/ProductCatalog.tsx
 M scripts/setup-local.ps1
 M storefront-next/docs/CONTENT_PROVENANCE.md
 D storefront/README.md
?? backend/local_setup_tests/test_empty_setup.py
?? backend/tools/audit_catalog_readonly.py
?? backend/tools/local_target.py
?? backend/tools/setup_local_empty.py
?? docs/DATABASE-CLEANUP-PROPOSAL.md
?? docs/FINAL-CLEANUP-FILES.tsv
?? docs/FINAL-CLEANUP-REPORT.md
?? docs/FINAL-CLEANUP-VERIFICATION.json
?? docs/FINAL-DATABASE-CANDIDATES.csv
```


## Authorized legacy retirement

29 November 2026, Asia/Manila. The owner explicitly confirmed that the old static website is officially retired, no longer hosted or used, and authorized coordinated local source removal. This clears the prior hosting-retention hold; the older pending-retirement statements above are historical. Branch remains **main**, with every earlier uncommitted cleanup change preserved. **No commit, push, merge, deployment, Git reset/restore/clean or history change occurred.**

### Exact scope and company media

Verified the former 60-file inventory against current tracked paths, filesystem contents, prior SHA-256 values and the classification manifest before removal. No extra/untracked file or unresolved active dependency was found. Root application directories with similar names were not selected. Removal used individual literal workspace-checked file paths and then empty-directory removal; the old build was never run. The previous 26-path cache cleanup was verified from its logs and was not repeated.

| Retired group | Tracked paths | Original bytes |
| --- | ---: | ---: |
| `storefront/` (excluding its previously removed README) | 33 | 479,644 |
| `site/` | 16 | 977,358 |
| `legacy-storefront/` | 1 | 2,080 |
| Root `admin.html` | 1 | 12,569 |
| Root `js/` | 4 | 61,637 |
| Root `css/` | 1 | 27,519 |
| Root `assets/` | 4 | 333,541 |
| **Total retired tracked paths** | **60** | **1,894,348** |

**59 files were removed and one original media file was migrated.** The original `assets/iso_logo.png` is preserved, unmodified, at [docs/company-source/iso_logo.png](company-source/iso_logo.png), **38,086 bytes**, SHA-256 **`00d2609eb042f906dcbe2316d45697e128524cc4c872955d2fd13c239bb07c41`**. The destination was checked before migration and its hash verified afterward. This is source/reference evidence; it does not assert company certification or add a public certification claim.

All legacy company PNGs were inspected and decoded. Active `storefront-next/public/brand/logo.png` and `logo-mark.png` are byte-identical to their legacy equivalents; active `ceo.png` has matching dimensions and decoded RGBA pixels despite different PNG encoding. All three active files remain byte-for-byte unchanged and were fetched over HTTP with identical hashes. The four company pages `/about`, `/mission-vision`, `/leadership` and `/contact` return 200. No branding was regenerated or replaced.

Exact retired old paths (the ISO path is the migration above):

```text
admin.html
assets/ceo.png
assets/iso_logo.png
assets/logo-mark.png
assets/logo.png
css/styles.css
js/admin.js
js/api.js
js/config.js
js/mock-backend.js
legacy-storefront/data.js
site/admin.html
site/assets/ceo.png
site/assets/iso_logo.png
site/assets/logo-mark.png
site/assets/logo.png
site/css/styles.css
site/index.html
site/js/admin.js
site/js/api.js
site/js/config.js
site/js/mock-backend.js
site/static/ceo-BVFsIQ7U.png
site/static/index-CFDRxSQq.css
site/static/index-CmN22FRi.js
site/static/iso_logo-DFPdTY5H.png
site/static/logo-mark-CjJmYcjR.png
storefront/.gitignore
storefront/.oxlintrc.json
storefront/index.html
storefront/package-lock.json
storefront/package.json
storefront/scripts/copy-admin.mjs
storefront/src/App.jsx
storefront/src/api.js
storefront/src/assets/ceo.png
storefront/src/assets/iso_logo.png
storefront/src/assets/logo-mark.png
storefront/src/assets/logo.png
storefront/src/components/CartDrawer.jsx
storefront/src/components/Footer.jsx
storefront/src/components/Header.jsx
storefront/src/components/Layout.jsx
storefront/src/components/PageHero.jsx
storefront/src/components/Pagination.jsx
storefront/src/components/ProductModal.jsx
storefront/src/config.js
storefront/src/context/AppContext.jsx
storefront/src/data.js
storefront/src/main.jsx
storefront/src/mock-backend.js
storefront/src/pages/About.jsx
storefront/src/pages/Catalog.jsx
storefront/src/pages/Contact.jsx
storefront/src/pages/Home.jsx
storefront/src/pages/Leadership.jsx
storefront/src/pages/Locations.jsx
storefront/src/pages/Mission.jsx
storefront/src/styles.css
storefront/vite.config.js
```

No targeted obsolete root directory remains: `storefront/`, `site/`, `legacy-storefront/`, `js/`, `css/` and `assets/` are absent; root `admin.html` is absent. Historical copies under ignored test checkout trees remain intentionally retained and are not active applications.

### Dependency and reference verification

- Flask registers the existing API/routes and uses backend-local static handling; no route or tool in the active runtime loads the retired group. Backend source and tests are unchanged in this retirement task.
- The dashboard remains `frontend/`; its Vite scripts, imports, generated asset URLs and Vercel configuration are independent of the removed admin/JS/CSS. Dashboard implementation, tests and lockfile are unchanged.
- `storefront-next/` remains the only public storefront. All **2,011 referenced dependencies across 20 fresh Next build traces exist**, with zero dependency on the retired roots. No active source/configuration loads a deleted file. Only its company-content provenance comment changed; application behavior was not restructured.
- Root README, developer setup, documentation index, current verification checklist, staging plan and Next documentation now describe the three active roots and completed retirement. The original legacy audit and image report are explicitly historical. The existing file-classification manifest records all 60 outcomes and the preserved media.
- Links in historical audit prose were converted to immutable Git source links, including a verified older revision for the earlier removed archive notice. Historical attribution and text were retained. Current provenance points to verified Next content/assets and the preserved ISO graphic.
- Retired hash bookmarks are documented in the developer guide: `/#/catalog` maps to `/products`, `/#/mission` to `/mission-vision`, and `/#/locations` to `/contact`; About/Leadership/Contact equivalents are also listed. Employee access remains the existing dashboard. **No compatibility app, duplicate routing, redirects or domain configuration was created.**

### Fresh regression results

All database-writing verification used a newly created disposable local rs0 instance on **127.0.0.1:27028**, not the existing development instance.

| Verification after source retirement | Result |
| --- | --- |
| Full Flask regression | **233 passed**, 185.46 seconds; no deselections |
| Local setup safety suite | **38 passed**, 7.42 seconds |
| Dashboard mapping/deployment checks and production build | **Passed**, including TypeScript/Vite |
| Next npm test, typecheck and production build | **Passed**; 37 TS/TSX source files parsed |
| Current browser UAT with both optional product-image/identity scenarios | **17 passed**, zero issues/runtime errors |
| Separate empty-database/manual-entry browser run | **2 check groups passed** on Flask 5000, Vite 5173, Next 3000 |
| Brand media and current company-page HTTP checks | **3 exact asset hashes matched; 4 page routes returned 200** |
| Current documentation/build references | **Passed**; no active local Markdown link targets a retired file |
| Git whitespace | `git diff --check` passed |

Browser coverage includes authenticated manual Add/Edit Product, separate descriptions/features/specifications, optional brand/manufacturer/images, no required barcode or selling price, real multiple-image uploads and reorder, Inventory/API/Next publication, galleries/search/categories/brands/pagination, genuine SKU/unit safeguards, receiving, inquiry acceptance, order approval/reservation/FEFO fulfillment, invoices, tracking, customer messaging, roles and responsive layouts. Optional brochure/image tests used disposable fixtures only; they do not make brochure import part of startup or normal setup. Products remain in the same existing products collection; Next contains no hardcoded catalog.

No application test failure remained and no test or security check was disabled/removed. An inventory-update helper initially detected an ambiguous substring match for the admin row; switching to exact parsed TSV rows completed the bookkeeping without widening deletion scope. Dashboard invalid-origin tests print expected rejected-configuration messages; the checks and build passed. SMTP was simulated in memory; external SMTP, cloud/Atlas deployment and human staff acceptance are outside these local results. The older browser scaffold runner remains historical; the current `tests/local-uat.mjs` ran every current scenario.

### Database and work preservation

A pre-task standalone read-only audit captured actual `iraseth_dev` records and indexes. The final direct read-only audit matches the complete snapshot: **128 products, 27 collections and all document/index fingerprints**, including prices, stock, orders, invoices and audit history. Counts alone were not used. No application startup, login, index creation or business write targeted this database.

Git HEAD and all index entries are unchanged. All **3 private working environment hashes** match. All **1,587 previously audited old-checkout source/media hashes** match, and their **13 private environment paths** remain present. All **1,554 inventoried older MongoDB storage files** remain present with unchanged sizes. No old checkout tree, virtual environment, installed dependency directory, source brochure or required product image was removed. Prior source changes outside the authorized documentation/provenance updates were preserved.

The task-owned preview servers and new MongoDB instance were stopped; task ports 5000/5011/5173/5174/3000/3101/27028 are closed. The unrelated existing MongoDB service on 27017 was not stopped or reconfigured. New disposable data remains at `test-results/legacy-retirement-mongo-2884cb3671c3469a9f82f8fe9058bc64/`; no database or collection was dropped.

### Repository reduction and remaining decisions

| Source snapshot measurement | Before retirement | After retirement |
| --- | ---: | ---: |
| Existing tracked paths with files present | 395 files / 28,363,453 bytes | 335 files / 26,473,252 bytes |
| Complete reviewable source (tracked + nonignored additions) | 404 files / 28,464,507 bytes | 345 files / 26,632,465 bytes |
| **Net complete source reduction** | | **1,832,042 bytes (1.747 MiB; 6.44%)** |
| Original company media retained at new path | | 1 file / 38,086 bytes |
| Retired root directory groups still present | 6 | **0** |

Gross legacy source removed from old paths is **1,894,348 bytes**. Preserving the **38,086-byte** original media gives **1,856,262 bytes** of source reduction before documentation/comment/inventory updates. The measured final source change below includes those updates and this report, rather than claiming only the gross deletion.

These are **logical source-file measurements**, excluding `.git`, dependencies, caches, builds, private environments and ignored test data. The reviewable source includes all remaining tracked files plus required nonignored new files, including the preserved ISO. The existing Git object history was not rewritten or repacked; this is a smaller source snapshot, not a claim that deleting working files shrank historical Git objects. Earlier cache savings are separate and are not added to source-size reduction.

New ignored validation files are limited to `test-results/legacy-retirement-*`: audit/hash manifests, the literal-path retirement script and removal journal, test/browser/asset results, and the new disposable MongoDB storage. They are not a backup checkout. Existing old test checkout sources remain on their unmatched-source/private-setting retention hold; all MongoDB storage, including new disposable data, remains on its separate hold. Working node_modules, virtual environments and build output remain installed. No further disk cleanup is included in this authorization.

The former external legacy-hosting question is resolved by the owner's explicit retirement confirmation. Current cloud deployment, real SMTP, staff acceptance, source-image/publication rights and future scaling remain separate operational work. No source dependency or asset-preservation blocker remains for the local retirement.

The complete local changes are **suitable for a future reviewed local source commit**. Review the complete existing modified/deleted/untracked set, including required new setup tests/tools/docs and the preserved media. Commit, push, merge and deployment still require explicit approval; none was performed.

Current complete Git status:

```text
 M .vscode/settings.json
 M DEVELOPER-SETUP.md
 M README.md
 D admin.html
 D assets/ceo.png
 D assets/iso_logo.png
 D assets/logo-mark.png
 D assets/logo.png
 M backend/README.md
 D backend/products_seed.json
 D backend/seed.py
 M backend/tools/browser_qa_server.py
 M backend/tools/configure_local.py
 M backend/tools/create_local_test_accounts.py
 M backend/tools/setup_local_catalog.py
 D css/styles.css
 M docs/GITHUB-REVIEW-CHECKLIST.md
 M docs/LEGACY-CLEANUP-AUDIT.md
 M docs/LOCAL-SETUP-REPORT.md
 M docs/LOCAL-UAT-REPORT.md
 M docs/README.md
 M docs/REPOSITORY-CLEANUP-REPORT.md
 M docs/STAGING-DEPLOYMENT-PLAN.md
 M docs/product-images/REPORT.md
 M frontend/src/ProductCatalog.tsx
 D js/admin.js
 D js/api.js
 D js/config.js
 D js/mock-backend.js
 D legacy-storefront/data.js
 M scripts/setup-local.ps1
 D site/admin.html
 D site/assets/ceo.png
 D site/assets/iso_logo.png
 D site/assets/logo-mark.png
 D site/assets/logo.png
 D site/css/styles.css
 D site/index.html
 D site/js/admin.js
 D site/js/api.js
 D site/js/config.js
 D site/js/mock-backend.js
 D site/static/ceo-BVFsIQ7U.png
 D site/static/index-CFDRxSQq.css
 D site/static/index-CmN22FRi.js
 D site/static/iso_logo-DFPdTY5H.png
 D site/static/logo-mark-CjJmYcjR.png
 M storefront-next/docs/CONTENT_PROVENANCE.md
 M storefront-next/docs/README.md
 M storefront-next/lib/content.ts
 D storefront/.gitignore
 D storefront/.oxlintrc.json
 D storefront/README.md
 D storefront/index.html
 D storefront/package-lock.json
 D storefront/package.json
 D storefront/scripts/copy-admin.mjs
 D storefront/src/App.jsx
 D storefront/src/api.js
 D storefront/src/assets/ceo.png
 D storefront/src/assets/iso_logo.png
 D storefront/src/assets/logo-mark.png
 D storefront/src/assets/logo.png
 D storefront/src/components/CartDrawer.jsx
 D storefront/src/components/Footer.jsx
 D storefront/src/components/Header.jsx
 D storefront/src/components/Layout.jsx
 D storefront/src/components/PageHero.jsx
 D storefront/src/components/Pagination.jsx
 D storefront/src/components/ProductModal.jsx
 D storefront/src/config.js
 D storefront/src/context/AppContext.jsx
 D storefront/src/data.js
 D storefront/src/main.jsx
 D storefront/src/mock-backend.js
 D storefront/src/pages/About.jsx
 D storefront/src/pages/Catalog.jsx
 D storefront/src/pages/Contact.jsx
 D storefront/src/pages/Home.jsx
 D storefront/src/pages/Leadership.jsx
 D storefront/src/pages/Locations.jsx
 D storefront/src/pages/Mission.jsx
 D storefront/src/styles.css
 D storefront/vite.config.js
?? backend/local_setup_tests/test_empty_setup.py
?? backend/tools/audit_catalog_readonly.py
?? backend/tools/local_target.py
?? backend/tools/setup_local_empty.py
?? docs/DATABASE-CLEANUP-PROPOSAL.md
?? docs/FINAL-CLEANUP-FILES.tsv
?? docs/FINAL-CLEANUP-REPORT.md
?? docs/FINAL-CLEANUP-VERIFICATION.json
?? docs/FINAL-DATABASE-CANDIDATES.csv
?? docs/company-source/iso_logo.png
```
