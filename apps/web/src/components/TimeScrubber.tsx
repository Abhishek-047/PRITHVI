import React from "react";

export interface TimeScrubberProps {
  hours: number;
  onChange: (hours: number) => void;
  preDate?: string;
  postDate?: string;
}

export const TimeScrubber: React.FC<TimeScrubberProps> = ({
  preDate = "Pre-event Median",
  postDate = "Post-event Acquisition",
}) => {
  return (
    <footer className="timeline-dock panel dock" aria-label="Observed acquisition timeline">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", height: "100%" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span className="badge observed">Observed Mode</span>
          <span style={{ color: "var(--text-2)" }}>
            Pre-event baseline: <strong style={{ color: "var(--text-1)" }}>{preDate}</strong>
          </span>
          <span style={{ color: "var(--text-3)" }}>→</span>
          <span style={{ color: "var(--text-2)" }}>
            Post-event SAR: <strong style={{ color: "var(--text-1)" }}>{postDate}</strong>
          </span>
        </div>
        <span style={{ color: "var(--text-3)", fontSize: 12 }}>
          Scenario horizons (+0h…+12h) hidden until terrain-driven frames are generated
        </span>
      </div>
    </footer>
  );
};
