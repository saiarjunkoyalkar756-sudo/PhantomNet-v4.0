import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import Cookies from 'js-cookie';
import {
  ArrowUpRight, ClipboardCheck, Cpu, Link2, Network, Play, RefreshCw, Shield, UsersRound, Wrench,
} from 'lucide-react';
import { fetchHuntDashboardSummary } from '@/services/threatHunting.service';
import { fetchContainmentRequests } from '@/services/governedResponse.service';
import {
  fetchBlockchainChain,
  fetchEnterprisePostureSummary,
} from '@/services/enterprise.service';
import KpiStrip from '@/features/dashboard/KpiStrip';
import NeedsDecisionPanel from '@/features/dashboard/NeedsDecisionPanel';
import AlertVolumeTrend from '@/features/dashboard/AlertVolumeTrend';
import SeverityMixCard from '@/features/dashboard/SeverityMixCard';
import WeeklyHeatmapCard from '@/features/dashboard/WeeklyHeatmapCard';
import PlatformHealthCard from '@/features/dashboard/PlatformHealthCard';
import MitreCoverageCard from '@/features/dashboard/MitreCoverageCard';
import RecentActivityFeed from '@/features/dashboard/RecentActivityFeed';

const MotionDiv = motion.div;

const containerVariants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { staggerChildren: 0.06 } },
};

const itemVariants = {
  hidden: { opacity: 0, y: 8 },
  visible: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 260, damping: 20 } },
};

