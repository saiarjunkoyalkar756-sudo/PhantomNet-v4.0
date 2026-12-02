import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react';
import api from '@/services/api';
import { WidgetEmpty, WidgetError, WidgetSkeleton } from '@/features/dashboard/DashboardStates';
import StatusPill from '@/features/governed-response/StatusPill';

const PAGE_SIZE = 25;
const SEVERITY_FILTERS = ['all', 'critical', 'high', 'medium', 'low', 'info'];
const STATUS_FILTERS = ['all', 'open', 'blocked', 'resolved'];

const formatAge = (ts) => {
  if (!ts) return '—';
  const diffMs = Date.now() - new Date(ts).getTime();
  if (Number.isNaN(diffMs) || diffMs < 0) return '—';
  const mins = Math.floor(diffMs / 60000);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h`;
  return `${Math.floor(hrs / 24)}d`;
};

const AlertsPage = () => {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [search, setSearch] = useState('');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortBy, setSortBy] = useState('timestamp');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);

  const [selectedAlert, setSelectedAlert] = useState(null);
  const [blockingId, setBlockingId] = useState(null);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.get('/alerts');
      setAlerts(Array.isArray(data) ? data : data?.items || []);
    } catch (err) {
      setError(err?.message || 'Unable to fetch alerts from /api/alerts.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  const handleSort = (col) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(col);
      setSortDir('asc');
    }
    setPage(1);
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return alerts.filter((a) => {
      const sev = String(a.severity || 'info').toLowerCase();
      const status = String(a.status || a.event_data?.action_taken || 'open').toLowerCase();
      if (severityFilter !== 'all' && sev !== severityFilter) return false;
      if (statusFilter !== 'all' && !status.includes(statusFilter)) return false;
      if (!q) return true;
      const hay = [
        a.id,
        a.alert_name,
        a.title,
        a.event_data?.source_ip,
        a.event_data?.mitre_id,
        a.tenant_id,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }, [alerts, search, severityFilter, statusFilter]);

  const sorted = useMemo(() => {
    const copy = [...filtered];
    copy.sort((a, b) => {
      let va = '';
      let vb = '';
      if (sortBy === 'severity') {
        const rank = { critical: 4, high: 3, medium: 2, low: 1, info: 0 };
        va = rank[String(a.severity || 'info').toLowerCase()] ?? 0;
        vb = rank[String(b.severity || 'info').toLowerCase()] ?? 0;
      } else if (sortBy === 'title') {
        va = String(a.alert_name || a.title || '');
        vb = String(b.alert_name || b.title || '');
      } else if (sortBy === 'timestamp') {
        va = new Date(a.timestamp || 0).getTime();
        vb = new Date(b.timestamp || 0).getTime();
      } else {
        va = String(a[sortBy] || '');
        vb = String(b[sortBy] || '');
      }
      if (va < vb) return sortDir === 'asc' ? -1 : 1;
      if (va > vb) return sortDir === 'asc' ? 1 : -1;
      return 0;
    });
    return copy;
  }, [filtered, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const paged = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const handleBlockIp = async (alertId) => {
    setBlockingId(alertId);
    try {
      await api.post(`/alerts/${alertId}/block`);
      await loadAlerts();
    } catch (err) {
      setError(err?.message || `Failed to block IP for alert ${alertId}.`);
    } finally {
      setBlockingId(null);
    }
  };

  const SortIcon = ({ col }) => {
    if (sortBy !== col) return <ArrowUpDown size={12} className="opacity-40" />;
    return sortDir === 'asc' ? <ArrowUp size={12} /> : <ArrowDown size={12} />;
  };

  return (
    <div className="soc-page soc-grid space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="soc-eyebrow">Triage queue</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[var(--soc-text)]">
            Security alerts
          </h1>
        </div>
        <button
          type="button"
          onClick={loadAlerts}
          disabled={loading}
          className="soc-focus inline-flex h-9 items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 text-xs font-medium text-[var(--soc-text)] transition hover:bg-[var(--soc-panel-hover)]"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {/* Filters */}
      <div className="soc-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="relative min-w-[220px] flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--soc-faint)]" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            aria-label="Search alerts"
            placeholder="Search by ID, title, IP, ATT&CK technique..."
            className="soc-focus h-9 w-full rounded-lg border border-[var(--soc-line)] bg-black/20 pl-9 pr-3 text-xs text-[var(--soc-text)] placeholder:text-[var(--soc-faint)]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Severity filter">
          {SEVERITY_FILTERS.map((sev) => (
            <button
              key={sev}
              type="button"
              onClick={() => {
                setSeverityFilter(sev);
                setPage(1);
              }}
              aria-pressed={severityFilter === sev}
              className={`soc-focus rounded-full border px-2.5 py-1 text-[11px] font-medium uppercase transition ${
                severityFilter === sev
                  ? 'border-[var(--soc-teal)] bg-[rgba(72,225,193,0.14)] text-[var(--soc-teal)]'
                  : 'border-[var(--soc-line)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {sev}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Status filter">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => {
                setStatusFilter(st);
                setPage(1);
              }}
              aria-pressed={statusFilter === st}
              className={`soc-focus rounded-full border px-2.5 py-1 text-[11px] font-medium uppercase transition ${
                statusFilter === st
                  ? 'border-[var(--soc-blue)] bg-[var(--soc-sev-low-bg)] text-[var(--soc-blue)]'
                  : 'border-[var(--soc-line)] text-[var(--soc-muted)] hover:text-[var(--soc-text)]'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      <div className="soc-card overflow-hidden">
        {loading ? (
          <div className="p-5">
            <WidgetSkeleton rows={6} />
          </div>
        ) : error ? (
          <div className="p-5">
            <WidgetError title="Failed to load alerts" message={error} onRetry={loadAlerts} />
          </div>
        ) : paged.length === 0 ? (
          <div className="p-6">
            <WidgetEmpty
              title="No matching alerts"
              description="Try clearing your search or severity/status filters, or refresh to check for new detections."
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--soc-line)] bg-white/[0.02] text-[11px] uppercase tracking-wider text-[var(--soc-muted)]">
                    <th className="px-4 py-3">
                      <button type="button" onClick={() => handleSort('severity')} className="soc-focus inline-flex items-center gap-1 font-semibold">
                        Severity <SortIcon col="severity" />
                      </button>
                    </th>
                    <th className="px-4 py-3">
                      <button type="button" onClick={() => handleSort('title')} className="soc-focus inline-flex items-center gap-1 font-semibold">
                        Title <SortIcon col="title" />
                      </button>
                    </th>
                    <th className="px-4 py-3">Asset / Source</th>
                    <th className="px-4 py-3">ATT&amp;CK</th>
                    <th className="px-4 py-3">Tenant</th>
                    <th className="px-4 py-3">
                      <button type="button" onClick={() => handleSort('timestamp')} className="soc-focus inline-flex items-center gap-1 font-semibold">
                        Age <SortIcon col="timestamp" />
                      </button>
                    </th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--soc-line)]">
                  {paged.map((alert) => {
                    const mitreId = alert.event_data?.mitre_id || alert.mitre_id || null;
                    const asset = alert.asset || alert.event_data?.source_ip || '—';
                    const tenant = alert.tenant_id || alert.tenant || 'default';
                    const status = alert.status || alert.event_data?.action_taken || 'open';
                    const isSelected = selectedAlert?.id === alert.id;

                    return (
                      <tr
                        key={alert.id}
                        tabIndex={0}
                        onClick={() => setSelectedAlert(alert)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedAlert(alert);
                          }
                        }}
                        className={`soc-focus cursor-pointer transition hover:bg-white/[0.04] ${
                          isSelected ? 'bg-[rgba(72,225,193,0.08)]' : ''
                        }`}
                      >
                        <td className="px-4 py-3">
                          <StatusPill value={alert.severity || 'info'} />
                        </td>
                        <td className="px-4 py-3 font-medium text-[var(--soc-text)]">
                          <div>{alert.alert_name || alert.title || 'Unnamed alert'}</div>
                          <div className="soc-mono text-[11px] text-[var(--soc-faint)]">{alert.id}</div>
                        </td>
                        <td className="soc-mono px-4 py-3 text-[var(--soc-muted)]">{asset}</td>
                        <td className="soc-mono px-4 py-3 text-[var(--soc-teal)]">{mitreId || '—'}</td>
                        <td className="soc-mono px-4 py-3 text-[var(--soc-muted)]">{tenant}</td>
                        <td className="soc-tabular px-4 py-3 text-[var(--soc-muted)]">
                          {formatAge(alert.timestamp)}
                        </td>
                        <td className="px-4 py-3">
                          <StatusPill value={status} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-[var(--soc-line)] px-4 py-3 text-xs text-[var(--soc-muted)]">
              <span className="soc-tabular">
                Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, sorted.length)} of{' '}
                {sorted.length}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="soc-focus inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--soc-line)] disabled:opacity-40"
                  aria-label="Previous page"
                >
                  <ChevronLeft size={14} />
                </button>
                <span className="soc-tabular">
                  {page} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="soc-focus inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--soc-line)] disabled:opacity-40"
                  aria-label="Next page"
                >
                  <ChevronRight size={14} />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Right-hand detail drawer */}
      {selectedAlert && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="Alert details"
          onClick={() => setSelectedAlert(null)}
        >
          <aside
            className="flex h-full w-full max-w-md flex-col border-l border-[var(--soc-line-strong)] bg-[var(--soc-panel)] p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[var(--soc-line)] pb-4">
              <div>
                <StatusPill value={selectedAlert.severity || 'info'} />
                <h2 className="mt-2 text-lg font-semibold text-[var(--soc-text)]">
                  {selectedAlert.alert_name || selectedAlert.title || 'Alert detail'}
                </h2>
                <p className="soc-mono mt-0.5 text-xs text-[var(--soc-faint)]">{selectedAlert.id}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedAlert(null)}
                className="soc-focus rounded-lg p-1.5 text-[var(--soc-muted)] hover:bg-white/[0.06] hover:text-[var(--soc-text)]"
                aria-label="Close drawer"
              >
                <X size={18} />
              </button>
            </div>

            <div className="custom-scrollbar flex-1 space-y-5 overflow-y-auto py-5 text-xs">
              <div>
                <p className="soc-eyebrow mb-2">Evidence</p>
                {selectedAlert.event_data ? (
                  <pre className="soc-mono overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-black/30 p-3 text-[11px] text-[var(--soc-text)]">
                    {JSON.stringify(selectedAlert.event_data, null, 2)}
                  </pre>
                ) : (
                  <WidgetEmpty
                    title="No evidence payload returned"
                    description="The alert record did not include an event_data object."
                  />
                )}
              </div>

              <div>
                <p className="soc-eyebrow mb-2">Decision trace</p>
                {selectedAlert.decision_trace ? (
                  <pre className="soc-mono overflow-x-auto rounded-xl border border-[var(--soc-line)] bg-black/30 p-3 text-[11px] text-[var(--soc-text)]">
                    {JSON.stringify(selectedAlert.decision_trace, null, 2)}
                  </pre>
                ) : (
                  <WidgetEmpty
                    title="No decision trace available"
                    description="The backend did not return a decision_trace for this alert."
                  />
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t border-[var(--soc-line)] pt-4">
              <Link
                to={`/soar?alert_id=${encodeURIComponent(selectedAlert.id)}`}
                className="soc-focus inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-[var(--soc-teal)] px-4 py-2.5 text-xs font-semibold text-[#06121c] transition hover:opacity-90"
              >
                <ShieldAlert size={14} />
                Request containment
              </Link>
              <button
                type="button"
                disabled={blockingId === selectedAlert.id}
                onClick={() => handleBlockIp(selectedAlert.id)}
                className="soc-focus rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-3 py-2.5 text-xs font-semibold text-[var(--soc-sev-critical)] disabled:opacity-50"
              >
                {blockingId === selectedAlert.id ? 'Blocking…' : 'Block IP'}
              </button>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
};

export default AlertsPage;
