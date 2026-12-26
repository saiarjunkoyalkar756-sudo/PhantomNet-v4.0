import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import NetworkIntelligencePanel from '../NetworkIntelligencePanel';

vi.mock('@/components/platform/InteractiveGraphCanvas', () => ({
  default: ({ nodes, edges }) => (
    <div data-testid="mock-topology-canvas">
      {nodes.length} nodes / {edges.length} edges
    </div>
  ),
}));

const fetchNetworkAgentsApi = vi.fn();
const fetchNetworkAnalyticsApi = vi.fn();
const runNetworkAnalysisApi = vi.fn();
const replayOfflineLogsApi = vi.fn();
const replayUnifiedRawLogsApi = vi.fn();

vi.mock('@/services/platform.service', () => ({
  fetchNetworkAgentsApi: (...a) => fetchNetworkAgentsApi(...a),
  fetchNetworkAnalyticsApi: (...a) => fetchNetworkAnalyticsApi(...a),
  runNetworkAnalysisApi: (...a) => runNetworkAnalysisApi(...a),
  replayOfflineLogsApi: (...a) => replayOfflineLogsApi(...a),
  replayUnifiedRawLogsApi: (...a) => replayUnifiedRawLogsApi(...a),
}));

const mockAgentsResponse = {
  data: {
    data: {
      engine_version: '2.4.0',
      agent_count: 9,
      agents: [
        { role_key: 'network_traffic', title: 'Network Traffic Agent', depth_levels: ['B', 'C'] },
        { role_key: 'network_qa', title: 'Network QA Agent', depth_levels: ['C'] },
      ],
    },
  },
};

const mockAnalyticsResponse = (overrides = {}) => ({
  data: {
    data: {
      data_quality: { quality_status: 'good', duplicate_count: 0, metadata_conflict_count: 0 },
      traffic_analytics: { flow_count: 4, sample_size: 8 },
      dns_analytics: { dns_event_count: 2, nxdomain_count: 1 },
      topology: {
        node_count: 2,
        edge_count: 1,
        nodes: [
          { id: '203.0.113.10', label: '203.0.113.10' },
          { id: '10.0.0.5', label: '10.0.0.5' },
        ],
        edges: [{ source: '203.0.113.10', target: '10.0.0.5', protocol_label: 'ssh', event_count: 4 }],
      },
      behaviour_findings: [],
      ...overrides,
    },
  },
});

