import React from "react";

export interface SourceHealthItem {
  sourceId: string;
  status: string;
}

export interface SourceHealthPanelProps {
  title: string;
  sources: SourceHealthItem[];
}

export const SourceHealthPanel: React.FC<SourceHealthPanelProps> = ({ title, sources }) => (
  <section className="panel" data-testid="source-health-panel">
    <h3>{title}</h3>
    {sources.length === 0 ? (
      <p>No data available</p>
    ) : (
      <ul>
        {sources.map((s) => (
          <li key={s.sourceId}>{s.sourceId}: {s.status}</li>
        ))}
      </ul>
    )}
  </section>
);
