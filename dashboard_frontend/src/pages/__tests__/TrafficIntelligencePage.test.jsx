import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchTrafficOverviewApi: vi.fn(),
  fetchTrafficEventsApi: vi.fn(),
  fetchTrafficCorrelationsApi: vi.fn(),
  fetchTrafficClassificationsApi: vi.fn(),
  seedTrafficScenarioApi: vi.fn(),
  resetTrafficDemoApi: vi.fn(),
  createTrafficAnalysisApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import TrafficIntelligencePage from '../TrafficIntelligencePage';

describe('TrafficIntelligencePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchTrafficOverviewApi.mockResolvedValue({
      data: {
        data: {
          is_synthetic: true,
          total_events: 20,
          normalized_events: 20,
          correlated_groups: 4,
          evidence_records: 5,
          classification_distribution: { repeated_connection_pattern: 1 },
          protocol_distribution: { HTTPS: 18, 'GRPC-SIM': 1 },
          rule_version: 'traffic-rules-v1.0',
          processing_status: 'ready',
        },
      },
    });
    mocks.fetchTrafficEventsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              event_id: 'syn-norm-1',
              timestamp: '2026-12-24T06:00:45Z',
              source_id: 'svc-web-02',
              destination_id: 'svc-api-01',
              protocol_label: 'HTTPS',
              event_category: 'app_request',
              direction: 'internal',
              provenance: 'fixture:normal_app_activity',
              scenario: 'normal_app_activity',
            },
          ],
          total: 1,
        },
      },
    });
    mocks.fetchTrafficCorrelationsApi.mockResolvedValue({
      data: { data: { items: [] } },
    });
    mocks.fetchTrafficClassificationsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              classification_id: 'cls-1',
              label: 'repeated_connection_pattern',
              rule_score: 0.8,
              rule_version: 'traffic-rules-v1.0',
              explanation: 'Synthetic repeated pattern test.',
              supporting_event_ids: ['syn-rep-1'],
            },
          ],
        },
      },
    });
    mocks.seedTrafficScenarioApi.mockResolvedValue({ data: { data: { seeded_count: 20 } } });
    mocks.createTrafficAnalysisApi.mockResolvedValue({
      data: {
        data: {
          task_id: 'task-123',
          status: 'created',
          deterministic_summary: 'Synthetic repeated pattern test.',
        },
      },
    });
  });

  it('renders synthetic badge, KPIs, and creates an analysis task', async () => {
    render(
      <MemoryRouter>
        <TrafficIntelligencePage />
      </MemoryRouter>
    );

    expect(screen.getByText('Synthetic Data Only')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText('20')).toHaveLength(2);
    });

    fireEvent.click(screen.getByRole('tab', { name: 'Classifications' }));
    await waitFor(() => {
      expect(screen.getByText('Synthetic repeated pattern test.')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Analyze with Agent/i }));
    await waitFor(() => {
      expect(mocks.createTrafficAnalysisApi).toHaveBeenCalledWith({
        classification_id: 'cls-1',
        correlation_id: null,
      });
      expect(screen.getByText(/Agent Analysis Task Created/i)).toBeInTheDocument();
    });
  });

  it('displays an error banner when loading fails', async () => {
    mocks.fetchTrafficOverviewApi.mockRejectedValueOnce({
      response: { data: { detail: 'Backend unavailable' } },
    });
    render(
      <MemoryRouter>
        <TrafficIntelligencePage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Backend unavailable');
    });
  });
});
