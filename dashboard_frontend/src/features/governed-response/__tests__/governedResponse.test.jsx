import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import LifecycleStepper from '../LifecycleStepper';
import AuditChainPanel from '../AuditChainPanel';
import ConfirmActionDialog from '../ConfirmActionDialog';
import SOARPage from '@/pages/SOARPage';

vi.mock('@/services/governedResponse.service', () => ({
  fetchContainmentRequests: vi.fn().mockResolvedValue([]),
  fetchDefensePolicies: vi.fn().mockResolvedValue([]),
  fetchContainmentPreflight: vi.fn().mockResolvedValue(null),
  createContainmentRequest: vi.fn(),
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
});
