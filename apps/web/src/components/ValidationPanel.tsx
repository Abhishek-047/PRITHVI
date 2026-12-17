import React from "react";

export interface ValidationMetrics {
  status?: string;
  reason?: string;
  iou?: number;
  f1?: number;
  csi?: number;
  bias?: number;
}

export interface ValidationPanelProps {
  title: string;
  data: ValidationMetrics | null;
}

export const ValidationPanel: React.FC<ValidationPanelProps> = ({ title, data }) => (
  <section className="panel" data-testid="validation-panel">
    <h3>{title}</h3>
    {!data || data.status === "no_data" || data.iou === undefined ? (
      <p>{data?.reason ?? "No data available"}</p>
    ) : (
      <dl>
        <dt>IoU</dt><dd>{data.iou.toFixed(2)}</dd>
        <dt>F1</dt><dd>{(data.f1 ?? 0).toFixed(2)}</dd>
        <dt>CSI</dt><dd>{(data.csi ?? 0).toFixed(2)}</dd>
        <dt>Bias</dt><dd>{(data.bias ?? 0).toFixed(2)}</dd>
      </dl>
    )}
  </section>
);
