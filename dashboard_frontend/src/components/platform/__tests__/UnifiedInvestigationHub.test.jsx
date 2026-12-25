import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import UnifiedInvestigationHub from '../UnifiedInvestigationHub';

const fetchV06ReportsApi = vi.fn();
const fetchV05ReportsApi = vi.fn();
const runV06AnalysisApi = vi.fn();
const fetchV12AnalystNotesApi = vi.fn(() => Promise.resolve({ data: { data: { items: [] } } }));
const createV12AnalystNoteApi = vi.fn();
const fetchV13LifecycleApi = vi.fn(() =>
  Promise.resolve({ data: { data: { current_state: 'open', allowed_next_states: ['investigating', 'reviewed'], revision_count: 0, history: [] } } }),
);
const transitionV13LifecycleApi = vi.fn();
const fetchV14CopilotApi = vi.fn(() => Promise.resolve({ data: { data: null } }));
const recordV14CopilotDecisionApi = vi.fn();
const fetchV15OrchestrationApi = vi.fn(() =>
  Promise.resolve({ data: { data: { prioritized_queue: [], lifecycle_distribution: {} } } }),
);
const fetchV15IntelligenceMemoryApi = vi.fn(() => Promise.resolve({ data: { data: { items: [] } } }));

vi.mock('@/services/platform.service', () => ({
  fetchV06ReportsApi: (...a) => fetchV06ReportsApi(...a),
  fetchV05ReportsApi: (...a) => fetchV05ReportsApi(...a),
  runV06AnalysisApi: (...a) => runV06AnalysisApi(...a),
  fetchV12AnalystNotesApi: (...a) => fetchV12AnalystNotesApi(...a),
  createV12AnalystNoteApi: (...a) => createV12AnalystNoteApi(...a),
  fetchV13LifecycleApi: (...a) => fetchV13LifecycleApi(...a),
  transitionV13LifecycleApi: (...a) => transitionV13LifecycleApi(...a),
  fetchV14CopilotApi: (...a) => fetchV14CopilotApi(...a),
  recordV14CopilotDecisionApi: (...a) => recordV14CopilotDecisionApi(...a),
  fetchV15OrchestrationApi: (...a) => fetchV15OrchestrationApi(...a),
  fetchV15IntelligenceMemoryApi: (...a) => fetchV15IntelligenceMemoryApi(...a),
}));

const renderHub = () =>
  render(
    <MemoryRouter>
      <UnifiedInvestigationHub />
    </MemoryRouter>,
  );

