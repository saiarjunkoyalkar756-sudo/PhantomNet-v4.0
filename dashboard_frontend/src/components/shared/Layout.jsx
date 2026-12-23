import React, { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import TopBar from './TopBar';
import CommandPalette from './CommandPalette';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';

const Layout = () => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const demoMode = useAuthStore((s) => s.demoMode);
  const accessToken = useAuthStore((s) => s.accessToken);
  const syncFromApi = usePlatformStore((s) => s.syncFromApi);
  const apiError = usePlatformStore((s) => s.error);
  const clearError = usePlatformStore((s) => s.clearError);

  useEffect(() => {
    if (!demoMode && accessToken) {
      syncFromApi();
    }
  }, [demoMode, accessToken, syncFromApi]);

  return (
    <div className="flex h-screen bg-[var(--soc-canvas)] text-[var(--soc-text)]">
      <Sidebar mobileOpen={mobileNavOpen} onCloseMobile={() => setMobileNavOpen(false)} />
      <div className="flex-1 flex flex-col overflow-hidden">
        <TopBar
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenCommandPalette={() => setCmdOpen(true)}
        />
        {apiError && !demoMode && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 border-b border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2 text-xs text-[var(--soc-sev-critical)] md:px-6"
          >
            <span>{apiError}</span>
            <button
              type="button"
              onClick={clearError}
              className="rounded px-2 py-0.5 font-medium underline hover:opacity-80"
            >
              Dismiss
            </button>
          </div>
        )}
        <main className="flex-1 overflow-x-hidden overflow-y-auto bg-[var(--soc-canvas)]">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={cmdOpen} onOpenChange={setCmdOpen} />
    </div>
  );
};

export default Layout;