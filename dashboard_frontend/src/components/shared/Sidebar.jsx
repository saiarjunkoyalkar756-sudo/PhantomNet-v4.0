import { useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Activity, AlertTriangle, Bot, Brain, Bug, CheckCircle2, ChevronDown,
  ChevronLeft, ChevronRight, ClipboardCheck, Cloud, Cpu, FileCheck2,
  FileSearch, FlaskConical, GitBranch, GlobeLock, Layers, LayoutDashboard,
  ListChecks, MessageSquare, Network, PlusCircle, Radar, RadioTower,
  Settings, Shield, ShieldAlert, ShieldCheck, Sparkles, UsersRound,
  Workflow, Wrench, X,
} from 'lucide-react';

const primarySections = [
  {
    label: 'Workspace',
    items: [
      { icon: LayoutDashboard, label: 'Overview', to: '/overview' },
      { icon: MessageSquare, label: 'AI Workspace', to: '/workspace' },
      { icon: PlusCircle, label: 'New Task', to: '/tasks/new' },
      { icon: ListChecks, label: 'Tasks & Sessions', to: '/tasks' },
    ],
  },
  {
    label: 'Agents & Graphs',
    items: [
      { icon: Bot, label: 'Agent Management', to: '/agent-management' },
      { icon: UsersRound, label: 'Multi-Agent', to: '/multi-agent' },
      { icon: Workflow, label: 'Workflow Builder', to: '/workflows' },
      { icon: Radar, label: 'Traffic Intelligence', to: '/traffic-intelligence' },
      { icon: FileCheck2, label: 'Evidence Explorer', to: '/evidence' },
      { icon: FileSearch, label: 'Investigations', to: '/investigations' },
      { icon: GitBranch, label: 'Exploration Graph', to: '/exploration-graph' },
      { icon: Brain, label: 'Knowledge & Memory', to: '/memory' },
    ],
  },
  {
    label: 'Review & Platform',
    items: [
      { icon: FileSearch, label: 'Findings', to: '/findings' },
      { icon: ShieldCheck, label: 'Decisions', to: '/decisions' },
      { icon: Shield, label: 'Defence Readiness', to: '/defence-readiness' },
      { icon: ClipboardCheck, label: 'Evaluations', to: '/evaluations' },
      { icon: ShieldAlert, label: 'Recovery', to: '/recovery' },
      { icon: RadioTower, label: 'Workers & Dispatch', to: '/workers' },
      { icon: CheckCircle2, label: 'Approvals', to: '/approvals' },
      { icon: Cpu, label: 'Model Providers', to: '/providers' },
      { icon: Wrench, label: 'Tools', to: '/tools' },
      { icon: Activity, label: 'Activity & Logs', to: '/activity' },
      { icon: Settings, label: 'Settings', to: '/settings' },
    ],
  },
];

// Preserved optional SOC/Security modules (collapsed by default so main nav stays uncluttered)
const socSections = [
  { icon: Layers, label: 'Command center', to: '/dashboard' },
  { icon: AlertTriangle, label: 'Alerts', to: '/alerts' },
  { icon: ClipboardCheck, label: 'Case management', to: '/case-management' },
  { icon: RadioTower, label: 'Threat hunting', to: '/threat-hunting' },
  { icon: Shield, label: 'Enterprise SIEM', to: '/siem' },
  { icon: Network, label: 'Network overview', to: '/network/overview' },
  { icon: GlobeLock, label: 'Micro-segmentation', to: '/network/segmentation' },
  { icon: ShieldAlert, label: 'TLS & network threats', to: '/network/threats' },
  { icon: GitBranch, label: 'Attack graph', to: '/attack-graph' },
  { icon: Radar, label: 'Threat intel OSINT', to: '/threat-intel' },
  { icon: FlaskConical, label: 'Malware sandbox', to: '/sandbox' },
  { icon: Bug, label: 'Vuln scanner', to: '/vulnerability-scanner' },
  { icon: Cloud, label: 'Cloud posture', to: '/cloud-security' },
  { icon: ShieldCheck, label: 'Governed response', to: '/soar' },
  { icon: Wrench, label: 'Endpoint remediation', to: '/self-healing' },
  { icon: UsersRound, label: 'Agents fleet', to: '/agents' },
  { icon: FileCheck2, label: 'Forensics & audit chain', to: '/forensics' },
  { icon: ClipboardCheck, label: 'Compliance audit', to: '/compliance-reporting' },
  { icon: Sparkles, label: 'AI decision log', to: '/ai-decision-log' },
];

