# Detection Engine Architecture (Phase H)

- **Module:** `backend_api/detection/service.py`.
- **Rule version:** `det-rules-v1.0` (deterministic rules only).
- **Rules:**
  - `det-freq-burst` — >= 5 events from same source.
  - `det-repeated-pair` — >= 4 events for same source→destination pair.
  - `det-proto-deviation` — protocol label differing from dominant baseline.
- **Duplicate suppression:** Deterministic `finding_id` prevents duplicate findings on repeated rule evaluations.
- **Fact vs. AI separation:** Findings store observed rule facts and supporting event IDs; `POST /detection/findings/{id}/investigate` creates an AI task that must cite evidence IDs and cannot approve decisions.
