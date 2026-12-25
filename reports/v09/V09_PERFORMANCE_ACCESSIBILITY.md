# PhantomNet V0.9 — Performance & Accessibility

## Performance Improvements
- Memoized `selected`, `linkedV05`, `agentEntries`, `rawTimeline`, `filteredTimeline`, and `pagedTimeline` with `useMemo` to avoid recomputing on unrelated state changes.
- Paginated timeline rendering (`TIMELINE_PAGE_SIZE = 25`), preventing unbounded DOM growth on large offline datasets (verified in Vitest with `30` events → `25` rendered on Page 1, filtered to `1` row on `"zeek"`).

## Accessibility Improvements
- Full WAI-ARIA Tabs pattern: `role="tablist"`, `role="tab"`, `aria-selected`, `aria-controls`, roving `tabIndex`, `role="tabpanel"`, `aria-labelledby`.
- Keyboard navigation: `ArrowRight`, `ArrowLeft`, `Home`, `End` with programmatic focus transfer.
- Focus visibility: `focus-visible:ring-2 focus-visible:ring-[var(--soc-teal)]`.
- Status & error announcements: `role="status" aria-live="polite"` and `role="alert"`.
- Labeled controls: `aria-label` on historical report selector, refresh button, and timeline filter input.
