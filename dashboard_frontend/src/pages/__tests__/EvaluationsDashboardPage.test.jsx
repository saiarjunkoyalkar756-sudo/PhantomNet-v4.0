import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchGovernanceEvaluationsApi: vi.fn(),
  runGovernanceEvaluationApi: vi.fn(),
  fetchIntegrationContractsApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import EvaluationsDashboardPage from '../EvaluationsDashboardPage';

describe('EvaluationsDashboardPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchGovernanceEvaluationsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              evaluation_id: 'eval-001',
              actor: 'operator',
              metrics: {
                decision_accuracy: 0.8,
                precision: 0.6667,
                recall: 1.0,
                evidence_completeness: 0.9333,
                policy_compliance: 1.0,
                human_approval_compliance: 1.0,
                enforcement_executed: false,
              },
            },
          ],
        },
      },
    });
    mocks.fetchIntegrationContractsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              contract_id: 'response.simulation_ledger',
              version: '1.0.0',
              kind: 'response_adapter',
              mode: 'simulation_only',
              enforcement_enabled: false,
              limitations: 'Tabletop only.',
            },
          ],
        },
      },
    });
    mocks.runGovernanceEvaluationApi.mockResolvedValue({
      data: { data: { evaluation_id: 'eval-002' } },
    });
  });

  it('renders synthetic metrics, integration contracts, and runs evaluation', async () => {
    render(
      <MemoryRouter>
        <EvaluationsDashboardPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('eval-001')).toBeInTheDocument();
    expect(screen.getByText('response.simulation_ledger')).toBeInTheDocument();
    expect(screen.getByText('Synthetic Only')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Run Evaluation/i }));
    await waitFor(() => {
      expect(mocks.runGovernanceEvaluationApi).toHaveBeenCalledTimes(1);
    });
  });
});
