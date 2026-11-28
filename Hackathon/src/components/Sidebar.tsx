import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Database,
  Sparkles,
  GitBranch,
  LogOut,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-react';
import { Logo } from './Logo';
import { useApp } from '../context/AppContext';

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/logs', label: 'Logs / Data Store', icon: Database },
  { to: '/features', label: 'Features', icon: Sparkles },
  { to: '/process-details', label: 'Process Details', icon: GitBranch },
];

export const Sidebar: React.FC<SidebarProps> = ({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}) => {
  const { logout } = useApp();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const sidebarContent = (isMobile = false) => (
    <div className="flex h-full flex-col justify-between bg-[#E9E8F8] border-r border-[#275599]/15 px-3 py-5 shadow-soft">
      <div>
        <div className="flex items-center justify-between px-2 mb-8">
          <Logo collapsed={!isMobile && collapsed} />
          {isMobile ? (
            <button
              onClick={onCloseMobile}
              className="rounded-lg p-1.5 text-[#4A5973] hover:bg-[#8DB9F0]/25 hover:text-[#121C2D] lg:hidden"
              aria-label="Close navigation menu"
            >
              <X className="h-5 w-5" />
            </button>
          ) : (
            <button
              onClick={onToggleCollapse}
              className="hidden lg:flex h-7 w-7 items-center justify-center rounded-lg border border-[#275599]/15 bg-white/70 text-[#275599] hover:text-[#121C2D] hover:bg-[#8DB9F0]/30 transition-colors"
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
          )}
        </div>

        <nav className="space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={isMobile ? onCloseMobile : undefined}
                className={({ isActive }) =>
                  `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all ${
                    isActive
                      ? 'bg-[#8DB9F0]/45 text-[#121C2D] font-semibold border border-[#3974C6]/30 shadow-sm'
                      : 'text-[#4A5973] hover:bg-[#8DB9F0]/20 hover:text-[#121C2D] border border-transparent'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon
                      className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                        isActive ? 'text-[#275599]' : 'text-[#4A5973] group-hover:text-[#121C2D]'
                      }`}
                    />
                    {(isMobile || !collapsed) && <span className="truncate">{item.label}</span>}
                    {isActive && (isMobile || !collapsed) && (
                      <span className="ml-auto h-2 w-2 rounded-full bg-[#F5B69E] ring-2 ring-[#121C2D]/15" />
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 pt-4 border-t border-[#275599]/10">
        {(isMobile || !collapsed) && (
          <div className="rounded-xl border border-[#275599]/15 bg-[#8DB9F0]/25 p-3">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-[#121C2D]">Local Demo Engine</span>
              <span className="h-2 w-2 rounded-full bg-emerald-600" />
            </div>
            <p className="mt-1 text-[11px] text-[#4A5973] leading-relaxed">
              Running on local browser state. Ready for FastAPI + MySQL sync.
            </p>
          </div>
        )}

        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-[#4A5973] hover:bg-[#F5B69E]/35 hover:text-[#943F22] border border-transparent hover:border-[#F5B69E]/60 transition-all"
        >
          <LogOut className="h-[18px] w-[18px] shrink-0" />
          {(isMobile || !collapsed) && <span>Logout</span>}
        </button>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden lg:block fixed inset-y-0 left-0 z-30 transition-all duration-300 ${
          collapsed ? 'w-[76px]' : 'w-64'
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="fixed inset-0 bg-[#121C2D]/40 backdrop-blur-sm"
            onClick={onCloseMobile}
          />
          <aside className="fixed inset-y-0 left-0 w-64 z-50">{sidebarContent(true)}</aside>
        </div>
      )}
    </>
  );
};
