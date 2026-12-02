import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Command } from 'cmdk';
import {
  Activity,
  AlertTriangle,
  Bot,
  Boxes,
  FileSearch,
  GitBranch,
  LayoutDashboard,
  LogOut,
  RadioTower,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  UsersRound,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';

const ROUTES = [
  { label: 'Command center', to: '/dashboard', icon: LayoutDashboard, group: 'Navigation' },
  { label: 'Alerts', to: '/alerts', icon: AlertTriangle, group: 'Navigation' },
  { label: 'Event stream', to: '/events', icon: Activity, group: 'Navigation' },
  { label: 'Case management', to: '/case-management', icon: FileSearch, group: 'Navigation' },
  { label: 'Threat hunting', to: '/threat-hunting', icon: RadioTower, group: 'Navigation' },
  { label: 'Governed response (SOAR)', to: '/soar', icon: ShieldCheck, group: 'Navigation' },
  { label: 'Agents', to: '/agents', icon: UsersRound, group: 'Navigation' },
  { label: 'Threat graph', to: '/threat-graph', icon: GitBranch, group: 'Navigation' },
  { label: 'SIEM integration', to: '/siem-integration', icon: Boxes, group: 'Navigation' },
  { label: 'AI decision log', to: '/ai-decision-log', icon: Bot, group: 'Navigation' },
  { label: 'Settings', to: '/settings', icon: Settings, group: 'Navigation' },
];

const CommandPalette = ({ open, onOpenChange }) => {
  const navigate = useNavigate();
  const logout = useAuthStore((s) => s.logout);

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpenChange(!open);
      } else if (e.key === 'Escape' && open) {
        onOpenChange(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onOpenChange]);

  if (!open) return null;

  const runAndClose = (fn) => {
    onOpenChange(false);
    fn();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-[14vh] backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      onClick={() => onOpenChange(false)}
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-2xl border border-[var(--soc-line-strong)] bg-[var(--soc-panel)] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <Command label="SOC Command Palette" className="w-full">
          <div className="flex items-center border-b border-[var(--soc-line)] px-4">
            <Search size={16} className="mr-2.5 shrink-0 text-[var(--soc-muted)]" />
            <Command.Input
              autoFocus
              placeholder="Jump to a page or run an action..."
              className="h-12 w-full bg-transparent text-sm text-[var(--soc-text)] outline-none placeholder:text-[var(--soc-faint)]"
            />
            <kbd className="rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[10px] text-[var(--soc-muted)]">
              ESC
            </kbd>
          </div>
          <Command.List className="custom-scrollbar max-h-80 overflow-y-auto p-2">
            <Command.Empty className="py-8 text-center text-xs text-[var(--soc-muted)]">
              No matching routes or actions.
            </Command.Empty>
            <Command.Group
              heading="Navigation"
              className="px-2 py-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--soc-faint)]"
            >
              {ROUTES.map((item) => {
                const Icon = item.icon;
                return (
                  <Command.Item
                    key={item.to}
                    value={`${item.label} ${item.to}`}
                    onSelect={() => runAndClose(() => navigate(item.to))}
                    className="soc-focus mt-0.5 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm text-[var(--soc-text)] aria-selected:bg-[rgba(72,225,193,0.12)] aria-selected:text-[var(--soc-teal)]"
                  >
                    <Icon size={16} className="shrink-0 opacity-80" />
                    <span className="flex-1 truncate">{item.label}</span>
                    <span className="soc-mono text-[11px] text-[var(--soc-faint)]">{item.to}</span>
                  </Command.Item>
                );
              })}
            </Command.Group>
            <Command.Group
              heading="Actions"
              className="mt-2 px-2 py-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--soc-faint)]"
            >
              <Command.Item
                value="Reload console data"
                onSelect={() => runAndClose(() => window.location.reload())}
                className="soc-focus mt-0.5 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm text-[var(--soc-text)] aria-selected:bg-[rgba(72,225,193,0.12)] aria-selected:text-[var(--soc-teal)]"
              >
                <RefreshCw size={16} className="shrink-0 opacity-80" />
                <span>Reload console</span>
              </Command.Item>
              <Command.Item
                value="Log out"
                onSelect={() => runAndClose(logout)}
                className="soc-focus mt-0.5 flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm text-[var(--soc-sev-critical)] aria-selected:bg-[var(--soc-sev-critical-bg)]"
              >
                <LogOut size={16} className="shrink-0" />
                <span>Log out</span>
              </Command.Item>
            </Command.Group>
          </Command.List>
        </Command>
      </div>
    </div>
  );
};

export default CommandPalette;
