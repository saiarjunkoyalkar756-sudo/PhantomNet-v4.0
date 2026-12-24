import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchRecoveryPlansApi: vi.fn(),
  createRecoveryPlanApi: vi.fn(),
  approveRecoveryPlanApi: vi.fn(),
  verifyRecoveryPlanApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import RecoveryWorkspacePage from '../RecoveryWorkspacePage';

describe('RecoveryWorkspacePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchRecoveryPlansApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              plan_id: 'rec-101',
              title: 'Recover worker crash',
              scenario_key: 'worker_crash',
              objective: 'Reclaim lease once.',
              status: 'awaiting_approval',
              created_by: 'creator-1',
              dependencies: ['postgres'],
              verification_criteria: ['lease_reclaimed_once'],
            },
          ],
          scenarios: {
            worker_crash: { title: 'Worker crash mid-task' },
          },
        },
      },
    });
    mocks.approveRecoveryPlanApi.mockResolvedValue({ data: { data: { status: 'approved' } } });
  });

  it('renders recovery plans and triggers non-self approval', async () => {
    render(
      <MemoryRouter>
        <RecoveryWorkspacePage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Recover worker crash')).toBeInTheDocument();
    expect(screen.getByText('Simulation-Only')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Approve/i }));
    await waitFor(() => {
      expect(mocks.approveRecoveryPlanApi).toHaveBeenCalledWith('rec-101');
    });
  });
});
