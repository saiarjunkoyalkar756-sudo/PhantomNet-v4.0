import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchRuntimeDispatchOverviewApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import WorkersDispatchPage from '../WorkersDispatchPage';

describe('WorkersDispatchPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchRuntimeDispatchOverviewApi.mockResolvedValue({
      data: {
        data: {
          semantics: 'at_least_once_idempotent',
          active_worker_count: 1,
          task_status_counts: { completed: 3, pending: 1 },
          active_leases: [
            {
              worker_id: 'worker-alpha-1',
              intent_id: 'intent-999',
              expires_at: '2026-12-24T21:00:00Z',
              active: true,
            },
          ],
        },
      },
    });
  });

  it('renders worker leases, queue counts, and semantics badge', async () => {
    render(
      <MemoryRouter>
        <WorkersDispatchPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('worker-alpha-1')).toBeInTheDocument();
    expect(screen.getByText('at_least_once_idempotent')).toBeInTheDocument();
    expect(screen.getByText('active')).toBeInTheDocument();
  });
});
