'use client';

import { useEffect, useState } from 'react';

// The pre-paint script in app/layout.tsx sets data-theme / data-mode on <html>.
// These controls only mirror that state into aria-pressed and save changes.
const THEMES = [
  { id: 'green', label: 'Green pad', hue: 155 },
  { id: 'blue', label: 'Blue ledger', hue: 258 },
  { id: 'buff', label: 'Buff pad', hue: 85 },
  { id: 'plum', label: 'Plum register', hue: 335 },
] as const;
const MODES = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
] as const;

function useRootAttr(attr: 'theme' | 'mode', fallback: string) {
  const [value, setValue] = useState(fallback);
  useEffect(() => setValue(document.documentElement.dataset[attr] ?? fallback), [attr, fallback]);
  const set = (v: string) => {
    document.documentElement.dataset[attr] = v;
    try { localStorage.setItem(`lp-${attr}`, v); } catch { /* storage blocked: keep it for this visit only */ }
    setValue(v);
  };
  return [value, set] as const;
}

export function ThemeSwitch() {
  const [theme, setTheme] = useRootAttr('theme', 'green');
  return (
    <div className="theme-switch" role="group" aria-label="Colour theme">
      {THEMES.map((t) => (
        <button key={t.id} type="button" aria-pressed={theme === t.id} aria-label={t.label} title={t.label} onClick={() => setTheme(t.id)}>
          <span className="sw" style={{ '--h': t.hue } as React.CSSProperties} />
        </button>
      ))}
    </div>
  );
}

export function ModeSwitch() {
  const [mode, setMode] = useRootAttr('mode', 'light');
  return (
    <div className="mode-switch" role="group" aria-label="Light or dark">
      {MODES.map((m) => (
        <button key={m.id} type="button" aria-pressed={mode === m.id} onClick={() => setMode(m.id)}>
          {m.label}
        </button>
      ))}
    </div>
  );
}
