import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import OverviewPage from '@/pages/OverviewPage';
import useAuthStore from '@/store/authStore';
import * as platformService from '@/services/platform.service';

vi.mock('@/services/platform.service', () => ({
  fetchTasks: vi.fn(),
  fetchAgentsApi: vi.fn(),
  fetchAgentSessions: vi.fn(),
  fetchExecutionEvents: vi.fn(),
  fetchProvidersStatusApi: vi.fn(),
  fetchTrafficOverviewApi: vi.fn(),
  fetchEvidenceOverviewApi: vi.fn(),
  fetchGovernanceOverviewApi: vi.fn(),
}));

describe('OverviewPage unified dashboard & live vs demo separation (Phase F)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    platformService.fetchTrafficOverviewApi.mockResolvedValue({ data: { data: { total_events: 20 } } });
    platformService.fetchEvidenceOverviewApi.mockResolvedValue({ data: { data: { total_evidence: 14 } } });
    platformService.fetchGovernanceOverviewApi.mockResolvedValue({
      data: { data: { pending_reviews: 2, simulated_outcomes: 1 } },
    });
  });

  it('shows real persisted counts across Tasks, Agents, Traffic, Evidence, and Governance without DemoNotice', async () => {
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'admin', role: 'admin' } });
    platformService.fetchTasks.mockResolvedValue({
      items: [
        { id: 't1', title: 'Live Task A', status: 'waiting_for_input', progress: 40 },
        { id: 't2', title: 'Live Task B', status: 'completed', progress: 100 },
        { id: 't3', title: 'Live Task C', status: 'failed', progress: 20 },
      ],
    });
    platformService.fetchAgentsApi.mockResolvedValue({
      items: [{ id: 'a1', name: 'Summary Bot', status: 'active', model_provider: 'openai', current_version: 2 }],
    });
    platformService.fetchAgentSessions.mockResolvedValue({ items: [] });
    platformService.fetchExecutionEvents.mockResolvedValue({ items: [] });
    platformService.fetchProvidersStatusApi.mockResolvedValue({ items: [{ provider: 'openai', configured: true }] });

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText('Live Task A')).toBeInTheDocument());
    expect(screen.queryByText(/local demo fixtures/i)).not.toBeInTheDocument();
    expect(screen.getByText(/1 failed · 3 total/i)).toBeInTheDocument();
    expect(screen.getByText('Summary Bot')).toBeInTheDocument();
    expect(screen.getByText('20')).toBeInTheDocument();
    expect(screen.getByText('14')).toBeInTheDocument();
    expect(screen.getByText(/1 simulated · Simulation Only/i)).toBeInTheDocument();
  });

  it('shows honest empty and unavailable states on partial optional-module failure', async () => {
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'admin', role: 'admin' } });
    platformService.fetchTasks.mockResolvedValue({ items: [] });
    platformService.fetchAgentsApi.mockResolvedValue({ items: [] });
    platformService.fetchAgentSessions.mockResolvedValue({ items: [] });
    platformService.fetchExecutionEvents.mockResolvedValue({ items: [] });
    platformService.fetchProvidersStatusApi.mockResolvedValue({ items: [] });
    platformService.fetchTrafficOverviewApi.mockRejectedValueOnce(new Error('offline'));

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText(/No tasks created yet/i)).toBeInTheDocument());
    expect(screen.getByText(/Some optional panels could not be loaded: Traffic Intelligence/i)).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
  });
});
