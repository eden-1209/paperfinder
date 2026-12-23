"""Self-contained Liquid Glass HTML/CSS/SVG/JS views for the Football Injuries dashboard.

Reuses the Paperfinder Optical Sieve / Calibration Plate design system:
- OKLCH mineral-spruce palette with Light / Dark / Auto theme switcher.
- Frosted translucent glass panels (`plate-frame`) with specular rim & grain.
- Drifting caustic backdrop orbs and inline SVG liquid-lens refraction filter.
- Iowan Old Style display serif, Avenir Next body, tabular ui-monospace readouts.
- Zero external requests (no CDN, fonts, CSS, JS, or images).
- Strict escaping: html.escape for SSR, DOM createElement/textContent for all dynamic rows.
"""
from __future__ import annotations

import html
import json
import urllib.parse
from typing import Any

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#095A4C"/>'
    '<rect x="6" y="7" width="20" height="18" rx="2" fill="none" stroke="#EAEEEB" stroke-width="1.9"/>'
    '<line x1="16" y1="7" x2="16" y2="25" stroke="#EAEEEB" stroke-width="1.6"/>'
    '<circle cx="16" cy="16" r="3.6" fill="none" stroke="#EAEEEB" stroke-width="1.6"/>'
    '</svg>'
)
_FAVICON_DATA_URI = "data:image/svg+xml," + urllib.parse.quote(_FAVICON_SVG, safe="")

_GRAIN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160">'
    '<filter id="n"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch"/></filter>'
    '<rect width="160" height="160" filter="url(#n)" opacity="0.032"/>'
    '</svg>'
)
_GRAIN_DATA_URI = "data:image/svg+xml," + urllib.parse.quote(_GRAIN_SVG, safe="")

_BRAND_MARK = (
    '<svg class="brand-mark" width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">'
    '<rect width="32" height="32" rx="5" fill="currentColor"/>'
    '<rect x="5.5" y="7.5" width="21" height="17" rx="2" fill="none" stroke="var(--ground)" stroke-width="2"/>'
    '<line x1="16" y1="7.5" x2="16" y2="24.5" stroke="var(--ground)" stroke-width="1.8"/>'
    '<circle cx="16" cy="16" r="3.6" fill="none" stroke="var(--ground)" stroke-width="1.8"/>'
    '</svg>'
)

_REASON_LABELS = {
    "non_injury_absence": "Non-injury absence",
    "duplicate_cross_club_entry": "Cross-club repeat",
    "duplicate_injury_interval": "Repeat interval",
    "ambiguous_without_active_play_cause": "Ambiguous (no active play)",
    "unrelated_clinical_disease": "Clinical disease",
    "unrelated_sport_or_nfl": "NFL / other sport",
    "outside_big_five_european_leagues": "Outside Big Five",
    "missing_injury_label": "Missing label",
}

