import { useState } from 'react';
import { ShieldOff, Zap } from 'lucide-react';
import StatusPill from './StatusPill';

const MODES = [
  { id: 'off', label: 'Off (human only)' },
  { id: 'recommend', label: 'Recommend' },
  { id: 'auto-execute', label: 'Auto-execute (TTL + protected list)' },
];

const AutoResponseControlPanel = ({
  policy,
  loading,
  onSave,
  onKillSwitch,
}) => {
  const [modeDraft, setModeDraft] = useState(null);
  const [dryRunDraft, setDryRunDraft] = useState(null);

  const mode = modeDraft ?? (policy?.mode || 'off');
  const dryRun = dryRunDraft ?? Boolean(policy?.dry_run);

  return (
    <section className="soc-card p-5" aria-label="Opt-in automatic blocking tier">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--soc-line)] pb-4">
        <div>
          <p className="soc-eyebrow">Autonomous defense tier</p>
          <h2 className="mt-1 text-base font-semibold text-[var(--soc-text)]">
            Opt-in automatic blocking &amp; kill switch
          </h2>
          <p className="mt-1 text-xs text-[var(--soc-muted)]">
            Defaults to <span className="soc-mono">off</span>. Protected CIDRs/critical assets are never auto-blocked.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill value={policy?.kill_switch_active ? 'blocked' : policy?.mode || 'off'} />
          <Zap size={16} className="text-[var(--soc-teal)]" />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-medium text-[var(--soc-muted)]">
            Mode
            <select
              aria-label="Auto-response mode"
              value={mode}
              onChange={(e) => setModeDraft(e.target.value)}
              disabled={loading}
              className="soc-focus ml-2 h-9 rounded-lg border border-[var(--soc-line)] bg-black/20 px-3 text-xs text-[var(--soc-text)]"
            >
              {MODES.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>

          <label className="inline-flex items-center gap-2 text-xs text-[var(--soc-muted)]">
            <input
              type="checkbox"
              checked={dryRun}
              onChange={(e) => setDryRunDraft(e.target.checked)}
              disabled={loading}
              className="soc-focus h-4 w-4 rounded border-[var(--soc-line)]"
            />
            Dry-run only
          </label>

          <button
            type="button"
            disabled={loading}
            onClick={() => {
              onSave({ mode, dry_run: dryRun });
              setModeDraft(null);
              setDryRunDraft(null);
            }}
            className="soc-focus rounded-lg bg-[var(--soc-teal)] px-3.5 py-2 text-xs font-semibold text-[#06121c] transition hover:opacity-90 disabled:opacity-50"
          >
            Save policy
          </button>
        </div>

        <button
          type="button"
          disabled={loading}
          onClick={() => {
            setModeDraft(null);
            setDryRunDraft(null);
            onKillSwitch();
          }}
          className="soc-focus inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-3.5 py-2 text-xs font-semibold text-[var(--soc-sev-critical)] transition hover:opacity-90 disabled:opacity-50"
        >
          <ShieldOff size={14} />
          Emergency kill switch
        </button>
      </div>
    </section>
  );
};

export default AutoResponseControlPanel;
