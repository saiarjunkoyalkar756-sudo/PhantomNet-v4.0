import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchInvestigationsApi: vi.fn(),
  createInvestigationApi: vi.fn(),
  fetchInvestigationDetailApi: vi.fn(),
  addInvestigationEntryApi: vi.fn(),
  transitionInvestigationStatusApi: vi.fn(),
}));

vi.mock('../../services/platform.service', () => mocks);

import InvestigationsWorkspacePage from '../InvestigationsWorkspacePage';

describe('InvestigationsWorkspacePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.fetchInvestigationsApi.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              investigation_id: 'inv-abc123',
              title: 'Synthetic burst case',
              status: 'open',
              severity: 'high',
            },
          ],
        },
      },
    });
    mocks.fetchInvestigationDetailApi.mockResolvedValue({
      data: {
        data: {
          investigation_id: 'inv-abc123',
          title: 'Synthetic burst case',
          summary: 'Repeated synthetic events.',
          status: 'open',
          severity: 'high',
          trace_id: 'trc_inv_1',
          evidence_refs: ['ev-1'],
          verified_facts: [{ entry_id: 'f1', statement: '3 events observed.', confidence: 1, provenance: 'ledger' }],
          ai_hypotheses: [{ entry_id: 'h1', statement: 'Possible batch job.', confidence: 0.6, uncertainty: 'Low baseline' }],
          timeline: [{ id: 't1', action: 'investigation.created', message: 'Opened', actor: 'operator' }],
        },
      },
    });
  });

  it('loads investigations and displays verified facts separately from AI hypotheses', async () => {
    render(
      <MemoryRouter>
        <InvestigationsWorkspacePage />
      </MemoryRouter>,
    );

    const card = await screen.findByText('Synthetic burst case');
    fireEvent.click(card);

    await waitFor(() => {
      expect(screen.getByText('3 events observed.')).toBeInTheDocument();
      expect(screen.getByText('Possible batch job.')).toBeInTheDocument();
      expect(screen.getByText('investigation.created')).toBeInTheDocument();
    });
  });
});
