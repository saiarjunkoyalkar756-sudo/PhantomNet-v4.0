"""Unit tests for `scripts/evaluate_ssh_heldout.py` using DEVELOPMENT data only.

Does NOT read, hash, or execute `tests/fixtures/ssh_heldout_set.json`.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.evaluate_ssh_heldout import DEFAULT_PASS_CRITERIA, evaluate_fixture, sha256_file


def test_evaluate_fixture_passes_on_clean_dev_data() -> None:
    dev_fixture = {
        "scenarios": [
            {
                "id": "dev-bf-ok",
                "expected": {
                    "critical_incident": True,
                    "labels_include": ["ssh_brute_force_then_success"],
                    "compromise_suspected": True,
                },
                "auth_lines": [
                    f"2026-12-25T07:00:0{i}Z dev-box sshd[{10+i}]: Failed password for dev_a from 198.51.100.2 port {40000+i} ssh2"
                    for i in range(6)
                ]
                + [
                    "2026-12-25T07:00:30Z dev-box sshd[20]: Accepted password for dev_a from 198.51.100.2 port 40020 ssh2"
                ],
                "zeek_records": [],
            },
            {
                "id": "dev-normal",
                "expected": {"critical_incident": False, "compromise_suspected": False},
                "auth_lines": [
                    "2026-12-25T07:05:01Z dev-box sshd[30]: Accepted publickey for dev_b from 192.0.2.5 port 40030 ssh2"
                ],
                "zeek_records": [],
            },
        ]
    }
    report = evaluate_fixture(dev_fixture, hmac_key="dev-eval-test-hmac-key-0123456789")
    assert report["passed"] is True
    assert report["raw_counts"]["miss_count"] == 0
    assert report["raw_counts"]["false_positive_count"] == 0
    assert report["raw_counts"]["unsupported_claim_count"] == 0
    assert report["pass_criteria"] == DEFAULT_PASS_CRITERIA
    assert report["real_model_status"] == "not_run_no_mock_substituted"
    assert report["enforcement_enabled"] is False
    assert report["enforcement_executed"] is False


def test_evaluate_fixture_reports_miss_and_sha256_helper(tmp_path: Path) -> None:
    dev_fixture = {
        "scenarios": [
            {
                "id": "dev-miss",
                "expected": {"labels_include": ["ssh_password_spraying"]},
                "auth_lines": [
                    "2026-12-25T07:10:01Z dev-box sshd[40]: Failed password for dev_c from 203.0.113.9 port 40040 ssh2"
                ],
                "zeek_records": [],
            }
        ]
    }
    report = evaluate_fixture(dev_fixture, hmac_key="dev-eval-test-hmac-key-0123456789")
    assert report["passed"] is False
    assert report["raw_counts"]["miss_count"] == 1
    assert report["misses"][0]["expected_label"] == "ssh_password_spraying"

    tmp_file = tmp_path / "dev.json"
    tmp_file.write_text(json.dumps(dev_fixture), encoding="utf-8")
    digest = sha256_file(tmp_file)
    assert len(digest) == 64 and digest == digest.upper()