_CSS = f"""
:root {{
  color-scheme: light dark;
  --ground: #DFE8E5;
  --surface: #F6F8F6;
  --surface-alt: #DCE3DE;
  --ink: #0E1715;
  --muted: #202F2A;
  --placeholder: #31443E;
  --line: oklch(0.35 0.04 172 / 0.14);
  --line-strong: oklch(0.35 0.05 172 / 0.30);
  --accent: #095A4C;
  --accent-deep: #053A30;
  --accent-fg: #F6F8F6;
  --accent-soft: oklch(0.55 0.09 172 / 0.16);
  --warn: #8F4600;
  --warn-fg: #FFFFFF;
  --warn-soft: oklch(0.65 0.14 55 / 0.16);
  --err: #921818;
  --err-soft: #FCE8E8;
  --impact: #523687;
  --recency: #8A5200;
  --glow-a: oklch(0.68 0.12 172 / 0.36);
  --glow-b: oklch(0.78 0.09 195 / 0.30);
  --glow-c: oklch(0.76 0.09 285 / 0.22);
  --glow-d: oklch(0.84 0.09 78 / 0.20);
  --glass-bg: oklch(0.985 0.008 168 / 0.56);
  --glass-bg-strong: oklch(0.99 0.006 168 / 0.70);
  --glass-hover: oklch(0.99 0.006 168 / 0.78);
  --glass-ctrl: oklch(1 0 0 / 0.50);
  --glass-border: oklch(1 0 0 / 0.74);
  --glass-rim-hi: oklch(1 0 0 / 0.92);
  --glass-rim-lo: oklch(0.30 0.05 172 / 0.10);
  --glass-shadow: 0 12px 32px oklch(0.20 0.04 175 / 0.09), 0 2px 6px oklch(0.20 0.04 175 / 0.05);
  --glass-sheen: oklch(1 0 0 / 0.24);
  --f-display: "Iowan Old Style", "New York", "Baskerville", Georgia, serif;
  --f-sans: "Avenir Next", "Helvetica Neue", "Segoe UI", system-ui, sans-serif;
  --f-mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  --r: 14px;
  --r-sm: 8px;
  --ease: cubic-bezier(0.16, 1, 0.3, 1);
  --gutter: clamp(16px, 2.8vw, 38px);
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --ground: #070D0C;
    --surface: #121B19;
    --surface-alt: #1B2825;
    --ink: #ECF2ED;
    --muted: #D4E4DD;
    --placeholder: #C0D6CD;
    --line: oklch(1 0 0 / 0.10);
    --line-strong: oklch(1 0 0 / 0.24);
    --accent: #52DAC0;
    --accent-deep: #80EBCE;
    --accent-fg: #061411;
    --accent-soft: oklch(0.76 0.12 172 / 0.18);
    --warn: #F0AE4A;
    --warn-fg: #120E06;
    --warn-soft: oklch(0.78 0.14 70 / 0.18);
    --err: #FF8C8C;
    --err-soft: #381719;
    --impact: #BBA3E8;
    --recency: #F0BA58;
    --glow-a: oklch(0.46 0.14 172 / 0.38);
    --glow-b: oklch(0.38 0.11 215 / 0.34);
    --glow-c: oklch(0.40 0.11 290 / 0.24);
    --glow-d: oklch(0.46 0.11 65 / 0.18);
    --glass-bg: oklch(0.19 0.022 172 / 0.50);
    --glass-bg-strong: oklch(0.21 0.024 172 / 0.64);
    --glass-hover: oklch(0.24 0.025 172 / 0.68);
    --glass-ctrl: oklch(1 0 0 / 0.08);
    --glass-border: oklch(1 0 0 / 0.18);
    --glass-rim-hi: oklch(1 0 0 / 0.30);
    --glass-rim-lo: oklch(0 0 0 / 0.36);
    --glass-shadow: 0 14px 38px oklch(0 0 0 / 0.44), 0 2px 8px oklch(0 0 0 / 0.26);
    --glass-sheen: oklch(1 0 0 / 0.08);
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --ground: #070D0C;
  --surface: #121B19;
  --surface-alt: #1B2825;
  --ink: #ECF2ED;
  --muted: #D4E4DD;
  --placeholder: #C0D6CD;
  --line: oklch(1 0 0 / 0.10);
  --line-strong: oklch(1 0 0 / 0.24);
  --accent: #52DAC0;
  --accent-deep: #80EBCE;
  --accent-fg: #061411;
  --accent-soft: oklch(0.76 0.12 172 / 0.18);
  --warn: #F0AE4A;
  --warn-fg: #120E06;
  --warn-soft: oklch(0.78 0.14 70 / 0.18);
  --err: #FF8C8C;
  --err-soft: #381719;
  --impact: #BBA3E8;
  --recency: #F0BA58;
  --glow-a: oklch(0.46 0.14 172 / 0.38);
  --glow-b: oklch(0.38 0.11 215 / 0.34);
  --glow-c: oklch(0.40 0.11 290 / 0.24);
  --glow-d: oklch(0.46 0.11 65 / 0.18);
  --glass-bg: oklch(0.19 0.022 172 / 0.50);
  --glass-bg-strong: oklch(0.21 0.024 172 / 0.64);
  --glass-hover: oklch(0.24 0.025 172 / 0.68);
  --glass-ctrl: oklch(1 0 0 / 0.08);
  --glass-border: oklch(1 0 0 / 0.18);
  --glass-rim-hi: oklch(1 0 0 / 0.30);
  --glass-rim-lo: oklch(0 0 0 / 0.36);
  --glass-shadow: 0 14px 38px oklch(0 0 0 / 0.44), 0 2px 8px oklch(0 0 0 / 0.26);
  --glass-sheen: oklch(1 0 0 / 0.08);
}}
:root[data-theme="light"] {{ color-scheme: light; }}

*, *::before, *::after {{ box-sizing: border-box; }}
html {{ background: var(--ground); color: var(--ink); scroll-behavior: smooth; }}
body {{
  margin: 0;
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  font-family: var(--f-sans);
  font-size: 14.5px;
  line-height: 1.5;
  background-color: var(--ground);
  background-image:
    radial-gradient(at 88% 12%, var(--glow-a), transparent 46%),
    radial-gradient(at 10% 82%, var(--glow-b), transparent 48%),
    radial-gradient(at 52% 28%, var(--glow-c), transparent 44%),
    radial-gradient(at 72% 88%, var(--glow-d), transparent 42%);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
  overflow-x: clip;
}}
.glass-backdrop {{ position: fixed; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; }}
.orb {{ position: absolute; border-radius: 999px; will-change: transform; }}
.orb-1 {{
  width: 58vw; height: 58vw; max-width: 760px; max-height: 760px;
  top: -16vw; right: -8vw;
  background: radial-gradient(circle, var(--glow-a), transparent 68%);
  animation: orb-drift-a 26s ease-in-out infinite;
}}
.orb-2 {{
  width: 52vw; height: 52vw; max-width: 680px; max-height: 680px;
  bottom: -14vw; left: -10vw;
  background: radial-gradient(circle, var(--glow-b), transparent 68%);
  animation: orb-drift-b 32s ease-in-out infinite;
}}
.orb-3 {{
  width: 44vw; height: 44vw; max-width: 560px; max-height: 560px;
  top: 28%; left: 30%;
  background: radial-gradient(circle, var(--glow-c), transparent 66%);
  animation: orb-drift-c 38s ease-in-out infinite;
}}
@keyframes orb-drift-a {{ 0%, 100% {{ transform: translate3d(0,0,0) scale(1); }} 50% {{ transform: translate3d(-5vw,4vh,0) scale(1.08); }} }}
@keyframes orb-drift-b {{ 0%, 100% {{ transform: translate3d(0,0,0) scale(1); }} 50% {{ transform: translate3d(6vw,-5vh,0) scale(1.06); }} }}
@keyframes orb-drift-c {{ 0%, 100% {{ transform: translate3d(0,0,0) scale(1); }} 50% {{ transform: translate3d(-4vw,-3vh,0) scale(1.12); }} }}
::selection {{ background: var(--accent); color: var(--accent-fg); }}
::placeholder {{ color: var(--placeholder); opacity: 1; }}
.hidden {{ display: none !important; }}
.mono {{ font-family: var(--f-mono); font-variant-numeric: tabular-nums; }}

.skip-link {{
  position: fixed; top: -120px; left: 16px; z-index: 100; padding: 9px 13px;
  background: var(--ink); color: var(--ground); font-size: 13px; font-weight: 600;
  text-decoration: none; border-radius: var(--r-sm); transition: top 0.16s var(--ease);
}}
.skip-link:focus-visible {{ top: 54px; outline: 2px solid var(--accent); outline-offset: 2px; }}

.shell {{ width: 100%; max-width: 1280px; margin: 0 auto; padding-inline: var(--gutter); }}

.plate-frame {{
  position: relative;
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(18px) saturate(165%);
  backdrop-filter: blur(18px) saturate(165%);
  border: 1px solid var(--glass-border);
  border-radius: var(--r);
  box-shadow: var(--glass-shadow), inset 0 1px 0 var(--glass-rim-hi), inset 0 -1px 0 var(--glass-rim-lo);
  transition: transform 0.3s var(--ease), box-shadow 0.3s var(--ease);
}}
.plate-frame::before {{
  content: ""; position: absolute; inset: -1px; padding: 1px; border-radius: inherit;
  background: linear-gradient(145deg, var(--glass-rim-hi), transparent 40%, transparent 62%, var(--glass-rim-hi));
  -webkit-mask: linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0);
  -webkit-mask-composite: xor; mask-composite: exclude;
  pointer-events: none; z-index: 2;
}}
.plate-frame::after {{
  content: ""; position: absolute; inset: 0; border-radius: inherit;
  background-image: url("{_GRAIN_DATA_URI}"); opacity: 0.72; pointer-events: none; z-index: 0;
}}
.plate-frame > * {{ position: relative; z-index: 1; }}

/* Sticky frosted topbar */
.topbar {{
  position: sticky; top: 0; z-index: 40;
  border-bottom: 1px solid var(--glass-border);
  background: var(--glass-bg-strong);
  -webkit-backdrop-filter: blur(16px) saturate(165%);
  backdrop-filter: blur(16px) saturate(165%);
  box-shadow: inset 0 -1px 0 var(--glass-rim-lo), 0 4px 18px oklch(0.2 0.04 175 / 0.06);
}}
.topbar-inner {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 48px; flex-wrap: wrap; padding-block: 6px; }}
.brand {{ display: inline-flex; align-items: center; gap: 9px; color: var(--ink); font-weight: 700; font-size: 15px; letter-spacing: -0.015em; text-decoration: none; }}
.brand-mark {{ display: block; flex-shrink: 0; }}
.top-right {{ display: inline-flex; align-items: center; gap: 7px; flex-wrap: wrap; }}
.loopback-note {{ font-family: var(--f-mono); font-size: 11.5px; color: var(--muted); margin-right: 4px; }}
.status-dot {{ display: inline-block; width: 7px; height: 7px; border-radius: 1px; background: var(--warn); flex-shrink: 0; }}

/* Buttons */
.btn {{
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 34px; padding: 0 12px; border-radius: var(--r-sm);
  border: 1px solid var(--line-strong); background: var(--glass-ctrl);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
  color: var(--ink); font-family: var(--f-sans); font-size: 12.5px; font-weight: 600;
  text-decoration: none; cursor: pointer; white-space: nowrap;
  transition: transform 0.18s var(--ease), background-color 0.16s var(--ease), color 0.16s var(--ease), border-color 0.16s var(--ease);
}}
@media (hover: hover) {{
  .btn:hover:not(:disabled) {{ transform: translateY(-1px); background: var(--ink); color: var(--ground); border-color: var(--ink); }}
}}
.btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.btn:active:not(:disabled) {{ transform: translateY(0) scale(0.98); }}
.btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
.btn-primary {{ background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }}
@media (hover: hover) {{
  .btn-primary:hover:not(:disabled) {{ background: var(--accent-deep); color: var(--accent-fg); border-color: var(--accent-deep); }}
}}
.btn-stop:hover:not(:disabled), .btn-stop:focus-visible {{ background: var(--warn); color: var(--warn-fg); border-color: var(--warn); }}
.btn-stop:hover:not(:disabled) .status-dot, .btn-stop:focus-visible .status-dot {{ background: var(--warn-fg); }}
.btn-theme {{ font-family: var(--f-mono); font-size: 11.5px; }}
.theme-glyph {{ width: 13px; height: 13px; flex-shrink: 0; }}

main {{ flex: 1; padding-block: 14px 28px; display: grid; gap: 14px; }}

/* Hero split */
.hero-grid {{ display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 14px 24px; align-items: center; }}
.hero-copy {{ grid-column: 1 / 8; }}
.hero-copy h1 {{
  margin: 0 0 8px;
  font-family: var(--f-display);
  font-size: clamp(1.9rem, 1.1rem + 2.5vw, 2.85rem);
  font-weight: 500;
  line-height: 1.01;
  letter-spacing: -0.03em;
  text-wrap: balance;
}}
.hero-lead {{ margin: 0; max-width: 58ch; color: var(--muted); font-size: 0.96rem; line-height: 1.48; }}
.hero-plate {{
  grid-column: 8 / 13; padding: 12px 15px 11px; overflow: hidden;
  background: var(--glass-bg-strong);
}}
.hero-plate-lens {{
  position: absolute !important; inset: -12px; z-index: 0 !important; pointer-events: none;
  background: radial-gradient(ellipse at 18% 12%, var(--glow-a), transparent 58%), radial-gradient(ellipse at 86% 88%, var(--glow-c), transparent 56%);
  filter: url(#liquid-lens); opacity: 0.72;
}}
.hero-plate-sheen {{
  position: absolute !important; inset: 0; z-index: 0 !important; pointer-events: none;
  background: linear-gradient(115deg, transparent 28%, var(--glass-sheen) 48%, transparent 64%);
  transform: translateX(-110%) skewX(-14deg);
  animation: glass-sheen 16s ease-in-out infinite;
}}
@keyframes glass-sheen {{ 0%, 72%, 100% {{ transform: translateX(-115%) skewX(-14deg); }} 36% {{ transform: translateX(115%) skewX(-14deg); }} }}
.plate-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 8px; }}
.plate-title {{ font-size: 11px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; }}
.plate-mode {{ font-family: var(--f-mono); font-size: 11px; color: var(--accent); }}
.funnel-bars {{ display: grid; gap: 5px; }}
.funnel-row {{ display: grid; grid-template-columns: 172px 1fr 56px; gap: 8px; align-items: center; font-size: 11.5px; }}
.funnel-row span {{ color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.funnel-row strong {{ font-family: var(--f-mono); text-align: right; font-variant-numeric: tabular-nums; font-size: 11.5px; }}
.funnel-track {{ height: 7px; background: var(--surface-alt); border-radius: 3px; overflow: hidden; }}
.funnel-fill {{ height: 100%; background: var(--accent); border-radius: 3px; transition: width 0.45s var(--ease); }}
.funnel-fill-drop {{ background: var(--warn); }}
.funnel-fill-base {{ background: var(--ink); opacity: 0.55; }}
.plate-metrics {{
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px;
  margin-top: 9px; padding-top: 8px; border-top: 1px solid var(--line);
}}
.pm {{ display: flex; flex-direction: column; gap: 1px; }}
.pm span {{ font-size: 10.5px; color: var(--muted); }}
.pm strong {{ font-family: var(--f-mono); font-size: 12.5px; font-variant-numeric: tabular-nums; color: var(--ink); }}

/* Filter instrument */
.instrument {{ padding: 13px 16px; display: grid; gap: 11px; }}
.search-row {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
.search-input {{
  flex: 1 1 260px; min-height: 38px; padding: 0 12px;
  border: 1px solid var(--line-strong); border-radius: var(--r-sm);
  background: var(--glass-ctrl); color: var(--ink);
  font-family: var(--f-sans); font-size: 14px;
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
}}
.search-input:focus-visible, .ctrl-select:focus-visible, .ctrl-num:focus-visible {{
  outline: 2px solid var(--accent); outline-offset: 1px; border-color: var(--accent);
}}
.pill-groups {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 10px 18px; }}
.group-label {{ display: block; font-size: 11px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: var(--muted); margin-bottom: 5px; }}
.chip-row {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.toggle-pill {{
  display: inline-flex; align-items: center; gap: 5px; min-height: 30px; padding: 0 10px;
  border-radius: 999px; border: 1px solid var(--line-strong);
  background: var(--glass-ctrl); color: var(--ink);
  font-family: var(--f-sans); font-size: 12px; font-weight: 600; cursor: pointer;
  transition: background-color 0.16s var(--ease), color 0.16s var(--ease), border-color 0.16s var(--ease), transform 0.16s var(--ease);
}}
.toggle-pill[aria-pressed="true"] {{ background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }}
@media (hover: hover) {{
  .toggle-pill:hover {{ transform: translateY(-1px); border-color: var(--accent); }}
}}
.toggle-pill:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}

.controls-grid {{ display: grid; grid-template-columns: 1fr 1.1fr 1.1fr 0.72fr 0.65fr 1.35fr; gap: 9px; align-items: end; }}
.ctrl-field {{ display: flex; flex-direction: column; gap: 4px; min-width: 0; }}
.ctrl-field label {{ font-size: 11px; font-weight: 600; color: var(--muted); }}
.ctrl-select, .ctrl-num {{
  width: 100%; min-height: 34px; padding: 0 9px;
  border: 1px solid var(--line-strong); border-radius: var(--r-sm);
  background: var(--glass-ctrl); color: var(--ink);
  font-family: var(--f-sans); font-size: 12.5px;
}}
.ctrl-num {{ font-family: var(--f-mono); font-variant-numeric: tabular-nums; }}
.rules-row {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 14px; padding-top: 8px; border-top: 1px solid var(--line); }}
.rule-toggles {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
.export-row {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.active-note {{ font-family: var(--f-mono); font-size: 11.5px; color: var(--muted); }}
.api-error {{
  padding: 9px 12px; border-radius: var(--r-sm); border: 1px solid var(--err);
  background: var(--err-soft); color: var(--err); font-size: 12.5px; font-weight: 600;
}}

/* KPI strip */
.kpi-grid {{ display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }}
.kpi {{ padding: 11px 14px; display: flex; flex-direction: column; gap: 2px; }}
.kpi span {{ font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
.kpi strong {{ font-family: var(--f-mono); font-size: clamp(1.2rem, 1rem + 0.7vw, 1.55rem); font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; }}
.kpi small {{ font-size: 11.5px; color: var(--muted); }}

/* Charts grid */
.charts-grid {{ display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px; }}
.chart-card {{ padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; }}
.chart-injuries {{ grid-column: 1 / 8; }}
.chart-league {{ grid-column: 8 / 13; }}
.chart-season {{ grid-column: 1 / 7; }}
.chart-excl {{ grid-column: 7 / 13; }}
.card-head {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}
.card-head h2 {{ margin: 0; font-family: var(--f-display); font-size: 1.15rem; font-weight: 500; letter-spacing: -0.015em; }}
.seg-switch {{ display: inline-flex; border: 1px solid var(--line-strong); border-radius: var(--r-sm); overflow: hidden; background: var(--glass-ctrl); }}
.seg-btn {{
  min-height: 28px; padding: 0 10px; border: 0; background: transparent; color: var(--ink);
  font-family: var(--f-sans); font-size: 11.5px; font-weight: 600; cursor: pointer;
}}
.seg-btn[aria-pressed="true"] {{ background: var(--accent); color: var(--accent-fg); }}
.seg-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}

.bar-list {{ display: grid; gap: 6px; }}
.bar-item {{
  display: grid; grid-template-columns: minmax(110px, 185px) 1fr 78px; gap: 8px; align-items: center;
  padding: 2px 4px; border-radius: 6px; border: 0; background: transparent; color: inherit;
  font-family: var(--f-sans); font-size: 12.5px; text-align: left; cursor: pointer; width: 100%;
  transition: background-color 0.14s var(--ease);
}}
@media (hover: hover) {{
  .bar-item:hover {{ background: var(--accent-soft); }}
}}
.bar-item:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
.bar-label {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--ink); font-weight: 500; }}
.bar-track {{ height: 9px; background: var(--surface-alt); border-radius: 3px; overflow: hidden; }}
.bar-fill {{ height: 100%; border-radius: 3px; background: var(--accent); transition: width 0.35s var(--ease); }}
.bar-fill-warn {{ background: var(--warn); }}
.bar-fill-impact {{ background: var(--impact); }}
.bar-val {{ font-family: var(--f-mono); font-size: 11.5px; text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }}

/* Table / Ledger */
.ledger-card {{ padding: 14px 16px; display: grid; gap: 10px; }}
.ledger-top {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}
.tab-group {{ display: inline-flex; gap: 6px; flex-wrap: wrap; }}
.tab-btn {{
  min-height: 34px; padding: 0 13px; border-radius: var(--r-sm);
  border: 1px solid var(--line-strong); background: var(--glass-ctrl); color: var(--ink);
  font-family: var(--f-sans); font-size: 12.5px; font-weight: 600; cursor: pointer;
  display: inline-flex; align-items: center; gap: 7px;
}}
.tab-btn[aria-selected="true"] {{ background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }}
.tab-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.tab-count {{ font-family: var(--f-mono); font-size: 11px; opacity: 0.88; }}
.table-wrap {{ width: 100%; overflow-x: auto; border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--glass-bg-strong); }}
table {{ width: 100%; border-collapse: collapse; min-width: 820px; font-size: 12.8px; }}
thead th {{
  position: sticky; top: 0; background: var(--surface-alt); color: var(--ink);
  text-align: left; font-size: 11px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase;
  padding: 9px 10px; border-bottom: 1px solid var(--line-strong); white-space: nowrap;
}}
th button.sort-hdr {{
  border: 0; background: transparent; color: inherit; font: inherit; text-transform: inherit;
  letter-spacing: inherit; cursor: pointer; padding: 0; display: inline-flex; align-items: center; gap: 4px;
}}
th button.sort-hdr:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
tbody td {{ padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: middle; }}
tbody tr:last-child td {{ border-bottom: 0; }}
tbody tr.data-row {{ cursor: pointer; transition: background-color 0.12s var(--ease); }}
@media (hover: hover) {{
  tbody tr.data-row:hover {{ background: var(--accent-soft); }}
}}
.player-btn {{
  border: 0; background: transparent; color: var(--accent); font: inherit; font-weight: 600;
  padding: 0; cursor: pointer; text-align: left; text-decoration: underline; text-decoration-color: transparent;
}}
.player-btn:hover, .player-btn:focus-visible {{ text-decoration-color: currentColor; outline: none; }}
.days-cell {{ min-width: 112px; }}
.days-inline {{ display: grid; grid-template-columns: 42px 1fr; gap: 7px; align-items: center; }}
.mini-track {{ height: 6px; background: var(--surface-alt); border-radius: 2px; overflow: hidden; }}
.mini-fill {{ height: 100%; background: var(--accent); border-radius: 2px; }}
.reason-badge {{
  display: inline-block; padding: 2px 7px; border-radius: 999px;
  font-family: var(--f-mono); font-size: 10.5px; font-weight: 600;
  background: var(--warn-soft); color: var(--ink); border: 1px solid var(--line-strong); white-space: nowrap;
}}
.pager {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 12.5px; color: var(--muted); }}
.pager-btns {{ display: inline-flex; align-items: center; gap: 6px; }}
.empty-state {{ padding: 28px; text-align: center; color: var(--muted); font-size: 13.5px; }}

/* Player modal drawer */
.drawer-backdrop {{
  position: fixed; inset: 0; z-index: 60; background: oklch(0.08 0.02 175 / 0.45);
  display: flex; justify-content: flex-end; align-items: stretch;
}}
.drawer {{
  width: min(560px, 100vw); height: 100%; padding: 20px 22px; overflow-y: auto;
  border-radius: 0; border-left: 1px solid var(--glass-border);
  background: var(--surface); display: grid; align-content: start; gap: 14px;
}}
.drawer-head {{ display: flex; justify-content: space-between; align-items: start; gap: 12px; }}
.drawer-head h2 {{ margin: 0; font-family: var(--f-display); font-size: 1.5rem; font-weight: 500; }}
.timeline-item {{ padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--glass-bg); display: grid; gap: 3px; }}
.timeline-top {{ display: flex; justify-content: space-between; gap: 10px; align-items: baseline; }}
.timeline-meta {{ font-family: var(--f-mono); font-size: 11.5px; color: var(--muted); }}

footer {{ border-top: 1px solid var(--line); padding-block: 14px; font-size: 12px; color: var(--muted); }}
.footer-inner {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}

@media (max-width: 1020px) {{
  .hero-copy {{ grid-column: 1 / -1; }}
  .hero-plate {{ grid-column: 1 / -1; }}
  .pill-groups {{ grid-template-columns: 1fr; }}
  .controls-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .kpi-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .chart-injuries, .chart-league, .chart-season, .chart-excl {{ grid-column: 1 / -1; }}
}}
@media (max-width: 640px) {{
  .controls-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .funnel-row {{ grid-template-columns: 128px 1fr 48px; }}
  .bar-item {{ grid-template-columns: 118px 1fr 68px; }}
  .loopback-note {{ display: none; }}
}}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation-duration: 0.001ms !important; animation-iteration-count: 1 !important; transition-duration: 0.001ms !important; }}
}}
"""


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _glass_backdrop_html() -> str:
    return (
        '<svg width="0" height="0" aria-hidden="true" style="position:absolute;pointer-events:none">'
        '<defs><filter id="liquid-lens" x="-10%" y="-10%" width="120%" height="120%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.008 0.014" numOctaves="2" seed="7" result="n">'
        '<animate attributeName="baseFrequency" dur="18s" '
        'values="0.008 0.014;0.012 0.009;0.008 0.014" repeatCount="indefinite"/>'
        '</feTurbulence>'
        '<feDisplacementMap in="SourceGraphic" in2="n" scale="14" xChannelSelector="R" yChannelSelector="G"/>'
        '</filter></defs></svg>'
        '<div class="glass-backdrop" aria-hidden="true">'
        '<div class="orb orb-1"></div>'
        '<div class="orb orb-2"></div>'
        '<div class="orb orb-3"></div>'
        '</div>'
    )


