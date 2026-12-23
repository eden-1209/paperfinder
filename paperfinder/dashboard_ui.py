"""Self-contained, in-memory HTML/CSS/SVG/JS views for the ephemeral loopback server.

Design system: Optical Sieve / Calibration Plate (OKLCH mineral-spruce palette,
animated inline-SVG pipeline infographic, continuous calibration transition,
real authors + highlighted anchor snippets, Light/Dark/System switcher).

Security invariants:
- Zero external requests (no CDN, fonts, CSS, JS, or images).
- Zero disk template reads (OG image bytes loaded once at module import).
- Strict escaping: html.escape for SSR, DOM createElement/textContent for dynamic
  results and <mark> match highlights, json.dumps for JS injection, http(s) URL checks.
- No em or en dashes in visible copy.
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from pathlib import Path

from . import config, report
from .sources import SOURCE_NAMES
from .sources.base import safe_http_url

_OG_PATH = Path(__file__).parent / "data" / "og.png"
OG_PNG_BYTES: bytes = _OG_PATH.read_bytes() if _OG_PATH.is_file() else b""
_OG_RESULTS_PATH = Path(__file__).parent / "data" / "og-results.png"
OG_RESULTS_PNG_BYTES: bytes = _OG_RESULTS_PATH.read_bytes() if _OG_RESULTS_PATH.is_file() else OG_PNG_BYTES

_SOURCE_META = {
    "arxiv": ("arXiv", False, ""),
    "europepmc": ("Europe PMC", False, ""),
    "crossref": ("Crossref", False, ""),
    "doaj": ("DOAJ", False, ""),
    "openalex": ("OpenAlex", True, "OPENALEX_API_KEY"),
    "semanticscholar": ("Semantic Scholar", True, "SEMANTICSCHOLAR_API_KEY"),
    "core": ("CORE", True, "CORE_API_KEY"),
    "offline_fixture": ("Local corpus", False, ""),
}

_FILTER_LABELS = {
    "empty_title": "Empty title",
    "short_abstract": "Short abstract",
    "too_old": "Too old",
    "retracted": "Retracted",
    "non_english": "Non-English",
    "non_research_type": "Non-research type",
    "not_oa": "Not open access",
}

_RULE_LABELS = {
    "abs_floor": "abs floor",
    "modz_floor": "mod-z floor",
    "iqr_floor": "IQR floor",
    "fallback": "fallback",
}

_EMBEDDER_LABELS = {
    "model2vec": "model2vec",
    "tfidf": "TF-IDF",
    "auto": "auto",
}

_SAMPLE_TOPICS = (
    ("Bone loss in microgravity", "bone density loss and microgravity in astronauts during spaceflight"),
    ("GNN molecules", "graph neural network molecular property prediction"),
    ("Ocean carbon warming", "ocean carbon sequestration climate warming"),
    ("Solid-state electrolytes", "solid state lithium battery electrolyte ionic conductivity"),
)

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#095A4C"/>'
    '<circle cx="16" cy="16" r="9" fill="none" stroke="#EAEEEB" stroke-width="2"/>'
    '<line x1="16" y1="3" x2="16" y2="11" stroke="#EAEEEB" stroke-width="2"/>'
    '<line x1="16" y1="21" x2="16" y2="29" stroke="#EAEEEB" stroke-width="2"/>'
    '<circle cx="16" cy="16" r="2.6" fill="#EAEEEB"/>'
    '</svg>'
)
_FAVICON_DATA_URI = "data:image/svg+xml," + urllib.parse.quote(_FAVICON_SVG, safe="")

# Subtle archival paper grain (inline feTurbulence, ~2.5% opacity, zero network calls)
_GRAIN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160">'
    '<filter id="n"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch"/></filter>'
    '<rect width="160" height="160" filter="url(#n)" opacity="0.032"/>'
    '</svg>'
)
_GRAIN_DATA_URI = "data:image/svg+xml," + urllib.parse.quote(_GRAIN_SVG, safe="")

_BRAND_MARK = (
    '<svg class="brand-mark" width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">'
    '<rect width="32" height="32" rx="4" fill="currentColor"/>'
    '<circle cx="16" cy="16" r="8.5" fill="none" stroke="var(--ground)" stroke-width="2.2"/>'
    '<line x1="16" y1="3" x2="16" y2="10.5" stroke="var(--ground)" stroke-width="2.2"/>'
    '<line x1="16" y1="21.5" x2="16" y2="29" stroke="var(--ground)" stroke-width="2.2"/>'
    '<circle cx="16" cy="16" r="2.5" fill="var(--ground)"/>'
    '</svg>'
)

_CSS = f"""
@property --btn-accent {{
  syntax: "<color>";
  initial-value: #095A4C;
  inherits: false;
}}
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
  --err: #921818;
  --err-soft: #FCE8E8;
  --impact: #523687;
  --recency: #8A5200;
  --band-a: oklch(0.45 0.08 174 / 0.22);
  --band-b: oklch(0.56 0.10 165 / 0.34);
  --glow-a: oklch(0.68 0.12 172 / 0.36);
  --glow-b: oklch(0.78 0.09 195 / 0.30);
  --glow-c: oklch(0.76 0.09 285 / 0.22);
  --glow-d: oklch(0.84 0.09 78 / 0.20);
  --glass-bg: oklch(0.985 0.008 168 / 0.56);
  --glass-bg-strong: oklch(0.99 0.006 168 / 0.68);
  --glass-hover: oklch(0.99 0.006 168 / 0.72);
  --glass-ctrl: oklch(1 0 0 / 0.46);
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
  --t-display: clamp(2rem, 1.15rem + 2.95vw, 3.35rem);
  --t-results-h1: clamp(1.5rem, 1.05rem + 1.65vw, 2.15rem);
  --t-lg: clamp(1.25rem, 1.05rem + 0.7vw, 1.65rem);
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
    --err: #FF8C8C;
    --err-soft: #381719;
    --impact: #BBA3E8;
    --recency: #F0BA58;
    --band-a: oklch(0.76 0.12 174 / 0.20);
    --band-b: oklch(0.82 0.13 166 / 0.32);
    --glow-a: oklch(0.46 0.14 172 / 0.38);
    --glow-b: oklch(0.38 0.11 215 / 0.34);
    --glow-c: oklch(0.40 0.11 290 / 0.24);
    --glow-d: oklch(0.46 0.11 65 / 0.18);
    --glass-bg: oklch(0.19 0.022 172 / 0.50);
    --glass-bg-strong: oklch(0.21 0.024 172 / 0.62);
    --glass-hover: oklch(0.24 0.025 172 / 0.64);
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
  --err: #FF8C8C;
  --err-soft: #381719;
  --impact: #BBA3E8;
  --recency: #F0BA58;
  --band-a: oklch(0.76 0.12 174 / 0.20);
  --band-b: oklch(0.82 0.13 166 / 0.32);
  --glow-a: oklch(0.46 0.14 172 / 0.38);
  --glow-b: oklch(0.38 0.11 215 / 0.34);
  --glow-c: oklch(0.40 0.11 290 / 0.24);
  --glow-d: oklch(0.46 0.11 65 / 0.18);
  --glass-bg: oklch(0.19 0.022 172 / 0.50);
  --glass-bg-strong: oklch(0.21 0.024 172 / 0.62);
  --glass-hover: oklch(0.24 0.025 172 / 0.64);
  --glass-ctrl: oklch(1 0 0 / 0.08);
  --glass-border: oklch(1 0 0 / 0.18);
  --glass-rim-hi: oklch(1 0 0 / 0.30);
  --glass-rim-lo: oklch(0 0 0 / 0.36);
  --glass-shadow: 0 14px 38px oklch(0 0 0 / 0.44), 0 2px 8px oklch(0 0 0 / 0.26);
  --glass-sheen: oklch(1 0 0 / 0.08);
}}
:root[data-theme="light"] {{
  color-scheme: light;
}}

*, *::before, *::after {{ box-sizing: border-box; }}
html {{
  background-color: var(--ground);
  color: var(--ink);
  scroll-behavior: smooth;
}}
body {{
  margin: 0;
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  font-family: var(--f-sans);
  font-size: 15px;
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
/* Drifting optical caustic backdrop for liquid-glass refraction */
.glass-backdrop {{
  position: fixed;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  overflow: hidden;
}}
.orb {{
  position: absolute;
  border-radius: 999px;
  will-change: transform;
}}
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
@keyframes orb-drift-a {{
  0%, 100% {{ transform: translate3d(0, 0, 0) scale(1); }}
  50% {{ transform: translate3d(-5vw, 4vh, 0) scale(1.08); }}
}}
@keyframes orb-drift-b {{
  0%, 100% {{ transform: translate3d(0, 0, 0) scale(1); }}
  50% {{ transform: translate3d(6vw, -5vh, 0) scale(1.06); }}
}}
@keyframes orb-drift-c {{
  0%, 100% {{ transform: translate3d(0, 0, 0) scale(1); }}
  50% {{ transform: translate3d(-4vw, -3vh, 0) scale(1.12); }}
}}
::selection {{ background: var(--accent); color: var(--accent-fg); }}
::placeholder {{ color: var(--placeholder); opacity: 1; }}

.skip-link {{
  position: fixed;
  top: -120px;
  left: 16px;
  z-index: 100;
  padding: 9px 13px;
  background: var(--ink);
  color: var(--ground);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  border-radius: var(--r);
  transition: top 0.16s var(--ease);
}}
.skip-link:focus, .skip-link:focus-visible {{ top: 56px; outline: 2px solid var(--accent); outline-offset: 2px; }}

.shell {{
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding-inline: var(--gutter);
}}

/* Liquid Glass panel: frost + translucency + specular rim + anti-banding grain */
.plate-frame {{
  position: relative;
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(18px) saturate(165%);
  backdrop-filter: blur(18px) saturate(165%);
  border: 1px solid var(--glass-border);
  border-radius: var(--r);
  box-shadow: var(--glass-shadow), inset 0 1px 0 var(--glass-rim-hi), inset 0 -1px 0 var(--glass-rim-lo);
  transition: transform 0.35s var(--ease), box-shadow 0.35s var(--ease);
}}
.plate-frame::before {{
  content: "";
  position: absolute;
  inset: -1px;
  padding: 1px;
  border-radius: inherit;
  background: linear-gradient(145deg, var(--glass-rim-hi), transparent 40%, transparent 62%, var(--glass-rim-hi));
  -webkit-mask: linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0);
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  pointer-events: none;
  z-index: 2;
}}
.plate-frame::after {{
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background-image: url("{_GRAIN_DATA_URI}");
  opacity: 0.75;
  pointer-events: none;
  z-index: 0;
}}
.plate-frame > * {{ position: relative; z-index: 1; }}

/* Sticky frosted Liquid Glass navigation bar */
.topbar {{
  position: sticky;
  top: 0;
  z-index: 40;
  border-bottom: 1px solid var(--glass-border);
  background: var(--glass-bg-strong);
  -webkit-backdrop-filter: blur(16px) saturate(165%);
  backdrop-filter: blur(16px) saturate(165%);
  box-shadow: inset 0 -1px 0 var(--glass-rim-lo), 0 4px 18px oklch(0.2 0.04 175 / 0.06);
}}
.topbar-inner {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 44px;
}}
.brand {{
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: var(--ink);
  text-decoration: none;
  font-weight: 700;
  font-size: 15px;
  letter-spacing: -0.015em;
}}
.brand-mark {{ display: block; flex-shrink: 0; }}
.top-right {{ display: inline-flex; align-items: center; gap: 8px; }}
.loopback-note {{
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  margin-right: 4px;
}}
.snapshot-pill {{
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  padding: 0 9px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r);
  background: transparent;
  color: var(--muted);
}}
.status-dot {{
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 1px;
  background: var(--warn);
  flex-shrink: 0;
}}

/* Buttons: unified full-surface color + lift + shadow (zero mid-sweep contrast seam) */
.btn {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 36px;
  padding: 0 14px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line-strong);
  background-color: var(--glass-ctrl);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.01em;
  text-decoration: none;
  cursor: pointer;
  white-space: nowrap;
  transition: transform 0.2s var(--ease), background-color 0.16s var(--ease), color 0.16s var(--ease), border-color 0.16s var(--ease), box-shadow 0.2s var(--ease);
}}
@media (hover: hover) {{
  .btn:hover:not(:disabled) {{
    transform: translateY(-1px);
    background-color: var(--ink);
    color: var(--ground);
    border-color: var(--ink);
    box-shadow: 0 2px 6px oklch(0.18 0.02 170 / 0.18);
  }}
}}
.btn:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  background-color: var(--ink);
  color: var(--ground);
  border-color: var(--ink);
}}
.btn:active:not(:disabled) {{ transform: translateY(0) scale(0.98); }}
.btn:disabled {{ opacity: 0.55; cursor: not-allowed; }}
.btn-primary:disabled {{
  opacity: 0.90;
  background-color: var(--accent-deep);
  color: var(--accent-fg);
  border-color: var(--accent-deep);
}}
@keyframes btn-busy {{
  0%, 100% {{ opacity: 0.96; }}
  50% {{ opacity: 0.78; }}
}}
.btn-primary.is-busy {{
  animation: btn-busy 1.1s ease-in-out infinite;
}}
.btn-sm {{ min-height: 32px; padding: 0 10px; font-size: 12px; }}

.btn-primary {{
  --btn-accent: var(--accent);
  min-height: 42px;
  padding: 0 22px;
  background-color: var(--btn-accent);
  color: var(--accent-fg);
  border-color: var(--accent);
  box-shadow: inset 0 1px 0 oklch(1 0 0 / 0.30), 0 4px 14px oklch(0.32 0.08 172 / 0.20);
  font-size: 14px;
}}
@media (hover: hover) {{
  .btn-primary:hover:not(:disabled) {{
    background-color: var(--accent-deep);
    color: var(--accent-fg);
    border-color: var(--accent-deep);
    box-shadow: 0 4px 12px oklch(0.32 0.08 172 / 0.28);
  }}
}}
.btn-primary:focus-visible {{ background-color: var(--accent-deep); color: var(--accent-fg); border-color: var(--accent-deep); }}
.btn-arrow {{ display: inline-block; transition: transform 0.22s var(--ease); }}
@media (hover: hover) {{
  .btn-primary:hover:not(:disabled) .btn-arrow {{ transform: translateX(4px); }}
}}

.btn-stop {{
  min-height: 32px;
  padding: 0 11px;
  font-size: 12px;
  color: var(--ink);
  border-color: var(--line-strong);
  background-color: var(--glass-ctrl);
}}
@media (hover: hover) {{
  .btn-stop:hover:not(:disabled) {{ background-color: var(--warn); color: var(--warn-fg); border-color: var(--warn); }}
  .btn-stop:hover:not(:disabled) .status-dot {{ background: var(--warn-fg); }}
}}
.btn-stop:focus-visible {{ background-color: var(--warn); color: var(--warn-fg); border-color: var(--warn); }}
.btn-stop:focus-visible .status-dot {{ background: var(--warn-fg); }}

.btn-pdf {{
  background-color: var(--accent);
  color: var(--accent-fg);
  border-color: var(--accent);
  box-shadow: inset 0 1px 0 oklch(1 0 0 / 0.28), 0 3px 10px oklch(0.32 0.08 172 / 0.18);
}}
@media (hover: hover) {{
  .btn-pdf:hover:not(:disabled) {{
    background-color: var(--accent-deep);
    color: var(--accent-fg);
    border-color: var(--accent-deep);
    box-shadow: 0 3px 10px oklch(0.32 0.08 172 / 0.24);
  }}
}}
.btn-pdf:focus-visible {{ background-color: var(--accent-deep); color: var(--accent-fg); border-color: var(--accent-deep); }}

/* Theme cycle button */
.btn-theme {{
  min-height: 32px;
  padding: 0 10px;
  font-size: 12px;
  font-family: var(--f-mono);
  color: var(--ink);
  background-color: var(--glass-ctrl);
}}
@media (hover: hover) {{
  .btn-theme:hover:not(:disabled) {{
    background-color: var(--ink);
    color: var(--ground);
    border-color: var(--ink);
    box-shadow: 0 2px 6px oklch(0.18 0.02 170 / 0.18);
  }}
}}
.btn-theme:focus-visible {{
  background-color: var(--ink);
  color: var(--ground);
  border-color: var(--ink);
}}
.theme-glyph {{ width: 13px; height: 13px; flex-shrink: 0; display: inline-block; }}

/* Main */
main {{ flex: 1; padding-block: 6px 8px; }}

/* Hero split: Masthead + Optical Calibration Plate */
.hero-grid {{
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 10px 24px;
  align-items: center;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
}}
.hero-copy {{ grid-column: 1 / 8; }}
.hero-copy h1 {{
  margin: 0 0 7px;
  font-family: var(--f-display);
  font-size: clamp(1.85rem, 1.0rem + 2.55vw, 2.75rem);
  font-weight: 500;
  line-height: 0.99;
  letter-spacing: -0.032em;
  text-wrap: balance;
}}
.hero-copy h1.results-h1 {{
  font-size: clamp(1.32rem, 0.98rem + 1.3vw, 1.8rem);
  line-height: 1.08;
  letter-spacing: -0.022em;
  margin-bottom: 4px;
}}
.hero-lead {{
  margin: 0;
  max-width: 54ch;
  font-size: clamp(0.94rem, 0.92rem + 0.14vw, 1.02rem);
  color: var(--muted);
  line-height: 1.48;
  text-wrap: pretty;
}}
.query-chips {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 9px;
}}
.q-chip {{
  padding: 2px 7px;
  border-radius: 2px;
  background: var(--surface-alt);
  border: 1px solid var(--line);
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--ink);
}}
.hero-plate {{
  grid-column: 8 / 13;
  padding: 7px 13px 6px;
  overflow: hidden;
  background: var(--glass-bg-strong);
  -webkit-backdrop-filter: blur(22px) saturate(180%);
  backdrop-filter: blur(22px) saturate(180%);
}}
@media (hover: hover) {{
  .hero-plate:hover {{
    transform: translateY(-2px);
    box-shadow: 0 18px 42px oklch(0.20 0.04 175 / 0.13), inset 0 1px 0 var(--glass-rim-hi), inset 0 -1px 0 var(--glass-rim-lo);
  }}
}}
/* Single hero Liquid Glass refraction layer (bends caustics behind crisp SVG text) */
.hero-plate-lens {{
  position: absolute !important;
  inset: -12px;
  z-index: 0 !important;
  pointer-events: none;
  background:
    radial-gradient(ellipse at 18% 12%, var(--glow-a), transparent 58%),
    radial-gradient(ellipse at 86% 88%, var(--glow-c), transparent 56%);
  filter: url(#liquid-lens);
  opacity: 0.72;
}}
.hero-plate-sheen {{
  position: absolute !important;
  inset: 0;
  z-index: 0 !important;
  pointer-events: none;
  background: linear-gradient(115deg, transparent 28%, var(--glass-sheen) 48%, transparent 64%);
  transform: translateX(-110%) skewX(-14deg);
  animation: glass-sheen 16s ease-in-out infinite;
}}
@keyframes glass-sheen {{
  0%, 72%, 100% {{ transform: translateX(-115%) skewX(-14deg); }}
  36% {{ transform: translateX(115%) skewX(-14deg); }}
}}
.plate-head {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 4px;
}}
.plate-title {{
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}}
.plate-mode {{
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}}
.ruler-svg {{ display: block; width: 100%; height: auto; overflow: visible; }}
.ruler-band, .ruler-floor, .ruler-cut {{
  transition: x 0.6s var(--ease), width 0.6s var(--ease), transform 0.6s var(--ease);
}}
.ruler-band-oklch {{
  fill: url(#signal-grad);
}}
.paper-dot {{
  transition: r 0.2s var(--ease), opacity 0.2s var(--ease), stroke-width 0.18s var(--ease);
  transform-box: fill-box;
  transform-origin: center;
  cursor: pointer;
}}
.paper-dot.is-active {{ opacity: 1; stroke: var(--ink); stroke-width: 1.5; }}
.paper-dot.loupe-dot.is-active {{ r: 4.8; }}
.paper-dot.main-dot.is-active {{ r: 3.5; }}
@keyframes dot-pop {{
  0% {{ transform: scale(0.75); opacity: 1; }}
  65% {{ transform: scale(1.16); opacity: 1; }}
  100% {{ transform: scale(1); opacity: 0.94; }}
}}
.paper-dot.animate-in {{
  animation: dot-pop 0.22s var(--ease) both;
  animation-delay: calc(var(--i, 0) * 24ms);
}}
@keyframes needle-scan {{
  0% {{ transform: translateX(0); opacity: 0.35; }}
  50% {{ transform: translateX(120px); opacity: 0.85; }}
  100% {{ transform: translateX(0); opacity: 0.35; }}
}}
.is-calibrating .ruler-scan {{
  display: inline !important;
  animation: needle-scan 1.4s ease-in-out infinite;
}}
.ruler-scan {{ display: none; }}
@keyframes reticle-pulse {{
  0% {{ transform: scale(1); opacity: 0.55; }}
  70% {{ transform: scale(2.8); opacity: 0; }}
  100% {{ transform: scale(2.8); opacity: 0; }}
}}
.ruler-pulse {{
  transform-box: fill-box;
  transform-origin: center;
  animation: reticle-pulse 3.2s ease-out infinite;
  pointer-events: none;
}}
.rbar-sym {{
  display: inline-block;
  border-top: 1.25px solid currentColor;
  line-height: 0.92;
  padding-top: 1px;
  font-style: italic;
  font-weight: 600;
}}
.plate-metrics {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-top: 3px;
  padding-top: 4px;
  border-top: 1px solid var(--line);
}}
.pm {{ display: flex; flex-direction: column; gap: 1px; }}
.pm span {{ font-size: 11px; color: var(--muted); }}
.pm strong {{
  font-family: var(--f-mono);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  white-space: nowrap;
}}

