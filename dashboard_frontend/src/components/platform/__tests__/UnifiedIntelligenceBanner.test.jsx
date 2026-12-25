import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import UnifiedIntelligenceBanner from '../UnifiedIntelligenceBanner';

const fetchV06ReportsApi = vi.fn();

vi.mock('@/services/platform.service', () => ({
  fetchV06ReportsApi: (...a) => fetchV06ReportsApi(...a),
}));

const renderBanner = () =>
  render(
    <MemoryRouter>
      <UnifiedIntelligenceBanner />
    </MemoryRouter>,
  );

describe('UnifiedIntelligenceBanner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders lifecycle navigation and empty state when no report exists', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({ data: { data: { items: [] } } });
    renderBanner();
    await waitFor(() => {
      expect(screen.getByText(/No persisted investigation report yet/i)).toBeTruthy();
      expect(screen.getByText(/Traffic & Events/i)).toBeTruthy();
      expect(screen.getByText(/9-Agent Analysis/i)).toBeTruthy();
    });
  });

  it('renders latest persisted cross-domain report metrics and error state', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              investigation_id: 'inv-ov-1',
              agent_count: 9,
              consensus: { outcome: 'disputed' },
              risk_intelligence: {
                severity: 'critical',
                confidence: 0.25,
                risk_confidence_explanation: 'Severity critical while confidence is low.',
              },
              evidence_intelligence: {
                quality: 'low',
                observed_relation_count: 4,
                inferred_relation_count: 3,
                independent_source_count: 2,
                duplicate_event_ids: 1,
              },
              agent_contributions: {
                network_traffic: { status: 'completed' },
                dns_intelligence: { status: 'failed' },
              },
            },
          ],
        },
      },
    });
    renderBanner();
    await waitFor(() => {
      expect(screen.getByText('inv-ov-1')).toBeTruthy();
      expect(screen.getByText('disputed')).toBeTruthy();
      expect(screen.getByText(/1 failed \(isolated\)/i)).toBeTruthy();
      expect(screen.getByText(/Severity critical while confidence is low/i)).toBeTruthy();
    });

    fetchV06ReportsApi.mockRejectedValueOnce({ response: { data: { detail: 'overview down' } } });
    renderBanner();
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('overview down');
    });
  });
});
