import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, RefreshCw, ShieldCheck } from "lucide-react";
import { api, ApiError } from "./api";
import type {
  AppConfig,
  DashboardSummary,
  Health,
  IncidentSummary,
  IngestResponse,
  MapData,
  ViewKey,
} from "./types";
import { loadOperator, saveOperator } from "./utils";
import { ToastProvider, useToast } from "./components/Toast";
import { Sidebar } from "./components/Sidebar";
import { Topbar } from "./components/Topbar";
import { NewAlertModal } from "./components/NewAlertModal";
import { IncidentDrawer } from "./components/IncidentDrawer";
import { Overview } from "./views/Overview";
import { IncidentsView, type QueuePreset } from "./views/Incidents";
import { MapPage } from "./views/MapPage";
import { SystemPage } from "./views/SystemPage";

const VIEW_KEYS: ViewKey[] = ["overview", "incidents", "map", "system"];

function parseView(): ViewKey {
  const raw = window.location.hash.replace(/^#\/?/, "").split(/[/?]/)[0];
  return (VIEW_KEYS as string[]).includes(raw) ? (raw as ViewKey) : "overview";
}

export default function App() {
  return (
    <ToastProvider>
      <Console />
    </ToastProvider>
  );
}

function Console() {
  const { notify } = useToast();
  const [view, setView] = useState<ViewKey>(parseView);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [operator, setOperator] = useState(loadOperator);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [activeIncidents, setActiveIncidents] = useState<IncidentSummary[]>([]);
  const [mapData, setMapData] = useState<MapData | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [online, setOnline] = useState(true);
  const [apiError, setApiError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [selectedRef, setSelectedRef] = useState<string | null>(null);
  const [alertOpen, setAlertOpen] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [queuePreset, setQueuePreset] = useState<QueuePreset | null>(null);
  const [dataVersion, setDataVersion] = useState(0);
  const [focusRef, setFocusRef] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const mounted = useRef(true);
  const requestSequence = useRef(0);

  const loadData = useCallback(async (silent = false) => {
    const sequence = ++requestSequence.current;
    if (!silent) setRefreshing(true);

    const [healthResult, configResult, summaryResult, incidentsResult, mapResult] = await Promise.allSettled([
      api.getHealth(),
      api.getConfig(),
      api.getSummary(),
      api.getIncidents({ status: "active", limit: 100 }),
      api.getMap(),
    ]);

    if (!mounted.current || sequence !== requestSequence.current) return;

    if (healthResult.status === "fulfilled") {
      setHealth(healthResult.value);
      setOnline(true);
      setApiError(null);
    } else {
      setOnline(false);
      setApiError(
        healthResult.reason instanceof ApiError
          ? healthResult.reason.message
          : "The SafeSignal API is unreachable. Check that the backend is running.",
      );
    }

    if (configResult.status === "fulfilled") setConfig(configResult.value);
    if (summaryResult.status === "fulfilled") setSummary(summaryResult.value);
    if (incidentsResult.status === "fulfilled") setActiveIncidents(incidentsResult.value.items);
    if (mapResult.status === "fulfilled") setMapData(mapResult.value);

    if (
      healthResult.status === "fulfilled" ||
      summaryResult.status === "fulfilled" ||
      incidentsResult.status === "fulfilled" ||
      mapResult.status === "fulfilled"
    ) {
      setLastUpdated(new Date());
    }

    setInitialLoading(false);
    setRefreshing(false);
  }, []);

  useEffect(() => {
    mounted.current = true;
    void loadData(false);

    const poll = window.setInterval(() => {
      if (document.visibilityState === "visible") void loadData(true);
    }, 30000);

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void loadData(true);
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      mounted.current = false;
      window.clearInterval(poll);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [loadData]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const onHashChange = () => setView(parseView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = useCallback((next: ViewKey) => {
    setView(next);
    setSidebarOpen(false);
    if (parseView() !== next) window.location.hash = `/${next}`;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleRefresh = useCallback(() => {
    setDataVersion((value) => value + 1);
    void loadData(false);
  }, [loadData]);

  const handleMutated = useCallback(() => {
    setDataVersion((value) => value + 1);
    void loadData(true);
  }, [loadData]);

  const handleOperatorChange = useCallback((next: string) => {
    setOperator(next);
    saveOperator(next);
  }, []);

  const openQueue = useCallback(
    (preset?: QueuePreset) => {
      setQueuePreset({ ...(preset ?? {}) });
      navigate("incidents");
    },
    [navigate],
  );

  const handleLocate = useCallback(
    (ref: string) => {
      setFocusRef(ref);
      setSelectedRef(null);
      navigate("map");
    },
    [navigate],
  );

  const handleCreated = useCallback(
    (result: IngestResponse) => {
      setAlertOpen(false);
      const incident = result.incident;
      const title = result.created
        ? `Incident ${incident.ref} created`
        : result.auto_linked
          ? `Report linked to ${incident.ref}`
          : `Incident ${incident.ref} recorded`;
      const message = `${incident.priority.effective_band} · ${incident.priority.score}/100 · ${incident.title}`;
      notify(result.created || result.auto_linked ? "success" : "info", title, message);
      if (result.warnings.length) {
        notify("warning", "Triage warnings", result.warnings.join(" "));
      }
      setSelectedRef(incident.ref);
      setDataVersion((value) => value + 1);
      void loadData(true);
    },
    [loadData, notify],
  );

  const handleSimulate = useCallback(async () => {
    setSimulating(true);
    try {
      const result = await api.simulate(operator);
      const count = result.created.length;
      const detail = count
        ? `${count} alert${count === 1 ? "" : "s"} triaged: ${result.created
            .map((item) => `${item.ref} ${item.band}`)
            .join(", ")}`
        : result.message;
      notify("success", "Simulated feed ingested", detail);
      setDataVersion((value) => value + 1);
      await loadData(true);
    } catch (caught) {
      notify(
        "error",
        "Simulation failed",
        caught instanceof ApiError ? caught.message : "The demo feed could not be generated.",
      );
    } finally {
      setSimulating(false);
    }
  }, [loadData, notify, operator]);

  const activeCount = summary?.active_count ?? activeIncidents.length;
  const pendingReviews = summary?.awaiting_review ?? 0;

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <Sidebar
        view={view}
        onNavigate={navigate}
        activeCount={activeCount}
        pendingReviews={pendingReviews}
        config={config}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="app-main">
        <Topbar
          view={view}
          config={config}
          online={online}
          operator={operator}
          onOperatorChange={handleOperatorChange}
          onOpenAlert={() => setAlertOpen(true)}
          onSimulate={() => void handleSimulate()}
          simulating={simulating}
          refreshing={refreshing}
          onRefresh={handleRefresh}
          onToggleSidebar={() => setSidebarOpen(true)}
          lastUpdated={lastUpdated}
        />

        {apiError ? (
          <div className="api-banner" role="status">
            <AlertTriangle size={16} aria-hidden="true" />
            <span>{apiError}</span>
            <button type="button" className="text-btn" onClick={handleRefresh} disabled={refreshing}>
              <RefreshCw size={13} className={refreshing ? "spin" : ""} aria-hidden="true" />
              Retry connection
            </button>
          </div>
        ) : null}

        <main className="content" id="main-content">
          {view === "overview" ? (
            <Overview
              summary={summary}
              incidents={activeIncidents}
              mapData={mapData}
              config={config}
              now={now}
              loading={initialLoading}
              onSelect={setSelectedRef}
              onOpenQueue={openQueue}
              onOpenMap={() => navigate("map")}
              onOpenSystem={() => navigate("system")}
              onNewAlert={() => setAlertOpen(true)}
            />
          ) : null}

          {view === "incidents" ? (
            <IncidentsView
              config={config}
              now={now}
              refreshToken={dataVersion}
              preset={queuePreset}
              onSelect={setSelectedRef}
              onNewAlert={() => setAlertOpen(true)}
            />
          ) : null}

          {view === "map" ? (
            <MapPage
              config={config}
              mapData={mapData}
              now={now}
              focusRef={focusRef}
              onFocus={setFocusRef}
              onSelect={setSelectedRef}
              onOpenQueue={() => openQueue()}
              onNewAlert={() => setAlertOpen(true)}
            />
          ) : null}

          {view === "system" ? (
            <SystemPage
              config={config}
              health={health}
              summary={summary}
              refreshing={refreshing}
              onRefresh={handleRefresh}
              onOpenQueue={() => openQueue()}
            />
          ) : null}
        </main>

        <footer className="app-footer">
          <span className="app-footer-guardrail">
            <ShieldCheck size={13} aria-hidden="true" />
            Advisory triage only. No autonomous dispatch or traffic control.
          </span>
          <span>
            {config?.app.name ?? "SafeSignal AI"} v{config?.app.version ?? "0.1.0"} · SQLite pilot ·{" "}
            {lastUpdated ? `synced ${lastUpdated.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}` : "connecting"}
          </span>
        </footer>
      </div>

      {alertOpen ? (
        <NewAlertModal
          operator={operator}
          onClose={() => setAlertOpen(false)}
          onCreated={handleCreated}
        />
      ) : null}

      {selectedRef ? (
        <IncidentDrawer
          key={selectedRef}
          incidentRef={selectedRef}
          operator={operator}
          config={config}
          onClose={() => setSelectedRef(null)}
          onMutated={handleMutated}
          onOpenRef={setSelectedRef}
          onLocate={handleLocate}
          notify={notify}
        />
      ) : null}
    </div>
  );
}
