import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import ExplorationGraphPage from '@/pages/ExplorationGraphPage';
import useAuthStore from '@/store/authStore';
import * as platformService from '@/services/platform.service';

vi.mock('@/services/platform.service', () => ({
  fetchDualGraphs: vi.fn(),
}));

describe('ExplorationGraphPage accessible List view (Phase 4)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'admin', role: 'admin' } });
  });

  it('switches to accessible List view, shows connections, and opens detail panel on click', async () => {
    platformService.fetchDualGraphs.mockResolvedValue({
      context_graph: {
        nodes: [
          { id: 'n1', label: 'Project Spec', type: 'document', attributes: { source: 'upload' } },
          { id: 'n2', label: 'Key Requirement', type: 'fact', attributes: {} },
        ],
        edges: [{ source: 'n1', target: 'n2', relation: 'contains' }],
      },
      execution_graph: { nodes: [], edges: [] },
      anchors: [],
    });

    render(
      <MemoryRouter>
        <ExplorationGraphPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText(/Context Graph \(2\)/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole('tab', { name: 'list' }));

    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Project Spec')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Project Spec'));

    expect(screen.getByRole('button', { name: /Close detail panel/i })).toBeInTheDocument();
  });

  it('shows empty state when graph has zero nodes', async () => {
    platformService.fetchDualGraphs.mockResolvedValue({
      context_graph: { nodes: [], edges: [] },
      execution_graph: { nodes: [], edges: [] },
      anchors: [],
    });

    render(
      <MemoryRouter>
        <ExplorationGraphPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText(/No nodes in this graph scope yet/i)).toBeInTheDocument());
  });
});