def _theme_btn_html() -> str:
    return (
        '<button id="theme-btn" class="btn btn-theme" type="button">'
        '<svg class="theme-glyph" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">'
        '<circle cx="8" cy="8" r="5.5"/><path d="M8 2.5a5.5 5.5 0 0 1 0 11z" fill="currentColor"/></svg>'
        '<span id="theme-label">Auto</span></button>'
    )


def _theme_script() -> str:
    return (
        '(function(){'
        'const b=document.getElementById("theme-btn");'
        'const lbl=document.getElementById("theme-label");'
        'if(!b)return;'
        'const modes=["auto","light","dark"];'
        'const labels={auto:"Auto",light:"Light",dark:"Dark"};'
        'let cur=sessionStorage.getItem("efi-theme")||"auto";'
        'if(modes.indexOf(cur)<0)cur="auto";'
        'function apply(m){'
        'if(m==="auto")document.documentElement.removeAttribute("data-theme");'
        'else document.documentElement.setAttribute("data-theme",m);'
        'if(lbl)lbl.textContent=labels[m];'
        'b.setAttribute("aria-label","Theme: "+labels[m]);'
        'sessionStorage.setItem("efi-theme",m);}'
        'apply(cur);'
        'b.addEventListener("click",function(){cur=modes[(modes.indexOf(cur)+1)%3];apply(cur);});'
        '})();'
    )


