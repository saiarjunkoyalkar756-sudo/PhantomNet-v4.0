import { useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Activity, AlertTriangle, Bot, Bug, ChevronLeft, ChevronRight, ClipboardCheck,
  Cloud, Cpu, FileCheck2, Fingerprint, FlaskConical, GitBranch, GlobeLock,
  LayoutDashboard, Network, Play, Radar, RadioTower, Settings, Shield,
  ShieldAlert, ShieldCheck, UsersRound, Wrench, X,
} from 'lucide-react';

const sections = [
  {
    label: 'Operations',
    items: [
      { icon: LayoutDashboard, label: 'Command center', to: '/dashboard' },
      { icon: AlertTriangle, label: 'Alerts', to: '/alerts' },
      { icon: ClipboardCheck, label: 'Case management', to: '/case-management' },
      { icon: Activity, label: 'Event stream', to: '/events' },
      { icon: RadioTower, label: 'Threat hunting', to: '/threat-hunting' },
      { icon: Shield, label: 'Enterprise SIEM', to: '/siem' },
    ],
  },
  {
    label: 'Networking & Deception',
    items: [
      { icon: Network, label: 'Network overview', to: '/network/overview' },
      { icon: GlobeLock, label: 'Micro-segmentation', to: '/network/segmentation' },
      { icon: ShieldAlert, label: 'TLS & network threats', to: '/network/threats' },
      { icon: GitBranch, label: 'Attack graph', to: '/attack-graph' },
    ],
  },
  {
    label: 'Security & Validation',
    items: [
      { icon: Play, label: 'Security validation', to: '/bas-validation' },
      { icon: Radar, label: 'Threat intel OSINT', to: '/threat-intel' },
      { icon: FlaskConical, label: 'Malware sandbox', to: '/sandbox' },
      { icon: Bug, label: 'Vuln scanner', to: '/vulnerability-scanner' },
      { icon: Cloud, label: 'Cloud posture', to: '/cloud-security' },
    ],
  },
  {
    label: 'Response & Forensics',
    items: [
      { icon: ShieldCheck, label: 'Governed response', to: '/soar' },
      { icon: Wrench, label: 'Endpoint remediation', to: '/self-healing' },
      { icon: UsersRound, label: 'Agents fleet', to: '/agents' },
      { icon: FileCheck2, label: 'Forensics & audit chain', to: '/forensics' },
    ],
  },
  {
    label: 'Governance & Platform',
    items: [
      { icon: ClipboardCheck, label: 'Compliance audit', to: '/compliance-reporting' },
      { icon: Cpu, label: 'Framework posture', to: '/compliance' },
      { icon: Bot, label: 'AI decision log', to: '/ai-decision-log' },
      { icon: Settings, label: 'Settings & webhooks', to: '/settings' },
    ],
  },
];

const Sidebar = ({ mobileOpen = false, onCloseMobile }) => {
  const [collapsed, setCollapsed] = useState(false);

  const navContent = (isMobile) => (
    <>
      <div className="flex h-[76px] items-center border-b border-[var(--soc-line)] px-4">
        <div className="flex min-w-0 flex-1 items-center gap-3 overflow-hidden">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-[rgba(72,225,193,0.28)] bg-[rgba(72,225,193,0.1)] text-[var(--soc-teal)] shadow-[0_0_20px_rgba(72,225,193,0.12)]">
            <Fingerprint className="h-5 w-5" strokeWidth={1.75} aria-hidden="true" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-tight text-[var(--soc-text)]">PhantomNet</p>
              <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--soc-teal)]">SOC v4.0</p>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="soc-focus grid h-8 w-8 shrink-0 place-items-center rounded-lg text-[var(--soc-muted)] transition hover:bg-white/[0.06] hover:text-[var(--soc-text)]"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setCollapsed((current) => !current)}
            className="soc-focus grid h-8 w-8 shrink-0 place-items-center rounded-lg text-[var(--soc-faint)] transition hover:bg-white/[0.06] hover:text-[var(--soc-text)]"
            aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'}
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <ChevronLeft className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
            )}
          </button>
        )}
      </div>
      <nav className="custom-scrollbar flex-1 overflow-y-auto px-3 py-4" aria-label="Primary">
        {sections.map((section) => (
          <div key={section.label} className="mb-5">
            {(!collapsed || isMobile) && (
              <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--soc-faint)]">
                {section.label}
              </p>
            )}
            <div className="space-y-0.5">
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={isMobile ? onCloseMobile : undefined}
                    title={collapsed && !isMobile ? item.label : undefined}
                    className={({ isActive }) =>
                      `soc-focus group flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] transition-all duration-150 active:scale-[0.98] ${
                        isActive
                          ? 'border border-[rgba(72,225,193,0.22)] bg-[rgba(72,225,193,0.1)] font-medium text-[#85f1d8] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]'
                          : 'border border-transparent text-[var(--soc-muted)] hover:bg-white/[0.04] hover:text-[var(--soc-text)]'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>
      {(!collapsed || isMobile) && (
        <div className="border-t border-[var(--soc-line)] p-3">
          <div className="rounded-lg border border-[var(--soc-line)] bg-black/20 p-2.5 text-[11px]">
            <p className="font-semibold text-[var(--soc-text)]">Evidence-first mode</p>
            <p className="mt-0.5 text-[var(--soc-faint)]">
              Response remains approval-bound and deployment-gated.
            </p>
          </div>
        </div>
      )}
    </>
  );

  return (
    <>
      <aside
        className={`hidden md:flex flex-col shrink-0 border-r border-[var(--soc-line)] bg-[var(--soc-panel)] transition-all duration-200 ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        {navContent(false)}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/70 backdrop-blur-sm" onClick={onCloseMobile} />
          <aside className="relative z-10 flex w-64 flex-col border-r border-[var(--soc-line)] bg-[var(--soc-panel)]">
            {navContent(true)}
          </aside>
        </div>
      )}
    </>
  );
};

export default Sidebar;
