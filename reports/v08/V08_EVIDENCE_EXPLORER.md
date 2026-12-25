# PhantomNet V0.8 — Evidence Explorer

Targeted enhancements in `EvidenceExplorerPage.jsx`:
- Displays explicit `evidence_id` in the detail drawer.
- Displays `Classification`: `inferred` (`correlation`/`classification`) vs. `observed` for source records.
- Displays timestamp quality badge (`valid` vs. `invalid/missing`) without silently mutating malformed source timestamps.
- Adds direct navigation link to `/investigations`.
