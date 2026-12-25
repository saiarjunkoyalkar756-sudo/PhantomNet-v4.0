import { useCallback, useEffect, useState } from 'react';
import { MessageSquarePlus, Send } from 'lucide-react';
import { createV12AnalystNoteApi, fetchV12AnalystNotesApi } from '@/services/platform.service';

const unwrap = (res) => res?.data?.data ?? res?.data ?? res ?? {};

const STATUS_OPTIONS = [
  { value: 'needs_review', label: 'Needs Review' },
  { value: 'verified_offline', label: 'Verified (Offline)' },
  { value: 'false_positive', label: 'False Positive' },
  { value: 'escalated', label: 'Escalated' },
];

export default function AnalystReviewNotes({ reportId }) {
  const [notes, setNotes] = useState([]);
  const [noteText, setNoteText] = useState('');
  const [reviewStatus, setReviewStatus] = useState('needs_review');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const loadNotes = useCallback(async () => {
    if (!reportId) {
      setNotes([]);
      return;
    }
    setError('');
    try {
      const res = await fetchV12AnalystNotesApi(reportId, { limit: 25 });
      const items = Array.isArray(unwrap(res).items) ? unwrap(res).items : [];
      setNotes(items);
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Unable to load analyst notes.');
    }
  }, [reportId]);

  useEffect(() => {
    loadNotes();
  }, [loadNotes]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const text = noteText.trim();
    if (!reportId || !text || saving) return;
    setSaving(true);
    setError('');
    try {
      await createV12AnalystNoteApi(reportId, { note: text, review_status: reviewStatus });
      setNoteText('');
      await loadNotes();
    } catch (err) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to save analyst note.');
    } finally {
      setSaving(false);
    }
  };

  if (!reportId) return null;

  return (
    <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--soc-canvas)] p-3.5 space-y-2.5 text-xs">
      <div className="flex items-center gap-1.5 font-semibold text-[var(--soc-text)]">
        <MessageSquarePlus className="h-3.5 w-3.5 text-[var(--soc-teal)]" aria-hidden="true" />
        Analyst Review &amp; Notes ({notes.length})
      </div>
      {error && (
        <div role="alert" className="rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-300">
          {error}
        </div>
      )}
      <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
        <select
          aria-label="Analyst review status"
          value={reviewStatus}
          onChange={(e) => setReviewStatus(e.target.value)}
          className="h-8 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2 text-xs text-[var(--soc-text)]"
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>{opt.label}</option>
          ))}
        </select>
        <input
          type="text"
          aria-label="Analyst note"
          value={noteText}
          onChange={(e) => setNoteText(e.target.value)}
          placeholder="Record offline analyst observation or rationale…"
          maxLength={2000}
          className="h-8 flex-1 rounded-md border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 text-xs text-[var(--soc-text)]"
        />
        <button
          type="submit"
          disabled={saving || !noteText.trim()}
          className="pn-btn-primary h-8 px-3 text-xs"
        >
          <Send size={12} />
          Save Note
        </button>
      </form>
      {notes.length === 0 ? (
        <p className="text-[11px] text-[var(--soc-faint)]">No analyst annotations recorded for this report yet.</p>
      ) : (
        <ul className="space-y-1.5">
          {notes.map((n) => (
            <li key={n.note_id} className="rounded border border-[var(--soc-line)] bg-[var(--soc-panel)] px-2.5 py-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[var(--soc-faint)]">
                <span className="font-semibold uppercase text-[var(--soc-teal)]">{n.review_status}</span>
                <span>{n.actor} · {n.created_at}</span>
              </div>
              <p className="mt-0.5 text-[var(--soc-muted)]">{n.note}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