const Dashboard = () => {
  const [summary, setSummary] = useState(null);
  const [timeRange, setTimeRange] = useState('1W');
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(null);

  const [pendingRequests, setPendingRequests] = useState([]);
  const [requestsLoading, setRequestsLoading] = useState(true);
  const [requestsError, setRequestsError] = useState(null);

  const [liveStatus, setLiveStatus] = useState('polling');
  const [liveEvents, setLiveEvents] = useState([]);
  const [posture, setPosture] = useState(null);
  const [chain, setChain] = useState(null);
  const [enterpriseLoading, setEnterpriseLoading] = useState(true);
  const lastSummaryHash = useRef('');

  const loadEnterprise = useCallback(async () => {
    setEnterpriseLoading(true);
    try {
      const [posRes, chRes] = await Promise.all([
        fetchEnterprisePostureSummary().catch(() => null),
        fetchBlockchainChain().catch(() => null),
      ]);
      if (posRes) setPosture(posRes);
      if (chRes) setChain(chRes);
    } finally {
      setEnterpriseLoading(false);
    }
  }, []);

  const loadSummary = useCallback(async (range = timeRange) => {
    setSummaryError(null);
    try {
      const data = await fetchHuntDashboardSummary(range);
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
  }, [timeRange]);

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
    loadEnterprise();
  }, [loadSummary, loadRequests, loadEnterprise]);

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
    <MotionDiv
      variants={containerVariants}
      initial="hidden"
      animate="visible"
      className="mx-auto max-w-[1440px] space-y-5 p-4 md:p-6 lg:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="soc-eyebrow">Command center</p>
          <h1 className="mt-0.5 text-[22px] font-semibold tracking-tight leading-7 text-[var(--soc-text)]">
            Security operations overview
          </h1>
          <p className="text-[13px] leading-5 text-[var(--soc-muted)]">
            Live detections, endpoint fleet, network segmentation, and immutable audit telemetry.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            title={
              liveStatus === 'live'
                ? 'Connected to /ws/alerts WebSocket'
                : 'Using 30s HTTP polling fallback'
            }
            className="inline-flex items-center gap-1.5 rounded-full border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-2.5 py-1 text-xs text-[var(--soc-muted)]"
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
              loadEnterprise();
            }}
            disabled={summaryLoading}
            title="Sync dashboard data"
            aria-label="Sync dashboard data"
            className="soc-focus soc-btn-primary grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] text-[var(--soc-text)] transition hover:border-[var(--soc-line-strong)] hover:bg-[var(--soc-panel-hover)]"
          >
            <RefreshCw className={`h-4 w-4 ${summaryLoading ? 'animate-spin' : ''}`} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* 0. Enterprise Live Telemetry Bento */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Link to="/siem" className="soc-card soc-card--interactive p-4">
          <div className="flex items-center justify-between text-xs text-[var(--soc-muted)]">
            <span className="flex items-center gap-2 font-medium">
              <Shield className="h-4 w-4 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
              Enterprise SIEM
            </span>
            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
          </div>
          {enterpriseLoading && !posture ? (
            <div className="soc-skeleton mt-3 h-7 w-24" />
          ) : (
            <p className="soc-tabular mt-2.5 text-2xl font-semibold text-[var(--soc-text)]">
              {posture?.siem?.active_rule_count ?? 0}{' '}
              <span className="text-xs font-normal text-[var(--soc-muted)]">
                rules · {posture?.siem?.recent_log_count ?? 0} logs
              </span>
            </p>
          )}
        </Link>

        <Link to="/agents" className="soc-card soc-card--interactive p-4">
          <div className="flex items-center justify-between text-xs text-[var(--soc-muted)]">
            <span className="flex items-center gap-2 font-medium">
              <UsersRound className="h-4 w-4 text-[var(--soc-blue)]" strokeWidth={1.75} aria-hidden="true" />
              Endpoint Fleet
            </span>
            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
          </div>
          {enterpriseLoading && !posture ? (
            <div className="soc-skeleton mt-3 h-7 w-24" />
          ) : (
            <p className="soc-tabular mt-2.5 text-2xl font-semibold text-[var(--soc-text)]">
              {posture?.agents?.registered_count ?? 0}{' '}
              <span className="text-xs font-normal text-[var(--soc-muted)]">registered agents</span>
            </p>
          )}
        </Link>

        <Link to="/compliance-reporting" className="soc-card soc-card--interactive p-4">
          <div className="flex items-center justify-between text-xs text-[var(--soc-muted)]">
            <span className="flex items-center gap-2 font-medium">
              <ClipboardCheck className="h-4 w-4 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
              SOC 2 / ISO Readiness
            </span>
            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
          </div>
          {enterpriseLoading && !posture ? (
            <div className="soc-skeleton mt-3 h-7 w-24" />
          ) : (
            <p className="soc-tabular mt-2.5 text-2xl font-semibold text-[var(--soc-text)]">
              {posture?.frameworks?.soc2?.score ?? 0}%{' '}
              <span className="text-xs font-normal text-[var(--soc-muted)]">
                ISO {posture?.frameworks?.iso_27001?.score ?? 0}%
              </span>
            </p>
          )}
        </Link>

        <Link to="/forensics" className="soc-card soc-card--interactive p-4">
          <div className="flex items-center justify-between text-xs text-[var(--soc-muted)]">
            <span className="flex items-center gap-2 font-medium">
              <Link2 className="h-4 w-4 text-[var(--soc-amber)]" strokeWidth={1.75} aria-hidden="true" />
              Audit Blockchain
            </span>
            <ArrowUpRight className="h-3.5 w-3.5 text-[var(--soc-faint)]" aria-hidden="true" />
          </div>
          {enterpriseLoading && !chain ? (
            <div className="soc-skeleton mt-3 h-7 w-24" />
          ) : (
            <p className="soc-tabular mt-2.5 text-2xl font-semibold text-[var(--soc-text)]">
              {chain?.length ?? 0}{' '}
              <span className="text-xs font-normal text-[var(--soc-muted)]">
                blocks · {chain?.chain_valid ? 'verified' : 'check'}
              </span>
            </p>
          )}
        </Link>
      </div>

      {/* Quick Module Launchers */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Link to="/network/overview" className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-3 py-1.5 text-[var(--soc-text)] transition hover:border-[var(--soc-line-strong)] active:scale-[0.98]">
          <Network className="h-3.5 w-3.5 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
          Network &amp; Deception
        </Link>
        <Link to="/network/segmentation" className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-3 py-1.5 text-[var(--soc-text)] transition hover:border-[var(--soc-line-strong)] active:scale-[0.98]">
          <Cpu className="h-3.5 w-3.5 text-[var(--soc-blue)]" strokeWidth={1.75} aria-hidden="true" />
          Zone Policies
        </Link>
        <Link to="/bas-validation" className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-3 py-1.5 text-[var(--soc-text)] transition hover:border-[var(--soc-line-strong)] active:scale-[0.98]">
          <Play className="h-3.5 w-3.5 text-[var(--soc-amber)]" strokeWidth={1.75} aria-hidden="true" />
          BAS Validation
        </Link>
        <Link to="/self-healing" className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--soc-line)] bg-[var(--soc-panel-raised)] px-3 py-1.5 text-[var(--soc-text)] transition hover:border-[var(--soc-line-strong)] active:scale-[0.98]">
          <Wrench className="h-3.5 w-3.5 text-[var(--soc-teal)]" strokeWidth={1.75} aria-hidden="true" />
          Endpoint Remediation
        </Link>
      </div>

      {/* 1. KPI strip */}
      <KpiStrip
        summary={summary}
        awaitingApprovalCount={requestsError ? null : pendingRequests.length}
        loading={summaryLoading}
        error={summaryError}
      />

      {/* 2. Main row: Alert trend (2/3) + Needs a decision (1/3) */}
      <MotionDiv variants={itemVariants} className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <AlertVolumeTrend
            data={summary?.volume_trend || summary?.alert_trend || []}
            loading={summaryLoading}
            error={summaryError}
            onRetry={loadSummary}
            timeRange={timeRange}
            onTimeRangeChange={(next) => {
              setTimeRange(next);
              loadSummary(next);
            }}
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
      </MotionDiv>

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
    </MotionDiv>
  );
};

export default Dashboard;
