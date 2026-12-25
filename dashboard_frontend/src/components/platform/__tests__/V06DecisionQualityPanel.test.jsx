import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import V06DecisionQualityPanel from '../V06DecisionQualityPanel';

const renderPanel = (initialEntry = '/defence-readiness') =>
  render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <V06DecisionQualityPanel />
    </MemoryRouter>,
  );

const fetchV06ReportsApi = vi.fn();
const runV06AnalysisApi = vi.fn();

vi.mock('@/services/platform.service', () => ({
  fetchV06ReportsApi: (...a) => fetchV06ReportsApi(...a),
  runV06AnalysisApi: (...a) => runV06AnalysisApi(...a),
}));

describe('V06DecisionQualityPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders empty state when no V0.6 decision reports exist', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });
    renderPanel();
    await waitFor(() => {
      expect(screen.getByText(/No V0.6 decision reports yet/i)).toBeTruthy();
    });
  });

  it('renders error state when backend fails', async () => {
    fetchV06ReportsApi.mockRejectedValueOnce({ response: { data: { detail: 'v06 unavailable' } } });
    renderPanel();
    await waitFor(() => {
      expect(screen.getByText('v06 unavailable')).toBeTruthy();
    });
  });

  it('renders disputed consensus, challenges, agents, cannot_conclude, and historical selector', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              report_id: 'rpt-v06-1',
              content_fingerprint: 'abcdef1234567890abcdef12',
              investigation_id: 'inv-v06-1',
              executive_summary: 'V0.6 offline assessment: outcome=disputed',
              consensus: { outcome: 'disputed', evidence_status: 'findings_disputed', reasons: ['Penalty applied'] },
              risk_intelligence: {
                severity: 'critical',
                confidence: 0.35,
                evidence_strength: 'low',
                potential_impact: 'high',
                investigation_priority: 'p1_immediate_review',
                risk_confidence_explanation: 'Severity critical while confidence is low due to QA rejection.',
              },
              evidence_intelligence: {
                observed_relation_count: 3,
                inferred_relation_count: 4,
                independent_source_count: 2,
                duplicate_event_ids: 0,
                missing_evidence: ['malformed_timestamps_present'],
              },
              independent_challenge: {
                challenge_status: 'rejected',
                challenges: [{ outcome: 'rejected', challenge_type: 'fabricated_evidence_ref', reason: 'unknown id' }],
              },
              agent_contributions: {
                network_traffic: { status: 'completed' },
                dns_intelligence: { status: 'failed' },
              },
              agent_disagreements: [{ type: 'partial_agent_failure', detail: 'dns_intelligence failed' }],
              observed_facts: ['8 normalized offline events'],
              inferences: ['Consensus outcome: disputed'],
              hypotheses: ['Credential Access Indicator'],
              cannot_conclude: ['Cannot claim real-world detection accuracy.'],
              evaluation_limitations: ['Synthetic/offline replay scope only.'],
            },
            {
              report_id: 'rpt-v06-0',
              content_fingerprint: '111111222222333333444444',
              investigation_id: 'inv-v06-0',
              executive_summary: 'Older clean report',
              consensus: { outcome: 'consensus', evidence_status: 'findings_supported', reasons: [] },
              risk_intelligence: { severity: 'medium', confidence: 0.83 },
              evidence_intelligence: { observed_relation_count: 2, inferred_relation_count: 1, independent_source_count: 2, duplicate_event_ids: 0, missing_evidence: [] },
              independent_challenge: { challenge_status: 'accepted', challenges: [] },
              agent_contributions: { network_traffic: { status: 'completed' } },
              agent_disagreements: [],
              observed_facts: [],
              inferences: [],
              hypotheses: [],
              cannot_conclude: [],
              evaluation_limitations: [],
            },
          ],
          total: 2,
        },
      },
    });
    renderPanel();
    await waitFor(() => {
      expect(screen.getByText(/inv-v06-1/)).toBeTruthy();
      expect(screen.getByText(/fp:abcdef123456/)).toBeTruthy();
      expect(screen.getByText(/Degraded \/ Disputed/i)).toBeTruthy();
      expect(screen.getByText(/fabricated_evidence_ref/i)).toBeTruthy();
      expect(screen.getByText(/dns_intelligence: failed/i)).toBeTruthy();
      expect(screen.getByText(/Cannot claim real-world detection accuracy/i)).toBeTruthy();
      expect(screen.getByText(/Severity critical while confidence is low/i)).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText(/Select historical decision report/i), {
      target: { value: 'rpt-v06-0' },
    });
    await waitFor(() => {
      expect(screen.getByText(/Older clean report/i)).toBeTruthy();
    });
  });
});
