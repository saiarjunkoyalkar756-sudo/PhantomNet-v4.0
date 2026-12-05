#!/usr/bin/env bash
# PhantomNet v4.0 — External Linux + Suricata + FIM Sensor Installer
set -euo pipefail

GATEWAY_URL="${PHANTOMNET_GATEWAY_URL:-https://phantomnet.3.27.169.179.nip.io}"
TENANT_ID="${PHANTOMNET_TENANT_ID:-default}"
INGEST_KEY="${PHANTOMNET_INGEST_KEY:?Set PHANTOMNET_INGEST_KEY before running}"
INSTALL_DIR="${PHANTOMNET_AGENT_DIR:-/opt/phantomnet-agent}"

sudo mkdir -p "$INSTALL_DIR/phantomnet_agent" /var/spool/phantomnet
sudo chmod 700 /var/spool/phantomnet

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
sudo cp "$REPO_ROOT/phantomnet_agent/"*.py "$INSTALL_DIR/phantomnet_agent/"

sudo tee /etc/default/phantomnet-sensor >/dev/null <<EOF
PHANTOMNET_GATEWAY_URL=$GATEWAY_URL
PHANTOMNET_TENANT_ID=$TENANT_ID
PHANTOMNET_INGEST_KEY=$INGEST_KEY
PHANTOMNET_LOG_PATH=/var/log/auth.log
PHANTOMNET_EVE_LOG_PATH=/var/log/suricata/eve.json
PHANTOMNET_DLQ_PATH=/var/spool/phantomnet/dlq.jsonl
PHANTOMNET_FIM_STATE_PATH=/var/spool/phantomnet/fim_baseline.json
PHANTOMNET_PROC_ROOT=/proc
PHANTOMNET_SHIP_INTERVAL=30
EOF
sudo chmod 600 /etc/default/phantomnet-sensor

sudo tee /etc/systemd/system/phantomnet-sensor.service >/dev/null <<EOF
[Unit]
Description=PhantomNet v4.0 Host, FIM & Suricata EVE Telemetry Shipper
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=/etc/default/phantomnet-sensor
ExecStart=/usr/bin/python3 -m phantomnet_agent.shipper
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now phantomnet-sensor.service
sudo systemctl status phantomnet-sensor.service --no-pager

