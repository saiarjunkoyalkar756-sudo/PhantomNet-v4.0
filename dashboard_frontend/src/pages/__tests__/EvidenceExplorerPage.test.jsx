import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchEvidenceOverviewApi: vi.fn(),
  searchEvidenceApi: vi.fn(),
  fetchEvidenceTimelineApi: vi.fn(),
  fetchEvidenceGraphApi: vi.fn(),
  fetchEvidenceDetailApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import EvidenceExplorerPage from '../EvidenceExplorerPage';

describe('EvidenceExplorerPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchEvidenceOverviewApi.mockResolvedValue({
      data: {
        data: {
          total_evidence: 12,
          related_tasks: 1,
          synthetic_count: 9,
          by_category: { synthetic_event: 8, agent_task: 1, classification: 1, memory_record: 2 },
        },
      },
    });
    mocks.searchEvidenceApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              evidence_id: 'agent_task:t-1',
              evidence_type: 'agent_task',
              source_ref: 't-1',
              title: 'Explain synthetic pattern',
              description: 'Deterministic analysis task.',
              provenance: 'task:created',
              timestamp: '2026-12-24T07:00:00Z',
              is_synthetic: true,
              route: '/tasks/t-1',
            },
          ],
          total: 1,
        },
      },
    });
    mocks.fetchEvidenceTimelineApi.mockResolvedValue({ data: { data: { items: [] } } });
    mocks.fetchEvidenceGraphApi.mockResolvedValue({
      data: { data: { graph_scope: 'unified_evidence', nodes: [], edges: [] } },
    });
    mocks.fetchEvidenceDetailApi.mockResolvedValue({
      data: {
        data: {
          item: {
            evidence_id: 'agent_task:t-1',
            evidence_type: 'agent_task',
            source_ref: 't-1',
            title: 'Explain synthetic pattern',
            description: 'Deterministic analysis task.',
            provenance: 'task:created',
            integrity_hash: 'sha256:abc123',
            route: '/tasks/t-1',
          },
          related_items: [],
        },
      },
    });
  });

  it('renders overview metrics and opens evidence detail on row click', async () => {
    render(
      <MemoryRouter>
        <EvidenceExplorerPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('12')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: 'Explorer' }));
    await waitFor(() => {
      expect(screen.getByText('Explain synthetic pattern')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Explain synthetic pattern'));
    await waitFor(() => {
      expect(screen.getByText('sha256:abc123')).toBeInTheDocument();
    });
  });

  it('shows error banner when backend fails', async () => {
    mocks.fetchEvidenceOverviewApi.mockRejectedValueOnce({
      response: { data: { detail: 'Evidence API offline' } },
    });
    render(
      <MemoryRouter>
        <EvidenceExplorerPage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Evidence API offline');
    });
  });
});
