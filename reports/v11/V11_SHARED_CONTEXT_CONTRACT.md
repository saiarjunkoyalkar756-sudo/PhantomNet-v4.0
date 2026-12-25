# PhantomNet V1.1 — Shared URL Context Contract

Utility: `dashboard_frontend/src/utils/investigationContext.js`

## Parameters
- `investigation_id`: canonical investigation identifier (`^[A-Za-z0-9._:-]{1,96}$`)
- `report_id`: canonical report identifier (`^[A-Za-z0-9._:-]{1,96}$`)
- `evidence_id`: optional focused evidence identifier (`^[A-Za-z0-9._:-]{1,96}$`)
- `source`: optional originating workspace slug (`overview`, `traffic-intelligence`, `investigations`, `evidence`, `defence-readiness`)

## Safety & Behavior
- Rejects malformed/unsafe strings (`hasInvalid: true`), never stores secrets or raw evidence payloads in URLs.
- Browser Back/Forward restores context via `useSearchParams` (`replace: false` on user selection).
- Missing or unauthorized IDs render explicit alert/empty states rather than fabricated data.
