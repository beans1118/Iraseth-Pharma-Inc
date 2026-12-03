# Content provenance and publication checks

Source: user-uploaded `Iraseth-Pharma-Inc(2).rar` (local checkout snapshot). Phase 1 has not verified the claims against independent company records.

Historical source paths below refer to Git revision `b48bf84fbcc75d0e8be5c36aef33c76554a349d3` in the uploaded checkout; they remain attribution even when a file is retired. [Browse the historical source](https://github.com/beans1118/Iraseth-Pharma-Inc/tree/b48bf84fbcc75d0e8be5c36aef33c76554a349d3/storefront/src). Current equivalents are relative to `storefront-next/` and are verified repository paths, not independent verification of company claims or image rights.

| Content | Current equivalent | Historical source |
| --- | --- | --- |
| About / establishment in July 2013 | `lib/content.ts` (`company.about`, `company.established`), `app/about/page.tsx` | `storefront/src/pages/About.jsx` |
| Mission, Vision, Commitment | `lib/content.ts`, `app/mission-vision/page.tsx` | `storefront/src/pages/Mission.jsx` |
| CEO name, portrait and message | `lib/content.ts`, `app/leadership/page.tsx`, `public/brand/ceo.png` | `storefront/src/pages/Leadership.jsx`, `storefront/src/assets/ceo.png`; PNG encoding differs but decoded pixels match |
| Contact location and phone numbers | `lib/content.ts`, `app/contact/page.tsx` | `storefront/src/pages/Contact.jsx`, `Locations.jsx` |
| Brand logo and wordmark | `public/brand/logo-mark.png`, `public/brand/logo.png` | `storefront/src/assets/logo-mark.png`, `logo.png`; files match byte-for-byte |
| Homepage medical hero background | `app/globals.css` uses the same Unsplash photograph, resized for the current layout | External Unsplash URL in `storefront/src/pages/Home.jsx`; licensing and publication rights still require review |

New marketing descriptions and category group labels are short, original proposed copy for site presentation, not a verified list of inventory categories or products. Do not treat them as claims about certification, warranties, clinical efficacy, suppliers or logistics. Source homepage claims about ISO certification, 16+ manufacturers, 2–4 day deliveries and sample purchase totals were not repeated as verified statements.

Before publication, obtain approval for all company details, full mission/vision, CEO photo/message, the source imagery license, final hero image, and public product/tax pricing presentation.


## Preserved company reference media

The owner confirmed the former static website is retired. Its unique original ISO graphic was moved unchanged from `assets/iso_logo.png` to [docs/company-source/iso_logo.png](../../docs/company-source/iso_logo.png) (38,086 bytes). SHA-256: `00d2609eb042f906dcbe2316d45697e128524cc4c872955d2fd13c239bb07c41`. The original is also attributable to [the historical source graphic](https://github.com/beans1118/Iraseth-Pharma-Inc/blob/b48bf84fbcc75d0e8be5c36aef33c76554a349d3/assets/iso_logo.png). This preserved evidence does not assert company certification or authorize public use of the mark.

Active `public/brand/logo.png` and `logo-mark.png` remain byte-identical to their retired source equivalents. Active `public/brand/ceo.png` retains identical dimensions and decoded pixels; its PNG encoding differs. These active files were neither moved nor modified. Historical source paths in the table above are attribution to the pinned Git revision, not current local imports or required files.
