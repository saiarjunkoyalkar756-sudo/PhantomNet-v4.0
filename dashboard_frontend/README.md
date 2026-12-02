# PhantomNet SOC Console (`dashboard_frontend`)

## Design System
- **Single source of truth:** `src/App.css` defines `--soc-*` tokens (deep navy canvas `#070b12`, panel `#0c1320`, teal accent `#48e1c1`, and semantic severity tokens `--soc-sev-critical|high|medium|low|info|ok`).
- **shadcn mapping:** `src/index.css` maps shadcn HSL variables onto the `--soc-*` palette.
- **Utilities:** `.soc-focus` (accessible focus ring), `.soc-tabular` (tabular numerals for counts), `.soc-mono` (monospace for IDs/hashes), and `prefers-reduced-motion` support.

## Folder Layout
- `src/components/shared/` — App shell (`Layout.jsx`, `TopBar.jsx`, `Sidebar.jsx`, `CommandPalette.jsx`, `PageHeader.jsx`).
- `src/features/dashboard/` — Command Center widgets (`KpiStrip`, `NeedsDecisionPanel`, `AlertVolumeTrend`, `SeverityMixCard`, `WeeklyHeatmapCard`, `PlatformHealthCard`, `MitreCoverageCard`, `RecentActivityFeed`, `DashboardStates`).
- `src/features/governed-response/` — SOAR widgets (`LifecycleStepper`, `AuditChainPanel`, `ConfirmActionDialog`, `StatusPill`).
- `src/pages/` — Route-level pages (`Dashboard.jsx`, `AlertsPage.jsx`, `SOARPage.jsx`, etc.).
- `src/services/` — Axios API client (`api.js`) and domain services.

## Scripts
```bash
npm run test    # Vitest unit & contract tests (run backend pytest first in CI to refresh fixtures)
npm run lint    # ESLint across src/
npm run build   # Production Vite build (dist/)
```
