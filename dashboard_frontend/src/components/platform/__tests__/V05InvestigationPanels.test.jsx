import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/components/platform/InteractiveGraphCanvas', () => ({
  default: ({ title, nodes, edges }) => (
    <div data-testid="mock-graph-canvas">
      {title} ({nodes.length} nodes / {edges.length} edges)
    </div>
  ),
}));

const mocks = vi.hoisted(() => ({
  fetchV05ReportsApi: vi.fn(),
  runV05InvestigationApi: vi.fn(),
  fetchDefenceCoreRunsApi: vi.fn(),
  runDefenceCoreApi: vi.fn(),
  fetchSshIncidentsApi: vi.fn(),
  analyzeSshIncidentsApi: vi.fn(),
  reviewSshIncidentApi: vi.fn(),
  simulateSshIncidentApi: vi.fn(),
  rollbackSshIncidentApi: vi.fn(),
  fetchSshIncidentAuditApi: vi.fn(),
}));

vi.mock('@/services/platform.service', () => mocks);

import DefenceCorePanel from '../DefenceCorePanel';
import SshIncidentsPanel from '../SshIncidentsPanel';
import V05InvestigationPanel from '../V05InvestigationPanel';

describe('V0.5 local investigation UI panels', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('V05InvestigationPanel renders empty, error, and populated report states honestly', async () => {
    mocks.fetchV05ReportsApi.mockResolvedValueOnce({ data: { items: [] } });
    const { unmount } = render(<V05InvestigationPanel />);
    await waitFor(() => expect(screen.getByText(/No V0\.5 investigation reports persisted yet/i)).toBeInTheDocument());
    expect(screen.getByText(/Simulation-Only · enforcement=false/i)).toBeInTheDocument();
    unmount();

    mocks.fetchV05ReportsApi.mockRejectedValueOnce(new Error('backend offline'));
    const errView = render(<V05InvestigationPanel />);
    await waitFor(() => expect(screen.getByText(/backend offline/i)).toBeInTheDocument());
    errView.unmount();

    mocks.fetchV05ReportsApi.mockResolvedValueOnce({
      data: {
        items: [
          {
            report_id: 'rpt-v05-test01',
            investigation_id: 'inv-core-test01',
            risk_explanation: {
              risk_tier: 'critical',
              risk_score: 92,
              confidence: 0.9,
              evidence_completeness: 1.0,
              risk_factors: ['Correlated multi-stage attack chain detected.'],
              uncertainty_notes: ['Synthetic records only.'],
            },
            qa: { verdict: 'pass' },
            attack_chain_reconstruction: { event_count: 15, total_span_seconds: 120, chain_count: 1 },
            evidence_graph: {
              nodes: [
                { id: 'inv-core-test01', label: 'inv', type: 'investigation', meta: {} },
                { id: 'ev-1', label: 'ev-1', type: 'evidence', meta: {} },
              ],
              edges: [{ source: 'ev-1', target: 'inv-core-test01', label: 'supports' }],
              node_count: 2,
              edge_count: 1,
            },
            contradiction_analysis: {
              contradiction_count: 0,
              contradictions: [],
              false_positive_note_count: 1,
              false_positive_notes: [{ type: 'single_event_web_probe', detail: 'Needs corroboration.' }],
            },
          },
        ],
      },
    });
    render(<V05InvestigationPanel />);
    await waitFor(() => expect(screen.getByText(/rpt-v05-test01/i)).toBeInTheDocument());
    expect(screen.getByText(/risk=critical \(92\/100\)/i)).toBeInTheDocument();
    expect(screen.getByText(/conf=0\.9/i)).toBeInTheDocument();
    expect(screen.getByText(/single_event_web_probe/i)).toBeInTheDocument();
    expect(screen.getByTestId('mock-graph-canvas')).toHaveTextContent('2 nodes / 1 edges');
  });

  it('DefenceCorePanel surfaces degraded partial agent failure and handoffs', async () => {
    mocks.fetchDefenceCoreRunsApi.mockResolvedValueOnce({
      data: {
        items: [
          {
            core_version: '0.4.1',
            investigation_id: 'inv-core-deg01',
            event_count: 9,
            findings: [{ finding_id: 'f1' }],
            chains: [],
            evidence_refs: ['ev-1'],
            duration_ms: 4.2,
            risk_assessment: { risk_tier: 'medium', risk_score: 58 },
            qa: { verdict: 'evidence_linked' },
            explanation: { mode: 'disabled' },
            approval: { status: 'awaiting_human_approval' },
            agent_results: [
              {
                agent_id: 'network_traffic',
                execution_id: 'e1',
                status: 'completed',
                execution_mode: 'deterministic_rule',
                reasoning_summary: 'Analyzed 9 normalized events.',
                confidence: 0.9,
                evidence_references: ['ev-1'],
                duration_ms: 0.5,
                limitations: [],
              },
              {
                agent_id: 'dns_intelligence',
                execution_id: 'e2',
                status: 'failed',
                execution_mode: 'failed',
                reasoning_summary: 'Agent failed; others preserved.',
                confidence: 0.0,
                evidence_references: [],
                duration_ms: 0.2,
                limitations: ['agent_exception:RuntimeError:dns_boom'],
              },
            ],
            agent_handoffs: [
              { handoff_id: 'h1', from_agent: 'network_traffic', to_agent: 'traffic_behaviour', evidence_references: ['ev-1'] },
            ],
          },
        ],
      },
    });
    render(<DefenceCorePanel />);
    await waitFor(() => expect(screen.getByText(/Degraded \(partial agent failure\)/i)).toBeInTheDocument());
    expect(screen.getByText(/network_traffic → traffic_behaviour/i)).toBeInTheDocument();
    expect(screen.getByText(/dns_boom/i)).toBeInTheDocument();
  });

  it('SshIncidentsPanel renders incident evidence IDs, approval state, and simulation label', async () => {
    mocks.fetchSshIncidentsApi.mockResolvedValueOnce({
      data: {
        items: [
          {
            incident_id: 'inc-ssh-ui-1',
            label: 'ssh_brute_force_then_success',
            severity: 'critical',
            source_id: '198.51.100.10',
            destination_id: 'ssh-sim-1',
            compromise_suspected: true,
            approval_state: 'awaiting_human_approval',
            simulated_state: 'normal',
            qa: { verdict: 'pass' },
            proposal: { target: '198.51.100.10', reason: 'Corroborated SSH burst.', expiry_seconds: 900 },
            supporting_event_ids: ['ev-s1', 'ev-s2'],
          },
        ],
      },
    });
    render(<SshIncidentsPanel />);
    await waitFor(() => expect(screen.getByText('ssh_brute_force_then_success')).toBeInTheDocument());
    expect(screen.getByText(/ev-s1, ev-s2/i)).toBeInTheDocument();
    expect(screen.getByText(/approval: awaiting_human_approval/i)).toBeInTheDocument();
    expect(screen.getByText(/Simulation-Only · enforcement=false/i)).toBeInTheDocument();
  });
});
