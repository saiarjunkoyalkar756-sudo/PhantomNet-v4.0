import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchV06ReportsApi: vi.fn(),
  runV06AnalysisApi: vi.fn(),
}));

vi.mock('@/services/platform.service', () => mocks);

import V06DecisionQualityPanel from '../V06DecisionQualityPanel';

describe('V06DecisionQualityPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders empty, error, and disputed decision-quality report states honestly', async () => {
    mocks.fetchV06ReportsApi.mockResolvedValueOnce({ data: { items: [] } });
    const empty = render(<V06DecisionQualityPanel />);
    await waitFor(() => expect(screen.getByText(/No V0\.6 decision reports yet/i)).toBeInTheDocument());
    expect(screen.getByText(/Simulation-Only · enforcement=false/i)).toBeInTheDocument();
    empty.unmount();

    mocks.fetchV06ReportsApi.mockRejectedValueOnce(new Error('v06 offline'));
    const err = render(<V06DecisionQualityPanel />);
    await waitFor(() => expect(screen.getByText(/v06 offline/i)).toBeInTheDocument());
    err.unmount();

    mocks.fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        items: [
          {
            report_id: 'rpt-v06-disp',
            investigation_id: 'inv-core-d1',
            executive_summary: 'Disputed offline assessment.',
            consensus: { outcome: 'disputed', weighted_confidence: 0.42 },
            risk_intelligence: {
              severity: 'critical',
              confidence: 0.42,
              evidence_strength: 'low',
              potential_impact: 'high',
              investigation_priority: 'p1_immediate_review',
            },
            evidence_intelligence: {
              observed_relation_count: 12,
              inferred_relation_count: 5,
              independent_source_count: 2,
              duplicate_event_ids: 0,
            },
            independent_challenge: {
              challenge_status: 'rejected',
              challenges: [{ outcome: 'rejected', challenge_type: 'fabricated_evidence_ref', reason: 'unknown_event_ids:fake-1' }],
            },
            observed_facts: ['12 observed links.'],
            inferences: ['Outcome disputed.'],
            hypotheses: ['Credential access indicator.'],
          },
        ],
      },
    });
    render(<V06DecisionQualityPanel />);
    await waitFor(() => expect(screen.getByText('disputed')).toBeInTheDocument());
    expect(screen.getByText(/severity=critical/i)).toBeInTheDocument();
    expect(screen.getByText(/confidence=0\.42/i)).toBeInTheDocument();
    expect(screen.getByText(/fabricated_evidence_ref/i)).toBeInTheDocument();
    expect(screen.getByText(/Observed: 12 observed links/i)).toBeInTheDocument();
  });
});
