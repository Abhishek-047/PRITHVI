import React, { useCallback, useEffect, useRef, useState } from "react";
import { Locale, STRINGS } from "./i18n/strings";
import { FogModeData, FogModePanel } from "./components/FogModePanel";
import { LayerItem, LayerManager } from "./components/LayerManager";
import { MapPanel } from "./components/MapPanel";
import { SafePathData, SafePathPanel } from "./components/SafePathPanel";
import { SourceHealthItem } from "./components/SourceHealthPanel";
import { TimeScrubber } from "./components/TimeScrubber";
import { ValidationMetrics, ValidationPanel } from "./components/ValidationPanel";

type InspectorTab = "impact" | "validation" | "safepath" | "fog" | "methods" | "briefing";

interface BenchmarkModel {
  name?: string;
  iou?: number;
  f1?: number;
  chips_evaluated?: number;
  india_iou?: number;
  india_chips_evaluated?: number;
  runtime_s?: number;
}

interface BenchmarkResponse {
  benchmarks?: {
    models?: BenchmarkModel[];
  };
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T | null> {
  try {
    const res = await fetch(url, init);
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export const App: React.FC = () => {
  const [locale, setLocale] = useState<Locale>("en");
  const [regionName, setRegionName] = useState<string>("No region selected");
  const [activeBbox, setActiveBbox] = useState<[number, number, number, number] | undefined>(undefined);
  const [drawMode, setDrawMode] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [hours, setHours] = useState<number>(0);
  const [activeTab, setActiveTab] = useState<InspectorTab>("impact");
  const [tourOpen, setTourOpen] = useState<boolean>(false);
  const [istTime, setIstTime] = useState<string>("");
  const [layers, setLayers] = useState<LayerItem[]>([]);
  const [impact, setImpact] = useState<Record<string, number> | null>(null);
  const [validation, setValidation] = useState<ValidationMetrics | null>(null);
  const [safepath, setSafepath] = useState<SafePathData | null>(null);
  const [fogMode, setFogMode] = useState<FogModeData | null>(null);
  const [sources, setSources] = useState<SourceHealthItem[]>([]);
  const [paletteOpen, setPaletteOpen] = useState<boolean>(false);
  const [selectedOrigin, setSelectedOrigin] = useState<{ lon: number; lat: number } | null>(null);
  const [selectedDestination, setSelectedDestination] = useState<{ lon: number; lat: number } | null>(null);

  const getBboxRef = useRef<() => [number, number, number, number] | null>(() => null);
  const mapRef = useRef<any>(null);
  const handleMapReady = useCallback((getBbox: () => [number, number, number, number]) => {
    getBboxRef.current = getBbox;
  }, []);

  useEffect(() => {
    const updateClock = () => {
      setIstTime(
        new Intl.DateTimeFormat("en-IN", {
          timeZone: "Asia/Kolkata",
          hour: "2-digit",
          minute: "2-digit",
          hour12: false,
        }).format(new Date()) + " IST"
      );
    };
    updateClock();
    const id = window.setInterval(updateClock, 30000);
    return () => window.clearInterval(id);
  }, []);

  // Command palette: ⌘/Ctrl+K
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
      if (e.key === "Escape") setPaletteOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    fetchJson<{ sources?: SourceHealthItem[] }>("/v1/sources/status").then((d) => {
      if (d?.sources) setSources(d.sources);
    });
    fetchJson<{ regions?: Array<{ id: string; name: string; bbox: [number, number, number, number]; flagship?: boolean }> }>("/v1/regions").then((r) => {
      const target = r?.regions?.find((x) => x.flagship) ?? r?.regions?.[0];
      if (!target) return;
      fetchJson<{ status?: string; layers?: Array<LayerItem & { stats?: { flooded_area_km2?: number; flooded_pixels?: number; people_exposed?: number; buildings_exposed?: number } }> }>(`/v1/regions/${target.id}/hazards`).then((h) => {
        if (h?.status === "ok" && h.layers && h.layers.length > 0) {
          setRegionName(target.name);
          setActiveBbox(target.bbox);
          setLayers(h.layers);
          const st = h.layers[0]?.stats;
          if (st && typeof st.flooded_area_km2 === "number") {
            setImpact({
              affected_area_km2: st.flooded_area_km2,
              flooded_pixels: st.flooded_pixels ?? 0,
              people_exposed: st.people_exposed ?? 0,
              buildings_exposed: st.buildings_exposed ?? 0,
            });
          }
          fetchJson<BenchmarkResponse>("/v1/models").then((m) => {
            const models = m?.benchmarks?.models ?? [];
            const prithvi = models.find((mod) => mod.name && mod.name.includes("Prithvi"));
            if (prithvi && typeof prithvi.iou === "number") {
              setValidation({
                iou: prithvi.iou,
                f1: prithvi.f1 ?? 0,
                chips_evaluated: prithvi.chips_evaluated ?? 0,
                india_iou: prithvi.india_iou ?? 0,
                india_chips_evaluated: prithvi.india_chips_evaluated ?? 0,
                runtime_s: prithvi.runtime_s ?? 0,
              } as ValidationMetrics);
            }
          });
        }
      });
    });
  }, []);

  const handleAnalyseArea = async () => {
    setBusy(true);
    try {
      const bbox = getBboxRef.current();
      if (!bbox) return;
      const region = await fetchJson<{ id: string; name?: string }>("/v1/regions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bbox, name: searchQuery || undefined }),
      });
      if (!region?.id) return;
      setRegionName(region.name ?? region.id);

      const [hazards, val] = await Promise.all([
        fetchJson<{ layers?: LayerItem[]; impact?: Record<string, number> }>(`/v1/regions/${region.id}/hazards`),
        fetchJson<ValidationMetrics>(`/v1/scenarios/${region.id}/validation`),
      ]);
      if (hazards?.layers) setLayers(hazards.layers);
      setImpact(hazards?.impact ?? null);
      setValidation(val);
    } finally {
      setBusy(false);
    }
  };

