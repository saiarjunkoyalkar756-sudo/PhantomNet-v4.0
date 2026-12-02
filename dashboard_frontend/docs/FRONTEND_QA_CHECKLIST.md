# Frontend Manual QA Checklist

- [ ] **Login:** Sign in at `/login` with valid credentials; verify redirect to `/dashboard` and token persistence across refresh.
- [ ] **Tenant Indicator:** Confirm `TopBar` displays `Tenant: <tenant_id|default>` from `useAuthStore()`.
- [ ] **Command Palette (`⌘K` / `Ctrl+K`):** Press `⌘K` / `Ctrl+K` (or click the search bar), filter routes, navigate to `/alerts` and `/soar`, and press `ESC` to close.
- [ ] **Route Audit:** Visit `/dashboard`, `/alerts`, `/soar`, `/events`, `/case-management`, `/threat-hunting`, `/agents`, `/threat-graph`, `/siem-integration`, `/ai-decision-log`, `/settings`, and `/admin/dashboard` (as admin) with 0 console errors.
- [ ] **Backend Down:** Stop `gateway-service`; verify `Dashboard.jsx` and `AlertsPage.jsx` show `WidgetError` with a working **Retry** button and no crash.
- [ ] **Backend Up:** Start `gateway-service`; click **Retry** and verify data loads.
- [ ] **Empty Data:** With 0 alerts / 0 pending requests, verify every widget renders its honest empty state.
- [ ] **1,000 Alerts:** Load 1,000+ alerts in `/alerts`; verify pagination (25/page), sorting, search, and severity/status chips remain responsive.
- [ ] **Socket Disconnect & Reconnect:** Verify `Dashboard.jsx` shows `Reconnecting (polling)` when Socket.IO is disconnected and `Live feed` when connected.
