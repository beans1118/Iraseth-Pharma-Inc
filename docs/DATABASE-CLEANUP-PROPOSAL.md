# Database cleanup proposal ? pending review

Audited 29 November 2026 (Asia/Manila). **No existing database record or index was changed. No database cleanup is authorized by this proposal.**

The configured local development database is **`iraseth_dev`**, containing **128 products**. Direct PyMongo reads were used; Flask/configuration startup and index creation were avoided. The reproducible audit is `backend/tools/audit_catalog_readonly.py`.

**Exact candidates: 124 records**, listed in [FINAL-DATABASE-CANDIDATES.csv](FINAL-DATABASE-CANDIDATES.csv). Identification requires the canonical brochure SHA-256, a valid source candidate ID and a matching normalized source name/brand `_brochure_identity`; names or `TMP-PDF` prefixes alone are insufficient. Source SHA-256: `4d1ac212740e739c6b5853231270cce2af22e66529916abc6835910b976a7696`. No provenance-uncertain records were found.

All 124 have quantity/baseline zero, zero physical/reserved batch stock and no references in receipts/batches, stock movements, reservations, fulfillment operations, orders, quotations/inquiries, invoices, invoice events or the other scanned collections. The scan traversed nested values in every collection. **127 catalog audit events refer to these products**, including image updates. Therefore zero stock does not establish safe hard deletion: it would leave historical catalog references unresolved and break existing product URLs or bookmarks. External systems/references cannot be established by local queries.

Preserve these originals and all their transaction history:

| Product ID | Current name | Quantity | Batch on hand |
| --- | --- | ---: | ---: |
| `MED-001` | Parasitamol | 99 | 99 |
| `MED-002` | mionyesic | 10 | 10 |
| `SMP-001` | Sample Product 123 | 1000 | 1000 |

Also preserve the additional manually created product `sadasnhdbasnjd` (ashdfghdusbfsdf), quantity/batch stock **1000**, its receipt/movement records and every other business/account record. No product identity or name was inferred from a placeholder seed.

**Recommended separate action:** after explicit approval, consider hiding the exact 124 imported records through the existing audited Storefront Settings workflow. This preserves product identities, catalog history and future review while removing them from the public catalog; it does not erase them from Inventory. Recheck stock, provenance, staff edits, publication state and all references immediately before any change. Export/backup and confirm a restoration procedure only as part of that separately approved database operation.

If physical deletion is still required, first agree how to preserve or resolve the 127 audit references and old URLs. Use an exact approved ID allowlist, compare-and-stop preconditions and transactions; abort on any changed record/reference. Never cascade-delete audit events, orders, receipts, invoices or stock to make a candidate eligible. No write/delete command is included or executed here.