const Sidebar = ({ mobileOpen = false, onCloseMobile }) => {
  const [collapsed, setCollapsed] = useState(false);
  const [socOpen, setSocOpen] = useState(false);

  const linkClass = ({ isActive }) =>
    `soc-focus group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors duration-150 ${
      isActive
        ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] font-medium text-[var(--pn-active-text)]'
        : 'border border-transparent text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]'
    }`;

  const navContent = (isMobile) => (
    <>
      <div className="flex h-14 items-center border-b border-[var(--soc-line)] px-3.5">
        <div className="flex min-w-0 flex-1 items-center gap-2.5 overflow-hidden">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--soc-teal)]">
            <Sparkles className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0 leading-tight">
              <p className="truncate text-[14px] font-semibold tracking-tight text-[var(--soc-text)]">
                PhantomNet
              </p>
              <p className="text-[10px] font-medium uppercase tracking-[0.12em] text-[var(--soc-faint)]">
                Agent Platform
              </p>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="soc-focus grid h-8 w-8 shrink-0 place-items-center rounded-lg text-[var(--soc-muted)] transition hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setCollapsed((current) => !current)}
            className="soc-focus grid h-7 w-7 shrink-0 place-items-center rounded-md text-[var(--soc-faint)] transition hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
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

      <nav className="custom-scrollbar flex-1 overflow-y-auto px-2.5 py-3.5" aria-label="Primary">
        {primarySections.map((section) => (
          <div key={section.label} className="mb-4">
            {(!collapsed || isMobile) && (
              <p className="mb-1 px-2.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--soc-faint)]">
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
                    className={linkClass}
                  >
                    <Icon className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}

        <div className="mt-2 border-t border-[var(--soc-line)] pt-3">
          {(!collapsed || isMobile) && (
            <button
              type="button"
              onClick={() => setSocOpen((v) => !v)}
              className="soc-focus flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-[0.1em] text-[var(--soc-faint)] transition hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
              aria-expanded={socOpen}
            >
              <span>Security / SOC Modules</span>
              <ChevronDown
                className={`h-3.5 w-3.5 transition-transform duration-150 ${socOpen ? 'rotate-180' : ''}`}
              />
            </button>
          )}
          {(socOpen || (collapsed && !isMobile)) && (
            <div className="mt-1 space-y-0.5">
              {socSections.slice(0, collapsed && !isMobile ? 4 : socSections.length).map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={isMobile ? onCloseMobile : undefined}
                    title={collapsed && !isMobile ? item.label : undefined}
                    className={linkClass}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0 opacity-80" strokeWidth={1.75} aria-hidden="true" />
                    {(!collapsed || isMobile) && <span className="truncate text-[12px]">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          )}
        </div>
      </nav>

      {(!collapsed || isMobile) && (
        <div className="border-t border-[var(--soc-line)] p-3">
          <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-3 py-2 text-[11px]">
            <p className="font-medium text-[var(--soc-text)]">Evidence-first mode</p>
            <p className="mt-0.5 text-[var(--soc-faint)]">
              SOC modules remain optional and approval-bound.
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
          collapsed ? 'w-[68px]' : 'w-60'
        }`}
      >
        {navContent(false)}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={onCloseMobile} />
          <aside className="relative z-10 flex w-64 flex-col border-r border-[var(--soc-line)] bg-[var(--soc-panel)]">
            {navContent(true)}
          </aside>
        </div>
      )}
    </>
  );
};

export default Sidebar;
