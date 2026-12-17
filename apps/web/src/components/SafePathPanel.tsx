import React from "react";

export interface SafePathData {
  status?: string;
  reason?: string;
  summary?: string;
  total_time_min?: number;
  max_edge_risk?: number;
  paths?: Array<{
    coordinates: Array<[number, number]>;
    risk_score: number;
    avoided_segments: string[];
    unavoidable: boolean;
  }>;
  assumptions?: string[];
  data_age?: string;
  emergency_number?: string;
  framing?: string;
}

export interface SafePathPanelProps {
  title: string;
  data: SafePathData | null;
  origin: { lon: number; lat: number } | null;
  destination: { lon: number; lat: number } | null;
  onSetOrigin: (p: { lon: number; lat: number } | null) => void;
  onSetDestination: (p: { lon: number; lat: number } | null) => void;
}

export const SafePathPanel: React.FC<SafePathPanelProps> = ({
  title,
  data,
  origin,
  destination,
  onSetOrigin,
  onSetDestination,
}) => (
  <section className="panel" data-testid="safepath-panel">
    <h3>{title}</h3>
    <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
      <button
        type="button"
        data-testid="pick-origin"
        onClick={() => onSetOrigin(null)}
      >
        Pick origin
      </button>
      <button
        type="button"
        data-testid="pick-destination"
        onClick={() => onSetDestination(null)}
      >
        Pick destination
      </button>
    </div>
    {!data || data.status === "no_data" || !data.summary ? (
      <p>{data?.reason ?? "No data available"}</p>
    ) : (
      <>
        <p>{data.summary}</p>
        <p>
          ETA: {data.total_time_min ?? "—"} min · Max edge risk:{" "}
          {data.max_edge_risk !== undefined ? data.max_edge_risk.toFixed(2) : "—"}
        </p>
        {data.paths && data.paths.length > 0 && (
          <>
            <p>Routes: {data.paths.length}</p>
            {data.paths.map((p, i) => (
              <div key={i} style={{ marginLeft: 16, fontSize: 12 }}>
                Route {i + 1}: risk {p.risk_score.toFixed(2)}
              </div>
            ))}
          </>
        )}
        <div data-testid="risk-score">
          {data.paths?.[0]?.risk_score !== undefined
            ? `Risk score: ${data.paths[0].risk_score.toFixed(2)}`
            : "Risk score: —"}
        </div>
        {data.emergency_number && (
          <p className="pill">Emergency: {data.emergency_number}</p>
        )}
      </>
    )}
  </section>
);
