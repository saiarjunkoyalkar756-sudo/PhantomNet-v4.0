import { Fingerprint, RefreshCw } from 'lucide-react';
import StatusPill from './StatusPill';

const AuditChainPanel = ({ verification, checkedAt, loading, onVerify }) => {
  const intact = verification ? Boolean(verification.valid ?? verification.intact) : null;

  return (
    <aside className="soc-card p-5" aria-label="Audit chain verification">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Audit &amp; immutable decisions</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Signed audit chain
          </h2>
        </div>
        <Fingerprint size={18} className="text-[var(--soc-blue)]" />
      </div>

      <button
        type="button"
        onClick={onVerify}
        disabled={loading}
        className="soc-focus mt-4 inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-[var(--soc-line-strong)] bg-white/[0.03] text-xs font-medium text-[var(--soc-text)] transition hover:bg-white/[0.06] disabled:cursor-not-allowed disabled:opacity-50"
      >
        <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
        {loading ? 'Verifying chain…' : 'Verify chain'}
      </button>

      {verification ? (
        <div className="mt-3 rounded-xl border border-[var(--soc-line)] bg-black/20 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--soc-text)]">Chain status</span>
            <StatusPill value={intact ? 'intact' : 'not intact'} />
          </div>
          <p className="soc-tabular mt-2 text-xs text-[var(--soc-muted)]">
            {verification.record_count ?? 0} signed containment records checked.
          </p>
          {checkedAt && (
            <p className="soc-mono mt-1 text-[11px] text-[var(--soc-faint)]">
              Checked at: {checkedAt}
            </p>
          )}
        </div>
      ) : (
        <p className="mt-3 text-xs leading-5 text-[var(--soc-muted)]">
          Verification runs server-side against the HMAC-signed containment ledger. No hashes are fabricated client-side.
        </p>
      )}
    </aside>
  );
};

export default AuditChainPanel;
