import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import OrchestrationMemoryPanel from '../OrchestrationMemoryPanel';

const fetchV15OrchestrationApi = vi.fn();
const fetchV15IntelligenceMemoryApi = vi.fn();

vi.mock('@/services/platform.service', () => ({
  fetchV15OrchestrationApi: (...a) => fetchV15OrchestrationApi(...a),
  fetchV15IntelligenceMemoryApi: (...a) => fetchV15IntelligenceMemoryApi(...a),
}));

describe('OrchestrationMemoryPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders empty queue and empty historical memory states cleanly', async () => {
    fetchV15OrchestrationApi.mockResolvedValueOnce({
      data: {
        data: {
          prioritized_queue: [],
          lifecycle_distribution: { open: 0, investigating: 0, reviewed: 0, closed: 0 },
        },
      },
    });
    fetchV15IntelligenceMemoryApi.mockResolvedValueOnce({
      data: { data: { items: [] } },
    });

    render(<OrchestrationMemoryPanel reportId="rpt-current-1" onSelectReport={vi.fn()} />);

    expect(screen.getByText(/Loading prioritized queue/i)).toBeTruthy();
    expect(screen.getByText(/Loading memory matches/i)).toBeTruthy();

    await waitFor(() => {
      expect(screen.getByText(/No investigations in queue yet/i)).toBeTruthy();
      expect(screen.getByText(/No matching prior reports found for this tenant/i)).toBeTruthy();
    });
    expect(screen.getByText(/Prior tenant-scoped matches only — never treated as current facts/i)).toBeTruthy();
    expect(fetchV15OrchestrationApi).toHaveBeenCalledWith({ limit: 10 });
    expect(fetchV15IntelligenceMemoryApi).toHaveBeenCalledWith('rpt-current-1', { limit: 5 });
  });

  it('skips memory API call when reportId is omitted', async () => {
    fetchV15OrchestrationApi.mockResolvedValueOnce({
      data: { data: { prioritized_queue: [], lifecycle_distribution: {} } },
    });

    render(<OrchestrationMemoryPanel />);

    await waitFor(() => {
      expect(screen.getByText(/No investigations in queue yet/i)).toBeTruthy();
    });
    expect(fetchV15IntelligenceMemoryApi).not.toHaveBeenCalled();
  });

  it('renders error alert when orchestration or memory API fails', async () => {
    fetchV15OrchestrationApi.mockRejectedValueOnce({
      response: { data: { detail: 'orchestration service unavailable' } },
    });
    fetchV15IntelligenceMemoryApi.mockResolvedValueOnce({ data: { data: { items: [] } } });

    render(<OrchestrationMemoryPanel reportId="rpt-err" />);

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('orchestration service unavailable');
    });
  });

  it('renders P1-P4 priority tiers, lifecycle counts, historical_only separation badge, and report selection callbacks', async () => {
    const onSelectReport = vi.fn();
    fetchV15OrchestrationApi.mockResolvedValueOnce({
      data: {
        data: {
          lifecycle_distribution: {
            open: 2,
            investigating: 1,
            reviewed: 3,
            closed: 4,
          },
          prioritized_queue: [
            {
              report_id: 'rpt-p1',
              priority_tier: 'p1',
              priority_score: 96,
              severity: 'critical',
              outcome: 'consensus',
              lifecycle_state: 'open',
              owner: 'alice',
            },
            {
              report_id: 'rpt-p2',
              priority_tier: 'p2',
              priority_score: 74,
              severity: 'high',
              outcome: 'disputed',
              lifecycle_state: 'investigating',
              owner: 'bob',
            },
            {
              report_id: 'rpt-p3',
              priority_tier: 'p3',
              priority_score: 48,
              severity: 'medium',
              outcome: 'consensus',
              lifecycle_state: 'reviewed',
            },
            {
              report_id: 'rpt-p4',
              priority_tier: 'p4',
              priority_score: 18,
              severity: 'low',
              outcome: 'insufficient_evidence',
              lifecycle_state: 'closed',
            },
          ],
        },
      },
    });
    fetchV15IntelligenceMemoryApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              report_id: 'rpt-hist-99',
              historical_severity: 'high',
              historical_outcome: 'consensus',
              shared_sources: ['offline_replay:auth', 'offline_replay:zeek'],
              is_current_fact: false,
            },
          ],
        },
      },
    });

    render(<OrchestrationMemoryPanel reportId="rpt-p1" onSelectReport={onSelectReport} />);

    await waitFor(() => {
      expect(screen.getByText(/Prioritized Investigation Queue \(4\)/i)).toBeTruthy();
      expect(screen.getByText(/Historical Intelligence Memory \(1\)/i)).toBeTruthy();
    });

    // Lifecycle distribution counts
    expect(screen.getByText(/open:2 · inv:1 · rev:3 · cls:4/i)).toBeTruthy();

    // P1-P4 priority tiers and scores
    expect(screen.getByText(/p1 \(96\)/i)).toBeTruthy();
    expect(screen.getByText(/p2 \(74\)/i)).toBeTruthy();
    expect(screen.getByText(/p3 \(48\)/i)).toBeTruthy();
    expect(screen.getByText(/p4 \(18\)/i)).toBeTruthy();
    expect(screen.getByText(/owner:alice/i)).toBeTruthy();
    expect(screen.getByText(/owner:bob/i)).toBeTruthy();

    // Historical separation badge and non-current-fact notice
    expect(screen.getByText('historical_only')).toBeTruthy();
    expect(screen.getByText(/never treated as current facts/i)).toBeTruthy();
    expect(screen.getByText(/shared: offline_replay:auth, offline_replay:zeek/i)).toBeTruthy();

    // Selecting reports from queue and historical memory
    fireEvent.click(screen.getByRole('button', { name: 'rpt-p2' }));
    expect(onSelectReport).toHaveBeenCalledWith('rpt-p2');

    fireEvent.click(screen.getByRole('button', { name: 'rpt-hist-99' }));
    expect(onSelectReport).toHaveBeenCalledWith('rpt-hist-99');
  });
});