/* Search Instrument */
.instrument {{
  padding: 8px clamp(16px, 2vw, 22px) 6px;
  margin-top: 6px;
}}
.query-bar {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 11px 16px;
  margin-top: 12px;
}}
.query-bar-main {{ min-width: 0; flex: 1 1 320px; }}
.query-bar-title {{
  margin: 0;
  font-family: var(--f-display);
  font-size: clamp(1.1rem, 1rem + 0.45vw, 1.35rem);
  font-weight: 500;
  line-height: 1.2;
}}
.query-bar-sub {{
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}}
.query-bar-actions {{ display: inline-flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
.field-label {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px 14px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 4px;
}}
.field-hint {{ font-size: 12px; font-weight: 400; color: var(--muted); }}
textarea {{
  width: 100%;
  min-height: 38px;
  padding: 5px 12px;
  resize: none;
  font-family: var(--f-sans);
  font-size: 14.5px;
  line-height: 1.44;
  color: var(--ink);
  background: var(--glass-ctrl);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
  transition: border-color 0.2s var(--ease), box-shadow 0.2s var(--ease), background-color 0.2s var(--ease);
}}
textarea:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-color: var(--accent);
  background: var(--ground);
}}

/* Sample query strip */
.samples {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 4px;
}}
.samples-label {{ font-size: 12px; color: var(--muted); margin-right: 2px; }}
.sample-row {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.sample-btn {{
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 0 10px;
  font-family: var(--f-sans);
  font-size: 12px;
  font-weight: 500;
  color: var(--ink);
  background: var(--glass-ctrl);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
  cursor: pointer;
  white-space: nowrap;
  transition: transform 0.22s var(--ease), border-color 0.2s var(--ease), background-color 0.2s var(--ease);
}}
@media (hover: hover) {{
  .sample-btn:hover {{
    border-color: var(--accent);
    background: var(--accent-soft);
    transform: translateX(2px);
  }}
}}
.sample-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.sample-btn:active {{ transform: scale(0.98); }}

/* Sources section */
.sources-grid {{
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  gap: 10px 16px;
  margin-top: 5px;
  padding-top: 5px;
  border-top: 1px solid var(--line);
}}
.group-label {{
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 4px;
}}
.chip-row {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }}
.chip-row-keys {{
  display: grid;
  grid-template-columns: minmax(106px, 0.9fr) minmax(172px, 1.55fr) minmax(90px, 0.78fr);
  gap: 7px;
}}
.toggle-pill {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 33px;
  padding: 0 10px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--glass-ctrl);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: transform 0.2s var(--ease), background-color 0.2s var(--ease), border-color 0.2s var(--ease), color 0.2s var(--ease);
}}
.toggle-pill[aria-pressed="true"] {{
  background: var(--accent-soft);
  border-color: var(--accent);
  font-weight: 600;
}}
.toggle-pill[aria-pressed="true"]::before {{
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 1px;
  background: var(--accent);
  flex-shrink: 0;
}}
.toggle-pill[data-env][aria-pressed="true"] {{
  background: var(--surface);
  border-style: dashed;
  border-color: var(--warn);
  color: var(--warn);
}}
.toggle-pill[data-env][aria-pressed="true"]::before {{ background: var(--warn); }}
.toggle-pill[data-env][aria-pressed="true"] .key-tag {{ color: var(--warn); border-color: var(--warn); }}
.key-tag {{
  font-family: var(--f-mono);
  font-size: 10px;
  color: var(--muted);
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  padding: 0 4px;
  line-height: 1.35;
}}
.key-note {{
  margin: 3px 0 0;
  min-height: 16px;
  padding: 1px 8px;
  font-size: 11px;
  color: var(--muted);
  background: transparent;
  border-left: 2px solid var(--line-strong);
  border-radius: 2px;
  display: flex;
  align-items: center;
  gap: 4px;
}}
.key-note.is-active {{
  color: var(--ink);
  background: var(--surface-alt);
  border-left-color: var(--warn);
}}
.key-note code {{ font-family: var(--f-mono); color: var(--ink); font-size: 10.5px; }}
@media (hover: hover) {{
  .toggle-pill:hover {{
    background: var(--surface-alt);
    border-color: var(--accent);
    transform: translateY(-1px);
  }}
  .toggle-pill[aria-pressed="true"]:hover {{
    background: color-mix(in oklch, var(--accent-soft) 68%, var(--accent) 32%);
    border-color: var(--accent-deep);
    color: var(--ink);
    box-shadow: 0 2px 8px oklch(0.32 0.08 172 / 0.16);
  }}
  .toggle-pill[aria-pressed="true"]:hover::before {{ background: var(--accent-deep); }}
  .toggle-pill[aria-pressed="true"]:hover .key-tag {{ color: var(--accent-deep); border-color: var(--accent-deep); }}
  .toggle-pill[data-env][aria-pressed="true"]:hover {{
    background: var(--surface-alt);
    border-style: dashed;
    border-color: var(--warn);
    color: var(--warn);
  }}
  .toggle-pill[data-env][aria-pressed="true"]:hover::before {{ background: var(--warn); }}
  .toggle-pill[data-env][aria-pressed="true"]:hover .key-tag {{ color: var(--warn); border-color: var(--warn); }}
}}
.toggle-pill:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.toggle-pill:active {{ transform: scale(0.98); }}

/* Full-width parameters row */
.params-grid {{
  display: grid;
  grid-template-columns: repeat(3, minmax(84px, 0.65fr)) minmax(160px, 1fr) minmax(240px, 1.8fr);
  gap: 6px 14px;
  margin-top: 5px;
  padding-top: 5px;
  border-top: 1px solid var(--line);
}}
.param {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
.param label {{ font-size: 11.5px; font-weight: 600; color: var(--ink); }}
.param input, .param select {{
  width: 100%;
  min-height: 32px;
  padding: 0 10px;
  font-family: var(--f-mono);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  background: var(--glass-ctrl);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  box-shadow: inset 0 1px 0 var(--glass-rim-hi);
}}
.param input[type="email"] {{ font-family: var(--f-sans); }}
.select-wrap {{ position: relative; }}
.select-wrap select {{ appearance: none; padding-right: 28px; cursor: pointer; }}
.select-wrap::after {{
  content: "";
  position: absolute;
  right: 11px;
  top: 50%;
  width: 6px;
  height: 6px;
  border-right: 1.6px solid var(--ink);
  border-bottom: 1.6px solid var(--ink);
  transform: translateY(-65%) rotate(45deg);
  pointer-events: none;
}}
.param input:focus-visible, .param select:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-color: var(--accent);
}}
.param-note {{ font-size: 11px; color: var(--muted); line-height: 1.28; }}

/* Options + primary CTA row */
.submit-bar {{
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 6px 16px;
  margin-top: 5px;
  padding-top: 5px;
  border-top: 1px solid var(--line);
}}
.active-summary {{
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}}
.options-row {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, auto));
  gap: 8px 20px;
}}
.opt-toggle {{
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 34px;
  padding: 0 8px;
  border: none;
  border-radius: var(--r);
  background: transparent;
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: transform 0.2s var(--ease), background-color 0.2s var(--ease);
}}
.opt-box {{
  width: 15px;
  height: 15px;
  border: 1.5px solid var(--line-strong);
  border-radius: 2px;
  background: var(--ground);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: background-color 0.2s var(--ease), border-color 0.2s var(--ease);
}}
.opt-toggle[aria-pressed="true"] .opt-box {{
  background: var(--accent);
  border-color: var(--accent);
}}
.opt-toggle[aria-pressed="true"] .opt-box::after {{
  content: "";
  width: 8px;
  height: 4px;
  border-left: 1.8px solid var(--accent-fg);
  border-bottom: 1.8px solid var(--accent-fg);
  transform: translateY(-1px) rotate(-45deg);
}}
@media (hover: hover) {{
  .opt-toggle:hover {{ background: var(--surface-alt); transform: translateY(-1px); }}
  .opt-toggle:hover .opt-box {{ border-color: var(--accent); }}
}}
.opt-toggle:focus-visible {{
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  background: var(--surface-alt);
}}
.opt-toggle:active {{ transform: scale(0.98); }}
.cta-group {{ display: inline-flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 10px; margin-left: auto; }}
.desktop-hint {{ display: inline-flex; align-items: center; gap: 3px; font-size: 11px; color: var(--muted); }}
kbd {{
  font-family: var(--f-mono);
  font-size: 10.5px;
  padding: 2px 5px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  background: var(--ground);
  color: var(--ink);
  line-height: 1.2;
}}
.search-status {{ font-family: var(--f-mono); font-size: 11.5px; color: var(--muted); font-variant-numeric: tabular-nums; min-height: 16px; line-height: 16px; }}
.search-status:empty {{ visibility: hidden; }}

/* Continuous Calibrated Pipeline Track (pre-search) */
.pipeline-ledger {{
  margin-top: 6px;
}}
.ledger-head {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 6px 14px;
  margin-bottom: 3px;
}}
.ledger-head h2 {{
  margin: 0;
  font-family: var(--f-display);
  font-size: clamp(1.02rem, 0.96rem + 0.3vw, 1.18rem);
  font-weight: 500;
  letter-spacing: -0.02em;
}}
.ledger-head span {{ font-size: 11.5px; color: var(--muted); }}
.pipeline-ledger .glossary {{ margin: 5px 0 0; }}
.pipeline-ledger .glossary summary {{ min-height: 32px; font-size: 11.5px; }}
.pipeline-track {{
  overflow: hidden;
}}
.track-axis {{
  position: relative;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: 4px 14px 4px;
  background: var(--glass-ctrl);
  border-bottom: 1px solid var(--line);
}}
.track-axis::before {{
  content: "";
  position: absolute;
  left: 28px;
  right: 28px;
  top: 50%;
  height: 1px;
  background: var(--line-strong);
}}
.track-stop {{
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: fit-content;
  padding-right: 8px;
  background: transparent;
  font-family: var(--f-mono);
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
}}
.track-dot {{
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--accent);
  border: 1.5px solid var(--surface);
  display: inline-block;
}}
.infographic-flow {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}}
.info-node {{
  padding: 5px 13px 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  border-right: 1px solid var(--line);
  transition: background-color 0.2s var(--ease), box-shadow 0.2s var(--ease);
}}
.info-node.is-active {{ background: var(--accent-soft); box-shadow: inset 0 2px 0 var(--accent); }}
.track-stop.is-active {{ color: var(--ink); }}
.track-stop.is-active .track-dot {{ transform: scale(1.3); background: var(--warn); }}
.info-node:last-child {{ border-right: none; }}
.info-top {{
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 11px;
}}
.info-stat-wrap {{ display: flex; align-items: baseline; gap: 6px; }}
.info-stat-sub {{
  display: inline;
  font-family: var(--f-sans);
  font-size: 11px;
  font-weight: 500;
  color: var(--muted);
  text-align: left;
}}
.info-icon {{
  width: 24px;
  height: 24px;
  color: var(--accent);
  flex-shrink: 0;
}}
.info-stat {{
  font-family: var(--f-sans);
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  line-height: 1;
}}
.node-step {{
  display: none;
  font-family: var(--f-mono);
  font-size: 10.5px;
  font-weight: 700;
  color: var(--accent);
  letter-spacing: 0.04em;
  margin-bottom: 2px;
}}
.info-node h3 {{
  margin: 1px 0 0;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: -0.01em;
}}
.info-node p {{
  margin: 0;
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.3;
}}
.info-reveal .info-node {{
  animation: node-rise 0.22s var(--ease) both;
  animation-delay: calc(var(--i, 0) * 30ms);
}}
.info-reveal .info-icon {{
  animation: icon-pop 0.22s var(--ease) both;
  animation-delay: calc(var(--i, 0) * 30ms + 20ms);
}}
@keyframes node-rise {{
  from {{ opacity: 0; transform: translateY(10px); }}
  to {{ opacity: 1; transform: translateY(0); }}
}}
@keyframes icon-pop {{
  0% {{ transform: scale(0.75); opacity: 0; }}
  65% {{ transform: scale(1.08); opacity: 1; }}
  100% {{ transform: scale(1); opacity: 1; }}
}}
@keyframes line-draw {{
  from {{ stroke-dashoffset: 28; }}
  to {{ stroke-dashoffset: 0; }}
}}

/* Full-width glossary disclosure band */
.glossary {{
  margin: 7px 0 9px;
  padding: 0;
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(16px) saturate(160%);
  backdrop-filter: blur(16px) saturate(160%);
  border: 1px solid var(--glass-border);
  border-radius: var(--r-sm);
  box-shadow: 0 6px 20px oklch(0.20 0.04 175 / 0.06), inset 0 1px 0 var(--glass-rim-hi);
  overflow: hidden;
}}
.glossary summary {{
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  color: var(--accent);
  list-style: none;
  display: flex;
  width: 100%;
  min-height: 34px;
  padding: 0 12px;
  align-items: center;
  gap: 6px;
}}
.glossary summary::-webkit-details-marker {{ display: none; }}
.glossary summary::before {{ content: "+"; font-family: var(--f-mono); font-size: 13px; }}
.glossary[open] summary::before {{ content: "−"; }}
.glossary summary:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; border-radius: 2px; }}
.glossary dl {{
  margin: 0 12px 8px;
  padding-top: 6px;
  border-top: 1px solid var(--line);
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 5px 16px;
  font-size: 11px;
  color: var(--muted);
}}
.glossary-item {{ display: flex; flex-direction: column; gap: 2px; }}
.glossary dt {{ font-family: var(--f-mono); color: var(--ink); font-weight: 600; }}
.glossary dd {{ margin: 0; line-height: 1.4; }}

/* Error banner */
.error-banner {{
  margin-top: 16px;
  padding: 12px 16px;
  background: var(--err-soft);
  color: var(--err);
  border: 1px solid var(--err);
  border-radius: var(--r);
  font-size: 13px;
  font-weight: 500;
}}

/* Results summary & funnel */
.results-section {{ margin-top: 8px; }}
.summary-grid {{
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 10px;
  align-items: stretch;
  margin-bottom: 5px;
}}
.panel {{ padding: 8px 14px; display: flex; flex-direction: column; }}
.why-band {{
  margin: 0 0 6px;
  padding: 6px 14px;
  font-size: 12px;
  line-height: 1.44;
  color: var(--muted);
}}
.why-band strong {{ color: var(--ink); font-weight: 600; }}
.phrase-warn {{
  display: inline-block;
  margin: 0 2px;
  padding: 0 6px;
  border: 1px dashed var(--warn);
  border-radius: 2px;
  color: var(--warn);
  font-family: var(--f-mono);
  font-size: 11px;
  font-weight: 600;
}}
.inline-refine-btn {{
  margin-left: 6px;
  padding: 1px 7px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  background: var(--surface);
  color: var(--ink);
  font-family: var(--f-mono);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.16s var(--ease), color 0.16s var(--ease), border-color 0.16s var(--ease), transform 0.16s var(--ease);
}}
@media (hover: hover) {{
  .inline-refine-btn:hover {{ background: var(--ink); color: var(--ground); border-color: var(--ink); transform: translateY(-1px); }}
}}
.inline-refine-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.rationale {{
  margin: 0;
  font-size: 12px;
  line-height: 1.44;
  color: var(--muted);
}}
.rationale strong {{ color: var(--ink); font-weight: 600; }}
.panel-policy {{ grid-column: 1 / 7; }}
.panel-diag {{ grid-column: 7 / 13; }}
.panel h2 {{
  margin: 0 0 6px;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
}}
.sub-h2 {{ margin-top: 8px !important; }}
.kv {{
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 12px;
  margin: 0;
  font-size: 13px;
}}
.kv dt {{ color: var(--muted); }}
.kv dd {{
  margin: 0;
  font-family: var(--f-mono);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  text-align: right;
}}
.weight-bar {{ display: flex; height: 8px; border-radius: 2px; overflow: hidden; margin: 11px 0 7px; background: var(--surface-alt); }}
.w-rel {{ background: var(--accent); }}
.w-imp {{ background: var(--impact); }}
.w-rec {{ background: var(--recency); }}
.legend-row {{
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 12px;
  color: var(--muted);
  font-family: var(--f-mono);
  font-variant-numeric: tabular-nums;
}}
.legend-item {{ display: inline-flex; align-items: center; gap: 5px; }}
.swatch {{ width: 8px; height: 8px; border-radius: 2px; display: inline-block; flex-shrink: 0; }}
.anchors {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.anchor-chip {{
  padding: 2px 8px;
  border-radius: var(--r);
  background: var(--accent-soft);
  border: 1px solid var(--accent);
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}}
.funnel-bars {{ display: grid; gap: 4px; }}
.funnel-row {{
  display: grid;
  grid-template-columns: 104px 1fr 34px;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}}
.funnel-row span {{ color: var(--muted); }}
.funnel-row strong {{ font-family: var(--f-mono); text-align: right; font-variant-numeric: tabular-nums; }}
.funnel-track {{ height: 7px; background: var(--surface-alt); border-radius: 2px; overflow: hidden; }}
.funnel-fill {{
  height: 100%;
  background: linear-gradient(in oklch, var(--accent), var(--accent-deep));
  transform-origin: left center;
  transition: transform 0.65s var(--ease);
}}
.funnel-fill-drop {{ background: var(--warn); }}
.list {{ list-style: none; padding: 0; margin: 0; font-size: 12.5px; }}
.list li {{
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 2px 0;
  border-bottom: 1px solid var(--line);
}}
.list li:last-child {{ border-bottom: none; }}
.list strong {{ font-family: var(--f-mono); font-size: 12px; font-variant-numeric: tabular-nums; }}

/* Bibliographic Index Rows */
.papers-head {{
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px 16px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--ink);
}}
.papers-head-left {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 14px; }}
.papers-head h2 {{
  margin: 0;
  font-family: var(--f-display);
  font-size: var(--t-lg);
  font-weight: 500;
}}
.papers-sub {{ font-size: 12px; color: var(--muted); }}
.sort-bar {{ display: inline-flex; flex-wrap: wrap; align-items: center; gap: 5px; }}
.sort-label {{ font-size: 11.5px; color: var(--muted); margin-right: 2px; }}
.sort-btn {{
  min-height: 26px;
  padding: 0 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
  background: var(--surface);
  color: var(--ink);
  font-family: var(--f-mono);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.18s var(--ease), background-color 0.18s var(--ease), border-color 0.18s var(--ease), color 0.18s var(--ease);
}}
.sort-btn[aria-pressed="true"] {{ background: var(--accent); border-color: var(--accent); color: var(--accent-fg); }}
@media (hover: hover) {{
  .sort-btn:hover {{ background: var(--surface-alt); border-color: var(--accent); transform: translateY(-1px); }}
  .sort-btn[aria-pressed="true"]:hover {{ background: var(--accent-deep); border-color: var(--accent-deep); color: var(--accent-fg); transform: translateY(-1px); box-shadow: 0 3px 10px oklch(0.32 0.08 172 / 0.30); }}
}}
.sort-btn:active {{ transform: scale(0.97); }}
.sort-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.copy-chip {{
  min-height: 32px;
  padding: 0 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
  background: var(--surface);
  color: var(--ink);
  font-family: var(--f-mono);
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.18s var(--ease), background-color 0.18s var(--ease), border-color 0.18s var(--ease), color 0.18s var(--ease);
}}
.q-chip.is-matched {{
  background: var(--accent-soft);
  border-color: var(--accent);
  font-weight: 600;
}}
mark.q-match {{
  background: transparent;
  color: inherit;
  text-decoration: underline dotted var(--accent);
  text-underline-offset: 3px;
  text-decoration-thickness: 1px;
  text-decoration-skip-ink: auto;
  padding: 0;
}}
@media (hover: hover) {{
  .copy-chip:hover {{
    background: var(--ink);
    border-color: var(--ink);
    color: var(--ground);
    transform: translateY(-1px);
    box-shadow: 0 3px 10px oklch(0.18 0.02 170 / 0.18);
  }}
}}
.copy-chip:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
.venue-name {{ font-style: italic; }}
#papers-list, .glass-sheet {{
  background: var(--glass-bg);
  -webkit-backdrop-filter: blur(16px) saturate(160%);
  backdrop-filter: blur(16px) saturate(160%);
  border: 1px solid var(--glass-border);
  border-radius: var(--r);
  box-shadow: var(--glass-shadow), inset 0 1px 0 var(--glass-rim-hi);
  overflow: hidden;
  margin-top: 8px;
}}
.paper-row {{
  display: grid;
  grid-template-columns: 42px minmax(0, 1fr) 84px;
  gap: 8px 16px;
  padding: 11px 14px;
  background: transparent;
  border-bottom: 1px solid var(--line);
  border-left: 2px solid transparent;
  align-items: start;
  transition: background-color 0.2s var(--ease), border-left-color 0.2s var(--ease);
}}
.paper-row:last-child {{ border-bottom: none; }}
.paper-row:focus-within {{ background: var(--glass-ctrl); border-left-color: var(--accent); }}
.paper-row.is-highlighted {{ background: var(--glass-ctrl); border-left-color: var(--accent); }}
.paper-row.is-pulsed {{ box-shadow: inset 0 0 0 1px var(--accent); }}
.paper-row.animate-in {{
  animation: node-rise 0.22s var(--ease) both;
  animation-delay: calc(var(--i, 0) * 20ms);
}}
@media (hover: hover) {{
  .paper-row:hover {{ background: var(--glass-ctrl); border-left-color: var(--accent); }}
  .paper-row:hover mark.match {{ background: var(--accent); color: var(--accent-fg); border-bottom-color: var(--accent-deep); }}
}}
.paper-row.is-highlighted mark.match, .paper-row:focus-within mark.match {{
  background: var(--accent);
  color: var(--accent-fg);
  border-bottom-color: var(--accent-deep);
}}
.paper-rank {{
  font-family: var(--f-mono);
  font-size: 13px;
  font-weight: 700;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  padding-top: 3px;
}}
.paper-body h3 {{
  margin: 0 0 4px;
  font-family: var(--f-display);
  font-size: clamp(1.04rem, 0.98rem + 0.32vw, 1.22rem);
  font-weight: 600;
  line-height: 1.26;
}}
.paper-authors {{
  margin: 0 0 4px;
  font-size: 12.5px;
  color: var(--muted);
  font-weight: 500;
}}
.paper-meta {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}}
.meta-tail {{ display: inline-flex; align-items: center; gap: 7px; white-space: nowrap; }}
.anchor-badge {{
  padding: 0 5px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  font-family: var(--f-mono);
  font-size: 10.5px;
  color: var(--ink);
  background: var(--surface-alt);
}}
.anchor-badge.is-full {{ border-color: var(--accent); background: var(--accent-soft); font-weight: 600; }}
.meta-nowrap {{ white-space: nowrap; }}
.paper-snippet {{
  margin: 7px 0 0;
  max-width: 72ch;
  font-size: 13.5px;
  line-height: 1.5;
  color: var(--ink);
}}
mark.match {{
  background: var(--accent-soft);
  color: var(--ink);
  padding: 0 2px 1px;
  border-radius: 2px;
  border-bottom: 1.5px solid var(--accent);
  font-weight: 600;
  transition: background-color 0.18s var(--ease), color 0.18s var(--ease);
}}
.source-tag {{
  display: inline-block;
  padding: 0 6px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  font-family: var(--f-mono);
  font-size: 11px;
  color: var(--ink);
  line-height: 1.5;
  white-space: nowrap;
}}
.paper-detail-grid {{
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(240px, 0.85fr);
  gap: 8px 22px;
  align-items: end;
  margin-top: 5px;
}}
.paper-metrics {{
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 5px;
  font-size: 12px;
  color: var(--muted);
}}
.paper-metrics strong {{ font-family: var(--f-mono); color: var(--ink); font-variant-numeric: tabular-nums; }}
.score-bars {{ display: grid; gap: 3px; width: 100%; max-width: 320px; margin-top: 0; justify-self: end; }}
.sbar-row {{
  display: grid;
  grid-template-columns: 74px 1fr 34px;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  color: var(--muted);
}}
.sbar {{ height: 5px; background: var(--surface-alt); border-radius: 2px; overflow: hidden; }}
.sbar-fill {{ height: 100%; }}
.sbar-relevance {{ background: var(--accent); }}
.sbar-impact {{ background: var(--impact); }}
.sbar-recency {{ background: var(--recency); }}
.paper-links {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }}
.no-pdf-note {{ font-size: 12px; color: var(--muted); }}
.paper-score {{ text-align: right; }}
.paper-score strong {{
  display: block;
  font-family: var(--f-mono);
  font-size: 20px;
  font-weight: 700;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}}
