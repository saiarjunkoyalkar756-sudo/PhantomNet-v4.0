# PhantomNet V0.9 — UX & Accessibility Audit

- **Tabs (`UnifiedInvestigationHub.jsx`):** Upgraded to WCAG 2.1 APG tab pattern (`role="tablist"`, roving `tabIndex`, `ArrowRight`/`ArrowLeft`/`Home`/`End`, `aria-controls`, `role="tabpanel"`, `aria-labelledby`, `focus-visible:ring-2`).
- **Live announcements:** Added `role="status" aria-live="polite"` for loading and analysis-completion feedback; errors use `role="alert"`.
- **Large dataset usability:** Added `aria-label="Filter timeline events"` search input and Previous/Next pagination controls (`25` rows/page).
- **Empty / loading / error / degraded states:** Preserved and explicitly labeled across all tabs with zero fabricated fallback data.
