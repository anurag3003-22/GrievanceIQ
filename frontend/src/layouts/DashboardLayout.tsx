import React, { useState } from 'react';
import {
  LayoutDashboard,
  FileText,
  BrainCircuit,
  MapPin,
  ClipboardCheck,
  Activity,
  FileBarChart2,
  Menu,
  X,
  ShieldCheck,
  Sparkles,
  AlertTriangle,
  Radar,
} from 'lucide-react';

export type NavPage =
  | 'dashboard'
  | 'warnings'
  | 'complaints'
  | 'root-cause'
  | 'map'
  | 'planner'
  | 'monitoring'
  | 'reports';

interface DashboardLayoutProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  aiStatus?: {
    ai_enabled: boolean;
    model: string;
    similarity_engine: string;
    message: string;
  };
  alertCount?: number;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'dashboard', label: 'Executive Dashboard', icon: LayoutDashboard },
  { id: 'warnings', label: 'Early Warning Center', icon: Radar },
  { id: 'complaints', label: 'Complaints Explorer', icon: FileText },
  { id: 'root-cause', label: 'Root-Cause Intelligence', icon: BrainCircuit },
  { id: 'map', label: 'Hotspot Map', icon: MapPin },
  { id: 'planner', label: 'Preventive Action Planner', icon: ClipboardCheck },
  { id: 'monitoring', label: 'Recurrence Monitoring', icon: Activity },
  { id: 'reports', label: 'Reports', icon: FileBarChart2 },
];

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({
  activePage,
  onNavigate,
  aiStatus,
  alertCount = 0,
  children,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  const currentLabel = NAV_ITEMS.find((n) => n.id === activePage)?.label || 'GrievanceIQ';

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-[60] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-slate-900 focus:shadow-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
      >
        Skip to main content
      </a>

      {/* Mobile overlay */}
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 bg-slate-900/50 z-30 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Dark Navy/Charcoal Sidebar */}
      <aside
        id="app-sidebar"
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800 transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center text-white shadow-sm">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="font-semibold text-sm tracking-tight text-white">GrievanceIQ</div>
              <div className="text-[11px] text-slate-400">Civic Root-Cause AI</div>
            </div>
          </div>
          <button
            type="button"
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav
          aria-label="Intelligence modules"
          className="flex-1 px-3 py-4 space-y-1 overflow-y-auto"
        >
          <div className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Intelligence Modules
          </div>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={isActive ? 'page' : undefined}
                onClick={() => {
                  onNavigate(item.id);
                  setMobileOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-teal-600/20 text-teal-300 border border-teal-500/30'
                    : 'text-slate-300 hover:bg-slate-800/80 hover:text-white border border-transparent'
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-teal-400' : 'text-slate-400'}`} />
                <span className="truncate flex-1 text-left">{item.label}</span>
                {item.id === 'warnings' && alertCount > 0 && (
                  <span
                    className="shrink-0 min-w-[20px] h-5 px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center"
                    title={`${alertCount} critical/high early warnings`}
                  >
                    {alertCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs text-slate-400 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-slate-500">AI Engine</span>
            {aiStatus?.ai_enabled ? (
              <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                <Sparkles className="w-3 h-3" /> Groq Live
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-amber-400 font-medium">
                <AlertTriangle className="w-3 h-3" /> Fallback Mode
              </span>
            )}
          </div>
          <div className="text-[11px] text-slate-500 truncate" title={aiStatus?.similarity_engine}>
            Matcher: {aiStatus?.similarity_engine || 'tfidf-ngram-cosine'}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              aria-expanded={mobileOpen}
              aria-controls="app-sidebar"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-lg font-semibold text-slate-900 tracking-tight">{currentLabel}</h1>
          </div>

          <div className="flex items-center gap-3">
            {aiStatus && !aiStatus.ai_enabled && (
              <div
                className="hidden md:flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-xs font-medium"
                title={aiStatus.message}
              >
                <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                Demo / Fallback AI (No GROQ_API_KEY)
              </div>
            )}
            {aiStatus?.ai_enabled && (
              <div className="hidden md:flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium">
                <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                Groq AI: {aiStatus.model}
              </div>
            )}
            <span className="text-xs text-slate-500 hidden sm:inline">Municipal Command</span>
          </div>
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto focus:outline-none"
        >
          {children}
        </main>
      </div>
    </div>
  );
};
