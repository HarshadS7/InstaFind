import { useState } from "react";
import { getTransparency, setTransparency } from "../lib/theme";

/** Changes how see-through the window is, live while dragging. */
export function TransparencySlider() {
  const [percent, setPercent] = useState(getTransparency);
  const change = (next: number) => {
    setPercent(next);
    setTransparency(next);
  };
  return (
    <label className="slider">
      Transparency
      <input
        type="range"
        min={0}
        max={100}
        step={5}
        value={percent}
        onChange={(e) => change(e.target.valueAsNumber)}
      />
      <span className="value">{percent}%</span>
    </label>
  );
}
