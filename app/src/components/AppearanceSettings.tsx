import { useState } from "react";
import { isLive, setAppearance, setLive } from "../glass";
import { useAppearance } from "../hooks/useAppearance";
import { isSameAppearance, LIMITS, type Mode, PRESETS, type Sliders } from "../lib/appearance";

const SLIDERS: { key: keyof Sliders; label: string; unit: string }[] = [
  { key: "tint", label: "Tint", unit: "%" },
  { key: "frost", label: "Blur", unit: "%" },
  { key: "guard", label: "Text protection", unit: "%" },
  { key: "vividness", label: "Colour strength", unit: "%" },
  { key: "corners", label: "Rounded corners", unit: "px" },
  { key: "edge", label: "Edge width", unit: "px" },
  { key: "bend", label: "Edge bending", unit: "%" },
  { key: "rainbow", label: "Rainbow edge", unit: "%" },
  { key: "shine", label: "Shine", unit: "%" },
];

const MODES: { mode: Mode; label: string }[] = [
  { mode: "auto", label: "Automatic" },
  { mode: "light", label: "Light" },
  { mode: "dark", label: "Dark" },
];

const COLORS = ["#2f6fed", "#7c4dff", "#e0457b", "#f08a24", "#1f9d6b", "#16a3b8"];

/** Everything about the look of the window. Changes show at once, as the panel is glass too. */
export function AppearanceSettings() {
  const look = useAppearance();
  const [live, showLive] = useState(isLive);
  return (
    <div className="appearance">
      <div className="choices" role="group" aria-label="Ready-made looks">
        {Object.entries(PRESETS).map(([name, preset]) => (
          <button
            key={name}
            aria-pressed={isSameAppearance(look, preset)}
            onClick={() => setAppearance(preset)}
          >
            {name}
          </button>
        ))}
      </div>

      {SLIDERS.map(({ key, label, unit }) => (
        <label key={key} className="slider">
          <span>{label}</span>
          <input
            type="range"
            min={LIMITS[key][0]}
            max={LIMITS[key][1]}
            value={look[key]}
            onChange={(e) => setAppearance({ [key]: e.target.valueAsNumber })}
          />
          <output>
            {look[key]} {unit}
          </output>
        </label>
      ))}

      <div className="option">
        <span>Tint colour</span>
        <div className="choices" role="group" aria-label="Tint colour">
          <button aria-pressed={look.color === null} onClick={() => setAppearance({ color: null })}>
            Plain
          </button>
          {COLORS.map((color) => (
            <button
              key={color}
              className="swatch"
              style={{ background: color }}
              title={color}
              aria-label={`Tint ${color}`}
              aria-pressed={look.color === color}
              onClick={() => setAppearance({ color })}
            />
          ))}
          <input
            type="color"
            title="Your own colour"
            aria-label="Your own colour"
            value={look.color ?? "#808080"}
            onChange={(e) => setAppearance({ color: e.target.value })}
          />
        </div>
      </div>

      <div className="option">
        <span>Text and glass</span>
        <div className="choices" role="group" aria-label="Text and glass">
          {MODES.map(({ mode, label }) => (
            <button key={mode} aria-pressed={look.mode === mode} onClick={() => setAppearance({ mode })}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="hint">Automatic picks dark or light text to suit what is behind the window.</p>

      <label className="check">
        <input
          type="checkbox"
          checked={live}
          onChange={(e) => {
            setLive(e.target.checked);
            showLive(e.target.checked);
          }}
        />
        Live glass
      </label>
      <p className="hint">
        Follows what is behind the window as it moves. Windows then leaves InstaFind out of
        screenshots and screen sharing; turn this off to show it there.
      </p>
    </div>
  );
}