.paper-score span {{ font-size: 11px; color: var(--muted); }}
.empty-state {{
  padding: 36px 20px;
  text-align: center;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 14px;
}}

/* Footer */
footer {{ border-top: 1px solid var(--glass-border); padding-block: 6px; font-size: 11.5px; color: var(--muted); background: var(--glass-bg); }}
.footer-inner {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 20px; }}
.mono-inline {{ font-family: var(--f-mono); font-variant-numeric: tabular-nums; }}
.mobile-snap-note {{
  display: inline-flex;
  align-items: center;
  margin: 0 0 6px;
  padding: 1px 7px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r);
  background: transparent;
  font-family: var(--f-mono);
  font-size: 10.5px;
  color: var(--muted);
  letter-spacing: 0.03em;
}}
.hidden {{ display: none !important; }}

/* Responsive */
@media (max-width: 960px) {{
  .hero-copy, .hero-plate {{ grid-column: 1 / -1; }}
  .sources-grid {{ grid-template-columns: 1fr; }}
  .params-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  .params-grid .param-emb {{ grid-column: 1 / 4; }}
  .params-grid .param-wide {{ grid-column: 1 / -1; }}
  .options-row {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .track-axis {{ display: none; }}
  .node-step {{ display: inline-block; }}
  .infographic-flow {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .info-node {{ border-bottom: 1px solid var(--line); }}
  .info-node:nth-child(2n) {{ border-right: none; }}
  .panel-policy, .panel-diag {{ grid-column: 1 / -1; }}
}}

@media (max-width: 960px) and (min-width: 641px) {{
  .hero-plate {{ width: 100%; max-width: none; }}
  .params-grid {{ grid-template-columns: repeat(6, minmax(0, 1fr)); }}
  .params-grid .param {{ grid-column: span 2; }}
  .params-grid .param-emb {{ grid-column: 1 / 3; }}
  .params-grid .param-wide {{ grid-column: 3 / 7; }}
  .options-row {{ grid-template-columns: repeat(4, minmax(0, 1fr)); width: 100%; gap: 6px 10px; }}
  .cta-group {{ width: 100%; justify-content: flex-end; margin-left: 0; padding-top: 6px; border-top: 1px solid var(--line); }}
  .pipeline-ledger {{ margin-top: 22px; }}
}}

@media (max-width: 640px) {{
  .loopback-note {{ display: none; }}
  .topbar-inner {{ min-height: 48px; gap: 8px; }}
  .topbar-inner.has-results {{ flex-wrap: wrap; padding-block: 6px; row-gap: 6px; }}
  .topbar-inner.has-results .top-right {{ width: 100%; justify-content: flex-end; }}
  .top-right {{ gap: 6px; }}
  .topbar .btn {{ padding: 0 9px; font-size: 12px; gap: 5px; }}
  .ledger-head {{ flex-direction: column; gap: 2px; }}
  .field-label {{ flex-direction: column; gap: 2px; }}
  .infographic-flow {{ grid-template-columns: 1fr; }}
  .info-node {{ border-right: none; border-bottom: 1px solid var(--line); }}
  .info-node:last-child {{ border-bottom: none; }}
  .samples {{ flex-direction: column; align-items: stretch; gap: 6px; }}
  .sample-row {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }}
  .sample-btn {{ justify-content: center; white-space: nowrap; font-size: 11.5px; min-height: 36px; padding: 4px 6px; }}
  .chip-row {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .chip-row-keys {{ grid-template-columns: 1fr; }}
  .params-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }}
  .params-grid .param-emb, .params-grid .param-wide {{ grid-column: 1 / -1; }}
  .submit-bar {{ display: flex; flex-direction: column; align-items: stretch; gap: 8px; }}
  .options-row {{
    grid-template-columns: repeat(2, minmax(0, 1fr));
    width: 100%;
    gap: 6px 8px;
    margin-top: 2px;
  }}
  .opt-toggle {{ padding-inline: 4px; }}
  .active-summary {{ display: none; }}
  .cta-group {{
    display: flex;
    width: 100%;
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    margin-left: 0;
    padding-top: 6px;
    border-top: 1px solid var(--line);
  }}
  .cta-group .btn-primary, .cta-group .btn {{ width: 100%; min-height: 46px; }}
  .desktop-hint {{ display: none; }}
  textarea {{ min-height: 80px; }}
  .paper-row {{
    grid-template-columns: auto 1fr;
    gap: 5px 10px;
    padding: 13px 12px;
  }}
  .paper-rank {{ grid-row: 1; grid-column: 1; padding-top: 0; align-self: baseline; }}
  .paper-score {{
    grid-row: 1;
    grid-column: 2;
    justify-self: end;
    display: inline-flex;
    align-items: baseline;
    gap: 5px;
    text-align: right;
  }}
  .paper-score strong {{ display: inline; font-size: 16px; }}
  .paper-row .paper-body {{ grid-row: 2; grid-column: 1 / -1; }}
  .paper-body h3 {{ padding-right: 0; margin-top: 0; font-size: 1.05rem; line-height: 1.28; }}
  .paper-detail-grid {{ grid-template-columns: 1fr; gap: 6px; }}
  .score-bars {{ justify-self: start; max-width: 100%; }}
  .paper-meta {{ gap: 3px 8px; font-size: 12.5px; }}
  .paper-snippet {{ font-size: 13px; }}
}}

@media (hover: none) {{ .desktop-hint {{ display: none; }} }}

@media (prefers-reduced-motion: reduce) {{
  html {{ scroll-behavior: auto; transition: none; }}
  *, *::before, *::after {{
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }}
  .orb, .hero-plate-sheen {{ animation: none !important; }}
  .hero-plate-lens {{ filter: none !important; }}
  .info-reveal .info-node, .info-reveal .info-icon, .info-reveal .conn-line,
  .paper-row.animate-in, .paper-dot.animate-in, .ruler-pulse {{ animation: none !important; opacity: 1 !important; transform: none !important; stroke-dashoffset: 0 !important; }}
  .ruler-pulse {{ opacity: 0 !important; }}
  .btn:hover:not(:disabled), .btn-primary:hover:not(:disabled) .btn-arrow,
  .sample-btn:hover, .toggle-pill:hover, .opt-toggle:hover, .hero-plate:hover {{ transform: none !important; }}
}}

@media (prefers-reduced-transparency: reduce) {{
  .glass-backdrop, .hero-plate-lens, .hero-plate-sheen, .plate-frame::after {{ display: none !important; }}
  .plate-frame, .hero-plate, .topbar, .glossary, #papers-list, .glass-sheet, footer {{
    background: var(--surface) !important;
    -webkit-backdrop-filter: none !important;
    backdrop-filter: none !important;
  }}
  .topbar {{ background: var(--ground) !important; }}
}}

