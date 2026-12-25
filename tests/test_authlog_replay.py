"""Unit tests for read-only sshd auth.log -> replay JSONL converter."""
from __future__ import annotations

from pathlib import Path

from backend_api.traffic_intel.log_replay import parse_replay_records
from scripts.authlog_to_replay_jsonl import convert_auth_log, parse_auth_log_line


def test_parse_auth_log_drops_usernames_and_integrates_with_replay(tmp_path: Path) -> None:
    log_file = tmp_path / "auth.log"
    log_file.write_text(
        "\n".join(
            [
                "2026-12-25T06:00:01Z host-a sshd[1234]: Failed password for invalid user secretuser from 198.51.100.7 port 54321 ssh2",
                "2026-12-25T06:00:05Z host-a sshd[1235]: Accepted publickey for ubuntu from 203.0.113.9 port 51111 ssh2",
                "2026-12-25T06:00:09Z host-a CRON[999]: unrelated line",
            ]
        ) + "\n",
        encoding="utf-8",
    )

    records = convert_auth_log(log_file, max_records=10)
    assert len(records) == 2
    assert records[0]["action"] == "DENY"
    assert records[0]["src_ip"] == "198.51.100.7"
    assert records[1]["action"] == "ALLOW"
    # Usernames must never leak into emitted records
    assert "secretuser" not in str(records)
    assert "ubuntu" not in str(records)

    accepted, rejected = parse_replay_records(records, source_format="firewall")
    assert len(accepted) == 2
    assert rejected == []
    assert all(e.provenance == "offline_replay:firewall" for e in accepted)
    assert parse_auth_log_line("not an sshd line") is None
