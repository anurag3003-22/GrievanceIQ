import React, { useCallback, useEffect, useState } from 'react';
import { DashboardLayout, type NavPage } from './layouts/DashboardLayout';
import { ToastContainer, type ToastMessage } from './components/Toast';
import { api } from './services/api';
import type { DashboardStats } from './types';

// Pages are loaded on demand so the initial shell does not download the
// charting and mapping libraries. Each import is split into its own chunk.
const ExecutiveDashboard = React.lazy(() =>
  import('./pages/ExecutiveDashboard').then((m) => ({ default: m.ExecutiveDashboard }))
);
const EarlyWarnings = React.lazy(() =>
  import('./pages/EarlyWarnings').then((m) => ({ default: m.EarlyWarnings }))
);
const ComplaintsExplorer = React.lazy(() =>
  import('./pages/ComplaintsExplorer').then((m) => ({ default: m.ComplaintsExplorer }))
);
const RootCauseIntelligence = React.lazy(() =>
  import('./pages/RootCauseIntelligence').then((m) => ({ default: m.RootCauseIntelligence }))
);
const HotspotMap = React.lazy(() =>
  import('./pages/HotspotMap').then((m) => ({ default: m.HotspotMap }))
);
const PreventiveActionPlanner = React.lazy(() =>
  import('./pages/PreventiveActionPlanner').then((m) => ({ default: m.PreventiveActionPlanner }))
);
const RecurrenceMonitoring = React.lazy(() =>
  import('./pages/RecurrenceMonitoring').then((m) => ({ default: m.RecurrenceMonitoring }))
);
const Reports = React.lazy(() =>
  import('./pages/Reports').then((m) => ({ default: m.Reports }))
);

function PageLoader() {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">Loading module…</span>
      <div className="h-8 w-56 rounded-lg bg-slate-200 animate-pulse" />
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-24 rounded-xl bg-slate-100 animate-pulse" />
        ))}
      </div>
      <div className="h-72 rounded-xl bg-slate-100 animate-pulse" />
    </div>
  );
}

export function App() {
  const [activePage, setActivePage] = useState<NavPage>('dashboard');
  const [selectedClusterId, setSelectedClusterId] = useState<string | null>(null);
  const [plannerClusterId, setPlannerClusterId] = useState<string | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loadingStats, setLoadingStats] = useState(true);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const pushToast = useCallback((type: 'success' | 'error' | 'info', text: string) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, type, text }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const loadStats = useCallback(async () => {
    setLoadingStats(true);
    try {
      const data = await api.getDashboardStats();
      setStats(data);
    } catch (err) {
      pushToast(
        'error',
        err instanceof Error
          ? `Backend connection issue: ${err.message}`
          : 'Unable to reach GrievanceIQ API'
      );
    } finally {
      setLoadingStats(false);
    }
  }, [pushToast]);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  const handleOpenCluster = (clusterId: string) => {
    setSelectedClusterId(clusterId);
    setActivePage('root-cause');
  };

  const handleOpenReport = (clusterId: string) => {
    setSelectedClusterId(clusterId);
    setActivePage('reports');
  };

  return (
    <DashboardLayout
      activePage={activePage}
      onNavigate={setActivePage}
      aiStatus={stats?.ai_status}
      alertCount={
        stats
          ? stats.early_warning_summary.critical + stats.early_warning_summary.high
          : 0
      }
    >
      <React.Suspense fallback={<PageLoader />}>
        {activePage === 'dashboard' && (
          <ExecutiveDashboard
            stats={stats}
            loading={loadingStats}
            onOpenCluster={handleOpenCluster}
            onNavigateComplaints={() => setActivePage('complaints')}
            onNavigateWarnings={() => setActivePage('warnings')}
            onNavigatePlanner={() => {
              setPlannerClusterId(null);
              setActivePage('planner');
            }}
          />
        )}

        {activePage === 'warnings' && (
          <EarlyWarnings
            onOpenCluster={handleOpenCluster}
            onOpenPlanner={(clusterId) => {
              setPlannerClusterId(clusterId ?? null);
              setActivePage('planner');
            }}
            onOpenMonitoring={() => setActivePage('monitoring')}
            onToast={pushToast}
          />
        )}

        {activePage === 'complaints' && (
          <ComplaintsExplorer
            onToast={pushToast}
            onOpenCluster={handleOpenCluster}
            onDataChanged={loadStats}
          />
        )}

        {activePage === 'root-cause' && (
          <RootCauseIntelligence
            selectedClusterId={selectedClusterId}
            onSelectCluster={setSelectedClusterId}
            onToast={pushToast}
            onDataChanged={loadStats}
            onOpenReport={handleOpenReport}
          />
        )}

        {activePage === 'map' && (
          <HotspotMap onOpenCluster={handleOpenCluster} onToast={pushToast} />
        )}

        {activePage === 'planner' && (
          <PreventiveActionPlanner
            onToast={pushToast}
            onDataChanged={loadStats}
            onOpenCluster={handleOpenCluster}
            presetClusterId={plannerClusterId}
          />
        )}

        {activePage === 'monitoring' && (
          <RecurrenceMonitoring onToast={pushToast} onOpenCluster={handleOpenCluster} />
        )}

        {activePage === 'reports' && (
          <Reports
            selectedClusterId={selectedClusterId}
            onSelectCluster={setSelectedClusterId}
            onToast={pushToast}
          />
        )}
      </React.Suspense>

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </DashboardLayout>
  );
}

export default App;
