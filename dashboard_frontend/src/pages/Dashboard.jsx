import { useCallback, useEffect, useRef, useState } from 'react';
import Cookies from 'js-cookie';
import { RefreshCw } from 'lucide-react';
import { fetchHuntDashboardSummary } from '@/services/threatHunting.service';
import { fetchContainmentRequests } from '@/services/governedResponse.service';
import KpiStrip from '@/features/dashboard/KpiStrip';
import NeedsDecisionPanel from '@/features/dashboard/NeedsDecisionPanel';
import AlertVolumeTrend from '@/features/dashboard/AlertVolumeTrend';
import SeverityMixCard from '@/features/dashboard/SeverityMixCard';
import WeeklyHeatmapCard from '@/features/dashboard/WeeklyHeatmapCard';
import PlatformHealthCard from '@/features/dashboard/PlatformHealthCard';
import MitreCoverageCard from '@/features/dashboard/MitreCoverageCard';
import RecentActivityFeed from '@/features/dashboard/RecentActivityFeed';

const Dashboard = () => {
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(null);

  const [pendingRequests, setPendingRequests] = useState([]);
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [requestsError, setRequestsError] = useState(null);

  const [liveStatus, setLiveStatus] = useState('polling');
  const [liveEvents, setLiveEvents] = useState([]);
  const lastSummaryHash = useRef('');

  const loadSummary = useCallback(async () => {
    setSummaryError(null);
    try {
      const data = await fetchHuntDashboardSummary();
      const nextHash = JSON.stringify(data || {});
      if (nextHash !== lastSummaryHash.current) {
        lastSummaryHash.current = nextHash;
        setSummary(data || {});
        if (Array.isArray(data?.recent_activity || data?.recent_alerts)) {
          setLiveEvents(data.recent_activity || data.recent_alerts);
        }
      }
    } catch (err) {
      setSummaryError(err?.message || 'Unable to reach threat-hunting summary endpoint');
    } finally {
      setSummaryLoading(false);
    }
  }, []);

  const loadRequests = useCallback(async () => {
    setRequestsError(null);
    try {
      const data = await fetchContainmentRequests();
      const list = Array.isArray(data) ? data : data?.items || [];
      setPendingRequests(list.filter((r) => String(r.status || '').toLowerCase() === 'requested'));
    } catch (err) {
      setRequestsError(err?.message || 'Unable to fetch containment requests');
    } finally {
      setRequestsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSummary();
    loadRequests();
  }, [loadSummary, loadRequests]);

  useEffect(() => {
    let ws = null;
    let reconnectTimer = null;
    let closed = false;
    let attempt = 0;

    const connectWs = () => {
      if (closed) return;
      const token = Cookies.get('accessToken');
      if (!token) {
        setLiveStatus('polling');
        return;
      }
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      ws = new WebSocket(`${proto}//${window.location.host}/ws/alerts`);

      ws.onopen = () => {
        ws.send(JSON.stringify({ type: 'auth', token }));
        attempt = 0;
        setLiveStatus('live');
      };
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg?.event === 'alert' && msg?.data) {
            setLiveEvents((prev) => [msg.data, ...prev].slice(0, 20));
          }
        } catch {
          // ignore malformed frame
        }
      };
      ws.onclose = () => {
        setLiveStatus('polling');
        if (!closed && Cookies.get('accessToken')) {
          const delay = Math.min(30000, 1000 * 2 ** attempt);
          attempt += 1;
          reconnectTimer = window.setTimeout(connectWs, delay);
        }
      };
      ws.onerror = () => setLiveStatus('polling');
    };

    connectWs();

    const pollId = window.setInterval(() => {
      if (!document.hidden) {
        loadSummary();
        loadRequests();
      }
    }, 30000);

    return () => {
      closed = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
      window.clearInterval(pollId);
    };
  }, [loadSummary, loadRequests]);

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4 md:p-6 lg:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Command center</p>
          <h1 className="mt-0.5 text-[20px] font-semibold leading-7 text-[var(--soc-text)]">
            Security operations overview
          </h1>
          <p className="text-[13px] leading-5 text-[var(--soc-muted)]">
            Live detections, pending approvals, and platform telemetry.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            title={
              liveStatus === 'live'
                ? 'Connected to /ws/alerts WebSocket'
                : 'Using 30s HTTP polling fallback'
            }
            className="inline-flex items-center gap-1.5 text-xs text-[var(--soc-muted)]"
            aria-live="polite"
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{
                backgroundColor:
                  liveStatus === 'live' ? 'var(--soc-sev-ok)' : 'var(--soc-sev-medium)',
              }}
            />
            {liveStatus === 'live' ? 'Live' : 'Polling'}
          </span>
          <button
            type="button"
            onClick={() => {
              loadSummary();
              loadRequests();
            }}
            disabled={summaryLoading}
            title="Sync dashboard data"
            aria-label="Sync dashboard data"
            className="soc-focus grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] text-[var(--soc-text)] transition hover:bg-[var(--soc-panel-hover)]"
          >
            <RefreshCw size={15} className={summaryLoading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {/* 1. KPI strip */}
      <KpiStrip
        summary={summary}
        awaitingApprovalCount={requestsError ? null : pendingRequests.length}
        loading={summaryLoading}
        error={summaryError}
      />

      {/* 2. Main row: Alert trend (2/3) + Needs a decision (1/3) */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <AlertVolumeTrend
            data={summary?.volume_trend || summary?.alert_trend || []}
            loading={summaryLoading}
            error={summaryError}
            onRetry={loadSummary}
          />
        </div>
        <div className="xl:col-span-4">
          <NeedsDecisionPanel
            requests={pendingRequests}
            loading={requestsLoading}
            error={requestsError}
            onRetry={loadRequests}
          />
        </div>
      </div>

      {/* 3. Second row: Severity mix, Weekly heatmap, Platform health */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <SeverityMixCard
          severityCounts={summary?.severity_counts}
          loading={summaryLoading}
          error={summaryError}
          onRetry={loadSummary}
        />
        <WeeklyHeatmapCard
          heatmap={summary?.weekly_heatmap}
          loading={summaryLoading}
          error={summaryError}
          onRetry={loadSummary}
        />
        <PlatformHealthCard
          services={summary?.platform_health || summary?.services}
          loading={summaryLoading}
          error={summaryError}
          onRetry={loadSummary}
        />
      </div>

      {/* Slim ATT&CK coverage line */}
      <MitreCoverageCard
        coverage={summary?.mitre_coverage || summary?.attack_coverage}
        loading={summaryLoading}
        error={summaryError}
        onRetry={loadSummary}
      />

      {/* Recent activity feed */}
      <RecentActivityFeed
        events={liveEvents}
        loading={summaryLoading}
        error={summaryError}
        onRetry={loadSummary}
      />
    </div>
  );
};

export default Dashboard;
