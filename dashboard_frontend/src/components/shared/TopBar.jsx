import { useNavigate } from 'react-router-dom';
import { Bell, ChevronDown, Command, LogOut, Menu, Plus, Search, ShieldCheck, User } from 'lucide-react';
import { ModeToggle } from './ThemeToggler';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import useAuthStore from '@/store/authStore';

const TopBar = ({ onOpenMobileNav, onOpenCommandPalette }) => {
  const navigate = useNavigate();
  const { user, demoMode, logout } = useAuthStore();
  const rawTenant = user?.tenant_id || user?.tenant || user?.organization || 'default';
  const tenantLabel =
    rawTenant === '00000000-0000-0000-0000-000000000001'
      ? 'default'
      : rawTenant.length > 16
        ? `${rawTenant.slice(0, 8)}…`
        : rawTenant;

  return (
    <header
      className="relative z-20 flex h-14 items-center justify-between gap-3 border-b border-[var(--soc-line)] px-4 backdrop-blur-xl md:px-6"
      style={{ backgroundColor: 'var(--pn-topbar)' }}
    >
      <div className="flex min-w-0 items-center gap-2.5">
        <button
          type="button"
          onClick={onOpenMobileNav}
          className="soc-focus grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] text-[var(--soc-muted)] md:hidden"
          aria-label="Open navigation"
        >
          <Menu size={18} />
        </button>
        <span
          title={rawTenant}
          className="hidden h-6 items-center rounded-md border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] px-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--soc-teal)] sm:inline-flex"
        >
          <ShieldCheck size={12} className="mr-1.5" />
          <span className="soc-mono">{tenantLabel}</span>
        </span>
        {demoMode && (
          <span className="inline-flex h-6 items-center rounded-md border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] px-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--soc-sev-medium)]">
            Demo Data
          </span>
        )}
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onOpenCommandPalette}
          aria-label="Open command palette"
          className="soc-focus hidden h-9 items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-3 text-xs text-[var(--soc-muted)] transition hover:border-[var(--soc-line-strong)] hover:bg-[var(--pn-subtle-fill-hover)] lg:flex"
        >
          <Search size={14} className="mr-2 text-[var(--soc-faint)]" />
          <span className="mr-8">Search or jump...</span>
          <span className="inline-flex items-center gap-0.5 rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[10px] text-[var(--soc-faint)]">
            <Command size={10} />K
          </span>
        </button>

        <button
          type="button"
          onClick={() => navigate('/tasks/new')}
          className="pn-btn-primary hidden h-9 px-3 text-xs sm:inline-flex"
        >
          <Plus size={14} />
          <span>New Task</span>
        </button>

        <button
          type="button"
          onClick={() => navigate('/approvals')}
          className="soc-focus grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] text-[var(--soc-muted)] transition hover:bg-[var(--pn-subtle-fill-hover)] hover:text-[var(--soc-text)]"
          aria-label="Approvals and notifications"
        >
          <Bell size={16} />
        </button>

        <ModeToggle />

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="soc-focus hidden items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] py-1 pl-1.5 pr-2 text-left transition hover:bg-[var(--pn-subtle-fill-hover)] sm:flex"
            >
              <span className="grid h-6 w-6 place-items-center rounded-md bg-[var(--pn-active-bg)] text-[10px] font-semibold text-[var(--soc-teal)]">
                {user?.email?.slice(0, 2).toUpperCase() || 'OP'}
              </span>
              <span className="hidden max-w-28 truncate text-xs font-medium text-[var(--soc-text)] xl:inline">
                {user?.email || 'Operator'}
              </span>
              <ChevronDown size={13} className="text-[var(--soc-faint)]" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-52">
            <DropdownMenuItem>
              <User className="mr-2 h-4 w-4" />
              <span>{demoMode ? 'Demo Operator' : user?.role || 'Analyst'}</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={logout}>
              <LogOut className="mr-2 h-4 w-4" />
              <span>{demoMode ? 'Exit Demo Mode' : 'Log out'}</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
};

export default TopBar;