  const t = STRINGS[locale];
  const toggleLayer = (id: string) =>
    setLayers((prev) => prev.map((l) => (l.id === id ? { ...l, visible: !l.visible } : l)));
  const fmtIn = (n: number) => new Intl.NumberFormat("en-IN").format(n);

  // Tour steps
  const tourSteps = [
    { caption: t.tourStep1, action: "select_region" },
    { caption: t.tourStep2, action: "toggle_flood" },
    { caption: t.tourStep3, action: "safepath_route" },
  ];

  return (
    <div className="cmd-shell" data-testid="app-shell">
      <MapPanel
        data-testid="map-canvas"
        bbox={activeBbox}
        layers={layers}
        drawMode={drawMode}
        onBboxDrawn={(b) => {
          setActiveBbox(b);
          setDrawMode(false);
        }}
        onMapReady={handleMapReady}
      />

      <header className="topbar" data-testid="topbar">
        <div className="topbar-brand">
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" strokeWidth="2" />
            <path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          <span>{t.appTitle}</span>
          <span className="pill">{regionName}</span>
        </div>

        <div className="topbar-controls">
          <input
            type="search"
            placeholder="Search region..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Search region"
          />
          <button type="button" onClick={() => setDrawMode((d) => !d)}>
            {drawMode ? "Cancel Draw" : "Draw Area"}
          </button>
          <button type="button" className="primary" onClick={handleAnalyseArea} disabled={busy}>
            {busy ? "..." : t.analyseArea}
          </button>
          <span className="pill" data-testid="source-health-pill">
            {t.sourceHealth}: {sources.length}
          </span>
          <span className="pill">{istTime}</span>
          <button type="button" onClick={() => setTourOpen((o) => !o)}>{t.guidedTour}</button>
        </div>
      </header>

      <aside className="left-rail" data-testid="left-rail" aria-label={t.layers}>
        {layers.length === 0 ? (
          <section className="panel">
            <h3>{t.layers}</h3>
            <p>No data available</p>
          </section>
        ) : (
          <LayerManager title={t.layers} layers={layers} onToggle={toggleLayer} />
        )}
      </aside>

      <aside className="right-inspector" data-testid="inspector" aria-label="Inspector">
        <div className="inspector-tabs" role="tablist">
          {(["impact", "validation", "safepath", "fog", "methods", "briefing"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={activeTab === tab}
              data-testid={`tab-${tab}`}
              className={activeTab === tab ? "active" : ""}
              onClick={() => setActiveTab(tab)}
            >
              {tab === "fog" ? t.fogMode : t[tab]}
            </button>
          ))}
        </div>
        <div className="inspector-body" data-testid="inspector-body">
          {activeTab === "impact" && (
            <section className="panel" data-testid="impact-panel">
              <h3>{t.impact}</h3>
              {!impact ? (
                <p>No data available</p>
              ) : (
                <div className="stat-grid">
                  <div className="stat" data-testid="stat-tile" data-metric="people_exposed">
                    <span className="label">{t.peopleExposed}</span>
                    <span className="value">{fmtIn(impact.people_exposed ?? 0)}</span>
                    <span className="unit">people</span>
                  </div>
                  <div className="stat" data-testid="stat-tile" data-metric="buildings_exposed">
                    <span className="label">{t.buildingsExposed}</span>
                    <span className="value">{fmtIn(impact.buildings_exposed ?? 0)}</span>
                    <span className="unit">buildings</span>
                  </div>
                  <div className="stat" data-testid="stat-tile" data-metric="flooded_area_km2">
                    <span className="label">{t.floodedArea}</span>
                    <span className="value">{fmtIn(impact.affected_area_km2 ?? 0)}</span>
                    <span className="unit">km²</span>
                  </div>
                  <div className="stat" data-testid="stat-tile" data-metric="flooded_pixels">
                    <span className="label">{t.floodedPixels}</span>
                    <span className="value">{fmtIn(impact.flooded_pixels ?? 0)}</span>
                    <span className="unit">pixels</span>
                  </div>
                </div>
              )}
            </section>
          )}
          {activeTab === "validation" && <ValidationPanel title={t.validation} data={validation} />}
          {activeTab === "safepath" && (
            <>
              <SafePathPanel
                title={t.safepath}
                data={safepath}
                origin={selectedOrigin}
                destination={selectedDestination}
                onSetOrigin={setSelectedOrigin}
                onSetDestination={setSelectedDestination}
              />
              <p className="pill">Emergency: 112</p>
            </>
          )}
          {activeTab === "fog" && <FogModePanel title={t.fogMode} data={fogMode} />}
          {activeTab === "methods" && (
            <section className="panel">
              <h3>{t.methods}</h3>
              <p>SAR change detection + Copernicus DEM + Open-Meteo + OSM graph. Never claims a route is safe.</p>
            </section>
          )}
          {activeTab === "briefing" && (
            <section className="panel">
              <h3>{t.briefing}</h3>
              <p>{regionName === "No region selected" ? "No data available" : `Active region: ${regionName}`}</p>
            </section>
          )}
          {tourOpen && (
            <section className="panel" data-testid="guided-tour">
              <h3>{t.guidedTour}</h3>
              {tourSteps.map((step, i) => (
                <div key={i} data-testid="tour-step">
                  <p>{i + 1}. {step.caption}</p>
                </div>
              ))}
              <button type="button" data-testid="tour-start" onClick={() => setTourOpen(false)}>
                {t.tourNext}
              </button>
            </section>
          )}
        </div>
      </aside>

      {/* Command palette */}
      {paletteOpen && (
        <div className="panel" data-testid="cmdk">
          <input
            data-testid="cmdk-item"
            type="text"
            placeholder="Type a command..."
            autoFocus
          />
        </div>
      )}

      <TimeScrubber hours={hours} onChange={setHours} />
    </div>
  );
};

export default App;
