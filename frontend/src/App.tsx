import React, { useCallback, useEffect, useState } from 'react';
import { DashboardLayout, type NavPage } from './layouts/DashboardLayout';
import { ExecutiveDashboard } from './pages/ExecutiveDashboard';
import { EarlyWarnings } from './pages/EarlyWarnings';
import { ComplaintsExplorer } from './pages/ComplaintsExplorer';
import { RootCauseIntelligence } from './pages/RootCauseIntelligence';
import { HotspotMap } from './pages/HotspotMap';
import { PreventiveActionPlanner } from './pages/PreventiveActionPlanner';
import { RecurrenceMonitoring } from './pages/RecurrenceMonitoring';
import { Reports } from './pages/Reports';
import { ToastContainer, type ToastMessage } from './components/Toast';
import { api } from './services/api';
import type { DashboardStats } from './types';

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

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </DashboardLayout>
  );
}

export default App;
