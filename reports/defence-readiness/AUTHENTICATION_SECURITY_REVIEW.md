# Authentication & Security Review

- **Date:** 2026-12-26
- **Scope:** Local static code review of `dashboard_frontend/src/pages/Login.jsx`, `dashboard_frontend/src/store/authStore.js`, and observed read-only browser behavior on `http://127.0.0.1:3000`.

## Findings

### 1. Client-Side Token Storage (`MEDIUM`)
- **File:** `dashboard_frontend/src/store/authStore.js` (lines 55–56)
- **Observation:** `accessToken` and `refreshToken` are stored via `js-cookie` (`Cookies.set(..., { secure: true, sameSite: 'strict' })`). Because these are set in JavaScript, they are **not `HttpOnly`**, making them readable to any XSS payload executing in the dashboard origin.
- **Recommendation:** Migrate session cookies to server-set `HttpOnly; Secure; SameSite=Strict` cookies before any broader exposure.

### 2. Observed Auto-Auth on Tunneled VPS Dashboard (`HIGH — Verify Before Exposure`)
- **Observation:** Read-only browser verification of `http://127.0.0.1:3000` observed an initial `/login` load (`401`/`404` console entries) followed by automatic `POST /api/auth/token [200]` and redirect to `/overview` without user input.
- **Code check:** Current `main`'s `dashboard_frontend/src/pages/Login.jsx` contains **no** auto-login effect — it only submits `/auth/token` on form submit or enters isolated `demoMode` (`accessToken: null`, `permissions: []`) when the user clicks **Explore Demo Workspace**.
- **Action required:** Verify what build/env flag is running on the VPS before exposing port `3000` beyond loopback SSH tunneling. Ensure no auto-login wrapper or default credential injection exists in production builds.

### 3. Form Accessibility Issue (`LOW`)
- DevTools flagged 5–6 form fields missing `id` or `name` attributes across dashboard views (non-blocking).

### 4. Exposed Keys in Chat (`HIGH — User Action`)
- Plaintext third-party API keys were pasted in chat earlier in this session. None were echoed, logged, committed, or called by automation. **Owner must rotate/revoke all exposed keys immediately.**

### 5. Positive Controls Verified
- `deploy/community/docker-compose.yml` binds host ports strictly to `127.0.0.1` (`check_security_invariants.py` exit `0`).
- `enterDemoMode()` sets `accessToken: null` and `permissions: []` (`isDemo: true`).
- `scripts/check_security_invariants.py` found `0` hardcoded secrets and `0` banned buzzwords.
