import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Bell,
  Calendar,
  Menu,
  ChevronDown,
  AlertTriangle,
  Sparkles,
  CheckCircle2,
} from 'lucide-react';
import { useApp } from '../context/AppContext';

interface TopbarProps {
  onOpenMobileMenu: () => void;
}

const DATE_OPTIONS = ['Last 7 Days', 'Last 30 Days', 'Q4 2026 (Demo)', 'Year to Date'];

const DEMO_NOTIFICATIONS = [
  {
    id: 'n1',
    title: 'Bottleneck Alert: Manager Approval',
    desc: '65% of sampled orders waited >12h in Management queue.',
    time: '4m ago',
    type: 'alert',
  },
  {
    id: 'n2',
    title: 'New AI Optimization Strategy',
    desc: 'Auto-approval rule could save 11.2h average cycle time.',
    time: '18m ago',
    type: 'ai',
  },
  {
    id: 'n3',
    title: 'Demo Dataset Loaded',
    desc: 'Order-to-Cash activity logs synced to local browser state.',
    time: '1h ago',
    type: 'info',
  },
];

export const Topbar: React.FC<TopbarProps> = ({ onOpenMobileMenu }) => {
  const { user, globalSearch, setGlobalSearch, dateRange, setDateRange, pushToast } = useApp();
  const [notifOpen, setNotifOpen] = useState(false);
  const [dateOpen, setDateOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement>(null);
  const dateRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setNotifOpen(false);
      if (dateRef.current && !dateRef.current.contains(e.target as Node)) setDateOpen(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (globalSearch.trim()) {
      navigate('/logs');
      pushToast({
        type: 'info',
        title: 'Filtered Logs',
        description: `Showing results matching "${globalSearch.trim()}"`,
      });
    }
  };

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-[#275599]/15 bg-[#E9E8F8]/90 backdrop-blur-md px-4 sm:px-6">
      <div className="flex items-center gap-3 flex-1 min-w-0">
        <button
          onClick={onOpenMobileMenu}
          className="rounded-xl border border-[#275599]/15 bg-white/70 p-2 text-[#121C2D] hover:bg-[#8DB9F0]/30 lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <form onSubmit={handleSearchSubmit} className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4A5973]" />
          <input
            type="text"
            value={globalSearch}
            onChange={(e) => setGlobalSearch(e.target.value)}
            placeholder="Search Case IDs, activities, departments..."
            className="w-full rounded-xl border border-[#275599]/15 bg-white/80 py-2 pl-10 pr-4 text-xs sm:text-sm text-[#121C2D] placeholder-[#64748B] focus:border-[#3974C6] focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]/50 transition-all"
          />
        </form>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Date Selector */}
        <div className="relative hidden sm:block" ref={dateRef}>
          <button
            onClick={() => setDateOpen((o) => !o)}
            className="flex items-center gap-2 rounded-xl border border-[#275599]/15 bg-white/80 px-3 py-2 text-xs font-medium text-[#121C2D] hover:border-[#3974C6]/40 transition-colors"
          >
            <Calendar className="h-3.5 w-3.5 text-[#275599]" />
            <span>{dateRange}</span>
            <ChevronDown className="h-3.5 w-3.5 text-[#4A5973]" />
          </button>

          {dateOpen && (
            <div className="absolute right-0 mt-2 w-44 rounded-xl glass-card p-1.5 shadow-soft-lg">
              {DATE_OPTIONS.map((opt) => (
                <button
                  key={opt}
                  onClick={() => {
                    setDateRange(opt);
                    setDateOpen(false);
                    pushToast({
                      type: 'info',
                      title: 'Date window updated',
                      description: `Viewing demo analytics for ${opt}.`,
                    });
                  }}
                  className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-xs transition-colors ${
                    dateRange === opt
                      ? 'bg-[#8DB9F0]/45 text-[#121C2D] font-semibold'
                      : 'text-[#4A5973] hover:bg-[#8DB9F0]/20 hover:text-[#121C2D]'
                  }`}
                >
                  <span>{opt}</span>
                  {dateRange === opt && <CheckCircle2 className="h-3.5 w-3.5 text-[#275599]" />}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Notifications */}
        <div className="relative" ref={notifRef}>
          <button
            onClick={() => setNotifOpen((o) => !o)}
            className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[#275599]/15 bg-white/80 text-[#121C2D] hover:border-[#3974C6]/40 transition-colors"
            aria-label="Notifications"
          >
            <Bell className="h-4 w-4" />
            <span className="absolute right-2 top-2 h-2 w-2 rounded-full bg-[#F5B69E] ring-1 ring-[#121C2D]/30" />
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 rounded-2xl glass-card p-3 shadow-soft-lg">
              <div className="flex items-center justify-between px-1 pb-2.5 border-b border-[#275599]/10">
                <span className="text-xs font-semibold text-[#121C2D]">Intelligence Alerts</span>
                <span className="demo-badge">Demo</span>
              </div>
              <div className="mt-2 space-y-2">
                {DEMO_NOTIFICATIONS.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => {
                      setNotifOpen(false);
                      navigate('/process-details');
                    }}
                    className="flex w-full items-start gap-2.5 rounded-xl p-2 text-left hover:bg-[#8DB9F0]/20 transition-colors"
                  >
                    <div className="mt-0.5 rounded-lg bg-[#F5B69E]/40 p-1.5 text-[#943F22]">
                      {n.type === 'alert' ? (
                        <AlertTriangle className="h-3.5 w-3.5" />
                      ) : (
                        <Sparkles className="h-3.5 w-3.5 text-[#275599]" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold text-[#121C2D] truncate">{n.title}</p>
                      <p className="mt-0.5 text-[11px] text-[#4A5973] line-clamp-2">{n.desc}</p>
                      <span className="mt-1 block text-[10px] text-[#64748B]">{n.time}</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* User Profile */}
        <div className="flex items-center gap-2.5 rounded-xl border border-[#275599]/15 bg-white/80 px-2.5 py-1.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#8DB9F0] text-xs font-bold text-[#121C2D]">
            {user?.name
              ? user.name
                  .split(' ')
                  .map((p) => p[0])
                  .join('')
                  .slice(0, 2)
                  .toUpperCase()
              : 'AM'}
          </div>
          <div className="hidden md:block leading-tight pr-1">
            <p className="text-xs font-semibold text-[#121C2D]">{user?.name ?? 'Alex Mercer'}</p>
            <p className="text-[10px] text-[#4A5973]">{user?.role ?? 'Demo Analyst'}</p>
          </div>
        </div>
      </div>
    </header>
  );
};
