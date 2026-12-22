import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { request, useApi } from "./api";
import { EmptyNetwork } from "./EmptyNetwork";
import { Header } from "./Header";
import { MapKey } from "./map/MapKey";
import { Ask } from "./panel/Ask";
import { Details } from "./panel/Details";
import { Log } from "./panel/Log";
import { Missions } from "./panel/Missions";
import { Panel, type Tab } from "./panel/Panel";
import type { Bridge, BridgeCollection, Memory, Mission, Network, Selection } from "./types";
import { ErrorBoundary } from "./ui/ErrorBoundary";

// The map library is most of the bundle, so the rest of the page does not wait for it.
const NetworkMap = lazy(() => import("./map/NetworkMap"));

const HEALTH_CHECK_MS = 15_000;

export function App() {
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision((current) => current + 1), []);
  const online = useHealth(refresh);

  const network = useApi<Network>("/api/network", revision);
  const missions = useApi<Mission[]>("/api/missions", revision);
  const memories = useApi<Memory[]>("/api/memory?limit=50", revision);
  const { data: collection } = useApi<BridgeCollection>("/api/bridges", revision);
  const bridges = useMemo(() => toBridges(collection), [collection]);

  const [selection, setSelection] = useState<Selection | null>(null);
  const [tab, setTab] = useState<Tab>("ask");
  const [panelOpen, setPanelOpen] = useState(true);
  const [hiddenBridges, setHiddenBridges] = useState<ReadonlySet<string>>(new Set());
  const [showSurvey, setShowSurvey] = useState(true);
  const [fitRequest, setFitRequest] = useState(0);

  const togglePanel = useCallback(() => setPanelOpen((open) => !open), []);
  useShortcut("KeyD", togglePanel);

  const select = useCallback((next: Selection) => {
    setSelection(next);
    setTab("details");
    setPanelOpen(true);
  }, []);

  const replaceNetwork = useCallback(() => {
    setSelection(null);
    refresh();
  }, [refresh]);

  const data = network.data;
  const shownBridges = useMemo(
    () => bridges.filter((bridge) => !hiddenBridges.has(bridge.status)),
    [bridges, hiddenBridges],
  );

  const problem = online ? network.error : "Lost contact with the graph database. Retrying every 15 seconds.";
  return (
    <div className="app">
      <Header
        network={data}
        missionCount={missions.data?.length}
        onSelect={select}
        onChanged={refresh}
        onReplaced={replaceNetwork}
      />
      {problem && (
        <p className="outage" role="alert">
          {problem}
          <button type="button" onClick={refresh}>
            Retry now
          </button>
        </p>
      )}
      {!data && !network.error && <p className="loading">Loading the network…</p>}
      {data?.is_empty && <EmptyNetwork onImported={replaceNetwork} />}
      {data && !data.is_empty && (
        <main className="workspace">
          <div className="map-area">
            <ErrorBoundary
              fallback={
                <p className="map-failure">The map could not be loaded. Reload the page to try again.</p>
              }
            >
              <Suspense fallback={<p className="loading">Loading the map…</p>}>
                <NetworkMap
                  network={data}
                  bridges={shownBridges}
                  selection={selection}
                  onSelect={select}
                  showSurvey={showSurvey}
                  panelOpen={panelOpen}
                  fitRequest={fitRequest}
                />
              </Suspense>
            </ErrorBoundary>
            <MapKey
              network={data}
              hiddenBridges={hiddenBridges}
              onToggleBridges={(status) => setHiddenBridges((current) => toggled(current, status))}
              showSurvey={showSurvey}
              onToggleSurvey={() => setShowSurvey((shown) => !shown)}
              onFit={() => setFitRequest((count) => count + 1)}
            />
          </div>
          <Panel
            tab={tab}
            onTab={setTab}
            open={panelOpen}
            onToggle={togglePanel}
            missionCount={missions.data?.length}
          >
            {{
              ask: <Ask onSelect={select} onChanged={refresh} />,
              missions: <Missions missions={missions.data} error={missions.error} onSelect={select} />,
              details: (
                <Details
                  selection={selection}
                  network={data}
                  bridges={bridges}
                  revision={revision}
                  onSelect={select}
                  onChanged={refresh}
                />
              ),
              log: <Log memories={memories.data} error={memories.error} onSelect={select} />,
            }}
          </Panel>
        </main>
      )}
    </div>
  );
}

function toBridges(collection: BridgeCollection | undefined): Bridge[] {
  return (collection?.features ?? []).map(({ properties, geometry }) => {
    const [lon, lat] = geometry.coordinates;
    return { ...properties, lon, lat };
  });
}

function toggled(set: ReadonlySet<string>, value: string): ReadonlySet<string> {
  const next = new Set(set);
  if (!next.delete(value)) next.add(value);
  return next;
}

/** Polls the server. Calls `onRecovered` when it answers again after a failure. */
function useHealth(onRecovered: () => void): boolean {
  const [online, setOnline] = useState(true);
  useEffect(() => {
    let wasOnline = true;
    const timer = setInterval(async () => {
      const isOnline = await request("/api/health").then(
        () => true,
        () => false,
      );
      setOnline(isOnline);
      if (isOnline && !wasOnline) onRecovered();
      wasOnline = isOnline;
    }, HEALTH_CHECK_MS);
    return () => clearInterval(timer);
  }, [onRecovered]);
  return online;
}

function useShortcut(code: string, action: () => void) {
  useEffect(() => {
    const listen = (event: KeyboardEvent) => {
      if (event.altKey && event.code === code) {
        event.preventDefault();
        action();
      }
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, [code, action]);
}
