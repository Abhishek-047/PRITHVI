import React from "react";

export interface FogModeData {
  status?: string;
  reason?: string;
  mode?: "road" | "rail";
  verdict?: "go_now" | "leave_earlier" | "alternative" | "delay";
  rail_schedule_caveat?: string;
}

export interface FogModePanelProps {
  title: string;
  data: FogModeData | null;
}

export const FogModePanel: React.FC<FogModePanelProps> = ({ title, data }) => (
  <section className="panel" data-testid="fog-mode-panel">
    <h3>{title}</h3>
    {!data || data.status === "no_data" || !data.verdict ? (
      <p>{data?.reason ?? "No data available"}</p>
    ) : (
      <>
        <p>Mode: {data.mode ?? "road"} · Verdict: <strong>{data.verdict}</strong></p>
        {data.rail_schedule_caveat && <p className="caveat">{data.rail_schedule_caveat}</p>}
      </>
    )}
  </section>
);
