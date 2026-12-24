import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import AgentManagementPage from '@/pages/AgentManagementPage';
import useAuthStore from '@/store/authStore';
import * as platformService from '@/services/platform.service';

vi.mock('@/services/platform.service', () => ({
  fetchAgentsApi: vi.fn(),
  fetchTemplatesApi: vi.fn(),
  fetchConversationsApi: vi.fn(),
  fetchProvidersStatusApi: vi.fn(),
  fetchMessagesApi: vi.fn(),
  createAgentApi: vi.fn(),
  updateAgentApi: vi.fn(),
  archiveAgentApi: vi.fn(),
  duplicateAgentApi: vi.fn(),
  fetchAgentVersionsApi: vi.fn(),
  fetchAgentUsageApi: vi.fn(),
  restoreAgentVersionApi: vi.fn(),
  createConversationApi: vi.fn(),
  updateConversationApi: vi.fn(),
  postMessageApi: vi.fn(),
  retryMessageApi: vi.fn(),
  testAgentPlaygroundApi: vi.fn(),
}));

describe('AgentManagementPage (Phase 2)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'op', role: 'analyst' } });
    platformService.fetchAgentsApi.mockResolvedValue({
      items: [
        {
          id: 'agent-1',
          name: 'Docs Helper',
          category: 'writing',
          description: 'Edits docs cleanly.',
          system_instructions: 'Be concise.',
          model_provider: 'openai',
          model_name: 'gpt-4o-mini',
          configuration: { temperature: 0.3, max_tokens: 512 },
          status: 'active',
          current_version: 2,
        },
      ],
    });
    platformService.fetchTemplatesApi.mockResolvedValue({ items: [] });
    platformService.fetchConversationsApi.mockResolvedValue({
      items: [
        { id: 'conv-1', agent_id: 'agent-1', title: 'Drafting Chat', status: 'active', updated_at: '2026-12-24T05:00:00Z' },
      ],
    });
    platformService.fetchProvidersStatusApi.mockResolvedValue({ items: [{ provider: 'openai', configured: false }] });
    platformService.fetchMessagesApi.mockResolvedValue({
      items: [
        {
          id: 'm-1',
          role: 'assistant',
          content: 'Provider openai requires PHANTOMNET_AI_API_KEY on the backend.',
          metadata: { status: 'failed', error_code: 'missing_api_key' },
          created_at: '2026-12-24T05:00:05Z',
        },
      ],
      total: 1,
    });
    platformService.updateAgentApi.mockResolvedValue({ id: 'agent-1', current_version: 3 });
    platformService.retryMessageApi.mockResolvedValue({
      id: 'm-2',
      role: 'assistant',
      content: 'Retried reply!',
      metadata: { status: 'ok' },
      created_at: '2026-12-24T05:01:00Z',
    });
  });

  it('shows unconfigured provider banner and supports editing an agent to create a new version', async () => {
    render(
      <MemoryRouter>
        <AgentManagementPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('Docs Helper')).toBeInTheDocument());
    expect(screen.getByText(/No live LLM provider is configured/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Edit/i }));
    fireEvent.change(screen.getByPlaceholderText('Change summary'), { target: { value: 'Adjusted temperature' } });
    fireEvent.click(screen.getByRole('button', { name: /Save New Version/i }));

    await waitFor(() => {
      expect(platformService.updateAgentApi).toHaveBeenCalledWith(
        'agent-1',
        expect.objectContaining({
          name: 'Docs Helper',
          change_summary: 'Adjusted temperature',
          configuration: { temperature: 0.3, max_tokens: 512 },
        })
      );
    });
  });

  it('shows failed assistant message status and supports retry in Conversations', async () => {
    render(
      <MemoryRouter>
        <AgentManagementPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('Docs Helper')).toBeInTheDocument());
    fireEvent.click(screen.getByRole('tab', { name: 'Conversations' }));

    await waitFor(() => expect(screen.getByText(/missing_api_key/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));

    await waitFor(() => {
      expect(platformService.retryMessageApi).toHaveBeenCalledWith('conv-1', 'm-1');
      expect(screen.getByText('Retried reply!')).toBeInTheDocument();
    });
  });
});
