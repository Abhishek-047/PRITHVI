import React from "react";

export interface LayerItem {
  id: string;
  name: string;
  sourceId: string;
  kind: string;
  visible: boolean;
}

export interface LayerManagerProps {
  title: string;
  layers: LayerItem[];
  onToggle: (id: string) => void;
}

export const LayerManager: React.FC<LayerManagerProps> = ({ title, layers, onToggle }) => (
  <section className="panel">
    <h3>{title}</h3>
    <ul>
      {layers.map((layer) => (
        <li key={layer.id}>
          <label>
            <input
              type="checkbox"
              checked={layer.visible}
              onChange={() => onToggle(layer.id)}
              data-testid={layer.id === "flood" ? "layer-toggle-flood" : undefined}
            />
            <span>{layer.name}</span>
          </label>
          <span className="badge">{layer.sourceId} · {layer.kind}</span>
        </li>
      ))}
    </ul>
  </section>
);