def _head(title: str, description: str, canonical_url: str = "") -> str:
    canon = f'<link rel="canonical" href="{_esc(canonical_url)}">' if canonical_url else ""
    return (
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="description" content="{_esc(description)}">'
        '<meta name="robots" content="noindex,nofollow">'
        f'{canon}'
        f'<link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}">'
        f'<title>{_esc(title)}</title>'
        f'<style>{_CSS}</style>'
    )


def render_404_html() -> bytes:
    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("Football Injuries: Route not indexed", "Requested path does not match the active local session.")}
</head>
<body>
{_glass_backdrop_html()}
<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Football Injuries</span></span>
    <span class="loopback-note">127.0.0.1 loopback</span>
  </div>
</header>
<main class="shell" style="display:flex;align-items:center;justify-content:center;padding-block:48px">
  <div class="plate-frame" style="width:100%;max-width:560px;padding:38px 40px">
    <p class="mono" style="color:var(--accent);font-size:12px;font-weight:700;letter-spacing:0.06em;margin:0 0 10px">HTTP 404 / UNINDEXED</p>
    <h1 style="font-family:var(--f-display);font-size:clamp(2rem,4vw,2.7rem);margin:0 0 12px;line-height:1.05">Route not indexed</h1>
    <p style="color:var(--muted);margin:0">This local session only responds on the private URL printed when <code>football-injuries</code> launched.</p>
  </div>
