import type { CSSProperties } from "react";

const BARS = 30;

export function AudioVisualizer({ active }: { active: boolean }) {
  return (
    <div className={`visualizer ${active ? "active" : ""}`} aria-hidden="true">
      {Array.from({ length: BARS }, (_, i) => (
        <span key={i} style={{ "--i": i } as CSSProperties} />
      ))}
    </div>
  );
}
