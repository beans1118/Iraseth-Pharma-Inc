# Documentation index

Use these documents as the current entry points. Earlier reports retain their original results and approval history; they are not instructions to repeat imports or apply historical pending actions.

| Task | Current document |
| --- | --- |
| Install, configure, manually enter products, run and test the local Flask/dashboard/storefront system | [DEVELOPER-SETUP.md](../DEVELOPER-SETUP.md) and [current verification](FINAL-CLEANUP-REPORT.md) |
| Prepare isolated staging, API origins, Atlas, SMTP, health checks and deployment order | [STAGING-DEPLOYMENT-PLAN.md](STAGING-DEPLOYMENT-PLAN.md) and [environment templates](staging/) |
| Review source and run verification before GitHub | [GITHUB-REVIEW-CHECKLIST.md](GITHUB-REVIEW-CHECKLIST.md) |
| Historical local release snapshot, exclusions, security scope and earlier test results | [LOCAL-COMMIT-REVIEW.md](LOCAL-COMMIT-REVIEW.md) |
| Cleanup outcome, exact changes, retained dependencies and current test results | [FINAL-CLEANUP-REPORT.md](FINAL-CLEANUP-REPORT.md) |
| Current isolated backend/browser verification commands | [GITHUB-REVIEW-CHECKLIST.md](GITHUB-REVIEW-CHECKLIST.md) and [latest results](FINAL-CLEANUP-REPORT.md) |
| Historical local UAT results and service limitations | [LOCAL-UAT-REPORT.md](LOCAL-UAT-REPORT.md) |
| Current PDF image results, exact mappings and unresolved placeholders | [product-images/REPORT.md](product-images/REPORT.md) |
| Historical import evidence and existing identity restrictions | [pdf-products/EXISTING-PRODUCTS-PROCEDURE.md](pdf-products/EXISTING-PRODUCTS-PROCEDURE.md) and [integration report](pdf-products/INTEGRATION-REPORT.md) |
| Original PDF, manifest, review decisions and media | [brochure/](brochure/) |
| Completed legacy retirement and retained company-source media | [FINAL-CLEANUP-REPORT.md](FINAL-CLEANUP-REPORT.md) and [ISO source reference](company-source/iso_logo.png) |
| Historical legacy dependency graph | [LEGACY-CLEANUP-AUDIT.md](LEGACY-CLEANUP-AUDIT.md) |
| Earlier backend design and safety history | [history/DEVELOPMENT-PHASE1-3-README.md](history/DEVELOPMENT-PHASE1-3-README.md) |
| Storefront API contracts, content provenance and inquiry workflow | [../storefront-next/docs/README.md](../storefront-next/docs/README.md) |

Brochure source media, CSV/JSON review and import metadata, approved WebPs and image plans remain at their existing paths because tools and tests read them. Historical UAT screenshots/logs and operation reports are retained as evidence rather than merged into current instructions. No source record or image should be removed as an apparently duplicate report artifact without checking its consumers.

The reviewed Git snapshot includes essential JSON audit summaries and source media. Regenerable browser screenshots are retained locally and ignored; historical report links to those screenshots describe optional local evidence, not files promised in a fresh clone. Rerun the isolated browser UAT to regenerate them. See [the exact staging/exclusion manifest](final-commit-verification/STAGING-MANIFEST.json).
