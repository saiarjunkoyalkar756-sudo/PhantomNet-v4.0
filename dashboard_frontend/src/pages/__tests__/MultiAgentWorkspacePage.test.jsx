import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchMultiAgentRolesApi: vi.fn(),
  registerMultiAgentRoleApi: vi.fn(),
  fetchMultiAgentDelegationsApi: vi.fn(),
  cancelMultiAgentDelegationApi: vi.fn(),
  fetchMultiAgentMessagesApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import MultiAgentWorkspacePage from '../MultiAgentWorkspacePage';

describe('MultiAgentWorkspacePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchMultiAgentRolesApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              role_key: 'orchestrator',
              name: 'Orchestrator Agent',
              description: 'Coordinates bounded multi-step tasks.',
              version: '1.0.0',
              capabilities: ['task:coordinate', 'task:delegate'],
              allowed_delegate_roles: ['planner', 'investigation'],
              lifecycle_state: 'active',
              requires_human_approval: false,
            },
          ],
        },
      },
    });
    mocks.fetchMultiAgentDelegationsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 'del-1',
              parent_task_id: '11111111-1111-1111-1111-111111111111',
              child_task_id: '22222222-2222-2222-2222-222222222222',
              from_role: 'orchestrator',
              to_role: 'investigation',
              goal: 'Inspect synthetic burst',
              depth: 1,
              trace_id: 'trc_abc123',
              budget: { max_tokens: 2000, max_duration_sec: 60 },
              status: 'pending',
            },
          ],
        },
      },
    });
    mocks.fetchMultiAgentMessagesApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              message_id: 'msg-1',
              sender_role: 'investigation',
              recipient_role: 'evidence',
              message_type: 'finding',
              trace_id: 'trc_abc123',
              hop_count: 1,
              provenance: 'multi_agent_runtime',
              status: 'recorded',
            },
          ],
        },
      },
    });
    mocks.cancelMultiAgentDelegationApi.mockResolvedValue({
      data: { data: { cancelled_count: 2 } },
    });
  });

  it('renders role registry, delegations, and messages from real APIs', async () => {
    render(
      <MemoryRouter>
        <MultiAgentWorkspacePage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Orchestrator Agent')).toBeInTheDocument();
    expect(screen.getByText('Simulation-Only')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Delegations/i }));
    expect(await screen.findByText('Inspect synthetic burst')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Cancel Tree/i }));
    await waitFor(() => {
      expect(mocks.cancelMultiAgentDelegationApi).toHaveBeenCalledWith(
        '11111111-1111-1111-1111-111111111111',
        { reason: 'Cancelled from Multi-Agent Workspace' },
      );
    });

    fireEvent.click(screen.getByRole('button', { name: /Agent Messages/i }));
    expect(await screen.findByText('investigation → evidence')).toBeInTheDocument();
    expect(screen.getByText('multi_agent_runtime')).toBeInTheDocument();
  });
});
