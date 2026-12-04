"""Tests for lightweight host telemetry & SIEM log shipper."""
from __future__ import annotations

from unittest.mock import patch

from phantomnet_agent.shipper import collect_host_metadata, read_recent_log_lines, run_shipper_cycle


def test_collect_host_metadata_and_read_recent_logs(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("line1\nline2\n\nline3\n", encoding="utf-8")

    meta = collect_host_metadata()
    assert meta["agent_id"].startswith("agent-")
    assert meta["status"] == "online"

    lines = read_recent_log_lines(str(log_file), max_lines=2)
    assert lines == ["line2", "line3"]


def test_run_shipper_cycle_posts_heartbeat_and_logs(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("web-01 sshd[12]: Failed password for root\n", encoding="utf-8")

    with patch("phantomnet_agent.shipper.post_json", return_value=(200, '{"ok":true}')) as mock_post:
        res = run_shipper_cycle(
            gateway_url="http://127.0.0.1:8011",
            tenant_id="default",
            ingest_key="pn_ing_test_secret",
            log_path=str(log_file),
        )

    assert res["status"] == 200
    assert res["shipped_count"] == 2
    assert mock_post.call_args.args[0] == "http://127.0.0.1:8011/api/enterprise/siem/ship"



def test_shipper_retries_dlq_spool_and_replay(tmp_path):
    log_file = tmp_path / "auth.log"
    log_file.write_text("web-01 sshd[12]: Failed password for root\n", encoding="utf-8")
    dlq_file = tmp_path / "dlq.jsonl"

    with patch("phantomnet_agent.shipper.post_json", side_effect=RuntimeError("network down")):
        res_fail = run_shipper_cycle(
            gateway_url="http://127.0.0.1:8011",
            tenant_id="default",
            ingest_key="pn_ing_test_secret",
            log_path=str(log_file),
            eve_log_path=None,
            dlq_path=str(dlq_file),
            max_retries=2,
            retry_delay=0.0,
        )
    assert res_fail["dlq_queued"] is True
    assert dlq_file.exists()

    with patch("phantomnet_agent.shipper.post_json", return_value=(200, '{"ok":true}')) as mock_post:
        res_ok = run_shipper_cycle(
            gateway_url="http://127.0.0.1:8011",
            tenant_id="default",
            ingest_key="pn_ing_test_secret",
            log_path=str(log_file),
            eve_log_path=None,
            dlq_path=str(dlq_file),
            max_retries=2,
            retry_delay=0.0,
        )
    assert res_ok["status"] == 200
    assert res_ok["dlq_replayed"] == 1
    assert not dlq_file.exists()
    assert mock_post.call_count == 2
    sent_headers = mock_post.call_args.args[2]
    assert "X-PhantomNet-Signature" in sent_headers
    assert "X-PhantomNet-Batch-ID" in sent_headers
