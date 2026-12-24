import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchGovernanceOverviewApi: vi.fn(),
  fetchDecisionsApi: vi.fn(),
  fetchDecisionSimulationsApi: vi.fn(),
  evaluateDecisionApi: vi.fn(),
  approveDecisionApi: vi.fn(),
  rejectDecisionApi: vi.fn(),
  clarifyDecisionApi: vi.fn(),
  simulateDecisionApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import DecisionsPage from '../DecisionsPage';

describe('DecisionsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchGovernanceOverviewApi.mockResolvedValue({
      data: {
        data: {
          total_decisions: 3,
          pending_reviews: 1,
          approved: 1,
          rejected: 0,
          simulated_outcomes: 1,
        },
      },
    });
    mocks.fetchDecisionsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              decision_id: 'dec-1',
              title: 'Simulated containment review',
              description: 'Deterministic policy requires approval.',
              category: 'simulated_containment',
              status: 'awaiting_approval',
              confidence: 0.88,
              version: 2,
              evidence_refs: ['classification:cls-1'],
              policy_evaluation: {
                policy_id: 'pol-human-approval-gate',
                result: 'require_approval',
                explanation: 'Explicit human approval required.',
              },
            },
          ],
        },
      },
    });
    mocks.fetchDecisionSimulationsApi.mockResolvedValue({ data: { data: { items: [] } } });
    mocks.approveDecisionApi.mockResolvedValue({
      data: {
        data: {
          decision_id: 'dec-1',
          title: 'Simulated containment review',
          status: 'approved',
          version: 3,
          evidence_refs: ['classification:cls-1'],
        },
      },
    });
  });

  it('renders simulation-only badge and approves a pending decision', async () => {
    render(
      <MemoryRouter>
        <DecisionsPage />
      </MemoryRouter>
    );

    expect(screen.getByText('Simulation Only')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('3')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: 'Approval Center' }));
    await waitFor(() => {
      expect(screen.getByText('Simulated containment review')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Simulated containment review'));
    fireEvent.click(screen.getByRole('button', { name: /Approve/i }));

    await waitFor(() => {
      expect(mocks.approveDecisionApi).toHaveBeenCalledWith('dec-1', {
        comment: '',
        expected_version: 2,
      });
    });
  });

  it('shows error alert when backend fails', async () => {
    mocks.fetchGovernanceOverviewApi.mockRejectedValueOnce({
      response: { data: { detail: 'Governance API offline' } },
    });
    render(
      <MemoryRouter>
        <DecisionsPage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Governance API offline');
    });
  });
});
