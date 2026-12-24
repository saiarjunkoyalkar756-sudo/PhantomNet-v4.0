import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchDefenceOverviewApi: vi.fn(),
  fetchTelemetryProvidersApi: vi.fn(),
  fetchTelemetryEventsApi: vi.fn(),
  fetchDetectionFindingsApi: vi.fn(),
  fetchResponseSimulationsApi: vi.fn(),
  fetchResponseProvidersApi: vi.fn(),
  evaluateDetectionsApi: vi.fn(),
  investigateFindingApi: vi.fn(),
  simulateResponseApi: vi.fn(),
  fetchGovernanceScenariosApi: vi.fn(),
  runGovernanceScenarioApi: vi.fn(),
  reviewGovernanceScenarioApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import DefenceReadinessPage from '../DefenceReadinessPage';

describe('DefenceReadinessPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchDefenceOverviewApi.mockResolvedValue({
      data: {
        data: {
          total_telemetry_events: 5,
          total_findings: 2,
          total_response_simulations: 1,
          telemetry_providers_configured: 1,
          telemetry_providers_total: 4,
        },
      },
    });
    mocks.fetchGovernanceScenariosApi.mockResolvedValue({
      data: { data: { items: [], catalog: [] } },
    });
    mocks.fetchTelemetryProvidersApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              provider_id: 'webhook-authorized',
              name: 'Authorized Webhook Telemetry',
              description: 'Not configured.',
              status: 'not_configured',
              configured: false,
              data_origin: 'authorized_provider',
            },
          ],
        },
      },
    });
    mocks.fetchDetectionFindingsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              finding_id: 'fnd-1',
              title: 'High event frequency from sim-client-1',
              rule_id: 'det-freq-burst',
              rule_version: 'det-rules-v1.0',
              severity: 'medium',
              confidence: 0.75,
              data_origin: 'synthetic',
              supporting_event_ids: ['tel-1'],
              explanation: 'Observed fact only.',
            },
          ],
        },
      },
    });
    mocks.fetchTelemetryEventsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              event_id: 'tel-1',
              provider_id: 'fixture-synthetic-provider',
              source_id: 'sim-client-1',
              destination_id: 'sim-api-1',
              protocol_label: 'HTTPS',
              event_category: 'connection',
              direction: 'inbound',
              data_origin: 'synthetic',
              provenance: 'test:ui',
              dedup_key: 'abc123',
              event_timestamp: '2026-12-24T08:00:00Z',
              ingested_at: '2026-12-24T08:00:01Z',
              schema_version: 'telemetry-v1.0',
            },
          ],
          total: 1,
        },
      },
    });
    mocks.fetchResponseSimulationsApi.mockResolvedValue({ data: { data: { items: [] } } });
    mocks.fetchResponseProvidersApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              provider_id: 'simulator-provider',
              name: 'PhantomNet Simulation Provider',
              description: 'Non-executing simulator.',
              status: 'ready',
              enforcement_enabled: false,
            },
          ],
        },
      },
    });
    mocks.evaluateDetectionsApi.mockResolvedValue({
      data: { data: { evaluated_events: 5, created_findings: 2, suppressed_duplicates: 0 } },
    });
  });

  it('renders simulation-only badge, KPIs, and runs rule evaluation', async () => {
    render(
      <MemoryRouter>
        <DefenceReadinessPage />
      </MemoryRouter>
    );

    expect(screen.getByText(/Simulation Only · No Live Enforcement/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('5')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Evaluate Rules' }));
    await waitFor(() => {
      expect(mocks.evaluateDetectionsApi).toHaveBeenCalledTimes(1);
    });
  });

  it('shows honest error alert when overview API fails', async () => {
    mocks.fetchDefenceOverviewApi.mockRejectedValueOnce({
      response: { data: { detail: 'Defence API offline' } },
    });
    render(
      <MemoryRouter>
        <DefenceReadinessPage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Defence API offline');
    });
  });

  it('renders Events tab, opens event detail with related findings, and shows event API errors', async () => {
    render(
      <MemoryRouter>
        <DefenceReadinessPage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Events' }));
    await waitFor(() => {
      expect(screen.getByText('tel-1')).toBeInTheDocument();
    });
    expect(screen.getAllByText('Synthetic').length).toBeGreaterThanOrEqual(2);

    fireEvent.click(screen.getByText('tel-1'));
    await waitFor(() => {
      expect(screen.getByText(/Related Findings \(1\)/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/High event frequency from sim-client-1/i)).toBeInTheDocument();
  });

  it('shows honest error alert when telemetry events request fails', async () => {
    mocks.fetchTelemetryEventsApi.mockRejectedValueOnce({
      response: { data: { detail: 'Telemetry events unavailable' } },
    });
    render(
      <MemoryRouter>
        <DefenceReadinessPage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole('tab', { name: 'Events' }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Telemetry events unavailable');
    });
  });
});