@supports not (backdrop-filter: blur(1px)) {{
  .plate-frame, .hero-plate, .topbar, .glossary, #papers-list, .glass-sheet {{
    background: var(--surface);
  }}
}}
"""


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _format_authors(authors: list[str] | None) -> str:
    clean = [str(a).strip() for a in (authors or []) if str(a).strip()]
    if not clean:
        return ""
    if len(clean) <= 3:
        return ", ".join(clean)
    return ", ".join(clean[:3]) + " et al."


def _truncate_words(s: str, limit: int = 44) -> str:
    clean = " ".join(s.split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return (cut if cut else clean[:limit]) + "..."


def _concise_title(topic: str) -> str:
    """Concise, never-truncated-mid-word page title without dangling stopwords."""
    t = _title_case_first(topic)
    if len(t) <= 44:
        return f"Paperfinder: {t}"
    stop = {"in", "of", "on", "for", "and", "or", "the", "a", "an", "to", "with", "during", "by", "at", "from", "into"}
    words = t.split()
    out: list[str] = []
    for w in words:
        if len(" ".join(out + [w])) > 40:
            break
        out.append(w)
    while len(out) > 2 and out[-1].lower().strip(",;:") in stop:
        out.pop()
    return "Paperfinder: " + (" ".join(out) if out else t[:40])


def _title_case_first(s: str) -> str:
    t = s.strip()
    return (t[0].upper() + t[1:]) if t else t


def _plural_papers(n: int) -> str:
    return "1 paper" if n == 1 else f"{n} papers"


def _human_source(name: str) -> str:
    return _SOURCE_META.get(name, (name.replace("_", " ").title(), False, ""))[0]


def _human_filter(name: str) -> str:
    return _FILTER_LABELS.get(name, name.replace("_", " ").capitalize())


def _human_rule(name: str) -> str:
    return _RULE_LABELS.get(name, name.replace("_", " "))


_VENUE_ACRONYMS = frozenset({"NPJ", "PLOS", "IEEE", "ACM", "BMJ", "JAMA", "DNA", "RNA", "PCR", "MRI", "CT", "AI", "ML", "NASA", "ESA", "WHO", "USA", "UK", "EU"})
_VENUE_MINOR = frozenset({"in", "of", "and", "or", "for", "the", "a", "an", "on", "to", "with", "at", "by", "from"})


def _clean_venue(venue: str | None) -> str:
    """Strip trailing city/region suffixes and normalize journal casing safely."""
    raw = " ".join((venue or "").split())
    if not raw:
        return "Unknown venue"
    cleaned = re.sub(r"\s*\([^()]*,[^()]*\)\s*$", "", raw).strip() or raw
    words = cleaned.split()
    out: list[str] = []
    for idx, w in enumerate(words):
        up = w.upper().strip(".,;:")
        if up in _VENUE_ACRONYMS:
            out.append(up + w[len(up):])
        elif w.isupper() and len(w) >= 2:
            out.append(w)
        elif idx > 0 and w.lower() in _VENUE_MINOR:
            out.append(w.lower())
        else:
            out.append(w[0].upper() + w[1:] if len(w) > 1 else w.upper())
    return " ".join(out)


def _format_cites(cites) -> str:
    if cites is None:
        return "Cites n/a"
    n = int(cites)
    return "1 cite" if n == 1 else f"{n:,} cites"


def _snippet(abstract: str | None, limit: int = 195, anchors: list[str] | None = None) -> str:
    if not abstract:
        return ""
    clean = " ".join(abstract.split())
    clean = re.sub(r"^(?:abstract|summary)\s*[:.\-]?\s+", "", clean, flags=re.IGNORECASE)
    if anchors and len(clean) > limit:
        terms = sorted({a.strip() for a in anchors if a and len(a.strip()) >= 3}, key=len, reverse=True)
        if terms:
            m = re.search("|".join(re.escape(t) for t in terms), clean, re.IGNORECASE)
            if m and m.start() > int(limit * 0.65):
                start = max(0, m.start() - 56)
                if start > 0:
                    sp = clean.find(" ", start)
                    start = (sp + 1) if 0 <= sp < m.start() else start
                window = clean[start:start + limit]
                if start + limit < len(clean):
                    window = window.rsplit(" ", 1)[0].rstrip(",;:") + "..."
                return ("..." + window) if start > 0 else window
    return _truncate_words(clean, limit)


def _highlight_anchors_html(
    text_str: str,
    anchors: list[str],
    secondary_terms: list[str] | None = None,
) -> str:
    """Safely highlight anchor phrases (<mark class='match'>) and query words (<mark class='q-match'>)."""
    if not text_str:
        return ""
    pri = sorted({a.strip() for a in (anchors or []) if a and len(a.strip()) >= 3}, key=len, reverse=True)
    pri_set = {p.lower() for p in pri}
    sec = sorted(
        {s.strip() for s in (secondary_terms or []) if s and len(s.strip()) >= 3 and s.strip().lower() not in pri_set},
        key=len,
        reverse=True,
    )
    if not pri and not sec:
        return _esc(text_str)
    all_terms = sorted(pri + sec, key=len, reverse=True)
    pattern = re.compile(r"\b(" + "|".join(re.escape(t) for t in all_terms) + r")\b", re.IGNORECASE)
    parts = pattern.split(text_str)
    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            cls = "match" if part.lower() in pri_set else "q-match"
            out.append(f'<mark class="{cls}">{_esc(part)}</mark>')
        else:
            out.append(_esc(part))
    return "".join(out)


def _head(title: str, description: str, *, canonical_url: str = "", og_image_url: str = "") -> str:
    ld_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "Paperfinder",
        "applicationCategory": "ResearchApplication",
        "operatingSystem": "macOS, Linux, Windows",
        "description": description,
    })
    canonical_tag = f'<link rel="canonical" href="{_esc(canonical_url)}">' if canonical_url else ""
    og_img_tag = (
        f'<meta property="og:image" content="{_esc(og_image_url)}">'
        f'<meta property="og:image:width" content="1200">'
        f'<meta property="og:image:height" content="630">'
        f'<meta name="twitter:image" content="{_esc(og_image_url)}">'
        if og_image_url else ""
    )
    return (
        f'<meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="robots" content="noindex, nofollow">'
        f'<meta name="description" content="{_esc(description)}">'
        f'<meta property="og:type" content="website">'
        f'<meta property="og:title" content="{_esc(title)}">'
        f'<meta property="og:description" content="{_esc(description)}">'
        f'{og_img_tag}'
        f'<meta name="twitter:card" content="summary_large_image">'
        f'{canonical_tag}'
        f'<link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}">'
        f'<title>{_esc(title)}</title>'
        f'<script type="application/ld+json">{ld_json}</script>'
        f'<style>{_CSS}</style>'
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
        'let cur=sessionStorage.getItem("pf-theme")||"auto";'
        'if(modes.indexOf(cur)<0)cur="auto";'
        'function apply(m){'
        'if(m==="auto")document.documentElement.removeAttribute("data-theme");'
        'else document.documentElement.setAttribute("data-theme",m);'
        'if(lbl)lbl.textContent=labels[m];else b.textContent=labels[m];'
        'b.setAttribute("aria-label","Theme: "+labels[m]);'
        'sessionStorage.setItem("pf-theme",m);}'
        'apply(cur);'
        'b.addEventListener("click",function(){cur=modes[(modes.indexOf(cur)+1)%3];apply(cur);});'
        '})();'
    )


def _calibration_svg(
    *,
    noise_floor: float = 0.30,
    target_keep: float | None = None,
    effective_cut: float | None = None,
    paper_sims: list[tuple[int, float]] | None = None,
    animate_dots: bool = False,
    kept_pct: int | None = None,
    dropped_sims: list[float] | None = None,
) -> str:
    """Optical Sieve Calibration Ruler with honest exact-x dots & adaptive vernier loupe."""
    x0, w = 22.0, 376.0
    floor_x = x0 + max(0.0, min(1.0, noise_floor)) * w
    cut_val = noise_floor if effective_cut is None else max(0.0, min(1.0, effective_cut))
    cut_x = x0 + cut_val * w
    keep_x = cut_x
    keep_w = max(8.0, (x0 + w) - keep_x)

    sims_only = [s for _, s in (paper_sims or [])]
    use_loupe = bool(sims_only) and (max(sims_only) - min(sims_only)) < 0.28
    vb_h = 132 if use_loupe else 110

    ticks = []
    tick_y1, tick_y2_maj, tick_y2_min, lbl_y = 54, 66, 60, 79
    for i in range(21):
        val = i / 20.0
        tx = x0 + val * w
        is_major = (i % 5 == 0)
        y2 = tick_y2_maj if is_major else tick_y2_min
        ticks.append(
            f'<line x1="{tx:.1f}" y1="{tick_y1}" x2="{tx:.1f}" y2="{y2}" '
            f'stroke="var(--line-strong)" stroke-width="{1.2 if is_major else 0.8}"/>'
        )
        if is_major and not use_loupe:
            ticks.append(
                f'<text x="{tx:.1f}" y="{lbl_y}" text-anchor="middle" fill="var(--muted)" '
                f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="10.5">{val:.2f}</text>'
            )
        elif is_major and use_loupe and i in (0, 10, 20):
            ticks.append(
                f'<text x="{tx:.1f}" y="{lbl_y - 3}" text-anchor="middle" fill="var(--muted)" '
                f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5">{val:.2f}</text>'
            )

    separated = abs(cut_x - floor_x) >= 34.0
    noise_text = f"noise {noise_floor:.2f}"
    noise_label = (
        f'<text id="ruler-noise-label" x="{max(44.0, min(floor_x, 352.0)):.1f}" y="20" text-anchor="middle" '
        f'fill="var(--muted)" font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" '
        f'opacity="{1 if separated else 0}">{_esc(noise_text)}</text>'
    )

    dropped_ticks = []
    if dropped_sims:
        for ds in dropped_sims:
            sx = x0 + max(0.0, min(1.0, float(ds))) * w
            if sx < cut_x - 1.5:
                dropped_ticks.append(
                    f'<line x1="{sx:.1f}" y1="35" x2="{sx:.1f}" y2="49" '
                    f'stroke="var(--muted)" stroke-width="1" opacity="0.45"/>'
                )

    main_dots = []
    if paper_sims:
        placed_x: list[float] = []
        offsets = (0.0, -4.2, 4.2, -6.5, 6.5)
        for idx, (rank, sim) in enumerate(sorted(paper_sims, key=lambda pair: (pair[1], pair[0]))):
            dx = x0 + max(0.0, min(1.0, sim)) * w
            level = sum(1 for px in placed_x if abs(dx - px) < 5.2)
            dy = max(34.5, min(49.5, 42.0 + offsets[level % len(offsets)]))
            placed_x.append(dx)
            cls = "paper-dot main-dot animate-in" if animate_dots else "paper-dot main-dot"
            main_dots.append(
                f'<circle class="{cls}" style="--i:{idx}" data-rank="{rank}" data-sim="{sim:.3f}" '
                f'cx="{dx:.1f}" cy="{dy:.1f}" r="2.2" fill="var(--accent)" opacity="0.92" '
                f'stroke="var(--surface)" stroke-width="0.6">'
                f'<title>#{rank:02d} similarity {sim:.3f}</title></circle>'
            )

    loupe_svg = ""
    if use_loupe and paper_sims:
        z_lo = max(0.0, (int((min(cut_val, min(sims_only)) - 0.015) * 50) / 50.0))
        z_hi = min(1.0, (int((max(sims_only) + 0.025) * 50 + 0.999) / 50.0))
        if z_hi - z_lo < 0.08:
            z_hi = min(1.0, z_lo + 0.08)
        lx1 = x0 + z_lo * w
        lx2 = x0 + z_hi * w
        l_parts = [
            f'<line x1="{lx1:.1f}" y1="54" x2="{x0:.1f}" y2="82" stroke="var(--accent)" stroke-width="0.9" stroke-dasharray="2.5 2.5" opacity="0.7"/>',
            f'<line x1="{lx2:.1f}" y1="54" x2="{x0 + w:.1f}" y2="82" stroke="var(--accent)" stroke-width="0.9" stroke-dasharray="2.5 2.5" opacity="0.7"/>',
            f'<rect x="{x0:.1f}" y="82" width="{w:.1f}" height="32" rx="2" fill="var(--surface-alt)" stroke="var(--line)" stroke-width="1"/>',
            f'<text x="{x0 + 4:.1f}" y="126" text-anchor="start" fill="var(--muted)" font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5">{z_lo:.2f}</text>',
            f'<text x="{x0 + w * 0.5:.1f}" y="126" text-anchor="middle" fill="var(--accent)" font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" font-weight="600">zoomed similarity ({z_lo:.2f} to {z_hi:.2f})</text>',
            f'<text x="{x0 + w - 4:.1f}" y="126" text-anchor="end" fill="var(--muted)" font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5">{z_hi:.2f}</text>',
        ]
        if z_lo <= cut_val <= z_hi:
            zcx = x0 + ((cut_val - z_lo) / (z_hi - z_lo)) * w
            l_parts.append(f'<line x1="{zcx:.1f}" y1="82" x2="{zcx:.1f}" y2="114" stroke="var(--accent)" stroke-width="1.8"/>')
        l_placed: list[tuple[float, float]] = []
        l_y_rows = (96.0, 88.5, 103.5)
        for idx, (rank, sim) in enumerate(sorted(paper_sims, key=lambda pair: (pair[1], pair[0]))):
            zdx = x0 + ((sim - z_lo) / (z_hi - z_lo)) * w
            zdy = 96.0
            for cand in l_y_rows:
                if all(abs(zdx - px) >= 10.5 or abs(cand - py) >= 7.2 for px, py in l_placed):
                    zdy = cand
                    break
            else:
                zdy = l_y_rows[idx % len(l_y_rows)]
            l_placed.append((zdx, zdy))
            cls = "paper-dot loupe-dot animate-in" if animate_dots else "paper-dot loupe-dot"
            l_parts.append(
                f'<line x1="{zdx:.1f}" y1="114" x2="{zdx:.1f}" y2="{zdy + 3.2:.1f}" stroke="var(--accent)" stroke-width="0.9" opacity="0.5"/>'
                f'<circle class="{cls}" style="--i:{idx}" data-rank="{rank}" data-sim="{sim:.3f}" '
                f'cx="{zdx:.1f}" cy="{zdy:.1f}" r="3.4" fill="var(--accent)" opacity="0.95" '
                f'stroke="var(--surface)" stroke-width="1.0">'
                f'<title>#{rank:02d} similarity {sim:.3f} (stacked vertically when close)</title></circle>'
            )
        loupe_svg = f'<g id="ruler-loupe">{"".join(l_parts)}</g>'
    elif not paper_sims:
        loupe_svg = (
            f'<g id="ruler-loupe-ghost">'
            f'<line x1="{floor_x:.1f}" y1="54" x2="{x0:.1f}" y2="85" stroke="var(--line-strong)" stroke-width="0.8" stroke-dasharray="2.5 2.5" opacity="0.72"/>'
            f'<line x1="{x0 + w * 0.85:.1f}" y1="54" x2="{x0 + w:.1f}" y2="85" stroke="var(--line-strong)" stroke-width="0.8" stroke-dasharray="2.5 2.5" opacity="0.72"/>'
            f'<rect x="{x0:.1f}" y="85" width="{w:.1f}" height="18" rx="2" fill="none" stroke="var(--line-strong)" stroke-width="0.9" stroke-dasharray="3 3" opacity="0.72"/>'
            f'<text x="{x0 + w * 0.5:.1f}" y="97.5" text-anchor="middle" fill="var(--muted)" font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9">zoomed similarity loupe activates after search</text>'
            f'</g>'
        )

    if effective_cut is None:
        label_text = f"noise / floor {noise_floor:.2f}"
        keep_label = "signal band"
        keep_label_x = min(382.0, keep_x + keep_w * 0.5)
    else:
        label_text = f"cut {cut_val:.3f}"
        if kept_pct is not None:
            keep_label = f"{kept_pct}% kept"
        else:
            keep_label = "retained"
        # Place band label cleanly right of dots if space permits
        max_dot_x = (x0 + max(sims_only) * w) if sims_only else keep_x
        keep_label_x = min(368.0, max(max_dot_x + 36.0, keep_x + keep_w * 0.62)) if (x0 + w - max_dot_x) >= 60 else min(380.0, keep_x + keep_w * 0.5)

    return (
        f'<svg id="ruler-svg" class="ruler-svg" viewBox="0 0 420 {vb_h}" role="img" '
        f'aria-label="Adaptive cosine similarity calibration ruler from 0.00 to 1.00">'
        f'<defs><linearGradient id="signal-grad" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="var(--band-a)"/>'
        f'<stop offset="100%" stop-color="var(--band-b)"/>'
        f'</linearGradient></defs>'
        f'<rect x="{x0:.1f}" y="30" width="{w:.1f}" height="24" rx="2" fill="var(--surface-alt)"/>'
        f'<rect id="ruler-noise" x="{x0:.1f}" y="30" width="{max(0.0, floor_x - x0):.1f}" height="24" fill="var(--line)" opacity="0.65"/>'
        f'<rect id="ruler-band" class="ruler-band ruler-band-oklch" x="{keep_x:.1f}" y="30" width="{keep_w:.1f}" height="24"/>'
        f'<line id="ruler-floor" class="ruler-floor" x1="{floor_x:.1f}" y1="22" x2="{floor_x:.1f}" y2="56" stroke="var(--muted)" stroke-width="1.4" stroke-dasharray="3 2"/>'
        f'{noise_label}'
        f'<rect id="ruler-scan" class="ruler-scan" x="{x0 + 18:.1f}" y="30" width="46" height="24" fill="var(--accent)" opacity="0.22"/>'
        f'<g id="ruler-cut-group" class="ruler-cut">'
        f'<line id="ruler-cut-line" x1="{cut_x:.1f}" y1="19" x2="{cut_x:.1f}" y2="56" stroke="var(--accent)" stroke-width="2.2"/>'
        f'<circle id="ruler-pulse" class="ruler-pulse" cx="{cut_x:.1f}" cy="19" r="4.2" fill="none" stroke="var(--accent)" stroke-width="1.3"/>'
        f'<circle id="ruler-cut-dot" cx="{cut_x:.1f}" cy="19" r="3.4" fill="var(--accent)"/>'
        f'</g>'
        f'<g id="ruler-dropped">{"".join(dropped_ticks)}</g>'
        f'<g id="ruler-dots">{"".join(main_dots)}</g>'
        f'<text id="ruler-keep-label" x="{keep_label_x:.1f}" y="45.5" text-anchor="middle" fill="var(--ink)" '
        f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" font-weight="600">{_esc(keep_label)}</text>'
        f'<text id="ruler-cut-label" x="{max(68.0, min(352.0, cut_x)):.1f}" y="10" text-anchor="middle" fill="var(--accent)" '
        f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" font-weight="700">{_esc(label_text)}</text>'
        f'{"".join(ticks)}'
        f'{loupe_svg}'
        f'</svg>'
    )


def _pipeline_infographic_html() -> str:
    """Single continuous calibrated pipeline track sharing the Calibration Plate grammar."""
    icon_extract = (
        '<svg class="info-icon" viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">'
        '<path d="M6 8h24l-9 11v8l-6 3V19L6 8z"/></svg>'
    )
    icon_retrieve = (
        '<svg class="info-icon" viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">'
        '<circle cx="18" cy="18" r="11"/><ellipse cx="18" cy="18" rx="5.5" ry="11"/><line x1="7" y1="18" x2="29" y2="18"/></svg>'
    )
    icon_calibrate = (
        '<svg class="info-icon" viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">'
        '<circle cx="18" cy="18" r="10"/><line x1="18" y1="4" x2="18" y2="11"/><line x1="18" y1="25" x2="18" y2="32"/>'
        '<line x1="4" y1="18" x2="11" y2="18"/><line x1="25" y1="18" x2="32" y2="18"/><circle cx="18" cy="18" r="2.8" fill="currentColor"/></svg>'
    )
    icon_rank = (
        '<svg class="info-icon" viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">'
        '<rect x="6" y="18" width="6" height="12" fill="currentColor" opacity="0.35"/>'
        '<rect x="15" y="12" width="6" height="18" fill="currentColor" opacity="0.65"/>'
        '<rect x="24" y="6" width="6" height="24" fill="currentColor"/></svg>'
    )
    return (
        '<section id="pipeline-ledger" class="pipeline-ledger info-reveal" aria-label="How adaptive filtering works">'
        '<div class="ledger-head">'
        '<h2>How each query calibrates</h2>'
        '<span>Deterministic, auditable, zero LLM required</span>'
        '</div>'
        '<div class="plate-frame pipeline-track">'
        '<div class="track-axis" aria-hidden="true">'
        '<span class="track-stop" data-stage="0"><i class="track-dot"></i>01 / PARSE</span>'
        '<span class="track-stop" data-stage="1"><i class="track-dot"></i>02 / FETCH</span>'
        '<span class="track-stop" data-stage="2"><i class="track-dot"></i>03 / GATE</span>'
        '<span class="track-stop" data-stage="3"><i class="track-dot"></i>04 / RANK</span>'
        '</div>'
        '<div class="infographic-flow">'
        f'<div class="info-node" data-stage="0" style="--i:0"><span class="node-step">01 / PARSE</span><div class="info-top">{icon_extract}'
        '<div class="info-stat-wrap"><span class="info-stat" data-count="50032">50,032</span><span class="info-stat-sub">Zipf terms</span></div></div>'
        '<h3>Extract &amp; role-flag</h3>'
        '<p>Separates entities, methods, and filler, seeding anchors from the static corpus table.</p></div>'
        f'<div class="info-node" data-stage="1" style="--i:1"><span class="node-step">02 / FETCH</span><div class="info-top">{icon_retrieve}'
        '<div class="info-stat-wrap"><span class="info-stat" data-count="4">4</span><span class="info-stat-sub">open APIs</span></div></div>'
        '<h3>Retrieve concurrently</h3>'
        '<p>Queries open indexes in parallel with backoff retries, XML cleanup, and caching.</p></div>'
        f'<div class="info-node" data-stage="2" style="--i:2"><span class="node-step">03 / GATE</span><div class="info-top">{icon_calibrate}'
        '<div class="info-stat-wrap"><span class="info-stat" data-count="3">3</span><span class="info-stat-sub">bounded rules</span></div></div>'
        '<h3>Calibrate &amp; gate</h3>'
        '<p>Recomputes pool IDF, derives floor, mod-z, and IQR cuts, and drops outliers.</p></div>'
        f'<div class="info-node" data-stage="3" style="--i:3"><span class="node-step">04 / RANK</span><div class="info-top">{icon_rank}'
        '<div class="info-stat-wrap"><span class="info-stat" data-count="99" data-suffix="%">99%</span><span class="info-stat-sub">winsorize cap</span></div></div>'
        '<h3>Dedupe &amp; diversify</h3>'
        '<p>Collapses DOI duplicates, winsorizes landmark cites, and diversifies via MMR.</p></div>'
        '</div></div>'
        + _glossary_html()
        + '</section>'
    )


def _glossary_html() -> str:
    return (
        '<details class="glossary">'
        '<summary>Policy glossary</summary>'
        '<dl>'
        '<div class="glossary-item"><dt><span class="rbar-sym">r</span> rarity</dt><dd>Mean pool-IDF rarity of anchor phrases (0 common in pool to 1 highly discriminating).</dd></div>'
        '<div class="glossary-item"><dt>abs floor</dt><dd>Adaptive minimum cosine similarity derived from the pre-gate quantile target.</dd></div>'
        '<div class="glossary-item"><dt>mod-z / IQR</dt><dd>Robust outlier rules using median absolute deviation and interquartile range, clamped safely.</dd></div>'
        '<div class="glossary-item"><dt>clamps</dt><dd>Hard safety bounds preventing extreme thresholds on tiny, narrow, or degenerate pools.</dd></div>'
        '<div class="glossary-item"><dt>winsorize</dt><dd>Caps citations at the 99th percentile so landmark papers stay prominent without hiding peers.</dd></div>'
        '<div class="glossary-item"><dt>MMR</dt><dd>Maximal Marginal Relevance (lambda 0.78) balances relevance against topical diversity.</dd></div>'
        '<div class="glossary-item"><dt>model2vec</dt><dd>Static embedding model (potion-base-8M); degrades cleanly to NumPy TF-IDF if absent.</dd></div>'
        '<div class="glossary-item"><dt>quantile target</dt><dd>Pre-gate similarity quantile used to set abs floor before anchor gating and top cap.</dd></div>'
        '</dl></details>'
    )


def _glass_backdrop_html() -> str:
    """Inline SVG liquid-glass refraction filter + gentle optical caustic orbs (zero network calls)."""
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


def render_404_html() -> bytes:
    """Centered, composed zero-leak 404 calibration plate."""
    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("Paperfinder: Route not indexed", "Requested path does not match the active local Paperfinder session.")}
</head>
<body>
{_glass_backdrop_html()}
<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <span class="loopback-note">127.0.0.1 loopback</span>
  </div>
</header>
<main id="main-content" class="shell" style="display:flex;align-items:center;justify-content:center;padding-block:48px">
  <div class="plate-frame" style="width:100%;max-width:580px;padding:40px 42px">
    <p class="mono-inline" style="color:var(--accent);font-size:12px;font-weight:700;letter-spacing:0.06em;margin:0 0 12px">HTTP 404 / UNINDEXED</p>
    <h1 style="font-family:var(--f-display);font-size:clamp(2.1rem,4vw,2.95rem);margin:0 0 14px;letter-spacing:-0.03em;line-height:1.05">Route not indexed</h1>
    <p style="color:var(--muted);margin:0 0 26px;max-width:44ch">This local session only responds on the private URL opened by your terminal. Check the address printed when Paperfinder launched.</p>
    <svg viewBox="0 0 420 32" aria-hidden="true" style="width:100%;display:block">
      <line x1="0" y1="10" x2="420" y2="10" stroke="var(--line-strong)" stroke-width="1"/>
      <line x1="0" y1="3" x2="0" y2="17" stroke="var(--line-strong)" stroke-width="1.3"/>
      <line x1="105" y1="6" x2="105" y2="14" stroke="var(--line-strong)" stroke-width="1"/>
      <line x1="210" y1="2" x2="210" y2="18" stroke="var(--accent)" stroke-width="1.8"/>
      <line x1="315" y1="6" x2="315" y2="14" stroke="var(--line-strong)" stroke-width="1"/>
      <line x1="420" y1="3" x2="420" y2="17" stroke="var(--line-strong)" stroke-width="1.3"/>
      <text x="0" y="29" fill="var(--muted)" font-family="ui-monospace,Menlo,monospace" font-size="10">0.00</text>
      <text x="210" y="29" text-anchor="middle" fill="var(--accent)" font-family="ui-monospace,Menlo,monospace" font-size="10" font-weight="600">no match on session ruler</text>
      <text x="420" y="29" text-anchor="end" fill="var(--muted)" font-family="ui-monospace,Menlo,monospace" font-size="10">1.00</text>
    </svg>
  </div>
</main>
<footer>
  <div class="shell footer-inner">
    <span>Paperfinder local viewer</span>
    <span>Zero browser tracking or third-party scripts.</span>
  </div>
</footer>
</body>
</html>
"""
    return doc.encode("utf-8")