describe('NetworkIntelligencePanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchNetworkAgentsApi.mockResolvedValue(mockAgentsResponse);
    fetchNetworkAnalyticsApi.mockResolvedValue(mockAnalyticsResponse());
  });

  it('renders safety invariants, metrics, topology, and agent cards on load', async () => {
    render(<NetworkIntelligencePanel />);

    await waitFor(() => {
      expect(screen.getByText(/LIVE_TELEMETRY_DISABLED · ENFORCEMENT_DISABLED/i)).toBeTruthy();
      expect(screen.getByText(/Network & Traffic AI Intelligence v2\.4\.0/i)).toBeTruthy();
      expect(screen.getByTestId('mock-topology-canvas').textContent).toContain('2 nodes / 1 edges');
      expect(screen.getByText('Network Traffic Agent')).toBeTruthy();
    });
  });

  it('renders error alert when initial load fails', async () => {
    fetchNetworkAnalyticsApi.mockRejectedValueOnce({
      response: { data: { detail: 'network analytics unavailable' } },
    });

    render(<NetworkIntelligencePanel />);

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('network analytics unavailable');
    });
  });

  it('supports JSON Records replay mode including invalid JSON validation and successful submission', async () => {
    replayOfflineLogsApi.mockResolvedValueOnce({
      data: {
        data: {
          accepted_count: 2,
          rejected_count: 0,
          enforcement_enabled: false,
        },
      },
    });

    render(<NetworkIntelligencePanel />);
    await waitFor(() => expect(screen.getByText('Import Logs')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: /Import Logs/i }));
    const jsonTextarea = screen.getByLabelText(/Exported JSON log records/i);

    fireEvent.change(jsonTextarea, { target: { value: '{not-valid-json' } });
    fireEvent.click(screen.getByRole('button', { name: /Import & Analyze/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Invalid JSON');
    });
    expect(replayOfflineLogsApi).not.toHaveBeenCalled();

    const validRecords = [
      {
        timestamp: '2026-12-25T05:00:00Z',
        event_type: 'dns',
        src_ip: '10.0.0.5',
        dest_ip: '10.0.0.53',
        proto: 'UDP',
      },
    ];
    fireEvent.change(jsonTextarea, { target: { value: JSON.stringify(validRecords) } });
    fireEvent.change(screen.getByLabelText(/Offline replay log format/i), { target: { value: 'zeek' } });
    fireEvent.click(screen.getByRole('button', { name: /Import & Analyze/i }));

    await waitFor(() => {
      expect(replayOfflineLogsApi).toHaveBeenCalledWith(validRecords, 'zeek');
      expect(screen.getByRole('status').textContent).toContain('Offline replay imported: 2 accepted, 0 rejected · enforcement=false');
    });
    expect(fetchNetworkAnalyticsApi).toHaveBeenCalledTimes(2);
  });

  it('supports Raw Multi-Source Logs replay submission via replayUnifiedRawLogsApi and renders full summary', async () => {
    replayUnifiedRawLogsApi.mockResolvedValueOnce({
      data: {
        data: {
          mode: 'offline_unified_raw_replay',
          accepted_count: 3,
          deduplicated_count: 1,
          skipped_count: 1,
          source_counts: { ssh: 2, pfirewall: 1, web: 1 },
          password_spraying_pseudonymization: 'hmac_sha256_configured',
          enforcement_enabled: false,
        },
      },
    });

    render(<NetworkIntelligencePanel />);
    await waitFor(() => expect(screen.getByText('Import Logs')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: /Import Logs/i }));
    fireEvent.click(screen.getByRole('button', { name: /Raw Multi-Source Logs/i }));

    const sourceSelect = screen.getByLabelText(/Raw log source/i);
    const rawTextarea = screen.getByLabelText(/Raw multi-source log lines/i);

    fireEvent.change(sourceSelect, { target: { value: 'ssh' } });
    fireEvent.change(rawTextarea, {
      target: {
        value: [
          'Dec 25 12:00:01 host sshd[101]: Failed password for invalid user admin from 203.0.113.10 port 51234 ssh2',
          'Dec 25 12:00:02 host sshd[101]: Failed password for invalid user root from 203.0.113.10 port 51235 ssh2',
        ].join('\n'),
      },
    });

    fireEvent.change(sourceSelect, { target: { value: 'pfirewall' } });
    fireEvent.change(rawTextarea, {
      target: {
        value: '2026-12-25 12:00:03 DROP TCP 203.0.113.10 10.0.0.5 51234 22 0 - 0 0 0 - - - RECEIVE',
      },
    });

    fireEvent.change(sourceSelect, { target: { value: 'web' } });
    fireEvent.change(rawTextarea, {
      target: {
        value: '203.0.113.10 - - [25/Dec/2026:12:00:04 +0000] "GET /admin/.env HTTP/1.1" 404 128 "-" "curl/8.0"',
      },
    });

    expect(screen.getByText(/staged: ssh:2 · pfirewall:1 · web:1 \(4\/500\)/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Import & Analyze/i }));

    await waitFor(() => {
      expect(replayUnifiedRawLogsApi).toHaveBeenCalledWith({
        ssh: [
          'Dec 25 12:00:01 host sshd[101]: Failed password for invalid user admin from 203.0.113.10 port 51234 ssh2',
          'Dec 25 12:00:02 host sshd[101]: Failed password for invalid user root from 203.0.113.10 port 51235 ssh2',
        ],
        pfirewall: [
          '2026-12-25 12:00:03 DROP TCP 203.0.113.10 10.0.0.5 51234 22 0 - 0 0 0 - - - RECEIVE',
        ],
        web: [
          '203.0.113.10 - - [25/Dec/2026:12:00:04 +0000] "GET /admin/.env HTTP/1.1" 404 128 "-" "curl/8.0"',
        ],
      });
    });

    const statusBanner = screen.getByRole('status');
    expect(statusBanner.textContent).toContain('3 accepted');
    expect(statusBanner.textContent).toContain('1 deduplicated');
    expect(statusBanner.textContent).toContain('1 skipped');
    expect(statusBanner.textContent).toContain('ssh=2, pfirewall=1, web=1');
    expect(statusBanner.textContent).toContain('pseudonymization=hmac_sha256_configured');
    expect(statusBanner.textContent).toContain('enforcement_enabled=false');

    // Refreshes analytics after raw replay
    expect(fetchNetworkAnalyticsApi).toHaveBeenCalledTimes(2);
  });

  it('runs Network AI Analysis and displays run summary with enforcement=false', async () => {
    runNetworkAnalysisApi.mockResolvedValueOnce({
      data: {
        data: {
          run_id: 'run-net-24',
          depth: 'C',
          selected_agents: ['network_traffic', 'network_qa'],
          qa_status: 'pass',
          behaviour_findings: [],
          enforcement_executed: false,
        },
      },
    });

    render(<NetworkIntelligencePanel />);
    await waitFor(() => expect(screen.getByText('Run Network AI Analysis')).toBeTruthy());

    fireEvent.click(screen.getByRole('button', { name: /Run Network AI Analysis/i }));

    await waitFor(() => {
      expect(runNetworkAnalysisApi).toHaveBeenCalledWith('C');
      expect(screen.getByText(/run-net-24/i)).toBeTruthy();
      expect(screen.getByText(/Enforcement: false/i)).toBeTruthy();
    });
  });
});
