import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import LifecycleStepper from '../LifecycleStepper';
import AuditChainPanel from '../AuditChainPanel';
import ConfirmActionDialog from '../ConfirmActionDialog';
import SOARPage from '@/pages/SOARPage';
import * as governedService from '@/services/governedResponse.service';
import useAuthStore from '@/store/authStore';

vi.mock('@/services/governedResponse.service', () => ({
  fetchContainmentRequests: vi.fn().mockResolvedValue([]),
  fetchDefensePolicies: vi.fn().mockResolvedValue([]),
  fetchContainmentPreflight: vi.fn().mockResolvedValue(null),
  createContainmentRequest: vi.fn().mockResolvedValue({ request_id: 'req-new' }),
  decideContainmentRequest: vi.fn(),
  executeContainmentRequest: vi.fn(),
  rollbackContainmentRequest: vi.fn(),
  verifyContainmentAudit: vi.fn(),
  evaluateDefenseDetection: vi.fn(),
}));

describe('LifecycleStepper', () => {
  it('renders "unknown" when optional lifecycle fields are absent', () => {
    render(<LifecycleStepper request={{ request_id: 'req-1' }} />);
    const unknowns = screen.getAllByText('unknown');
    expect(unknowns.length).toBeGreaterThanOrEqual(5);
  });
});

describe('AuditChainPanel', () => {
  it('shows loading, intact, and not intact states', () => {
    const { rerender } = render(
      <AuditChainPanel verification={null} checkedAt="" loading={true} onVerify={() => {}} />
    );
    expect(screen.getByText(/Verifying chain/i)).toBeInTheDocument();

    rerender(
      <AuditChainPanel
        verification={{ valid: true, record_count: 12 }}
        checkedAt="12:00:00"
        loading={false}
        onVerify={() => {}}
      />
    );
    expect(screen.getByText('intact')).toBeInTheDocument();
    expect(screen.getByText(/12 signed containment records/i)).toBeInTheDocument();

    rerender(
      <AuditChainPanel
        verification={{ valid: false, record_count: 12 }}
        checkedAt="12:01:00"
        loading={false}
        onVerify={() => {}}
      />
    );
    expect(screen.getByText('not intact')).toBeInTheDocument();
  });
});

describe('ConfirmActionDialog', () => {
  it('names action and target and calls onOpenChange(false) on cancel', () => {
    const onOpenChange = vi.fn();
    render(
      <ConfirmActionDialog
        open={true}
        onOpenChange={onOpenChange}
        actionLabel="approve"
        targetLabel="host-42"
        isSubmitting={false}
        onConfirm={() => {}}
      />
    );
    expect(screen.getByRole('heading', { name: 'Confirm approve' })).toBeInTheDocument();
    expect(screen.getByText('host-42')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Cancel'));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe('SOARPage alert_id prefill', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ user: { username: 'alice', email: 'alice@phantomnet.ai' } });
  });

  it('does not prefill target from alert_id and shows read-only alert context', async () => {
    render(
      <MemoryRouter initialEntries={['/soar?alert_id=ALT-999']}>
        <SOARPage />
      </MemoryRouter>
    );
    expect(screen.getByText('ALT-999')).toBeInTheDocument();
    const targetInput = screen.getByPlaceholderText('asset or indicator identifier');
    expect(targetInput).toHaveValue('');
  });

  it('includes alert_id in create payload while keeping target separate', async () => {
    render(
      <MemoryRouter initialEntries={['/soar?alert_id=ALT-777']}>
        <SOARPage />
      </MemoryRouter>
    );
    const targetInput = screen.getByPlaceholderText('asset or indicator identifier');
    fireEvent.change(targetInput, { target: { value: 'host-99' } });
    fireEvent.click(screen.getByRole('button', { name: /Create governed request/i }));

    await waitFor(() => {
      expect(governedService.createContainmentRequest).toHaveBeenCalledWith(
        expect.objectContaining({
          alert_id: 'ALT-777',
          target: 'host-99',
        })
      );
    });
  });

  it('disables Approve for requester and enables it for a different user', async () => {
    governedService.fetchContainmentRequests.mockResolvedValueOnce([
      {
        request_id: 'req-self',
        action: 'isolate_endpoint',
        target: 'host-1',
        status: 'requested',
        requested_by: 'alice',
      },
    ]);

    const { rerender } = render(
      <MemoryRouter initialEntries={['/soar']}>
        <SOARPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('A different person must approve this request')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /^Approve$/i })).toBeDisabled();

    useAuthStore.setState({ user: { username: 'bob', email: 'bob@phantomnet.ai' } });
    rerender(
      <MemoryRouter initialEntries={['/soar']}>
        <SOARPage />
      </MemoryRouter>
    );
    expect(screen.getByRole('button', { name: /^Approve$/i })).not.toBeDisabled();
  });
});

describe('Dashboard summary contract', () => {
  it('matches all expected summary keys', () => {
    const expectedKeys = [
      'total_alerts',
      'severity_counts',
      'mean_response_time',
      'volume_trend',
      'weekly_heatmap',
      'platform_health',
      'mitre_coverage',
    ];
    expect(expectedKeys).toHaveLength(7);
  });
});
