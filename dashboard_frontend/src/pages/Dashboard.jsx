import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import Cookies from 'js-cookie';
import { RefreshCw } from 'lucide-react';
import { fetchHuntDashboardSummary } from '@/services/threatHunting.service';
import { fetchContainmentRequests } from '@/services/governedResponse.service';
import KpiStrip from '@/features/dashboard/KpiStrip';
import NeedsDecisionPanel from '@/features/dashboard/NeedsDecisionPanel';
import SeverityMixCard from '@/features/dashboard/SeverityMixCard';
import WeeklyHeatmapCard from '@/features/dashboard/WeeklyHeatmapCard';
import PlatformHealthCard from '@/features/dashboard/PlatformHealthCard';
import MitreCoverageCard from '@/features/dashboard/MitreCoverageCard';
import RecentActivityFeed from '@/features/dashboard/RecentActivityFeed';
import { WidgetSkeleton } from '@/features/dashboard/DashboardStates';

const AlertVolumeTrend = lazy(() => import('@/features/dashboard/AlertVolumeTrend'));

const Dashboard = () => {
  const [timeRange, setTimeRange] = useState('24h');
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(null);

  const [pendingRequests, setPendingRequests] = useState([]);
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [requestsError, setRequestsError] = useState(null);

  const [liveStatus, setLiveStatus] = useState('reconnecting');
  const [liveEvents, setLiveEvents] = useState([]);

  const loadSummary = useCallback(async () => {
    setSummaryLoading(true);
    setSummaryError(null);
    try {
      const data = await fetchHuntDashboardSummary({ time_range: timeRange });
      setSummary(data || {});
      if (Array.isArray(data?.recent_activity || data?.recent_alerts)) {
        setLiveEvents(data.recent_activity || data.recent_alerts);
      }
    } catch (err) {
      setSummaryError(err?.message || 'Unable to reach threat-hunting summary endpoint');
    } finally {
      setSummaryLoading(false);
    }
  }, [timeRange]);

  const loadRequests = useCallback(async () => {
    setRequestsLoading(true);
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
        setLiveStatus('reconnecting');
        return;
      }
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${proto}//${window.location.host}/ws/alerts`;
      ws = new WebSocket(url);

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
        setLiveStatus('reconnecting');
        if (!closed) {
          const delay = Math.min(30000, 1000 * 2 ** attempt);
          attempt += 1;
          reconnectTimer = window.setTimeout(connectWs, delay);
        }
      };
      ws.onerror = () => {
        setLiveStatus('reconnecting');
      };
    };

    connectWs();

    const pollId = window.setInterval(() => {
      loadSummary();
      loadRequests();
    }, 30000);

    return () => {
      closed = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
      window.clearInterval(pollId);
    };
  }, [loadSummary, loadRequests]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className="soc-page soc-grid space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Command center</p>
          <h1 className="mt-0.5 text-xl font-bold tracking-tight text-[var(--soc-text)]">
            Security operations overview
          </h1>
        </div>
        <div className="flex items-center gap-2.5">
          <span
            className="inline-flex items-center gap-2 rounded-full border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 py-1.5 text-xs font-medium text-[var(--soc-muted)]"
            aria-live="polite"
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{
                backgroundColor:
                  liveStatus === 'live' ? 'var(--soc-sev-ok)' : 'var(--soc-sev-medium)',
              }}
            />
            {liveStatus === 'live' ? 'Live feed' : 'Reconnecting (polling)'}
          </span>
          <button
            type="button"
            onClick={() => {
              loadSummary();
              loadRequests();
            }}
            disabled={summaryLoading}
            className="soc-focus inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel)] px-3 text-xs font-medium text-[var(--soc-text)] transition hover:bg-[var(--soc-panel-hover)]"
          >
            <RefreshCw size={13} className={summaryLoading ? 'animate-spin' : ''} />
            Sync
          </button>
        </div>
      </div>

      {/* 1. KPI strip */}
      <KpiStrip
        summary={summary}
        awaitingApprovalCount={pendingRequests.length}
        loading={summaryLoading}
        error={summaryError}
        onRetry={loadSummary}
      />

      {/* 2. Alert volume trend & 3. Needs a decision */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <Suspense
            fallback={
              <div className="soc-card p-5">
                <WidgetSkeleton rows={4} />
              </div>
            }
          >
            <AlertVolumeTrend
              data={summary?.volume_trend || summary?.alert_trend || []}
              timeRange={timeRange}
              onTimeRangeChange={setTimeRange}
              loading={summaryLoading}
              error={summaryError}
              onRetry={loadSummary}
            />
          </Suspense>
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

      {/* 4. Severity mix & 5. Weekly activity heatmap */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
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
      </div>

      {/* 6. Platform health & Real ATT&CK coverage */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <PlatformHealthCard
          services={summary?.platform_health || summary?.services}
          loading={summaryLoading}
          error={summaryError}
          onRetry={loadSummary}
        />
        <MitreCoverageCard
          coverage={summary?.mitre_coverage || summary?.attack_coverage}
          loading={summaryLoading}
          error={summaryError}
          onRetry={loadSummary}
        />
      </div>

      {/* 7. Recent activity feed */}
      <RecentActivityFeed
        events={liveEvents}
        loading={summaryLoading}
        error={summaryError}
        onRetry={loadSummary}
      />
    </motion.div>
  );
};

export default Dashboard;
