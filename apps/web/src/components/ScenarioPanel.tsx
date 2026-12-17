import React from "react";

export interface ScenarioPanelProps {
  title: string;
  rainMultiplier: number;
  windMultiplier: number;
  onRainChange: (val: number) => void;
  onWindChange: (val: number) => void;
}

export const ScenarioPanel: React.FC<ScenarioPanelProps> = ({
  title,
  rainMultiplier,
  windMultiplier,
  onRainChange,
  onWindChange,
}) => (
  <section className="panel">
    <h3>{title}</h3>
    <label>
      Rain ×{rainMultiplier.toFixed(1)}
      <input
        type="range"
        min={0.5}
        max={3.0}
        step={0.1}
        value={rainMultiplier}
        onChange={(e) => onRainChange(Number(e.target.value))}
      />
    </label>
    <label>
      Wind ×{windMultiplier.toFixed(1)}
      <input
        type="range"
        min={0.5}
        max={3.0}
        step={0.1}
        value={windMultiplier}
        onChange={(e) => onWindChange(Number(e.target.value))}
      />
    </label>
  </section>
);