def render_results_html(
    result,
    token: str,
    explain: bool = False,
    *,
    canonical_url: str = "",
) -> bytes:
    """Server-side rendered live viewer results page for `--topic ... --serve`."""
    data = report.to_dict(result, explain=explain)
    query = data.get("query") or {}
    pol = data.get("policy") or {}
    papers = data.get("papers") or []
    diag = data.get("diagnostics") or {}

    anchor_list = list(pol.get("anchors") or [])
    extras_by_rank = {
        idx: {
            "snippet": _snippet(getattr(p, "abstract", ""), anchors=anchor_list),
            "authors": _format_authors(getattr(p, "authors", None)),
        }
        for idx, p in enumerate(result.papers or [], start=1)
    }

    embedder_raw = str(diag.get("embedder") or "model2vec")
    embedder_label = _EMBEDDER_LABELS.get(embedder_raw, embedder_raw)
    noise_floor = float(config.NOISE_FLOOR.get(embedder_raw, 0.30))
    eff_cut = float(pol.get("effective_cut", noise_floor))
    target_keep = pol.get("target_keep")
    rule_label = _human_rule(str(diag.get("outlier_rule") or "fallback"))
    weights = pol.get("weights") or {}
    w_rel = float(weights.get("relevance", 0.0))
    w_imp = float(weights.get("impact", 0.0))
    w_rec = float(weights.get("recency", 0.0))
    removed = diag.get("removed") or {}
    after_f = int(diag.get("after_filters", 0))
    gate_drop = int(removed.get("anchor_gate", 0))
    out_drop = int(removed.get("topical_outliers", 0))
    dup_drop = int(removed.get("duplicates", 0))
    final_n = int(diag.get("final", len(papers)))
    top_capped = max(0, after_f - gate_drop - out_drop - dup_drop - final_n)
    denom = max(1, after_f)

    kept_corpus = " ".join(
        f"{p.get('title', '')} {getattr(po, 'abstract', '')}"
        for p, po in zip(papers, result.papers or [])
    ).lower()
    query_terms_html = "".join(
        f'<span class="q-chip{" is-matched" if len(t) >= 3 and t.lower() in kept_corpus else ""}">{_esc(t)}</span>'
        for t in str(query.get("retrieval_query") or "").split()
    )

    anchors_html = "".join(
        f'<span class="anchor-chip">{_esc(a)}</span>' for a in anchor_list
    ) or '<span class="field-hint">No anchors (anchor gate disabled)</span>'

    clamps = pol.get("clamps_fired") or []
    clamps_text = ", ".join(_esc(c) for c in clamps) if clamps else "None (within bounds)"

    sources_dict = diag.get("sources") or {}
    total_fetched = sum(int(info.get("returned", 0)) for info in sources_dict.values() if "error" not in info)
    filters_items = f"<li><span>Total fetched</span><strong>{total_fetched}</strong></li>" + (
        "".join(
            f"<li><span>{_esc(_human_filter(k))}</span><strong>{int(v)}</strong></li>"
            for k, v in (diag.get("filters") or {}).items()
        ) or '<li><span>None dropped</span><strong>0</strong></li>'
    )

    def _source_status(info: dict) -> str:
        if "error" in info:
            return "Error: " + str(info["error"])
        cnt = int(info.get("returned", 0))
        if cnt == 0:
            return "0 (no matches)"
        return str(cnt) + (" cached" if info.get("cached") else "")

    sources_items = "".join(
        f'<li><span>{_esc(_human_source(name))}</span><strong>{_esc(_source_status(info))}</strong></li>'
        for name, info in sources_dict.items()
    )

    paper_sims = [(int(r.get("rank", 0)), float(r.get("similarity", 0.0))) for r in papers]
    dropped_sims = list(getattr(result, "dropped_sims", None) or [])
    sim_vals = [s for _, s in paper_sims]
    sim_range_text = f"{min(sim_vals):.3f} to {max(sim_vals):.3f}" if sim_vals else "n/a"
    kept_pct_int = int(round(final_n * 100 / denom)) if after_f else 0
    ret_pct = f"{kept_pct_int}%"
    q_word_list = str(query.get("retrieval_query") or "").split()
    cap_note = f", dropped {top_capped} below top-{final_n} cap" if top_capped else ""
    n_anc = int(pol.get("n_anchors", len(anchor_list)))
    min_h = int(pol.get("min_anchor_hits", 0))
    missed_phrase_notes = []
    if papers and anchor_list:
        for anc in anchor_list:
            anc_low = str(anc).strip().lower()
            if " " in anc_low and anc_low not in kept_corpus:
                missed_phrase_notes.append(f'<span class="phrase-warn">0/{len(papers)} matched exact phrase &ldquo;{_esc(anc)}&rdquo;</span>')
    phrase_note = ("; " + " ".join(missed_phrase_notes) + " (try narrower terms)") if missed_phrase_notes else ""
    rationale_text = (
        f"<strong>Why {eff_cut:.3f}?</strong> "
        f'Pool rarity <span class="rbar-sym">r</span> = {float(pol.get("r_bar", 0.0)):.3f} set '
        f"{_esc(rule_label)} (q = {int(round(float(target_keep or 0) * 100))}%) "
        f"above {noise_floor:.2f}{cap_note}; min hits {min_h}/{n_anc} admits single-anchor matches "
        f"weighted {int(round(w_rel*100))}/{int(round(w_imp*100))}/{int(round(w_rec*100))} (rel/imp/rec){phrase_note}."
    )

    paper_rows: list[str] = []
    for idx, row in enumerate(papers):
        rank = int(row.get("rank", 0))
        title_raw = str(row.get("title", ""))
        title = _highlight_anchors_html(title_raw, anchor_list, q_word_list)
        year_num = row.get("year")
        year = _esc(year_num if year_num is not None else "n/a")
        year_sort = int(year_num) if year_num is not None else -1
        venue = _esc(_clean_venue(row.get("venue")))
        source_label = _esc(_human_source(str(row.get("source") or "")))
        cites = row.get("citations")
        cites_label = _format_cites(cites)
        cites_sort = int(cites) if cites is not None else -1
        sim_val = float(row.get("similarity", 0.0))
        sim = f"{sim_val:.3f}"
        hits = int(row.get("anchor_hits", 0))
        score_val = float(row.get("score", 0.0))
        score = f"{score_val:.3f}"
        extra = extras_by_rank.get(rank, {})
        authors_html = f'<p class="paper-authors">{_esc(extra["authors"])}</p>' if extra.get("authors") else ""
        snip_html = (
            f'<p class="paper-snippet">{_highlight_anchors_html(extra["snippet"], anchor_list, q_word_list)}</p>'
            if extra.get("snippet") else ""
        )

        links: list[str] = []
        pdf_safe = safe_http_url(row.get("pdf_url"))
        if pdf_safe:
            links.append(
                f'<a class="btn btn-pdf" href="{_esc(pdf_safe)}" '
                f'target="_blank" rel="noopener noreferrer">Open PDF</a>'
            )
        doi_raw = row.get("doi")
        if doi_raw:
            doi_url = safe_http_url(f"https://doi.org/{doi_raw}")
            if doi_url:
                links.append(
                    f'<a class="btn" href="{_esc(doi_url)}" '
                    f'target="_blank" rel="noopener noreferrer">DOI</a>'
                )
        url_safe = safe_http_url(row.get("url"))
        if url_safe and not doi_raw:
            links.append(
                f'<a class="btn" href="{_esc(url_safe)}" '
                f'target="_blank" rel="noopener noreferrer">Landing page</a>'
            )
        if not pdf_safe:
            links.append('<span class="no-pdf-note">No direct OA PDF</span>')

        bars_html = ""
        comps = row.get("components")
        if isinstance(comps, dict) and comps:
            segs = []
            for label, key in (("Rel", "relevance"), ("Impact/yr", "impact"), ("Recency", "recency")):
                if key in comps:
                    val = float(comps[key])
                    pct = max(0, min(100, int(round(val * 100))))
                    segs.append(
                        f'<div class="sbar-row"><span>{label}</span>'
                        f'<div class="sbar"><div class="sbar-fill sbar-{key}" style="width:{pct}%"></div></div>'
                        f'<strong class="mono-inline">{val:.2f}</strong></div>'
                    )
            bars_html = f'<div class="score-bars">{"".join(segs)}</div>'

        badge_cls = "anchor-badge is-full" if n_anc and hits >= n_anc else "anchor-badge"
        badge_txt = f"{hits}/{n_anc} anchors" if n_anc else f"{hits} hits"
        paper_rows.append(
            f'<article class="paper-row animate-in" style="--i:{idx}" data-rank="{rank}" '
            f'data-score="{score_val:.6f}" data-sim="{sim_val:.6f}" data-year="{year_sort}" data-cites="{cites_sort}">'
            f'<div class="paper-rank">#{rank:02d}</div>'
            f'<div class="paper-body">'
            f'<h3>{title}</h3>'
            f'{authors_html}'
            f'<p class="paper-meta"><span class="meta-nowrap">{year}</span><span class="venue-name">{venue}</span>'
            f'<span class="meta-tail"><span class="source-tag">{source_label}</span><span class="meta-nowrap">{_esc(cites_label)}</span></span></p>'
            f'{snip_html}'
            f'<div class="paper-detail-grid">'
            f'<div><div class="paper-metrics"><span>Similarity <strong>{sim}</strong></span>'
            f'<span class="{badge_cls}">{_esc(badge_txt)}</span></div>'
            f'<div class="paper-links">{"".join(links)}</div></div>'
            f'{bars_html}'
            f'</div>'
            f'</div>'
            f'<div class="paper-score"><strong>{score}</strong><span>score</span></div>'
            f'</article>'
        )

    papers_html = "\n".join(paper_rows) if paper_rows else (
        '<div class="empty-state">No papers matched after eligibility filtering and adaptive gating.</div>'
    )

    topic_raw = str(query.get("topic", ""))
    topic_display = _title_case_first(topic_raw)
    title_str = _concise_title(topic_display)
    og_img_url = f"{canonical_url}og.png" if canonical_url.endswith("/") else f"/{token}/og.png"
    token_js = json.dumps(token)
    mode_default = f"{pol.get('mode', 'fallback')} / {rule_label}"

    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head(title_str, f"Ranked open-access literature results for {_truncate_words(topic_display, 90)}", canonical_url=canonical_url, og_image_url=og_img_url)}
</head>
<body>
{_glass_backdrop_html()}
<a class="skip-link" href="#main-content">Skip to results</a>
<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <div class="top-right">
      <a class="btn btn-sm" href="/{_esc(token)}/data.json" download="paperfinder-results.json">JSON</a>
      {_theme_btn_html()}
      <button id="close-btn" class="btn btn-stop" type="button">
        <span class="status-dot" aria-hidden="true"></span><span>Stop server</span>
      </button>
    </div>
  </div>
</header>

<main id="main-content" class="shell">
  <section class="hero-grid">
    <div class="hero-copy">
      <p class="mobile-snap-note">Read-only snapshot</p>
      <h1 class="results-h1">{_esc(topic_display)}</h1>
      <p class="hero-lead">Showing {_plural_papers(len(papers))} scored with {_esc(embedder_label)}. Dots on the ruler mark each kept paper's cosine similarity.</p>
      <div class="query-chips" aria-label="Retrieval query terms">{query_terms_html}<button id="copy-query-btn" class="copy-chip" type="button" data-query="{_esc(topic_raw)}">Copy query</button></div>
    </div>
    <div class="plate-frame hero-plate">
      <div class="hero-plate-lens" aria-hidden="true"></div>
      <div class="hero-plate-sheen" aria-hidden="true"></div>
      <div class="plate-head">
        <span class="plate-title">Calibration Plate</span>
        <span id="plate-mode" class="plate-mode">{_esc(mode_default)}</span>
      </div>
      {_calibration_svg(noise_floor=noise_floor, target_keep=target_keep, effective_cut=eff_cut, paper_sims=paper_sims, animate_dots=True, kept_pct=kept_pct_int, dropped_sims=dropped_sims)}
      <div class="plate-metrics">
        <div class="pm" title="Mean pool-IDF rarity of extracted anchor phrases (0 common to 1 rare)"><span><span class="rbar-sym">r</span> rarity</span><strong>{float(pol.get("r_bar", 0.0)):.3f}</strong></div>
        <div class="pm"><span>quantile</span><strong>{_esc("n/a" if target_keep is None else f"{int(round(float(target_keep) * 100))}%")}</strong></div>
        <div class="pm"><span>cut</span><strong>{eff_cut:.3f}</strong></div>
        <div class="pm"><span>min hits</span><strong>{int(pol.get("min_anchor_hits", 0))}/{int(pol.get("n_anchors", 0))}</strong></div>
      </div>
    </div>
  </section>

  <section class="results-section">
    <div id="server-status" class="search-status" aria-live="polite" style="margin-bottom:8px"></div>
    <div class="summary-grid">
      <div class="plate-frame panel panel-policy">
        <h2>Adaptive Policy</h2>
        <dl class="kv">
          <dt>Mode / rarity source</dt><dd>{_esc(pol.get("mode", ""))} / {_esc(pol.get("rarity_source", ""))}</dd>
          <dt>Floor / mod-z / IQR</dt><dd>{float(pol.get("abs_floor", 0.0)):.3f} / {float(pol.get("modz_cut", 0.0)):.2f} / {float(pol.get("iqr_mult", 0.0)):.2f}</dd>
          <dt>Max age window</dt><dd>{int(pol.get("max_age", 30))} yrs</dd>
          <dt>Clamps fired</dt><dd>{clamps_text}</dd>
        </dl>
        <div class="weight-bar" role="img" aria-label="Weights: relevance {w_rel:.2f}, impact {w_imp:.2f}, recency {w_rec:.2f}">
          <div class="w-rel" style="width:{w_rel * 100:.1f}%"></div>
          <div class="w-imp" style="width:{w_imp * 100:.1f}%"></div>
          <div class="w-rec" style="width:{w_rec * 100:.1f}%"></div>
        </div>
        <div class="legend-row">
          <span class="legend-item"><i class="swatch" style="background:var(--accent)"></i>Rel {w_rel:.2f}</span>
          <span class="legend-item"><i class="swatch" style="background:var(--impact)"></i>Impact {w_imp:.2f}</span>
          <span class="legend-item"><i class="swatch" style="background:var(--recency)"></i>Recency {w_rec:.2f}</span>
        </div>
        <h2 class="sub-h2">Anchor phrases</h2>
        <div class="anchors">{anchors_html}</div>
        <h2 class="sub-h2">Sources</h2>
        <ul class="list">{sources_items}</ul>
      </div>

      <div class="plate-frame panel panel-diag">
        <h2>Retrieval Funnel</h2>
        <div class="funnel-bars">
          <div class="funnel-row"><span>Eligible pool</span><div class="funnel-track"><div class="funnel-fill" style="width:100%"></div></div><strong>{after_f}</strong></div>
          <div class="funnel-row"><span>Anchor drop</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(gate_drop * 100 / denom)))}%"></div></div><strong>{gate_drop}</strong></div>
          <div class="funnel-row"><span>Outlier drop</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(out_drop * 100 / denom)))}%"></div></div><strong>{out_drop}</strong></div>
          <div class="funnel-row"><span>Deduped</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(dup_drop * 100 / denom)))}%"></div></div><strong>{dup_drop}</strong></div>
          {f'<div class="funnel-row"><span>Top-{final_n} cap trim</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(top_capped * 100 / denom)))}%"></div></div><strong>{top_capped}</strong></div>' if top_capped else ''}
          <div class="funnel-row"><span>Final ranked</span><div class="funnel-track"><div class="funnel-fill" style="width:{min(100, int(round(final_n * 100 / denom)))}%"></div></div><strong>{final_n}</strong></div>
        </div>
        <h2 class="sub-h2">Filter Drops</h2>
        <ul class="list">{filters_items}</ul>
        <h2 class="sub-h2">Ranking Spec</h2>
        <dl class="kv">
          <dt>Embedder</dt><dd>{_esc(embedder_label)}</dd>
          <dt>Kept similarity</dt><dd>{_esc(sim_range_text)}</dd>
          <dt>Pool retention</dt><dd>{final_n}/{after_f} ({ret_pct})</dd>
          <dt>MMR diversity</dt><dd>lambda {config.MMR_LAMBDA:.2f}</dd>
          <dt>Citation cap</dt><dd>99th pct winsorized</dd>
        </dl>
      </div>
    </div>
    <div class="plate-frame why-band"><p class="rationale">{rationale_text}</p></div>
    {_glossary_html()}

    <div class="papers-head">
      <div class="papers-head-left">
        <h2>Ranked Literature</h2>
        <span class="papers-sub">Rel min-max; Impact/yr avg-tie pct (0-cite ties share mid-rank); Recency 8-yr half-life.</span>
      </div>
      <div class="sort-bar" role="group" aria-label="Sort papers">
        <span class="sort-label">Sort:</span>
        <button class="sort-btn" type="button" data-sort="score" aria-pressed="true">Score</button>
        <button class="sort-btn" type="button" data-sort="sim" aria-pressed="false">Sim</button>
        <button class="sort-btn" type="button" data-sort="year" aria-pressed="false">Year</button>
        <button class="sort-btn" type="button" data-sort="cites" aria-pressed="false">Cites</button>
      </div>
    </div>
    <div id="papers-list">{papers_html}</div>
  </section>
</main>

<footer>
  <div class="shell footer-inner">
    <span>Paperfinder local ephemeral viewer</span>
    <span>Zero browser tracking or third-party scripts.</span>
  </div>
</footer>