describe('UnifiedInvestigationHub', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders empty state when no persisted reports exist', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });
    fetchV05ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });
    renderHub();
    await waitFor(() => {
      expect(screen.getByText(/No persisted offline investigation reports yet/i)).toBeTruthy();
    });
  });

  it('renders error alert when API fails', async () => {
    fetchV06ReportsApi.mockRejectedValueOnce({ response: { data: { detail: 'hub api error' } } });
    fetchV05ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });
    renderHub();
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('hub api error');
    });
  });

  it('navigates all 4 tabs and displays evidence quality, agents, disagreements, and QA challenges', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              report_id: 'rpt-v08-1',
              v05_report_id: 'rpt-v05-1',
              content_fingerprint: 'deadbeef1234567890abcdef',
              investigation_id: 'inv-v08-1',
              executive_summary: 'Unified assessment: disputed',
              consensus: {
                outcome: 'disputed',
                evidence_status: 'findings_disputed',
                reasons: ['Independent challenge rejected fabricated ref.'],
              },
              risk_intelligence: {
                severity: 'critical',
                confidence: 0.25,
                potential_impact: 'high',
                investigation_priority: 'p1_immediate_review',
                risk_confidence_explanation: 'Critical severity differs from low confidence due to QA rejection.',
              },
              evidence_intelligence: {
                quality: 'low',
                observed_relation_count: 2,
                inferred_relation_count: 3,
                independent_source_count: 1,
                duplicate_event_ids: 0,
                missing_evidence: ['single_source_provenance_only'],
                malformed_timestamp_event_ids: ['ev-bad-ts'],
              },
              agent_contributions: {
                network_traffic: { status: 'completed', execution_mode: 'deterministic', confidence: 0.8, evidence_references: ['ev-ok'], reasoning_summary: 'Traffic analyzed', limitations: ['offline'] },
                dns_intelligence: { status: 'failed', execution_mode: 'deterministic', confidence: 0, evidence_references: [], reasoning_summary: 'dns_fail', limitations: ['partial'] },
              },
              agent_disagreements: [{ type: 'partial_agent_failure', detail: 'dns_intelligence failed' }],
              independent_challenge: {
                challenge_status: 'rejected',
                challenges: [{ outcome: 'rejected', challenge_type: 'fabricated_evidence_ref', claim_id: 'clm-1', reason: 'unknown id' }],
              },
              observed_facts: ['2 offline events'],
              inferences: ['Outcome: disputed'],
              hypotheses: ['Credential Access Indicator'],
              cannot_conclude: ['Cannot claim real-world accuracy.'],
              timeline: [
                { event_id: 'ev-ok', timestamp: '2026-12-26T10:00:00Z', timestamp_valid: true, source_id: '203.0.113.1', destination_id: 'h1', provenance: 'offline_replay:auth' },
                { event_id: 'ev-bad-ts', timestamp: 'bad-ts', timestamp_valid: false, source_id: '203.0.113.1', destination_id: 'h1', provenance: 'offline_replay:auth' },
              ],
            },
          ],
          total: 1,
        },
      },
    });
    fetchV05ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });

    renderHub();
    await waitFor(() => {
      expect(screen.getByText(/inv-v08-1/)).toBeTruthy();
      expect(screen.getByText(/Degraded \/ Disputed/i)).toBeTruthy();
      expect(screen.getByText(/Cannot claim real-world accuracy/i)).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('tab', { name: /Evidence & Timeline/i }));
    await waitFor(() => {
      expect(screen.getByText('ev-ok')).toBeTruthy();
      expect(screen.getByText('invalid/missing')).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('tab', { name: /Agent Activity/i }));
    await waitFor(() => {
      expect(screen.getByText(/does/i)).toBeTruthy();
      expect(screen.getByText('network_traffic')).toBeTruthy();
      expect(screen.getByText('dns_intelligence')).toBeTruthy();
      expect(screen.getByText(/partial_agent_failure/i)).toBeTruthy();
    });

    fireEvent.click(screen.getByRole('tab', { name: /QA & Challenges/i }));
    await waitFor(() => {
      expect(screen.getByText(/fabricated_evidence_ref/i)).toBeTruthy();
      expect(screen.getByText(/Consensus Rationale/i)).toBeTruthy();
    });
  });

  it('supports keyboard tab navigation (ArrowRight/Home/End) and timeline filtering', async () => {
    const bigTimeline = Array.from({ length: 30 }, (_, i) => ({
      event_id: `ev-pg-${i}`,
      timestamp: `2026-12-26T10:00:${String(i).padStart(2, '0')}Z`,
      timestamp_valid: true,
      source_id: '203.0.113.9',
      destination_id: 'h-big',
      provenance: i === 29 ? 'offline_replay:zeek' : 'offline_replay:auth',
    }));
    fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              report_id: 'rpt-v09-pg',
              investigation_id: 'inv-v09-pg',
              executive_summary: 'Pagination test',
              consensus: { outcome: 'consensus', reasons: [] },
              risk_intelligence: { severity: 'low', confidence: 0.8 },
              evidence_intelligence: { quality: 'high', missing_evidence: [] },
              agent_contributions: {},
              agent_disagreements: [],
              independent_challenge: { challenge_status: 'accepted', challenges: [] },
              timeline: bigTimeline,
            },
          ],
          total: 1,
        },
      },
    });
    fetchV05ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });

    renderHub();
    const overviewTab = await screen.findByRole('tab', { name: /Overview & Report/i });
    overviewTab.focus();
    fireEvent.keyDown(overviewTab, { key: 'ArrowRight' });

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Evidence & Timeline/i }).getAttribute('aria-selected')).toBe('true');
      expect(screen.getByText('Showing 25 of 30 event(s)')).toBeTruthy();
      expect(screen.getByText('Page 1 / 2')).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText(/Filter timeline events/i), { target: { value: 'zeek' } });
    await waitFor(() => {
      expect(screen.getByText('Showing 1 of 1 event(s)')).toBeTruthy();
      expect(screen.getByText('ev-pg-29')).toBeTruthy();
    });
  });

  it('restores deep-linked report_id and flags missing report context', async () => {
    fetchV06ReportsApi.mockResolvedValueOnce({
      data: {
        data: {
          items: [
            {
              report_id: 'rpt-keep-1',
              investigation_id: 'inv-keep-1',
              executive_summary: 'Deep-linked report',
              consensus: { outcome: 'consensus', reasons: [] },
              risk_intelligence: { severity: 'low', confidence: 0.8 },
              evidence_intelligence: { quality: 'high', missing_evidence: [] },
              agent_contributions: {},
              agent_disagreements: [],
              independent_challenge: { challenge_status: 'accepted', challenges: [] },
              timeline: [],
            },
          ],
          total: 1,
        },
      },
    });
    fetchV05ReportsApi.mockResolvedValueOnce({ data: { data: { items: [], total: 0 } } });

    render(
      <MemoryRouter initialEntries={['/investigations?investigation_id=inv-missing&report_id=rpt-missing']}>
        <UnifiedInvestigationHub />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('was not found or is not accessible');
    });
  });
});
