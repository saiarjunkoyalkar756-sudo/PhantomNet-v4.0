import { useNavigate } from 'react-router-dom';
import { Bell, ChevronDown, Command, LogOut, Menu, Search, ShieldCheck, User } from 'lucide-react';
import { ModeToggle } from './ThemeToggler';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import useAuthStore from '@/store/authStore';

const TopBar = ({ onOpenMobileNav, onOpenCommandPalette }) => {
  const navigate = useNavigate();
  const { user, logout } = useAuthStore();
  const tenantLabel = user?.tenant_id || user?.tenant || user?.organization || 'default';

  return (
    <header className="relative z-20 flex h-14 items-center justify-between gap-4 border-b border-[var(--soc-line)] bg-[#09111c]/92 px-4 backdrop-blur-xl md:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileNav}
          className="soc-focus grid h-11 w-11 place-items-center rounded-lg border border-[var(--soc-line)] text-[var(--soc-muted)] md:hidden"
          aria-label="Open navigation"
        >
          <Menu size={18} />
        </button>
        <span className="hidden h-6 items-center rounded-md border border-[rgba(72,225,193,0.16)] bg-[rgba(72,225,193,0.07)] px-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--soc-teal)] sm:inline-flex">
          <ShieldCheck size={12} className="mr-1.5" />
          <span className="soc-mono">{tenantLabel}</span>
        </span>
      </div>
      <div className="flex items-center gap-2 sm:gap-3">
        <button
          type="button"
          onClick={onOpenCommandPalette}
          aria-label="Open command palette"
          className="soc-focus hidden h-9 items-center rounded-lg border border-[var(--soc-line)] bg-white/[0.025] px-3 text-xs text-[var(--soc-muted)] transition hover:border-[rgba(72,225,193,0.35)] hover:bg-white/[0.06] sm:flex"
        >
          <Search size={15} className="mr-2 text-[var(--soc-faint)]" />
          <span className="mr-4 lg:mr-10">Search or jump...</span>
          <span className="inline-flex items-center gap-1 rounded border border-[var(--soc-line)] px-1.5 py-0.5 text-[10px] text-[var(--soc-faint)]">
            <Command size={10} />K
          </span>
        </button>
        <button
          type="button"
          onClick={() => navigate('/alerts')}
          className="soc-focus grid h-9 w-9 place-items-center rounded-lg border border-[var(--soc-line)] bg-white/[0.025] text-[var(--soc-muted)] transition hover:bg-white/[0.06] hover:text-[var(--soc-text)]"
          aria-label="Notifications"
        >
          <Bell size={17} />
        </button>
        <ModeToggle />
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="soc-focus hidden items-center gap-2 rounded-lg border border-[var(--soc-line)] bg-white/[0.025] py-1.5 pl-1.5 pr-2 text-left transition hover:bg-white/[0.06] sm:flex"
            >
              <span className="grid h-6 w-6 place-items-center rounded-md bg-[#203b52] text-[10px] font-semibold text-[#b7e5ff]">
                {user?.email?.slice(0, 2).toUpperCase() || 'AN'}
              </span>
              <span className="hidden max-w-28 truncate text-xs font-medium text-slate-300 lg:inline">
                {user?.email || 'Analyst'}
              </span>
              <ChevronDown size={14} className="text-[var(--soc-faint)]" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-52">
            <DropdownMenuItem>
              <User className="mr-2 h-4 w-4" />
              <span>{user?.role || 'Analyst'}</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={logout}>
              <LogOut className="mr-2 h-4 w-4" />
              <span>Log out</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
};

export default TopBar;
