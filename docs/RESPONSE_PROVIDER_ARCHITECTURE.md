# Response Provider Architecture (Phase H)

- **Module:** `backend_api/response_providers/service.py`.
- **Safety boundary:** `enforcement_enabled = False` on **all** providers. No live firewall rules, network blocking, endpoint isolation, packet manipulation, or external infrastructure changes are executed.
- **Built-in provider:** `simulator-provider` (`ready`, `is_simulated=True`).
- **Contract-only adapters:** `firewall-adapter`, `endpoint-adapter` (`not_configured`, `enforcement_enabled=False`).
- **Verification records:** Simulated outcomes always record `verification.verified = False` and `verification.status = "simulated_only"`.
