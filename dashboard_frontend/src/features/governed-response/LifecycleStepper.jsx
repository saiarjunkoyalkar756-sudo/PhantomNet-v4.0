import StatusPill from './StatusPill';

const deriveSteps = (req) => {
  if (!req) return [];

  const status = String(req.status || '').toLowerCase();

  const requestedState = req.created_at || req.requested_at || status ? (status ? 'recorded' : 'unknown') : 'unknown';

  const approvedState =
    req.approved_at || req.approved_by
      ? 'approved'
      : status === 'rejected'
      ? 'rejected'
      : status === 'approved' || status === 'executed' || status === 'verified'
      ? 'approved'
      : status === 'requested'
      ? 'pending'
      : 'unknown';

  const auditSignedState =
    req.audit_signature !== undefined
      ? req.audit_signature
        ? 'recorded'
        : 'missing'
      : req.audit_signed !== undefined
      ? req.audit_signed
        ? 'recorded'
        : 'missing'
      : 'unknown';

  const executedState =
    req.executed_at
      ? 'executed'
      : status === 'executed' || status === 'verified'
      ? 'executed'
      : status === 'failed'
      ? 'failed'
      : 'unknown';

  const verifiedState =
    req.verification_status
      ? req.verification_status
      : req.verified_at
      ? 'verified'
      : status === 'verified'
      ? 'verified'
      : 'unknown';

  const rollbackState =
    req.can_rollback !== undefined
      ? req.can_rollback
        ? 'ready'
        : 'unavailable'
      : req.rollback_ready !== undefined
      ? req.rollback_ready
        ? 'ready'
        : 'unavailable'
      : 'unknown';

  return [
    { label: 'Requested', state: requestedState },
    { label: 'Approved', state: approvedState },
    { label: 'Audit signed', state: auditSignedState },
    { label: 'Executed', state: executedState },
    { label: 'Verified', state: verifiedState },
    { label: 'Rollback ready', state: rollbackState },
  ];
};

const LifecycleStepper = ({ request }) => {
  const steps = deriveSteps(request);

  if (!request) {
    return (
      <div className="rounded-xl border border-dashed border-[var(--soc-line)] p-4 text-center text-xs text-[var(--soc-muted)]">
        Select a containment request to inspect its lifecycle.
      </div>
    );
  }

  return (
    <div className="space-y-2" aria-label="Containment lifecycle">
      {steps.map((step, idx) => (
        <div
          key={step.label}
          className="flex items-center justify-between gap-3 rounded-lg border border-[var(--soc-line)] bg-white/[0.02] px-3 py-2"
        >
          <div className="flex items-center gap-2.5">
            <span className="soc-tabular soc-mono grid h-5 w-5 place-items-center rounded-full border border-[var(--soc-line-strong)] text-[10px] text-[var(--soc-muted)]">
              {idx + 1}
            </span>
            <span className="text-xs font-medium text-[var(--soc-text)]">{step.label}</span>
          </div>
          <StatusPill value={step.state} />
        </div>
      ))}
    </div>
  );
};

export default LifecycleStepper;