<script>
{_theme_script()}
(function() {{
  const token = {token_js};
  const modeDefault = {json.dumps(mode_default)};
  const plateMode = document.getElementById("plate-mode");
  const btn = document.getElementById("close-btn");
  const status = document.getElementById("server-status");

  const rows = Array.from(document.querySelectorAll(".paper-row[data-rank]"));
  rows.forEach(function(row) {{
    const rank = row.getAttribute("data-rank");
    const dots = Array.from(document.querySelectorAll('.paper-dot[data-rank="' + rank + '"]'));
    if (!dots.length) return;
    const on = function() {{
      dots.forEach(function(d) {{
        d.classList.add("is-active");
        if (d.parentNode) d.parentNode.appendChild(d);
      }});
      plateMode.textContent = "#" + String(rank).padStart(2, "0") + " / sim " + (dots[0].getAttribute("data-sim") || "");
    }};
    const off = function() {{
      dots.forEach(function(d) {{ d.classList.remove("is-active"); }});
      plateMode.textContent = modeDefault;
    }};
    row.addEventListener("pointerenter", on);
    row.addEventListener("pointerleave", off);
    row.addEventListener("focusin", on);
    row.addEventListener("focusout", off);
    dots.forEach(function(dot) {{
      dot.addEventListener("pointerenter", function() {{ on(); row.classList.add("is-highlighted"); }});
      dot.addEventListener("pointerleave", function() {{ off(); row.classList.remove("is-highlighted"); }});
      dot.addEventListener("click", function() {{
        row.scrollIntoView({{ behavior: "smooth", block: "center" }});
        row.classList.add("is-pulsed");
        setTimeout(function() {{ row.classList.remove("is-pulsed"); }}, 900);
      }});
    }});
  }});

  const copyBtn = document.getElementById("copy-query-btn");
  if (copyBtn && navigator.clipboard) {{
    copyBtn.addEventListener("click", function() {{
      const q = copyBtn.getAttribute("data-query") || "";
      navigator.clipboard.writeText(q).then(function() {{
        copyBtn.textContent = "Copied";
        setTimeout(function() {{ copyBtn.textContent = "Copy query"; }}, 1400);
      }}).catch(function() {{}});
    }});
  }}

  const pList = document.getElementById("papers-list");
  Array.from(document.querySelectorAll(".sort-btn[data-sort]")).forEach(function(sb) {{
    sb.addEventListener("click", function() {{
      const key = sb.getAttribute("data-sort");
      Array.from(document.querySelectorAll(".sort-btn[data-sort]")).forEach(function(x) {{
        x.setAttribute("aria-pressed", x === sb ? "true" : "false");
      }});
      const sorted = rows.slice().sort(function(a, b) {{
        return Number(b.getAttribute("data-" + key) || -1) - Number(a.getAttribute("data-" + key) || -1);
      }});
      sorted.forEach(function(r) {{ pList.appendChild(r); }});
    }});
  }});

  btn.addEventListener("click", async function() {{
    btn.disabled = true;
    status.textContent = "Stopping local server...";
    try {{
      const res = await fetch("/" + token + "/shutdown", {{ method: "POST" }});
      if (res.ok) {{
        status.textContent = "Server stopped. You can close this tab.";
      }} else {{
        status.textContent = "Stop failed (" + res.status + ").";
        btn.disabled = false;
      }}
    }} catch (_e) {{
      status.textContent = "Server disconnected.";
    }}
  }});
}})();
</script>
</body>
</html>
"""
    return doc.encode("utf-8")


def render_dashboard_html(
    token: str,
    defaults: dict,
    *,
    canonical_url: str = "",
) -> bytes:
    """Interactive Optical Sieve / Calibration Plate search dashboard."""
    enabled_raw = defaults.get("sources") or "arxiv,europepmc,crossref,doaj"
    if isinstance(enabled_raw, str):
        enabled_set = {s.strip().lower() for s in enabled_raw.split(",") if s.strip()}
    else:
        enabled_set = {str(s).strip().lower() for s in enabled_raw if str(s).strip()}

    keyless = [n for n in SOURCE_NAMES if not _SOURCE_META[n][1]]
    keyed = [n for n in SOURCE_NAMES if _SOURCE_META[n][1]]

    def _source_btn(name: str) -> str:
        label, needs_key, env_var = _SOURCE_META[name]
        pressed = "true" if name in enabled_set else "false"
        kbadge = '<span class="key-tag">key</span>' if needs_key else ""
        env_attr = f' data-env="{_esc(env_var)}" title="Requires {env_var} in environment"' if env_var else ""
        return (
            f'<button type="button" class="toggle-pill" data-source="{_esc(name)}" '
            f'aria-pressed="{pressed}"{env_attr}>{_esc(label)}{kbadge}</button>'
        )

    samples_html = "".join(
        f'<button type="button" class="sample-btn" data-topic="{_esc(full)}">{_esc(short)}</button>'
        for short, full in _SAMPLE_TOPICS
    )

    top_val = int(defaults.get("top") or 15)
    per_source_val = int(defaults.get("per_source") or 60)
    max_age_val = "" if defaults.get("max_age") is None else str(int(defaults["max_age"]))
    email_val = _esc(defaults.get("email") or "")
    embedder_val = str(defaults.get("embedder_name") or "auto")
    initial_floor = float(config.NOISE_FLOOR["tfidf" if embedder_val == "tfidf" else "model2vec"])
    oa_pressed = "true" if defaults.get("oa_only") else "false"
    explain_pressed = "true" if defaults.get("explain", True) else "false"
    cache_pressed = "true" if defaults.get("cache") else "false"
    resolve_pressed = "true" if defaults.get("resolve_pdf") else "false"

    emb_options = "".join(
        f'<option value="{_esc(opt)}"{" selected" if opt == embedder_val else ""}>{_esc(label)}</option>'
        for opt, label in (
            ("auto", "Auto (model2vec)"),
            ("model2vec", "model2vec"),
            ("tfidf", "TF-IDF fallback"),
        )
    )
    og_img_url = f"{canonical_url}og.png" if canonical_url.endswith("/") else f"/{token}/og.png"
    token_js = json.dumps(token)
    source_labels_js = json.dumps({k: v[0] for k, v in _SOURCE_META.items()})
    filter_labels_js = json.dumps(_FILTER_LABELS)
    rule_labels_js = json.dumps(_RULE_LABELS)
    noise_floors_js = json.dumps(config.NOISE_FLOOR)

    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("Paperfinder: Search Dashboard", "Local open-access academic paper finder using adaptive keyword-driven rarity and similarity thresholds.", canonical_url=canonical_url, og_image_url=og_img_url)}
</head>
<body>
{_glass_backdrop_html()}
<a class="skip-link" href="#topic-input">Skip to search</a>

<header class="topbar">
  <div id="topbar-inner" class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <div class="top-right">
      <span id="loopback-note" class="loopback-note">127.0.0.1 loopback</span>
      <button id="hdr-edit-btn" class="btn btn-sm hidden" type="button">Edit</button>
      <button id="hdr-new-btn" class="btn btn-sm hidden" type="button">New</button>
      <button id="hdr-json-btn" class="btn btn-sm hidden" type="button">JSON</button>
      {_theme_btn_html()}
      <button id="close-btn" class="btn btn-stop" type="button">
        <span class="status-dot" aria-hidden="true"></span><span>Stop server</span>
      </button>
    </div>
  </div>
</header>

<main id="main-content" class="shell">
  <section id="hero-grid" class="hero-grid" aria-label="Overview and calibration instrument">
    <div class="hero-copy">
      <h1 id="hero-title">Find papers that match your actual question.</h1>
      <p id="hero-lead" class="hero-lead">Search open scholarly indexes locally using adaptive thresholds derived from your query's own rarity, returning legal open-access links.</p>
      <div id="hero-query-chips" class="query-chips hidden" aria-label="Retrieval query terms"></div>
    </div>
    <div id="hero-plate" class="plate-frame hero-plate">
      <div class="hero-plate-lens" aria-hidden="true"></div>
      <div class="hero-plate-sheen" aria-hidden="true"></div>
      <div class="plate-head">
        <span class="plate-title">Calibration Plate</span>
        <span id="plate-mode" class="plate-mode">standby / {_esc(embedder_val)}</span>
      </div>
      {_calibration_svg(noise_floor=initial_floor, target_keep=None, effective_cut=None)}
      <div class="plate-metrics">
        <div class="pm" title="Mean pool-IDF rarity of extracted anchor phrases (0 common to 1 rare)"><span><span class="rbar-sym">r</span> rarity</span><strong id="pm-rbar">pending</strong></div>
        <div class="pm"><span>quantile</span><strong id="pm-keep">15 to 60%</strong></div>
        <div class="pm"><span id="pm-cut-label">floor</span><strong id="pm-floor">{initial_floor:.2f}</strong></div>
        <div class="pm"><span id="pm-hits-label">anchors</span><strong id="pm-anchors">up to 5</strong></div>
      </div>
    </div>
  </section>

  <section id="query-bar" class="plate-frame query-bar hidden" aria-label="Active search controls">
    <div class="query-bar-main">
      <p id="query-bar-sub" class="query-bar-sub"></p>
    </div>
    <div class="query-bar-actions">
      <button id="edit-search-btn" class="btn btn-sm" type="button">Edit search</button>
      <button id="bar-new-btn" class="btn btn-sm" type="button">New search</button>
      <button id="bar-download-btn" class="btn btn-sm" type="button">JSON</button>
    </div>
  </section>

  <section id="instrument-section" class="plate-frame instrument" aria-label="Search controls">
    <form id="search-form" novalidate>
      <div class="field-label">
        <label for="topic-input">Topic summary or research question</label>
        <span class="field-hint">Paste a sentence or full abstract paragraph</span>
      </div>
      <textarea id="topic-input" name="topic" aria-label="Topic summary or research question" placeholder="Example: bone density loss and microgravity in astronauts during long-duration spaceflight"></textarea>

      <div class="samples" aria-label="Sample research questions">
        <span class="samples-label">Try:</span>
        <div class="sample-row">{samples_html}</div>
      </div>

      <div class="sources-grid">
        <div>
          <span class="group-label">Open databases (no key needed)</span>
          <div class="chip-row">{"".join(_source_btn(n) for n in keyless)}</div>
        </div>
        <div>
          <span class="group-label">Optional databases (env API key)</span>
          <div class="chip-row-keys">{"".join(_source_btn(n) for n in keyed)}</div>
          <p id="key-note" class="key-note" aria-live="polite">Select an optional source to view its required environment variable.</p>
        </div>
      </div>

      <div class="params-grid">
        <div class="param">
          <label for="top-input">Top results</label>
          <input id="top-input" name="top" type="number" min="1" max="100" value="{top_val}">
          <span class="param-note">Ranked cap</span>
        </div>
        <div class="param">
          <label for="per-source-input">Per source</label>
          <input id="per-source-input" name="per_source" type="number" min="1" max="200" value="{per_source_val}">
          <span class="param-note">Fetched each</span>
        </div>
        <div class="param">
          <label for="max-age-input">Max age</label>
          <input id="max-age-input" name="max_age" type="number" min="1" max="60" placeholder="auto" value="{_esc(max_age_val)}">
          <span class="param-note">Years, or auto</span>
        </div>
        <div class="param param-emb">
          <label for="embedder-input">Embedder</label>
          <div class="select-wrap">
            <select id="embedder-input" name="embedder">{emb_options}</select>
          </div>
          <span class="param-note">Sets cosine noise floor</span>
        </div>
        <div class="param param-wide">
          <label for="email-input">Contact email (optional)</label>
          <input id="email-input" name="email" type="email" placeholder="you@institution.org" value="{email_val}">
          <span class="param-note">For Crossref polite pool and Unpaywall PDF lookup</span>
        </div>
      </div>

      <div class="submit-bar">
        <div class="options-row">
          <button id="explain-btn" class="opt-toggle" type="button" aria-pressed="{explain_pressed}">
            <span class="opt-box" aria-hidden="true"></span><span>Explain scores</span>
          </button>
          <button id="oa-only-btn" class="opt-toggle" type="button" aria-pressed="{oa_pressed}">
            <span class="opt-box" aria-hidden="true"></span><span>Open access only</span>
          </button>
          <button id="resolve-pdf-btn" class="opt-toggle" type="button" aria-pressed="{resolve_pressed}">
            <span class="opt-box" aria-hidden="true"></span><span>Resolve PDFs</span>
          </button>
          <button id="cache-btn" class="opt-toggle" type="button" aria-pressed="{cache_pressed}">
            <span class="opt-box" aria-hidden="true"></span><span>Cache responses</span>
          </button>
        </div>
        <div class="cta-group">
          <span id="active-summary" class="active-summary">{sum(1 for n in SOURCE_NAMES if n in enabled_set)} APIs active</span>
          <span class="desktop-hint"><kbd>Cmd/Ctrl</kbd>+<kbd>Enter</kbd></span>
          <button id="download-btn" class="btn hidden" type="button">Download JSON</button>
          <button id="new-search-btn" class="btn hidden" type="button">New search</button>
          <button id="search-btn" class="btn btn-primary" type="submit">
            <span>Find Papers</span><span class="btn-arrow" aria-hidden="true">&rarr;</span>
          </button>
        </div>
      </div>
      <div id="search-status" class="search-status" aria-live="polite" style="margin-top:2px">Ready to calibrate across {sum(1 for n in SOURCE_NAMES if n in enabled_set)} open indexes.</div>
    </form>
  </section>

  <div id="error-box" class="error-banner hidden" role="alert"></div>

  <section id="results-section" class="results-section hidden" aria-label="Search results">
    <div id="summary-grid" class="summary-grid"></div>
    <div id="why-slot"></div>
    <div id="glossary-slot"></div>
    <div id="results-list"></div>
  </section>

  {_pipeline_infographic_html()}
</main>

<footer>
  <div class="shell footer-inner">
    <span>Paperfinder local ephemeral dashboard</span>
    <span id="footer-status">Zero browser tracking or third-party scripts.</span>
  </div>
</footer>

<script>
{_theme_script()}
(function() {{
  const token = {token_js};
  const sourceLabels = {source_labels_js};
  const filterLabels = {filter_labels_js};
  const ruleLabels = {rule_labels_js};
  const noiseFloors = {noise_floors_js};
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const form = document.getElementById("search-form");
  const instrumentSection = document.getElementById("instrument-section");
  const queryBar = document.getElementById("query-bar");
  const queryBarSub = document.getElementById("query-bar-sub");
  const editSearchBtn = document.getElementById("edit-search-btn");
  const barNewBtn = document.getElementById("bar-new-btn");
  const barDownloadBtn = document.getElementById("bar-download-btn");
  const heroTitle = document.getElementById("hero-title");
  const heroLead = document.getElementById("hero-lead");
  const heroQueryChips = document.getElementById("hero-query-chips");
  const topbarInner = document.getElementById("topbar-inner");
  const loopbackNote = document.getElementById("loopback-note");
  const hdrEditBtn = document.getElementById("hdr-edit-btn");
  const hdrNewBtn = document.getElementById("hdr-new-btn");
  const hdrJsonBtn = document.getElementById("hdr-json-btn");
  const activeSummary = document.getElementById("active-summary");
  const whySlot = document.getElementById("why-slot");
  const glossarySlot = document.getElementById("glossary-slot");
  const defaultTitle = heroTitle.textContent;
  const defaultLead = heroLead.textContent;
  const topicInput = document.getElementById("topic-input");
  const embedderInput = document.getElementById("embedder-input");
  const heroPlate = document.getElementById("hero-plate");
  const searchBtn = document.getElementById("search-btn");
  const downloadBtn = document.getElementById("download-btn");
  const newSearchBtn = document.getElementById("new-search-btn");
  const searchStatus = document.getElementById("search-status");
  const closeBtn = document.getElementById("close-btn");
  const footerStatus = document.getElementById("footer-status");
  const errorBox = document.getElementById("error-box");
  const keyNote = document.getElementById("key-note");
  const resultsSection = document.getElementById("results-section");
  const summaryGrid = document.getElementById("summary-grid");
  const resultsList = document.getElementById("results-list");
  const pipelineLedger = document.getElementById("pipeline-ledger");
  const plateMode = document.getElementById("plate-mode");
  const pmRbar = document.getElementById("pm-rbar");
  const pmKeep = document.getElementById("pm-keep");
  const pmCutLabel = document.getElementById("pm-cut-label");
  const pmHitsLabel = document.getElementById("pm-hits-label");
  const pmFloor = document.getElementById("pm-floor");
  const pmAnchors = document.getElementById("pm-anchors");
  const rulerSvg = document.getElementById("ruler-svg");
  let lastPayload = null;
  let lastModeText = "";
  let timerId = null;

  function svgEl(tag, attrs) {{
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    if (attrs) Object.keys(attrs).forEach(function(k) {{ n.setAttribute(k, String(attrs[k])); }});
    return n;
  }}

  function cleanVenue(raw) {{
    const s = String(raw || "").trim().replace(/\\s+/g, " ");
    if (!s) return "Unknown venue";
    const c = s.replace(/\\s*\\([^()]*,[^()]*\\)\\s*$/, "").trim() || s;
    const acr = new Set(["NPJ","PLOS","IEEE","ACM","BMJ","JAMA","DNA","RNA","NASA","ESA","WHO","USA","UK","EU"]);
    const minor = new Set(["in","of","and","or","for","the","a","an","on","to","with","at","by","from"]);
    return c.split(" ").map(function(w, i) {{
      const up = w.toUpperCase().replace(/[.,;:]+$/, "");
      if (acr.has(up)) return up + w.slice(up.length);
      if (w.length >= 2 && w === w.toUpperCase()) return w;
      if (i > 0 && minor.has(w.toLowerCase())) return w.toLowerCase();
      return w.charAt(0).toUpperCase() + w.slice(1);
    }}).join(" ");
  }}

  function formatCites(v) {{
    if (v === null || v === undefined) return "Cites n/a";
    const n = Number(v);
    return n === 1 ? "1 cite" : n.toLocaleString("en-US") + " cites";
  }}

  function updateActiveCount() {{
    if (!activeSummary) return;
    const keyless = document.querySelectorAll('.toggle-pill:not([data-env])[aria-pressed="true"]').length;
    const keyedBtns = Array.from(document.querySelectorAll('.toggle-pill[data-env][aria-pressed="true"]'));
    let txt = String(keyless) + (keyless === 1 ? " API active" : " APIs active");
    if (keyedBtns.length === 1) {{
      txt += " \u00b7 " + humanSource(keyedBtns[0].getAttribute("data-source")) + " needs key";
    }} else if (keyedBtns.length > 1) {{
      txt += " \u00b7 " + String(keyedBtns.length) + " need keys";
    }}
    activeSummary.textContent = txt;
  }}

  const _stopWords = new Set(["the","and","for","that","with","this","from","into","over","under","during","about","between","their","using","based","study","paper","papers","find","research","question","effect","effects","analysis"]);
  function updateStandbyPreview() {{
    if (lastPayload) return;
    const floor = embedderInput.value === "tfidf" ? Number(noiseFloors.tfidf || 0.10) : Number(noiseFloors.model2vec || 0.30);
    const raw = (topicInput.value || "").trim();
    const tokens = raw.toLowerCase().split(/[^a-z0-9-]+/).filter(function(w) {{ return w.length >= 3 && !_stopWords.has(w); }});
    const uniq = Array.from(new Set(tokens));
    if (!uniq.length) {{
      pmRbar.textContent = "pending";
      pmKeep.textContent = "15 to 60%";
      pmFloor.textContent = floor.toFixed(2);
      pmAnchors.textContent = "up to 5";
      updateRuler(floor, floor, null, "standby / " + embedderInput.value, null, null, null);
      return;
    }}
    const estAnchors = Math.min(5, Math.max(1, Math.round(uniq.length / 2)));
    const estR = Math.min(0.88, 0.28 + Math.min(uniq.length, 8) * 0.065);
    const estCut = Math.max(floor, Math.min(0.75, floor + (estR - 0.35) * 0.35));
    const estQ = Math.round(Math.max(15, Math.min(60, 60 - estR * 45)));
    pmRbar.textContent = "~" + estR.toFixed(2) + " est";
    pmKeep.textContent = "~" + String(estQ) + "%";
    pmFloor.textContent = estCut.toFixed(3);
    pmAnchors.textContent = "est. " + String(estAnchors);
    updateRuler(floor, estCut, estQ / 100, "preview / " + String(uniq.length) + " terms", null, null, null);
  }}

  function el(tag, className, text) {{
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }}

  function safeUrl(raw) {{
    if (!raw || typeof raw !== "string") return null;
    const s = raw.trim();
    return /^https?:\\/\\//i.test(s) ? s : null;
  }}

  function clear(node) {{ while (node.firstChild) node.removeChild(node.firstChild); }}
  function showError(msg) {{ errorBox.textContent = msg; errorBox.classList.remove("hidden"); }}
  function hideError() {{ errorBox.classList.add("hidden"); errorBox.textContent = ""; }}

  function isPressed(id) {{
    const node = document.getElementById(id);
    return node ? node.getAttribute("aria-pressed") === "true" : false;
  }}

  function humanSource(name) {{ return sourceLabels[name] || String(name || "").replace(/_/g, " "); }}
  function humanFilter(name) {{ return filterLabels[name] || String(name || "").replace(/_/g, " "); }}
  function humanRule(name) {{ return ruleLabels[name] || String(name || "").replace(/_/g, " "); }}
  function pluralPapers(n) {{ return n === 1 ? "1 paper" : n + " papers"; }}

  function countUp(node, target, duration, suffix) {{
    if (reduceMotion) {{
      node.textContent = Number(target).toLocaleString("en-US") + (suffix || "");
      return;
    }}
    const start = performance.now();
    const goal = Number(target);
    function step(now) {{
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      node.textContent = Math.round(goal * eased).toLocaleString("en-US") + (suffix || "");
      if (p < 1) requestAnimationFrame(step);
    }}
    requestAnimationFrame(step);
  }}

  // Animate infographic counters once on load (instant final value under reduced motion)
  if (!reduceMotion && "IntersectionObserver" in window) {{
    const obs = new IntersectionObserver(function(entries) {{
      entries.forEach(function(ent) {{
        if (!ent.isIntersecting) return;
        obs.disconnect();
        Array.from(pipelineLedger.querySelectorAll("[data-count]")).forEach(function(n, idx) {{
          setTimeout(function() {{
            countUp(n, n.getAttribute("data-count"), 280, n.getAttribute("data-suffix") || "");
          }}, idx * 45);
        }});
      }});
    }}, {{ threshold: 0.15 }});
    obs.observe(pipelineLedger);
  }}

  Array.from(document.querySelectorAll(".toggle-pill, .opt-toggle")).forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      const next = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", next ? "true" : "false");
      updateActiveCount();
      const envVar = btn.getAttribute("data-env");
      if (envVar) {{
        if (next) {{
          clear(keyNote);
          keyNote.appendChild(document.createTextNode("Export "));
          keyNote.appendChild(el("code", "", envVar));
          keyNote.appendChild(document.createTextNode(" before running Paperfinder to query " + humanSource(btn.getAttribute("data-source")) + "."));
          keyNote.classList.add("is-active");
        }} else {{
          const activeKey = document.querySelector('.toggle-pill[data-env][aria-pressed="true"]');
          if (activeKey) {{
            clear(keyNote);
            keyNote.appendChild(document.createTextNode("Export "));
            keyNote.appendChild(el("code", "", activeKey.getAttribute("data-env")));
            keyNote.appendChild(document.createTextNode(" before running Paperfinder to query " + humanSource(activeKey.getAttribute("data-source")) + "."));
            keyNote.classList.add("is-active");
          }} else {{
            keyNote.textContent = "Select an optional source to view its required environment variable.";
            keyNote.classList.remove("is-active");
          }}
        }}
      }}
    }});
  }});

  function appendHighlighted(parent, textStr, anchors, secondaryTerms) {{
    const clean = String(textStr || "");
    const pri = (anchors || []).map(function(a) {{ return String(a || "").trim(); }}).filter(function(a) {{ return a.length >= 3; }});
    const priSet = new Set(pri.map(function(a) {{ return a.toLowerCase(); }}));
    const sec = (secondaryTerms || []).map(function(s) {{ return String(s || "").trim(); }}).filter(function(s) {{ return s.length >= 3 && !priSet.has(s.toLowerCase()); }});
    const terms = Array.from(new Set(pri.concat(sec))).sort(function(a, b) {{ return b.length - a.length; }});
    if (!terms.length) {{ parent.appendChild(document.createTextNode(clean)); return; }}
    const escaped = terms.map(function(t) {{ return t.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&"); }});
    const re = new RegExp("\\\\b(" + escaped.join("|") + ")\\\\b", "gi");
    const parts = clean.split(re);
    parts.forEach(function(part, i) {{
      if (i % 2 === 1) parent.appendChild(el("mark", priSet.has(part.toLowerCase()) ? "match" : "q-match", part));
      else if (part) parent.appendChild(document.createTextNode(part));
    }});
  }}

  function updateRuler(floorVal, cutVal, targetKeep, modeText, papers, keptPct, droppedSims) {{
    const x0 = 22, w = 376;
    const fClamped = Math.max(0, Math.min(1, Number(floorVal)));
    const cClamped = Math.max(0, Math.min(1, Number(cutVal)));
    const floorX = x0 + fClamped * w;
    const cutX = x0 + cClamped * w;
    const keepW = Math.max(8, (x0 + w) - cutX);

    const hasPapers = Array.isArray(papers) && papers.length > 0;
    const simsOnly = hasPapers ? papers.map(function(p) {{ return Math.max(0, Math.min(1, Number(p.similarity || 0))); }}) : [];
    const useLoupe = hasPapers && (Math.max.apply(null, simsOnly) - Math.min.apply(null, simsOnly)) < 0.28;
    const vbH = useLoupe ? 132 : 110;

    rulerSvg.setAttribute("viewBox", "0 0 420 " + String(vbH));
    clear(rulerSvg);

    const defs = svgEl("defs");
    const grad = svgEl("linearGradient", {{ id: "signal-grad", x1: "0%", y1: "0%", x2: "100%", y2: "0%" }});
    grad.appendChild(svgEl("stop", {{ offset: "0%", "stop-color": "var(--band-a)" }}));
    grad.appendChild(svgEl("stop", {{ offset: "100%", "stop-color": "var(--band-b)" }}));
    defs.appendChild(grad);
    rulerSvg.appendChild(defs);

    rulerSvg.appendChild(svgEl("rect", {{ x: x0, y: 30, width: w, height: 24, rx: 2, fill: "var(--surface-alt)" }}));
    rulerSvg.appendChild(svgEl("rect", {{ id: "ruler-noise", x: x0, y: 30, width: Math.max(0, floorX - x0).toFixed(1), height: 24, fill: "var(--line)", opacity: "0.65" }}));
    rulerSvg.appendChild(svgEl("rect", {{ id: "ruler-band", class: "ruler-band ruler-band-oklch", x: cutX.toFixed(1), y: 30, width: keepW.toFixed(1), height: 24 }}));
    rulerSvg.appendChild(svgEl("line", {{ id: "ruler-floor", class: "ruler-floor", x1: floorX.toFixed(1), y1: 22, x2: floorX.toFixed(1), y2: 56, stroke: "var(--muted)", "stroke-width": "1.4", "stroke-dasharray": "3 2" }}));

    if (Math.abs(cutX - floorX) >= 34) {{
      const nt = svgEl("text", {{ id: "ruler-noise-label", x: Math.max(44, Math.min(floorX, 352)).toFixed(1), y: 20, "text-anchor": "middle", fill: "var(--muted)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5" }});
      nt.textContent = "noise " + fClamped.toFixed(2);
      rulerSvg.appendChild(nt);
    }}

    rulerSvg.appendChild(svgEl("rect", {{ id: "ruler-scan", class: "ruler-scan", x: (x0 + 18).toFixed(1), y: 30, width: 46, height: 24, fill: "var(--accent)", opacity: "0.22" }}));

    const cutG = svgEl("g", {{ id: "ruler-cut-group", class: "ruler-cut" }});
    cutG.appendChild(svgEl("line", {{ id: "ruler-cut-line", x1: cutX.toFixed(1), y1: 19, x2: cutX.toFixed(1), y2: 56, stroke: "var(--accent)", "stroke-width": "2.2" }}));
    cutG.appendChild(svgEl("circle", {{ id: "ruler-pulse", class: "ruler-pulse", cx: cutX.toFixed(1), cy: 19, r: 4.2, fill: "none", stroke: "var(--accent)", "stroke-width": "1.3" }}));
    cutG.appendChild(svgEl("circle", {{ id: "ruler-cut-dot", cx: cutX.toFixed(1), cy: 19, r: 3.4, fill: "var(--accent)" }}));
    rulerSvg.appendChild(cutG);

    const dropG = svgEl("g", {{ id: "ruler-dropped" }});
    if (Array.isArray(droppedSims)) {{
      droppedSims.forEach(function(ds) {{
        const sx = x0 + Math.max(0, Math.min(1, Number(ds))) * w;
        if (sx < cutX - 1.5) {{
          dropG.appendChild(svgEl("line", {{ x1: sx.toFixed(1), y1: 35, x2: sx.toFixed(1), y2: 49, stroke: "var(--muted)", "stroke-width": "1", opacity: "0.45" }}));
        }}
      }});
    }}
    rulerSvg.appendChild(dropG);

    const dotsG = svgEl("g", {{ id: "ruler-dots" }});
    if (hasPapers) {{
      const sorted = papers.slice().sort(function(a, b) {{
        return Number(a.similarity || 0) - Number(b.similarity || 0) || Number(a.rank || 0) - Number(b.rank || 0);
      }});
      const placed = [];
      const off = [0, -4.2, 4.2, -6.5, 6.5];
      sorted.forEach(function(p, idx) {{
        const sim = Math.max(0, Math.min(1, Number(p.similarity || 0)));
        const dx = x0 + sim * w;
        const lvl = placed.filter(function(px) {{ return Math.abs(dx - px) < 5.2; }}).length;
        const dy = Math.max(34.5, Math.min(49.5, 42 + off[lvl % off.length]));
        placed.push(dx);
        const c = svgEl("circle", {{ class: reduceMotion ? "paper-dot main-dot" : "paper-dot main-dot animate-in", "data-rank": p.rank, "data-sim": sim.toFixed(3), cx: dx.toFixed(1), cy: dy.toFixed(1), r: "2.6", fill: "var(--accent)", opacity: "0.92", stroke: "var(--surface)", "stroke-width": "0.7" }});
        c.style.setProperty("--i", String(idx));
        const t = svgEl("title"); t.textContent = "#" + String(p.rank).padStart(2, "0") + " similarity " + sim.toFixed(3);
        c.appendChild(t);
        dotsG.appendChild(c);
      }});
    }}
    rulerSvg.appendChild(dotsG);

    const maxDotX = hasPapers ? (x0 + Math.max.apply(null, simsOnly) * w) : cutX;
    const keepLabelText = (!hasPapers && targetKeep === null)
      ? "signal band"
      : (keptPct !== null && keptPct !== undefined ? String(keptPct) + "% kept" : "retained");
    const keepLabelX = hasPapers && (x0 + w - maxDotX >= 60)
      ? Math.min(368, Math.max(maxDotX + 36, cutX + keepW * 0.62))
      : Math.min(380, cutX + keepW * 0.5);
    const kt = svgEl("text", {{ id: "ruler-keep-label", x: keepLabelX.toFixed(1), y: 45.5, "text-anchor": "middle", fill: "var(--ink)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5", "font-weight": "600" }});
    kt.textContent = keepLabelText;
    rulerSvg.appendChild(kt);

    const ct = svgEl("text", {{ id: "ruler-cut-label", x: Math.max(68, Math.min(352, cutX)).toFixed(1), y: 10, "text-anchor": "middle", fill: "var(--accent)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5", "font-weight": "700" }});
    ct.textContent = (!hasPapers && targetKeep === null) ? "noise / floor " + fClamped.toFixed(2) : "cut " + cClamped.toFixed(3);
    rulerSvg.appendChild(ct);

    for (let i = 0; i <= 20; i++) {{
      const val = i / 20;
      const tx = x0 + val * w;
      const isMaj = (i % 5 === 0);
      rulerSvg.appendChild(svgEl("line", {{ x1: tx.toFixed(1), y1: 54, x2: tx.toFixed(1), y2: isMaj ? 66 : 60, stroke: "var(--line-strong)", "stroke-width": isMaj ? "1.2" : "0.8" }}));
      if (isMaj && (!useLoupe || i === 0 || i === 10 || i === 20)) {{
        const lt = svgEl("text", {{ x: tx.toFixed(1), y: useLoupe ? 76 : 79, "text-anchor": "middle", fill: "var(--muted)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": useLoupe ? "9.5" : "10.5" }});
        lt.textContent = val.toFixed(2);
        rulerSvg.appendChild(lt);
      }}
    }}

    if (useLoupe) {{
      const zLo = Math.max(0, Math.floor((Math.min(cClamped, Math.min.apply(null, simsOnly)) - 0.015) * 50) / 50);
      let zHi = Math.min(1, Math.ceil((Math.max.apply(null, simsOnly) + 0.025) * 50) / 50);
      if (zHi - zLo < 0.08) zHi = Math.min(1, zLo + 0.08);
      const lx1 = x0 + zLo * w, lx2 = x0 + zHi * w;
      const loupeG = svgEl("g", {{ id: "ruler-loupe" }});
      loupeG.appendChild(svgEl("line", {{ x1: lx1.toFixed(1), y1: 54, x2: x0, y2: 82, stroke: "var(--accent)", "stroke-width": "0.9", "stroke-dasharray": "2.5 2.5", opacity: "0.7" }}));
      loupeG.appendChild(svgEl("line", {{ x1: lx2.toFixed(1), y1: 54, x2: x0 + w, y2: 82, stroke: "var(--accent)", "stroke-width": "0.9", "stroke-dasharray": "2.5 2.5", opacity: "0.7" }}));
      loupeG.appendChild(svgEl("rect", {{ x: x0, y: 82, width: w, height: 32, rx: 2, fill: "var(--surface-alt)", stroke: "var(--line)", "stroke-width": "1" }}));
      const tLo = svgEl("text", {{ x: x0 + 4, y: 126, "text-anchor": "start", fill: "var(--muted)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5" }}); tLo.textContent = zLo.toFixed(2); loupeG.appendChild(tLo);
      const tMid = svgEl("text", {{ x: x0 + w * 0.5, y: 126, "text-anchor": "middle", fill: "var(--accent)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5", "font-weight": "600" }}); tMid.textContent = "zoomed similarity (" + zLo.toFixed(2) + " to " + zHi.toFixed(2) + ")"; loupeG.appendChild(tMid);
      const tHi = svgEl("text", {{ x: x0 + w - 4, y: 126, "text-anchor": "end", fill: "var(--muted)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9.5" }}); tHi.textContent = zHi.toFixed(2); loupeG.appendChild(tHi);
      if (zLo <= cClamped && cClamped <= zHi) {{
        const zcx = x0 + ((cClamped - zLo) / (zHi - zLo)) * w;
        loupeG.appendChild(svgEl("line", {{ x1: zcx.toFixed(1), y1: 82, x2: zcx.toFixed(1), y2: 114, stroke: "var(--accent)", "stroke-width": "1.8" }}));
      }}
      const lPlaced = [];
      const lRows = [96, 88.5, 103.5];
      const lSorted = papers.slice().sort(function(a, b) {{
        return Number(a.similarity || 0) - Number(b.similarity || 0) || Number(a.rank || 0) - Number(b.rank || 0);
      }});
      lSorted.forEach(function(p, idx) {{
        const sim = Math.max(0, Math.min(1, Number(p.similarity || 0)));
        const zdx = x0 + ((sim - zLo) / (zHi - zLo)) * w;
        let zdy = 96;
        for (let oi = 0; oi < lRows.length; oi++) {{
          const cyCand = lRows[oi];
          if (lPlaced.every(function(pt) {{ return Math.abs(zdx - pt[0]) >= 10.5 || Math.abs(cyCand - pt[1]) >= 7.2; }})) {{
            zdy = cyCand; break;
          }}
        }}
        lPlaced.push([zdx, zdy]);
        loupeG.appendChild(svgEl("line", {{ x1: zdx.toFixed(1), y1: 114, x2: zdx.toFixed(1), y2: (zdy + 3.2).toFixed(1), stroke: "var(--accent)", "stroke-width": "0.9", opacity: "0.5" }}));
        const c = svgEl("circle", {{ class: reduceMotion ? "paper-dot loupe-dot" : "paper-dot loupe-dot animate-in", "data-rank": p.rank, "data-sim": sim.toFixed(3), cx: zdx.toFixed(1), cy: zdy.toFixed(1), r: "3.4", fill: "var(--accent)", opacity: "0.95", stroke: "var(--surface)", "stroke-width": "1.0" }});
        c.style.setProperty("--i", String(idx));
        const t = svgEl("title"); t.textContent = "#" + String(p.rank).padStart(2, "0") + " similarity " + sim.toFixed(3) + " (stacked vertically when close)";
        c.appendChild(t);
        loupeG.appendChild(c);
      }});
      rulerSvg.appendChild(loupeG);
    }} else if (!hasPapers) {{
      const gG = svgEl("g", {{ id: "ruler-loupe-ghost" }});
      gG.appendChild(svgEl("line", {{ x1: floorX.toFixed(1), y1: 54, x2: x0, y2: 85, stroke: "var(--line-strong)", "stroke-width": "0.8", "stroke-dasharray": "2.5 2.5", opacity: "0.72" }}));
      gG.appendChild(svgEl("line", {{ x1: (x0 + w * 0.85).toFixed(1), y1: 54, x2: x0 + w, y2: 85, stroke: "var(--line-strong)", "stroke-width": "0.8", "stroke-dasharray": "2.5 2.5", opacity: "0.72" }}));
      gG.appendChild(svgEl("rect", {{ x: x0, y: 85, width: w, height: 18, rx: 2, fill: "none", stroke: "var(--line-strong)", "stroke-width": "0.9", "stroke-dasharray": "3 3", opacity: "0.72" }}));
      const gt = svgEl("text", {{ x: x0 + w * 0.5, y: 97.5, "text-anchor": "middle", fill: "var(--muted)", "font-family": "ui-monospace,SF Mono,Menlo,monospace", "font-size": "9" }});
      gt.textContent = "zoomed similarity loupe activates after search";
      gG.appendChild(gt);
      rulerSvg.appendChild(gG);
    }}

    plateMode.textContent = modeText;
    lastModeText = modeText;
  }}

  embedderInput.addEventListener("change", updateStandbyPreview);
  topicInput.addEventListener("input", updateStandbyPreview);

  Array.from(document.querySelectorAll(".sample-btn")).forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      topicInput.value = btn.getAttribute("data-topic") || "";
      topicInput.focus();
      updateStandbyPreview();
      searchStatus.textContent = "Sample loaded. Select Find Papers to calibrate.";
    }});
  }});

  function resetSearch() {{
    topicInput.value = "";
    lastPayload = null;
    heroTitle.textContent = defaultTitle;
    heroTitle.classList.remove("results-h1");
    heroLead.textContent = defaultLead;
    clear(heroQueryChips);
    heroQueryChips.classList.add("hidden");
    queryBar.classList.add("hidden");
    instrumentSection.classList.remove("hidden");
    resultsSection.classList.add("hidden");
    pipelineLedger.classList.remove("hidden");
    downloadBtn.classList.add("hidden");
    newSearchBtn.classList.add("hidden");
    if (topbarInner) topbarInner.classList.remove("has-results");
    if (loopbackNote) loopbackNote.classList.remove("hidden");
    if (hdrEditBtn) hdrEditBtn.classList.add("hidden");
    if (hdrNewBtn) hdrNewBtn.classList.add("hidden");
    if (hdrJsonBtn) hdrJsonBtn.classList.add("hidden");
    clear(whySlot);
    const floor = embedderInput.value === "tfidf" ? Number(noiseFloors.tfidf || 0.10) : Number(noiseFloors.model2vec || 0.30);
    updateRuler(floor, floor, null, "standby / " + embedderInput.value, null, null, null);
    if (pmCutLabel) pmCutLabel.textContent = "floor";
    if (pmHitsLabel) pmHitsLabel.textContent = "anchors";
    pmRbar.textContent = "pending";
    pmKeep.textContent = "15 to 60%";
    pmFloor.textContent = floor.toFixed(2);
    pmAnchors.textContent = "up to 5";
    searchStatus.textContent = "";
    hideError();
    topicInput.focus();
  }}
  newSearchBtn.addEventListener("click", resetSearch);
  barNewBtn.addEventListener("click", resetSearch);
  editSearchBtn.addEventListener("click", function() {{
    instrumentSection.classList.remove("hidden");
    queryBar.classList.add("hidden");
    topicInput.focus();
  }});

  function addKv(dl, k, v) {{ dl.appendChild(el("dt", "", k)); dl.appendChild(el("dd", "", v)); }}
  function addLi(ul, k, v) {{ const li = el("li"); li.appendChild(el("span", "", k)); li.appendChild(el("strong", "", v)); ul.appendChild(li); }}

  function addFunnel(box, label, count, denom, isDrop) {{
    const row = el("div", "funnel-row");
    row.appendChild(el("span", "", label));
    const track = el("div", "funnel-track");
    const fill = el("div", "funnel-fill" + (isDrop ? " funnel-fill-drop" : ""));
    const ratio = Math.min(1, Number(count) / denom);
    fill.style.width = Math.round(ratio * 100) + "%";
    if (!reduceMotion) {{
      fill.style.transform = "scaleX(0)";
      requestAnimationFrame(function() {{
        requestAnimationFrame(function() {{ fill.style.transform = "scaleX(1)"; }});
      }});
    }}
    track.appendChild(fill);
    row.appendChild(track);
    const num = el("strong", "", "0");
    if (reduceMotion) num.textContent = String(count);
    else countUp(num, count, 600, "");
    row.appendChild(num);
    box.appendChild(row);
  }}

  function addLegend(box, colorVar, text) {{
    const item = el("span", "legend-item");
    const sw = el("i", "swatch");
    sw.style.background = colorVar;
    item.appendChild(sw);
    item.appendChild(document.createTextNode(text));
    box.appendChild(item);
  }}

  function renderResults(data, elapsedText) {{
    clear(summaryGrid);
    clear(whySlot);
    clear(glossarySlot);
    clear(resultsList);
    const query = data.query || {{}};
    const pol = data.policy || {{}};
    const diag = data.diagnostics || {{}};
    const papers = data.papers || [];
    const emb = diag.embedder || "model2vec";
    const embLabel = emb === "tfidf" ? "TF-IDF" : emb;
    const floorVal = Number(noiseFloors[emb] || 0.30);
    const cutVal = Number(pol.effective_cut !== undefined ? pol.effective_cut : floorVal);
    const tKeep = pol.target_keep === null || pol.target_keep === undefined ? null : Number(pol.target_keep);
    const anchors = pol.anchors || [];
    const rem = diag.removed || {{}};
    const afterF = Number(diag.after_filters || 0);
    const gateDrop = Number(rem.anchor_gate || 0);
    const outDrop = Number(rem.topical_outliers || 0);
    const dupDrop = Number(rem.duplicates || 0);
    const finalCount = Number(diag.final !== undefined ? diag.final : papers.length);
    const topCapped = Math.max(0, afterF - gateDrop - outDrop - dupDrop - finalCount);
    const denom = Math.max(1, afterF);
    const keptPct = afterF ? Math.round(finalCount * 100 / denom) : 0;

    const topicStr = String(query.topic || "").trim();
    if (topicStr) {{
      heroTitle.textContent = topicStr.charAt(0).toUpperCase() + topicStr.slice(1);
      heroTitle.classList.add("results-h1");
    }}
    heroLead.textContent = "Showing " + pluralPapers(papers.length) + " scored with " + embLabel + ". Dots on the ruler mark each kept paper's cosine similarity.";
    clear(heroQueryChips);
    const keptText = papers.map(function(p) {{ return String(p.title || "") + " " + String(p.snippet || ""); }}).join(" ").toLowerCase();
    const qTokens = String(query.retrieval_query || "").split(/\\s+/).filter(Boolean);
    qTokens.forEach(function(tok) {{
      const matched = tok.length >= 3 && keptText.indexOf(tok.toLowerCase()) >= 0;
      heroQueryChips.appendChild(el("span", matched ? "q-chip is-matched" : "q-chip", tok));
    }});
    const liveCopy = el("button", "copy-chip", "Copy query");
    liveCopy.type = "button";
    liveCopy.addEventListener("click", function() {{
      if (navigator.clipboard) navigator.clipboard.writeText(topicStr).then(function() {{
        liveCopy.textContent = "Copied";
        setTimeout(function() {{ liveCopy.textContent = "Copy query"; }}, 1400);
      }}).catch(function() {{}});
    }});
    heroQueryChips.appendChild(liveCopy);
    heroQueryChips.classList.remove("hidden");

    queryBar.classList.add("hidden");
    instrumentSection.classList.add("hidden");
    if (topbarInner) topbarInner.classList.add("has-results");
    if (loopbackNote) loopbackNote.classList.add("hidden");
    if (hdrEditBtn) hdrEditBtn.classList.remove("hidden");
    if (hdrNewBtn) hdrNewBtn.classList.remove("hidden");
    if (hdrJsonBtn) hdrJsonBtn.classList.remove("hidden");

    updateRuler(floorVal, cutVal, tKeep, (pol.mode || "adaptive") + " / " + humanRule(diag.outlier_rule || emb), papers, keptPct, data._dropped_sims || []);
    if (pmCutLabel) pmCutLabel.textContent = "cut";
    if (pmHitsLabel) pmHitsLabel.textContent = "min hits";
    pmRbar.textContent = Number(pol.r_bar || 0).toFixed(3);
    pmKeep.textContent = tKeep === null ? "n/a" : Math.round(tKeep * 100) + "%";
    pmFloor.textContent = cutVal.toFixed(3);
    pmAnchors.textContent = String(pol.min_anchor_hits || 0) + "/" + String(pol.n_anchors || 0);

    const weights = pol.weights || {{}};
    const wRel = Number(weights.relevance || 0);
    const wImp = Number(weights.impact || 0);
    const wRec = Number(weights.recency || 0);

    const polPanel = el("div", "plate-frame panel panel-policy");
    polPanel.appendChild(el("h2", "", "Adaptive Policy"));
    const dl = el("dl", "kv");
    addKv(dl, "Mode / rarity source", (pol.mode || "?") + " / " + (pol.rarity_source || "?"));
    addKv(dl, "Floor / mod-z / IQR", Number(pol.abs_floor || 0).toFixed(3) + " / " + Number(pol.modz_cut || 0).toFixed(2) + " / " + Number(pol.iqr_mult || 0).toFixed(2));
    addKv(dl, "Max age window", String(pol.max_age || 30) + " yrs");
    const clamps = pol.clamps_fired || [];
    addKv(dl, "Clamps fired", clamps.length ? clamps.join(", ") : "None (within bounds)");
    polPanel.appendChild(dl);

    const wBar = el("div", "weight-bar");
    wBar.setAttribute("role", "img");
    wBar.setAttribute("aria-label", "Weights: relevance " + wRel.toFixed(2) + ", impact " + wImp.toFixed(2) + ", recency " + wRec.toFixed(2));
    const rSeg = el("div", "w-rel"); rSeg.style.width = (wRel * 100).toFixed(1) + "%";
    const iSeg = el("div", "w-imp"); iSeg.style.width = (wImp * 100).toFixed(1) + "%";
    const cSeg = el("div", "w-rec"); cSeg.style.width = (wRec * 100).toFixed(1) + "%";
    wBar.appendChild(rSeg); wBar.appendChild(iSeg); wBar.appendChild(cSeg);
    polPanel.appendChild(wBar);

    const legend = el("div", "legend-row");
    addLegend(legend, "var(--accent)", "Rel " + wRel.toFixed(2));
    addLegend(legend, "var(--impact)", "Impact " + wImp.toFixed(2));
    addLegend(legend, "var(--recency)", "Recency " + wRec.toFixed(2));
    polPanel.appendChild(legend);

    polPanel.appendChild(el("h2", "sub-h2", "Anchor phrases"));
    const anchorBox = el("div", "anchors");
    if (anchors.length) anchors.forEach(function(a) {{ anchorBox.appendChild(el("span", "anchor-chip", a)); }});
    else anchorBox.appendChild(el("span", "field-hint", "No anchors (anchor gate disabled)"));
    polPanel.appendChild(anchorBox);

    polPanel.appendChild(el("h2", "sub-h2", "Sources"));
    const sUl = el("ul", "list");
    const sources = diag.sources || {{}};
    let totalFetched = 0;
    Object.keys(sources).forEach(function(name) {{
      const info = sources[name] || {{}};
      if (!info.error) totalFetched += Number(info.returned || 0);
      const val = info.error
        ? "Error: " + info.error
        : (Number(info.returned || 0) === 0 ? "0 (no matches)" : String(info.returned || 0) + (info.cached ? " cached" : ""));
      addLi(sUl, humanSource(name), val);
    }});
    polPanel.appendChild(sUl);
    summaryGrid.appendChild(polPanel);

    const diagPanel = el("div", "plate-frame panel panel-diag");
    diagPanel.appendChild(el("h2", "", "Retrieval Funnel"));
    const fBars = el("div", "funnel-bars");
    addFunnel(fBars, "Eligible pool", afterF, denom, false);
    addFunnel(fBars, "Anchor drop", gateDrop, denom, true);
    addFunnel(fBars, "Outlier drop", outDrop, denom, true);
    addFunnel(fBars, "Deduped", dupDrop, denom, true);
    if (topCapped > 0) addFunnel(fBars, "Top-" + String(finalCount) + " cap trim", topCapped, denom, true);
    addFunnel(fBars, "Final ranked", finalCount, denom, false);
    diagPanel.appendChild(fBars);

    diagPanel.appendChild(el("h2", "sub-h2", "Filter Drops"));
    const fUl = el("ul", "list");
    addLi(fUl, "Total fetched", String(totalFetched));
    const filters = diag.filters || {{}};
    const fKeys = Object.keys(filters);
    if (fKeys.length) fKeys.forEach(function(k) {{ addLi(fUl, humanFilter(k), String(filters[k])); }});
    else addLi(fUl, "None dropped", "0");
    diagPanel.appendChild(fUl);

    diagPanel.appendChild(el("h2", "sub-h2", "Ranking Spec"));
    const simArr = papers.map(function(p) {{ return Number(p.similarity || 0); }});
    const simRange = simArr.length
      ? Math.min.apply(null, simArr).toFixed(3) + " to " + Math.max.apply(null, simArr).toFixed(3)
      : "n/a";
    const retPct = String(keptPct) + "%";
    const rdl = el("dl", "kv");
    addKv(rdl, "Embedder", embLabel);
    addKv(rdl, "Kept similarity", simRange);
    addKv(rdl, "Pool retention", String(finalCount) + "/" + String(afterF) + " (" + retPct + ")");
    addKv(rdl, "MMR diversity", "lambda {config.MMR_LAMBDA:.2f}");
    addKv(rdl, "Citation cap", "99th pct winsorized");
    diagPanel.appendChild(rdl);

    const nAnc = Number(pol.n_anchors || anchors.length || 0);
    const minHits = Number(pol.min_anchor_hits || 0);
    const missedPhrases = [];
    if (papers.length && anchors.length) {{
      anchors.forEach(function(anc) {{
        const al = String(anc || "").trim().toLowerCase();
        if (al.indexOf(" ") >= 0 && keptText.indexOf(al) < 0) {{
          missedPhrases.push('0/' + String(papers.length) + ' matched exact phrase "' + String(anc) + '"');
        }}
      }});
    }}
    const whyBand = el("div", "plate-frame why-band");
    const rat = el("p", "rationale");
    rat.appendChild(el("strong", "", "Why " + cutVal.toFixed(3) + "? "));
    rat.appendChild(document.createTextNode("Pool rarity "));
    rat.appendChild(el("span", "rbar-sym", "r"));
    rat.appendChild(document.createTextNode(
      " = " + Number(pol.r_bar || 0).toFixed(3) +
      " set " + humanRule(diag.outlier_rule || "fallback") +
      " (q = " + String(Math.round((tKeep || 0) * 100)) + "%) above " +
      floorVal.toFixed(2) +
      (topCapped > 0 ? ", dropped " + String(topCapped) + " below top-" + String(finalCount) + " cap" : "") +
      "; min hits " + String(minHits) + "/" + String(nAnc) + " admits single-anchor matches weighted " +
      String(Math.round(wRel * 100)) + "/" + String(Math.round(wImp * 100)) + "/" + String(Math.round(wRec * 100)) + " (rel/imp/rec)"
    ));
    if (missedPhrases.length) {{
      rat.appendChild(document.createTextNode("; "));
      missedPhrases.forEach(function(mp, idx) {{
        if (idx > 0) rat.appendChild(document.createTextNode(" "));
        rat.appendChild(el("span", "phrase-warn", mp));
      }});
      const refBtn = el("button", "inline-refine-btn", "Edit query");
      refBtn.type = "button";
      refBtn.addEventListener("click", function() {{ instrumentSection.classList.remove("hidden"); topicInput.focus(); }});
      rat.appendChild(refBtn);
    }}
    rat.appendChild(document.createTextNode("."));
    whyBand.appendChild(rat);
    summaryGrid.appendChild(diagPanel);
    whySlot.appendChild(whyBand);

    const gl = el("details", "glossary");
    gl.appendChild(el("summary", "", "Policy glossary"));
    const gdl = el("dl");
    [
      ["r", "rarity", "Mean pool-IDF rarity of anchor phrases (0 common to 1 discriminating)."],
      ["", "abs floor", "Adaptive minimum cosine similarity derived from the pre-gate quantile target."],
      ["", "mod-z / IQR", "Robust outlier rules using MAD and interquartile range, clamped safely."],
      ["", "clamps", "Hard safety bounds preventing extreme thresholds on tiny or degenerate pools."],
      ["", "winsorize", "Caps citations at the 99th percentile so landmarks stay visible without hiding peers."],
      ["", "MMR", "Maximal Marginal Relevance (lambda 0.78) balances relevance against diversity."],
      ["", "model2vec", "Static embedding model (potion-base-8M); degrades cleanly to NumPy TF-IDF if absent."],
      ["", "quantile target", "Pre-gate similarity quantile used to set abs floor before anchor gating and top cap."]
    ].forEach(function(item) {{
      const wrap = el("div", "glossary-item");
      const dt = el("dt");
      if (item[0]) {{ dt.appendChild(el("span", "rbar-sym", item[0])); dt.appendChild(document.createTextNode(" " + item[1])); }}
      else dt.textContent = item[1];
      wrap.appendChild(dt);
      wrap.appendChild(el("dd", "", item[2]));
      gdl.appendChild(wrap);
    }});
    gl.appendChild(gdl);
    glossarySlot.appendChild(gl);

    const head = el("div", "papers-head");
    const hLeft = el("div", "papers-head-left");
    hLeft.appendChild(el("h2", "", "Ranked Literature"));
    hLeft.appendChild(el("span", "papers-sub", "Rel min-max; Impact/yr avg-tie pct (0-cite ties share mid-rank); Recency 8-yr half-life."));
    head.appendChild(hLeft);
    const sortBar = el("div", "sort-bar");
    sortBar.setAttribute("role", "group");
    sortBar.setAttribute("aria-label", "Sort papers");
    sortBar.appendChild(el("span", "sort-label", "Sort:"));
    [["score", "Score"], ["sim", "Sim"], ["year", "Year"], ["cites", "Cites"]].forEach(function(pair, i) {{
      const sb = el("button", "sort-btn", pair[1]);
      sb.type = "button"; sb.setAttribute("data-sort", pair[0]);
      sb.setAttribute("aria-pressed", i === 0 ? "true" : "false");
      sortBar.appendChild(sb);
    }});
    head.appendChild(sortBar);
    resultsList.appendChild(head);

    if (!papers.length) {{
      resultsList.appendChild(el("div", "empty-state", "No papers matched after eligibility filtering and adaptive gating."));
      resultsSection.classList.remove("hidden");
      pipelineLedger.classList.add("hidden");
      return;
    }}

    const cardsWrap = el("div", "glass-sheet");
    const rowNodes = [];
    papers.forEach(function(row, idx) {{
      const art = el("article", reduceMotion ? "paper-row" : "paper-row animate-in");
      art.style.setProperty("--i", String(idx));
      art.setAttribute("data-rank", String(row.rank));
      art.setAttribute("data-score", String(Number(row.score || 0)));
      art.setAttribute("data-sim", String(Number(row.similarity || 0)));
      art.setAttribute("data-year", String(row.year === null || row.year === undefined ? -1 : Number(row.year)));
      art.setAttribute("data-cites", String(row.citations === null || row.citations === undefined ? -1 : Number(row.citations)));

      const dots = Array.from(rulerSvg.querySelectorAll('.paper-dot[data-rank="' + row.rank + '"]'));
      const onHi = function() {{
        dots.forEach(function(d) {{
          d.classList.add("is-active");
          if (d.parentNode) d.parentNode.appendChild(d);
        }});
        plateMode.textContent = "#" + String(row.rank).padStart(2, "0") + " / sim " + Number(row.similarity || 0).toFixed(3);
      }};
      const offHi = function() {{
        dots.forEach(function(d) {{ d.classList.remove("is-active"); }});
        plateMode.textContent = lastModeText;
      }};
      art.addEventListener("pointerenter", onHi);
      art.addEventListener("pointerleave", offHi);
      art.addEventListener("focusin", onHi);
      art.addEventListener("focusout", offHi);
      dots.forEach(function(dot) {{
        dot.addEventListener("pointerenter", function() {{ onHi(); art.classList.add("is-highlighted"); }});
        dot.addEventListener("pointerleave", function() {{ offHi(); art.classList.remove("is-highlighted"); }});
        dot.addEventListener("click", function() {{
          art.scrollIntoView({{ behavior: reduceMotion ? "auto" : "smooth", block: "center" }});
          art.classList.add("is-pulsed");
          setTimeout(function() {{ art.classList.remove("is-pulsed"); }}, 900);
        }});
      }});

      art.appendChild(el("div", "paper-rank", "#" + String(row.rank).padStart(2, "0")));
      const body = el("div", "paper-body");
      const h3 = el("h3");
      appendHighlighted(h3, row.title || "(untitled)", anchors, qTokens);
      body.appendChild(h3);
      if (row.authors) body.appendChild(el("p", "paper-authors", row.authors));

      const meta = el("p", "paper-meta");
      const yr = row.year === null || row.year === undefined ? "n/a" : String(row.year);
      meta.appendChild(el("span", "meta-nowrap", yr));
      meta.appendChild(el("span", "venue-name", cleanVenue(row.venue)));
      const tail = el("span", "meta-tail");
      tail.appendChild(el("span", "source-tag", humanSource(row.source || "")));
      tail.appendChild(el("span", "meta-nowrap", formatCites(row.citations)));
      meta.appendChild(tail);
      body.appendChild(meta);

      if (row.snippet) {{
        const snip = el("p", "paper-snippet");
        appendHighlighted(snip, row.snippet, anchors, qTokens);
        body.appendChild(snip);
      }}

      const detailGrid = el("div", "paper-detail-grid");
      const leftCol = el("div");
      const metrics = el("div", "paper-metrics");
      const simS = el("span", "", "Similarity ");
      simS.appendChild(el("strong", "", Number(row.similarity || 0).toFixed(3)));
      const hCount = Number(row.anchor_hits || 0);
      const bCls = nAnc && hCount >= nAnc ? "anchor-badge is-full" : "anchor-badge";
      const bTxt = nAnc ? String(hCount) + "/" + String(nAnc) + " anchors" : String(hCount) + " hits";
      metrics.appendChild(simS); metrics.appendChild(el("span", bCls, bTxt));
      leftCol.appendChild(metrics);

      const links = el("div", "paper-links");
      const pdfUrl = safeUrl(row.pdf_url);
      if (pdfUrl) {{
        const a = el("a", "btn btn-pdf", "Open PDF");
        a.href = pdfUrl; a.target = "_blank"; a.rel = "noopener noreferrer";
        links.appendChild(a);
      }}
      if (row.doi) {{
        const doiUrl = safeUrl("https://doi.org/" + row.doi);
        if (doiUrl) {{
          const a = el("a", "btn", "DOI");
          a.href = doiUrl; a.target = "_blank"; a.rel = "noopener noreferrer";
          links.appendChild(a);
        }}
      }} else {{
        const landing = safeUrl(row.url);
        if (landing) {{
          const a = el("a", "btn", "Landing page");
          a.href = landing; a.target = "_blank"; a.rel = "noopener noreferrer";
          links.appendChild(a);
        }}
      }}
      if (!pdfUrl) links.appendChild(el("span", "no-pdf-note", "No direct OA PDF"));
      leftCol.appendChild(links);
      detailGrid.appendChild(leftCol);

      if (row.components && typeof row.components === "object") {{
        const bars = el("div", "score-bars");
        [["Rel", "relevance"], ["Impact/yr", "impact"], ["Recency", "recency"]].forEach(function(pair) {{
          const label = pair[0], key = pair[1];
          if (row.components[key] === undefined) return;
          const v = Number(row.components[key]);
          const br = el("div", "sbar-row");
          br.appendChild(el("span", "", label));
          const track = el("div", "sbar");
          const fill = el("div", "sbar-fill sbar-" + key);
          fill.style.width = Math.max(0, Math.min(100, Math.round(v * 100))) + "%";
          track.appendChild(fill);
          br.appendChild(track);
          br.appendChild(el("strong", "mono-inline", v.toFixed(2)));
          bars.appendChild(br);
        }});
        detailGrid.appendChild(bars);
      }}
      body.appendChild(detailGrid);
      art.appendChild(body);

      const scoreBox = el("div", "paper-score");
      scoreBox.appendChild(el("strong", "", Number(row.score || 0).toFixed(3)));
      scoreBox.appendChild(el("span", "", "score"));
      art.appendChild(scoreBox);
      rowNodes.push(art);
      cardsWrap.appendChild(art);
    }});

    Array.from(sortBar.querySelectorAll(".sort-btn")).forEach(function(sb) {{
      sb.addEventListener("click", function() {{
        const key = sb.getAttribute("data-sort");
        Array.from(sortBar.querySelectorAll(".sort-btn")).forEach(function(x) {{
          x.setAttribute("aria-pressed", x === sb ? "true" : "false");
        }});
        const sorted = rowNodes.slice().sort(function(a, b) {{
          return Number(b.getAttribute("data-" + key) || -1) - Number(a.getAttribute("data-" + key) || -1);
        }});
        sorted.forEach(function(r) {{ cardsWrap.appendChild(r); }});
      }});
    }});

    resultsList.appendChild(cardsWrap);
    resultsSection.classList.remove("hidden");
    pipelineLedger.classList.add("hidden");
  }}

  async function runSearch(e) {{
    if (e) e.preventDefault();
    hideError();
    const topic = topicInput.value.trim();
    if (!topic) {{ showError("Enter a topic summary or research question first."); topicInput.focus(); return; }}
    const sources = Array.from(document.querySelectorAll('.toggle-pill[aria-pressed="true"]')).map(function(btn) {{
      return btn.getAttribute("data-source");
    }});
    if (!sources.length) {{ showError("Select at least one open database."); return; }}

    const maxAgeRaw = document.getElementById("max-age-input").value.trim();
    const payload = {{
      topic: topic,
      sources: sources,
      top: Number(document.getElementById("top-input").value || 15),
      per_source: Number(document.getElementById("per-source-input").value || 60),
      max_age: maxAgeRaw ? Number(maxAgeRaw) : null,
      embedder_name: embedderInput.value,
      email: document.getElementById("email-input").value.trim() || null,
      explain: isPressed("explain-btn"),
      oa_only: isPressed("oa-only-btn"),
      resolve_pdf: isPressed("resolve-pdf-btn"),
      cache: isPressed("cache-btn")
    }};

    searchBtn.disabled = true;
    searchBtn.classList.add("is-busy");
    const sbText = searchBtn.querySelector("span");
    const sbArr = searchBtn.querySelector(".btn-arrow");
    if (sbText) sbText.textContent = "Calibrating...";
    if (sbArr) sbArr.style.display = "none";
    heroPlate.classList.add("is-calibrating");
    plateMode.textContent = "fetching / gating...";
    pmRbar.textContent = "live";
    pmAnchors.textContent = "gating...";
    downloadBtn.classList.add("hidden");
    newSearchBtn.classList.add("hidden");
    const setStage = function(idx) {{
      Array.from(document.querySelectorAll("[data-stage]")).forEach(function(elNode) {{
        elNode.classList.toggle("is-active", Number(elNode.getAttribute("data-stage")) === idx);
      }});
    }};
    setStage(1);
    const stageTimer = setTimeout(function() {{ setStage(2); }}, 260);
    const started = Date.now();
    searchStatus.textContent = "Querying open databases...";
    timerId = setInterval(function() {{
      searchStatus.textContent = "Querying open databases... " + ((Date.now() - started) / 1000).toFixed(1) + "s";
    }}, 200);

    try {{
      const res = await fetch("/" + token + "/search", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify(payload)
      }});
      const data = await res.json();
      if (!res.ok) {{
        showError(data.error || ("Search failed (" + res.status + ")."));
        searchStatus.textContent = "Error";
        plateMode.textContent = "error";
        return;
      }}
      lastPayload = data;
      const elapsed = ((Date.now() - started) / 1000).toFixed(1) + "s";
      const paint = function() {{
        renderResults(data, elapsed);
        downloadBtn.classList.remove("hidden");
        newSearchBtn.classList.remove("hidden");
      }};
      if (!reduceMotion && document.startViewTransition) {{
        document.startViewTransition(paint);
      }} else {{
        paint();
      }}
      searchStatus.textContent = "Calibrated and ranked " + pluralPapers((data.papers || []).length) + " in " + elapsed + ".";
      window.scrollTo({{ top: 0, behavior: reduceMotion ? "auto" : "smooth" }});
    }} catch (_err) {{
      showError("Could not reach the local Paperfinder server.");
      searchStatus.textContent = "Disconnected";
      plateMode.textContent = "offline";
    }} finally {{
      clearTimeout(stageTimer);
      setStage(-1);
      if (timerId) {{ clearInterval(timerId); timerId = null; }}
      heroPlate.classList.remove("is-calibrating");
      searchBtn.disabled = false;
      searchBtn.classList.remove("is-busy");
      if (sbText) sbText.textContent = "Find Papers";
      if (sbArr) sbArr.style.display = "";
    }}
  }}

  form.addEventListener("submit", runSearch);
  topicInput.addEventListener("keydown", function(e) {{
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") runSearch(e);
  }});
  function downloadLatest() {{
    if (!lastPayload) return;
    const blob = new Blob([JSON.stringify(lastPayload, null, 2)], {{ type: "application/json" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "paperfinder-results.json";
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
  }}
  downloadBtn.addEventListener("click", downloadLatest);
  barDownloadBtn.addEventListener("click", downloadLatest);
  if (hdrJsonBtn) hdrJsonBtn.addEventListener("click", downloadLatest);
  if (hdrNewBtn) hdrNewBtn.addEventListener("click", resetSearch);
  if (hdrEditBtn) hdrEditBtn.addEventListener("click", function() {{ instrumentSection.classList.remove("hidden"); topicInput.focus(); }});
  closeBtn.addEventListener("click", async function() {{
    closeBtn.disabled = true;
    footerStatus.textContent = "Stopping local server...";
    try {{
      const res = await fetch("/" + token + "/shutdown", {{ method: "POST" }});
      if (res.ok) {{
        footerStatus.textContent = "Server stopped. You can close this tab.";
        searchStatus.textContent = "Local server stopped.";
      }} else {{
        footerStatus.textContent = "Stop failed (" + res.status + ").";
        closeBtn.disabled = false;
      }}
    }} catch (_e) {{
      footerStatus.textContent = "Server disconnected.";
    }}
  }});
}})();
</script>
</body>
</html>
"""
    return doc.encode("utf-8")
