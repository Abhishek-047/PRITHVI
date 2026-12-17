import React from "react";

export interface AlertItem {
  id: string;
  headline: string;
  severity: string;
}

export interface AlertsPanelProps {
  title: string;
  alerts: AlertItem[];
}

export const AlertsPanel: React.FC<AlertsPanelProps> = ({ title, alerts }) => (
  <section className="panel" data-testid="alerts-panel">
    <h3>{title}</h3>
    {alerts.length === 0 ? (
      <p>No data available</p>
    ) : (
      <ul>
        {alerts.map((a) => (
          <li key={a.id}>[{a.severity}] {a.headline}</li>
        ))}
      </ul>
    )}
  </section>
);