</main>
<footer>
  <div class="shell footer-inner">
    <span>European Football Injuries local dashboard</span>
    <span>Zero tracking or third-party scripts.</span>
  </div>
</footer>
</body>
</html>
"""
    return doc.encode("utf-8")


def render_dashboard_html(
    *,
    token: str,
    facets: dict[str, Any],
    initial_data: dict[str, Any],
    canonical_url: str = "",
) -> bytes:
    league_pills = "".join(
        f'<button type="button" class="toggle-pill" data-league="{_esc(lg)}" aria-pressed="false">{_esc(lg)}</button>'
        for lg in facets.get("leagues", [])
    )
    season_pills = "".join(
        f'<button type="button" class="toggle-pill" data-season="{_esc(s)}" aria-pressed="false">{_esc(s)}</button>'
        for s in facets.get("seasons", [])
    )
    pos_options = '<option value="">All positions</option>' + "".join(
        f'<option value="{_esc(pos)}">{_esc(pos)}</option>' for pos in facets.get("positions", [])
    )
    inj_options = '<option value="">All injury labels</option>' + "".join(
        f'<option value="{_esc(inj)}">{_esc(inj)}</option>' for inj in facets.get("injuries", [])
    )
    reason_options = '<option value="">All exclusion reasons</option>' + "".join(
        f'<option value="{_esc(r)}">{_esc(_REASON_LABELS.get(r, r))}</option>' for r in facets.get("reasons", [])
    )

    raw_rows = int(initial_data["totals"]["raw_rows"])
    kept_all = int(initial_data["totals"]["kept_all"])
    ret_pct = initial_data["totals"]["retention_pct"]
    days_bounds = facets.get("days_bounds") or [0, 0]
    age_bounds = facets.get("age_bounds") or [0, 0]

    # Safely serialize JSON for inline <script> (prevent </script> breakout)
    def _js_json(obj: Any) -> str:
        return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")

    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("European Football Injuries (2020-2025) Dashboard", "Interactive local dashboard for exploring, filtering, and auditing European Football Injuries across the Big Five leagues.", canonical_url=canonical_url)}
</head>
<body>
{_glass_backdrop_html()}
<a class="skip-link" href="#search-input">Skip to filters</a>

<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Football Injuries</span></span>
    <div class="top-right">
      <span class="loopback-note">127.0.0.1 loopback</span>
      {_theme_btn_html()}
      <button id="close-btn" class="btn btn-stop" type="button">
        <span class="status-dot" aria-hidden="true"></span><span>Stop server</span>
      </button>
    </div>
  </div>
</header>

<main id="main-content" class="shell">
  <section class="hero-grid" aria-label="Overview and retention funnel">
    <div class="hero-copy">
      <h1>European Football Injuries (2020-2025)</h1>
      <p class="hero-lead">Interactive local explorer for the Big Five leagues. Inspect athletic injuries, toggle active-play and cross-club transfer rules live, and audit every excluded record.</p>
    </div>
    <div class="plate-frame hero-plate">
      <div class="hero-plate-lens" aria-hidden="true"></div>
      <div class="hero-plate-sheen" aria-hidden="true"></div>
      <div class="plate-head">
        <span class="plate-title">Retention Funnel</span>
        <span id="plate-mode" class="plate-mode">{ret_pct:.1f}% retained</span>
      </div>
      <div id="funnel-bars" class="funnel-bars" aria-live="polite"></div>
      <div class="plate-metrics">
        <div class="pm"><span>raw rows</span><strong id="pm-raw">{raw_rows:,}</strong></div>
        <div class="pm"><span>clean kept</span><strong id="pm-kept">{kept_all:,}</strong></div>
        <div class="pm"><span>median days</span><strong id="pm-median">{initial_data["kpis"]["median_days"]}</strong></div>
        <div class="pm"><span>players</span><strong id="pm-players">{initial_data["kpis"]["unique_players"]:,}</strong></div>
      </div>
    </div>
  </section>

  <section class="plate-frame instrument" aria-label="Filter and rule controls">
    <div class="search-row">
      <input id="search-input" class="search-input" type="search" placeholder="Search player, club, injury, or position..." aria-label="Search player, club, injury, or position">
      <button id="reset-btn" class="btn" type="button">Reset filters</button>
    </div>

    <div class="pill-groups">
      <div>
        <span class="group-label">Big Five Leagues</span>
        <div class="chip-row" id="league-pills">{league_pills}</div>
      </div>
      <div>
        <span class="group-label">Seasons</span>
        <div class="chip-row" id="season-pills">{season_pills}</div>
      </div>
    </div>

    <div class="controls-grid">
      <div class="ctrl-field">
        <label for="pos-select">Position</label>
        <select id="pos-select" class="ctrl-select">{pos_options}</select>
      </div>
      <div class="ctrl-field">
        <label for="inj-select">Injury label</label>
        <select id="inj-select" class="ctrl-select">{inj_options}</select>
      </div>
      <div class="ctrl-field">
        <label for="reason-select">Exclusion reason</label>
        <select id="reason-select" class="ctrl-select">{reason_options}</select>
      </div>
      <div class="ctrl-field">
        <label for="min-days">Min days ({days_bounds[0]}-{days_bounds[1]})</label>
        <input id="min-days" class="ctrl-num" type="number" min="0" placeholder="Any">
      </div>
      <div class="ctrl-field">
        <label for="max-days">Max days</label>
        <input id="max-days" class="ctrl-num" type="number" min="0" placeholder="Any">
      </div>
      <div class="ctrl-field">
        <label for="sort-select">Sort order</label>
        <select id="sort-select" class="ctrl-select">
          <option value="days:desc">Days (high to low)</option>
          <option value="games_missed:desc">Games (high to low)</option>
          <option value="season:asc">Season (oldest)</option>
          <option value="league:asc">League (A to Z)</option>
          <option value="age:desc">Age (oldest)</option>
          <option value="start_date:desc">Start date (newest)</option>
          <option value="player:asc">Player (A to Z)</option>
        </select>
      </div>
    </div>

    <div class="rules-row">
      <div class="rule-toggles">
        <span class="group-label" style="margin:0 4px 0 0">Rules</span>
        <button id="toggle-dedupe" type="button" class="toggle-pill" aria-pressed="true">Collapse club transfers</button>
        <button id="toggle-ambig" type="button" class="toggle-pill" aria-pressed="true">Drop ambiguous labels</button>
        <span id="filter-status" class="active-note"></span>
      </div>
      <div class="export-row">
        <a id="dl-clean" class="btn btn-primary" href="/{_esc(token)}/export/clean.csv">Clean CSV</a>
        <a id="dl-audit" class="btn" href="/{_esc(token)}/export/audit.csv">Audit CSV</a>
        <a id="dl-json" class="btn" href="/{_esc(token)}/export/summary.json">JSON summary</a>
      </div>
    </div>
    <div id="api-error" class="api-error hidden" role="alert"></div>
  </section>

  <section class="kpi-grid" aria-label="Filtered summary metrics">
    <div class="plate-frame kpi"><span>Filtered records</span><strong id="kpi-records">0</strong><small id="kpi-records-sub">of clean set</small></div>
    <div class="plate-frame kpi"><span>Total days out</span><strong id="kpi-days">0</strong><small id="kpi-max-days">max 0d</small></div>
    <div class="plate-frame kpi"><span>Median days</span><strong id="kpi-median">0</strong><small>per recorded injury</small></div>
    <div class="plate-frame kpi"><span>Games missed</span><strong id="kpi-games">0</strong><small>summed matches</small></div>
    <div class="plate-frame kpi"><span>Average age</span><strong id="kpi-age">0</strong><small id="kpi-age-sub">range {age_bounds[0]}-{age_bounds[1]}</small></div>
  </section>

  <section class="charts-grid" aria-label="Visual breakdown">
    <div class="plate-frame chart-card chart-injuries">
      <div class="card-head">
        <h2>Top Athletic Injuries</h2>
        <div class="seg-switch" role="group" aria-label="Injury ranking metric">
          <button type="button" class="seg-btn" id="metric-count" aria-pressed="true">Records</button>
          <button type="button" class="seg-btn" id="metric-days" aria-pressed="false">Days missed</button>
        </div>
      </div>
      <div id="chart-injuries" class="bar-list"></div>
    </div>

    <div class="plate-frame chart-card chart-league">
      <div class="card-head"><h2>By League</h2><span class="active-note">Click to filter</span></div>
      <div id="chart-league" class="bar-list"></div>
    </div>

    <div class="plate-frame chart-card chart-season">
      <div class="card-head"><h2>By Season</h2><span class="active-note">Click to filter</span></div>
      <div id="chart-season" class="bar-list"></div>
    </div>

    <div class="plate-frame chart-card chart-excl">
      <div class="card-head"><h2>Exclusion Audit Breakdown</h2><span class="active-note">Click to inspect</span></div>
      <div id="chart-excl" class="bar-list"></div>
    </div>
  </section>

  <section class="plate-frame ledger-card" aria-label="Records table">
    <div class="ledger-top">
      <div class="tab-group" role="tablist" aria-label="Record sets">
        <button id="tab-kept" class="tab-btn" role="tab" type="button" aria-selected="true">Kept injuries <span id="tab-kept-count" class="tab-count">0</span></button>
        <button id="tab-excl" class="tab-btn" role="tab" type="button" aria-selected="false">Excluded audit <span id="tab-excl-count" class="tab-count">0</span></button>
      </div>
      <span id="table-meta" class="active-note"></span>
    </div>

    <div class="table-wrap">
      <table>
        <thead id="table-head"></thead>
        <tbody id="table-body"></tbody>
      </table>
    </div>

    <div class="pager">
      <span id="pager-info">Page 1 of 1</span>
      <div class="pager-btns">
        <button id="prev-btn" class="btn" type="button">Previous</button>
        <button id="next-btn" class="btn" type="button">Next</button>
      </div>
    </div>
  </section>
</main>

<div id="player-backdrop" class="drawer-backdrop hidden" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
  <div class="drawer plate-frame">
    <div class="drawer-head">
      <div>
        <p class="mono" style="margin:0 0 4px;font-size:11px;color:var(--accent);text-transform:uppercase;letter-spacing:0.06em">Player history</p>
        <h2 id="drawer-title">Player</h2>
        <p id="drawer-sub" class="active-note" style="margin:4px 0 0"></p>
      </div>
      <button id="drawer-close" class="btn" type="button">Close</button>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      <button id="drawer-filter-btn" class="btn btn-primary" type="button">Filter table to player</button>
    </div>
    <div id="drawer-body" style="display:grid;gap:8px"></div>
  </div>
</div>

<footer>
  <div class="shell footer-inner">
    <span>Source: Kaggle European Football Injuries (2020-2025) v2 (CC BY-SA 4.0)</span>
    <span>Served locally on 127.0.0.1. Zero external requests or tracking.</span>
  </div>
</footer>

<script>{_theme_script()}</script>
<script>
(function() {{
  const TOKEN = {_js_json(token)};
  const BASE = "/" + TOKEN;
  const REASON_LABELS = {_js_json(_REASON_LABELS)};
  const INITIAL_DATA = {_js_json(initial_data)};

  const state = {{
    tab: "kept",
    page: 1,
    page_size: 50,
    search: "",
    leagues: [],
    seasons: [],
    position: "",
    injury: "",
    reason: "",
    min_days: "",
    max_days: "",
    sort_by: "days",
    sort_dir: "desc",
    dedupe_transfers: true,
    drop_ambiguous: true,
    injuryMetric: "count",
  }};

  let lastData = INITIAL_DATA;
  let searchTimer = null;
  let activePlayer = "";

  function el(tag, cls, text) {{
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }}
  function fmt(n) {{
    return Number(n || 0).toLocaleString();
  }}
  function clearNode(node) {{
    while (node.firstChild) node.removeChild(node.firstChild);
  }}
  function reasonText(code) {{
    return REASON_LABELS[code] || code || "";
  }}
  function updateExportLinks() {{
    const qs = "?dedupe_transfers=" + (state.dedupe_transfers ? "1" : "0") +
      "&drop_ambiguous=" + (state.drop_ambiguous ? "1" : "0");
    document.getElementById("dl-clean").href = BASE + "/export/clean.csv" + qs;
    document.getElementById("dl-audit").href = BASE + "/export/audit.csv" + qs;
    document.getElementById("dl-json").href = BASE + "/export/summary.json" + qs;
  }}
  function syncPillStates() {{
    document.querySelectorAll("[data-league]").forEach(function(btn) {{
      btn.setAttribute("aria-pressed", state.leagues.indexOf(btn.dataset.league) >= 0 ? "true" : "false");
    }});
    document.querySelectorAll("[data-season]").forEach(function(btn) {{
      btn.setAttribute("aria-pressed", state.seasons.indexOf(btn.dataset.season) >= 0 ? "true" : "false");
    }});
    document.getElementById("toggle-dedupe").setAttribute("aria-pressed", state.dedupe_transfers ? "true" : "false");
    document.getElementById("toggle-ambig").setAttribute("aria-pressed", state.drop_ambiguous ? "true" : "false");
    document.getElementById("tab-kept").setAttribute("aria-selected", state.tab === "kept" ? "true" : "false");
    document.getElementById("tab-excl").setAttribute("aria-selected", state.tab === "excluded" ? "true" : "false");
    document.getElementById("metric-count").setAttribute("aria-pressed", state.injuryMetric === "count" ? "true" : "false");
    document.getElementById("metric-days").setAttribute("aria-pressed", state.injuryMetric === "days" ? "true" : "false");
    updateExportLinks();
  }}

  function renderFunnel(data) {{
    const container = document.getElementById("funnel-bars");
    clearNode(container);
    const raw = Math.max(1, data.totals.raw_rows);
    (data.funnel || []).forEach(function(step) {{
      const row = el("div", "funnel-row");
      row.appendChild(el("span", "", step.label));
      const track = el("div", "funnel-track");
      const cls = step.kind === "drop" ? "funnel-fill funnel-fill-drop" : (step.kind === "base" ? "funnel-fill funnel-fill-base" : "funnel-fill");
      const fill = el("div", cls);
      const pct = step.count === 0 ? 0 : Math.max(2, Math.min(100, Math.round((step.count / raw) * 100)));
      fill.style.width = pct + "%";
      track.appendChild(fill);
      row.appendChild(track);
      row.appendChild(el("strong", "", fmt(step.count)));
      container.appendChild(row);
    }});
    document.getElementById("plate-mode").textContent = data.totals.retention_pct.toFixed(1) + "% retained";
    document.getElementById("pm-raw").textContent = fmt(data.totals.raw_rows);
    document.getElementById("pm-kept").textContent = fmt(data.totals.kept_all);
    document.getElementById("pm-median").textContent = data.kpis.median_days + "d";
    document.getElementById("pm-players").textContent = fmt(data.kpis.unique_players);
  }}

  function renderBarList(nodeId, items, opts) {{
    const container = document.getElementById(nodeId);
    clearNode(container);
    if (!items || !items.length) {{
      container.appendChild(el("div", "empty-state", "No matching records."));
      return;
    }}
    const maxVal = Math.max(1, Math.max.apply(null, items.map(opts.valueOf)));
    items.forEach(function(item) {{
      const v = opts.valueOf(item);
      const btn = el("button", "bar-item");
      btn.type = "button";
      btn.title = opts.tooltipOf(item);
      btn.appendChild(el("span", "bar-label", opts.labelOf(item)));
      const track = el("div", "bar-track");
      const fill = el("div", "bar-fill" + (opts.fillClass ? " " + opts.fillClass : ""));
      fill.style.width = Math.max(2, Math.round((v / maxVal) * 100)) + "%";
      track.appendChild(fill);
      btn.appendChild(track);
      btn.appendChild(el("span", "bar-val", opts.formatVal(item)));
      btn.addEventListener("click", function() {{ opts.onClick(item); }});
      container.appendChild(btn);
    }});
  }}

  function renderCharts(data) {{
    const injItems = state.injuryMetric === "days" ? data.charts.top_by_days : data.charts.top_by_count;
    renderBarList("chart-injuries", injItems, {{
      labelOf: function(x) {{ return x.label; }},
      valueOf: function(x) {{ return state.injuryMetric === "days" ? x.days : x.count; }},
      formatVal: function(x) {{ return state.injuryMetric === "days" ? fmt(x.days) + "d" : fmt(x.count); }},
      tooltipOf: function(x) {{ return x.label + ": " + fmt(x.count) + " records, " + fmt(x.days) + " days, median " + x.median_days + "d"; }},
      fillClass: state.injuryMetric === "days" ? "bar-fill-impact" : "",
      onClick: function(x) {{
        state.injury = state.injury === x.label ? "" : x.label;
        document.getElementById("inj-select").value = state.injury;
        state.tab = "kept";
        state.page = 1;
        runQuery();
      }},
    }});

    renderBarList("chart-league", data.charts.by_league, {{
      labelOf: function(x) {{ return x.label; }},
      valueOf: function(x) {{ return x.count; }},
      formatVal: function(x) {{ return fmt(x.count); }},
      tooltipOf: function(x) {{ return x.label + ": " + fmt(x.count) + " injuries, " + fmt(x.days) + " days"; }},
      onClick: function(x) {{
        const idx = state.leagues.indexOf(x.label);
        if (idx >= 0) state.leagues.splice(idx, 1);
        else state.leagues = [x.label];
        state.page = 1;
        runQuery();
      }},
    }});

    renderBarList("chart-season", data.charts.by_season, {{
      labelOf: function(x) {{ return x.label; }},
      valueOf: function(x) {{ return x.count; }},
      formatVal: function(x) {{ return fmt(x.count); }},
      tooltipOf: function(x) {{ return "Season " + x.label + ": " + fmt(x.count) + " injuries, " + fmt(x.days) + " days"; }},
      onClick: function(x) {{
        const idx = state.seasons.indexOf(x.label);
        if (idx >= 0) state.seasons.splice(idx, 1);
        else state.seasons = [x.label];
        state.page = 1;
        runQuery();
      }},
    }});

    renderBarList("chart-excl", data.charts.exclusion_breakdown, {{
      labelOf: function(x) {{ return reasonText(x.reason); }},
      valueOf: function(x) {{ return x.count; }},
      formatVal: function(x) {{ return fmt(x.count); }},
      tooltipOf: function(x) {{ return reasonText(x.reason) + ": " + fmt(x.count) + " excluded rows"; }},
      fillClass: "bar-fill-warn",
      onClick: function(x) {{
        state.tab = "excluded";
        state.reason = x.reason;
        document.getElementById("reason-select").value = x.reason;
        state.sort_by = "days";
        state.sort_dir = "desc";
        state.page = 1;
        runQuery();
      }},
    }});
  }}

  function renderTable(data) {{
    const tbl = data.table;
    const isExcl = tbl.tab === "excluded";
    const head = document.getElementById("table-head");
    const body = document.getElementById("table-body");
    clearNode(head);
    clearNode(body);

    const cols = [
      ["season", "Season"],
      ["league", "League"],
      ["player", "Player"],
      ["club", "Club"],
      ["position", "Position"],
      ["age", "Age"],
      ["injury", "Injury"],
      ["days", "Days"],
      ["games_missed", "Games"],
      ["start_date", "From"],
    ];
    if (isExcl) cols.push(["exclusion_reason", "Reason"]);

    const htr = el("tr");
    cols.forEach(function(col) {{
      const key = col[0], label = col[1];
      const th = el("th");
      const btn = el("button", "sort-hdr", label + (tbl.sort_by === key ? (tbl.sort_dir === "asc" ? " \u2191" : " \u2193") : ""));
      btn.type = "button";
      btn.addEventListener("click", function() {{
        if (state.sort_by === key) state.sort_dir = state.sort_dir === "asc" ? "desc" : "asc";
        else {{
          state.sort_by = key;
          state.sort_dir = (key === "days" || key === "games_missed" || key === "age") ? "desc" : "asc";
        }}
        state.page = 1;
        runQuery();
      }});
      th.appendChild(btn);
      htr.appendChild(th);
    }});
    head.appendChild(htr);

    if (!tbl.rows || !tbl.rows.length) {{
      const tr = el("tr");
      const td = el("td", "empty-state", "No records match the current filters.");
      td.colSpan = cols.length;
      tr.appendChild(td);
      body.appendChild(tr);
    }} else {{
      const maxDays = Math.max(1, tbl.max_days || 1);
      tbl.rows.forEach(function(r) {{
        const tr = el("tr", "data-row");
        tr.appendChild(el("td", "mono", r.season));
        tr.appendChild(el("td", "", r.league));
        const ptd = el("td");
        const pbtn = el("button", "player-btn", r.player);
        pbtn.type = "button";
        pbtn.addEventListener("click", function(ev) {{
          ev.stopPropagation();
          openPlayerDrawer(r.player);
        }});
        ptd.appendChild(pbtn);
        tr.appendChild(ptd);
        tr.appendChild(el("td", "", r.club));
        tr.appendChild(el("td", "", r.position));
        tr.appendChild(el("td", "mono", r.age === null ? "" : r.age));
        tr.appendChild(el("td", "", r.injury));

        const dtd = el("td", "days-cell");
        const wrap = el("div", "days-inline");
        wrap.appendChild(el("span", "mono", r.days === null ? "" : fmt(r.days)));
        const track = el("div", "mini-track");
        const fill = el("div", "mini-fill");
        fill.style.width = r.days ? Math.max(3, Math.round((r.days / maxDays) * 100)) + "%" : "0%";
        track.appendChild(fill);
        wrap.appendChild(track);
        dtd.appendChild(wrap);
        tr.appendChild(dtd);

        tr.appendChild(el("td", "mono", r.games_missed === null ? "" : fmt(r.games_missed)));
        tr.appendChild(el("td", "mono", r.start_date));
        if (isExcl) {{
          const rtd = el("td");
          rtd.appendChild(el("span", "reason-badge", reasonText(r.exclusion_reason)));
          tr.appendChild(rtd);
        }}
        tr.addEventListener("click", function() {{ openPlayerDrawer(r.player); }});
        body.appendChild(tr);
      }});
    }}

    document.getElementById("tab-kept-count").textContent = fmt(data.totals.kept_filtered);
    document.getElementById("tab-excl-count").textContent = fmt(data.totals.excluded_filtered);
    document.getElementById("table-meta").textContent =
      "Showing " + fmt(tbl.rows.length) + " of " + fmt(tbl.total_rows) + " rows";
    document.getElementById("pager-info").textContent =
      "Page " + tbl.page + " of " + tbl.total_pages + " (" + fmt(tbl.total_rows) + " matching)";
    document.getElementById("prev-btn").disabled = tbl.page <= 1;
    document.getElementById("next-btn").disabled = tbl.page >= tbl.total_pages;
  }}

  function renderAll(data) {{
    lastData = data;
    syncPillStates();
    renderFunnel(data);
    document.getElementById("kpi-records").textContent = fmt(data.kpis.records);
    document.getElementById("kpi-records-sub").textContent = "of " + fmt(data.totals.kept_all) + " clean";
    document.getElementById("kpi-days").textContent = fmt(data.kpis.total_days);
    document.getElementById("kpi-max-days").textContent = "max " + fmt(data.kpis.max_days) + "d";
    document.getElementById("kpi-median").textContent = data.kpis.median_days + "d";
    document.getElementById("kpi-games").textContent = fmt(data.kpis.total_games);
    document.getElementById("kpi-age").textContent = data.kpis.avg_age ? String(data.kpis.avg_age) : "-";
    renderCharts(data);
    renderTable(data);
    const parts = [];
    if (state.leagues.length) parts.push(state.leagues.join(", "));
    if (state.seasons.length) parts.push(state.seasons.join(", "));
    if (state.injury) parts.push(state.injury);
    if (state.reason && state.tab === "excluded") parts.push(reasonText(state.reason));
    document.getElementById("filter-status").textContent = parts.length ? "Active: " + parts.join(" / ") : "";
  }}

  function showApiError(msg) {{
    const box = document.getElementById("api-error");
    if (!box) return;
    box.textContent = msg;
    box.classList.remove("hidden");
  }}
  function clearApiError() {{
    const box = document.getElementById("api-error");
    if (!box) return;
    box.textContent = "";
    box.classList.add("hidden");
  }}

  function runQuery() {{
    fetch(BASE + "/query", {{
      method: "POST",
      headers: {{ "Content-Type": "application/json" }},
      body: JSON.stringify(state),
    }})
      .then(function(res) {{
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      }})
      .then(function(data) {{
        if (!data || data.error) throw new Error((data && data.error) || "Invalid response");
        clearApiError();
        renderAll(data);
      }})
      .catch(function(err) {{
        showApiError("Could not update filters from local server (" + (err.message || "request failed") + ").");
      }});
  }}

  function openPlayerDrawer(name) {{
    if (!name) return;
    activePlayer = name;
    document.getElementById("drawer-title").textContent = name;
    document.getElementById("drawer-sub").textContent = "Loading history...";
    clearNode(document.getElementById("drawer-body"));
    document.getElementById("player-backdrop").classList.remove("hidden");

    const url = BASE + "/player?name=" + encodeURIComponent(name) +
      "&dedupe_transfers=" + (state.dedupe_transfers ? "1" : "0") +
      "&drop_ambiguous=" + (state.drop_ambiguous ? "1" : "0");
    fetch(url)
      .then(function(res) {{
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      }})
      .then(function(info) {{
        const body = document.getElementById("drawer-body");
        clearNode(body);
        document.getElementById("drawer-sub").textContent =
          info.kept.length + " kept injuries, " + info.excluded.length + " excluded/repeat entries";

        if (info.kept.length) {{
          body.appendChild(el("span", "group-label", "Kept athletic injuries"));
          info.kept.forEach(function(r) {{
            const card = el("div", "timeline-item");
            const top = el("div", "timeline-top");
            top.appendChild(el("strong", "", r.injury));
            top.appendChild(el("span", "mono", (r.days || 0) + "d / " + (r.games_missed || 0) + "g"));
            card.appendChild(top);
            card.appendChild(el("div", "timeline-meta", r.season + "  " + r.club + " (" + r.league + ")  " + r.start_date + " -> " + r.end_date));
            body.appendChild(card);
          }});
        }}
        if (info.excluded.length) {{
          body.appendChild(el("span", "group-label", "Excluded & cross-club repeats"));
          info.excluded.forEach(function(r) {{
            const card = el("div", "timeline-item");
            const top = el("div", "timeline-top");
            top.appendChild(el("strong", "", r.injury));
            top.appendChild(el("span", "reason-badge", reasonText(r.exclusion_reason)));
            card.appendChild(top);
            card.appendChild(el("div", "timeline-meta", r.season + "  " + r.club + " (" + r.league + ")  " + r.start_date + " -> " + r.end_date));
            body.appendChild(card);
          }});
        }}
      }})
      .catch(function(err) {{
        document.getElementById("drawer-sub").textContent =
          "Could not load player history (" + (err.message || "request failed") + ").";
      }});
  }}

  function closeDrawer() {{
    document.getElementById("player-backdrop").classList.add("hidden");
  }}

  // Event bindings
  document.getElementById("search-input").addEventListener("input", function(e) {{
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function() {{
      state.search = e.target.value;
      state.page = 1;
      runQuery();
    }}, 180);
  }});
  document.querySelectorAll("[data-league]").forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      const lg = btn.dataset.league;
      const idx = state.leagues.indexOf(lg);
      if (idx >= 0) state.leagues.splice(idx, 1);
      else state.leagues.push(lg);
      state.page = 1;
      runQuery();
    }});
  }});
  document.querySelectorAll("[data-season]").forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      const s = btn.dataset.season;
      const idx = state.seasons.indexOf(s);
      if (idx >= 0) state.seasons.splice(idx, 1);
      else state.seasons.push(s);
      state.page = 1;
      runQuery();
    }});
  }});
  document.getElementById("pos-select").addEventListener("change", function(e) {{ state.position = e.target.value; state.page = 1; runQuery(); }});
  document.getElementById("inj-select").addEventListener("change", function(e) {{ state.injury = e.target.value; state.page = 1; runQuery(); }});
  document.getElementById("reason-select").addEventListener("change", function(e) {{
    state.reason = e.target.value;
    if (state.reason) state.tab = "excluded";
    state.page = 1;
    runQuery();
  }});
  document.getElementById("min-days").addEventListener("change", function(e) {{ state.min_days = e.target.value; state.page = 1; runQuery(); }});
  document.getElementById("max-days").addEventListener("change", function(e) {{ state.max_days = e.target.value; state.page = 1; runQuery(); }});
  document.getElementById("sort-select").addEventListener("change", function(e) {{
    const parts = e.target.value.split(":");
    state.sort_by = parts[0];
    state.sort_dir = parts[1] || "desc";
    state.page = 1;
    runQuery();
  }});
  document.getElementById("toggle-dedupe").addEventListener("click", function() {{
    state.dedupe_transfers = !state.dedupe_transfers;
    state.page = 1;
    runQuery();
  }});
  document.getElementById("toggle-ambig").addEventListener("click", function() {{
    state.drop_ambiguous = !state.drop_ambiguous;
    state.page = 1;
    runQuery();
  }});
  document.getElementById("metric-count").addEventListener("click", function() {{
    state.injuryMetric = "count";
    syncPillStates();
    renderCharts(lastData);
  }});
  document.getElementById("metric-days").addEventListener("click", function() {{
    state.injuryMetric = "days";
    syncPillStates();
    renderCharts(lastData);
  }});
  document.getElementById("tab-kept").addEventListener("click", function() {{ state.tab = "kept"; state.page = 1; runQuery(); }});
  document.getElementById("tab-excl").addEventListener("click", function() {{ state.tab = "excluded"; state.page = 1; runQuery(); }});
  document.getElementById("prev-btn").addEventListener("click", function() {{ if (state.page > 1) {{ state.page -= 1; runQuery(); }} }});
  document.getElementById("next-btn").addEventListener("click", function() {{ state.page += 1; runQuery(); }});
  document.getElementById("reset-btn").addEventListener("click", function() {{
    state.search = ""; state.leagues = []; state.seasons = []; state.position = "";
    state.injury = ""; state.reason = ""; state.min_days = ""; state.max_days = "";
    state.sort_by = "days"; state.sort_dir = "desc"; state.page = 1; state.tab = "kept";
    document.getElementById("search-input").value = "";
    document.getElementById("pos-select").value = "";
    document.getElementById("inj-select").value = "";
    document.getElementById("reason-select").value = "";
    document.getElementById("min-days").value = "";
    document.getElementById("max-days").value = "";
    document.getElementById("sort-select").value = "days:desc";
    runQuery();
  }});
  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  document.getElementById("player-backdrop").addEventListener("click", function(e) {{
    if (e.target === e.currentTarget) closeDrawer();
  }});
  document.getElementById("drawer-filter-btn").addEventListener("click", function() {{
    state.search = activePlayer;
    document.getElementById("search-input").value = activePlayer;
    state.page = 1;
    closeDrawer();
    runQuery();
  }});
  document.getElementById("close-btn").addEventListener("click", function() {{
    fetch(BASE + "/shutdown", {{ method: "POST" }}).then(function() {{
      document.body.textContent = "Server stopped. You can close this tab.";
      document.body.style.padding = "48px";
      document.body.style.fontFamily = "var(--f-sans)";
    }}).catch(function() {{}});
  }});
  document.addEventListener("keydown", function(e) {{
    if (e.key === "Escape") closeDrawer();
  }});

  renderAll(INITIAL_DATA);
}})();
</script>
</body>
</html>
"""
    return doc.encode("utf-8")
