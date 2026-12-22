"""Self-contained, in-memory HTML/CSS/SVG/JS views for the ephemeral loopback server.

Design system: Optical Sieve / Calibration Plate (see DESIGN.md).
Security invariants:
- Zero external requests (no CDN, fonts, CSS, JS, or images).
- Zero disk template reads.
- Strict escaping: html.escape for SSR, DOM textContent for dynamic search results,
  json.dumps for JS token injection, and http(s) scheme checks on every link.
- No em or en dashes in visible copy.
"""
from __future__ import annotations

import html
import json
import urllib.parse

from . import config, report
from .sources import SOURCE_NAMES
from .sources.base import safe_http_url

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
    '<rect width="32" height="32" rx="6" fill="#0B5D4E"/>'
    '<circle cx="16" cy="16" r="9" fill="none" stroke="#ECEFED" stroke-width="2"/>'
    '<line x1="16" y1="3" x2="16" y2="11" stroke="#ECEFED" stroke-width="2"/>'
    '<line x1="16" y1="21" x2="16" y2="29" stroke="#ECEFED" stroke-width="2"/>'
    '<circle cx="16" cy="16" r="2.6" fill="#ECEFED"/>'
    '</svg>'
)
_FAVICON_DATA_URI = "data:image/svg+xml," + urllib.parse.quote(_FAVICON_SVG, safe="")

_BRAND_MARK = (
    '<svg class="brand-mark" width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">'
    '<rect width="32" height="32" rx="4" fill="currentColor"/>'
    '<circle cx="16" cy="16" r="8.5" fill="none" stroke="var(--ground)" stroke-width="2.2"/>'
    '<line x1="16" y1="3" x2="16" y2="10.5" stroke="var(--ground)" stroke-width="2.2"/>'
    '<line x1="16" y1="21.5" x2="16" y2="29" stroke="var(--ground)" stroke-width="2.2"/>'
    '<circle cx="16" cy="16" r="2.5" fill="var(--ground)"/>'
    '</svg>'
)

_CSS = """
:root {
  color-scheme: light dark;
  --ground: #ECEFED;
  --surface: #F7F9F7;
  --surface-alt: #DFE5E1;
  --ink: #0F1715;
  --muted: #34433E;
  --line: #BDC7C2;
  --line-strong: #7E908A;
  --accent: #0B5D4E;
  --accent-deep: #063C32;
  --accent-fg: #F7F9F7;
  --accent-soft: #D0E3DD;
  --warn: #9A4D00;
  --warn-fg: #FFFFFF;
  --err: #9B1C1C;
  --err-soft: #FDE8E8;
  --impact: #5B3E8C;
  --recency: #9A5B00;
  --f-display: "Iowan Old Style", "New York", "Baskerville", Georgia, serif;
  --f-sans: "Avenir Next", "Helvetica Neue", "Segoe UI", system-ui, sans-serif;
  --f-mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  --r: 3px;
  --ease: cubic-bezier(0.22, 1, 0.36, 1);
  --gutter: clamp(16px, 2.8vw, 38px);
  --t-display: clamp(2rem, 1.1rem + 3vw, 3.35rem);
  --t-results-h1: clamp(1.5rem, 1.05rem + 1.7vw, 2.2rem);
  --t-lg: clamp(1.25rem, 1.05rem + 0.7vw, 1.65rem);
}
@media (prefers-color-scheme: dark) {
  :root {
    --ground: #0C1211;
    --surface: #131C1A;
    --surface-alt: #1C2926;
    --ink: #E7ECEA;
    --muted: #AAC0B8;
    --line: #273632;
    --line-strong: #4A615B;
    --accent: #4CD3B8;
    --accent-deep: #7AE6D0;
    --accent-fg: #071412;
    --accent-soft: #17342E;
    --warn: #E89F3C;
    --warn-fg: #141008;
    --err: #F87171;
    --err-soft: #38181A;
    --impact: #B39DDB;
    --recency: #F2B44C;
  }
}
*, *::before, *::after { box-sizing: border-box; }
html { background: var(--ground); color: var(--ink); scroll-behavior: smooth; }
body {
  margin: 0;
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  font-family: var(--f-sans);
  font-size: 15px;
  line-height: 1.48;
  background: var(--ground);
  color: var(--ink);
  -webkit-font-smoothing: antialiased;
}
::selection { background: var(--accent); color: var(--accent-fg); }

.skip-link {
  position: fixed;
  top: 10px;
  left: 10px;
  z-index: 100;
  padding: 10px 14px;
  background: var(--ink);
  color: var(--ground);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  border-radius: var(--r);
  translate: 0 -160%;
  transition: translate 0.2s var(--ease);
}
.skip-link:focus { translate: 0 0; outline: 2px solid var(--accent); outline-offset: 2px; }

.shell {
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding-inline: var(--gutter);
}

/* Top bar */
.topbar { border-bottom: 1px solid var(--line); background: var(--ground); }
.topbar-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 54px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: var(--ink);
  text-decoration: none;
  font-weight: 700;
  font-size: 15px;
  letter-spacing: -0.01em;
}
.brand-mark { display: block; flex-shrink: 0; }
.top-right { display: inline-flex; align-items: center; gap: 10px; }
.loopback-note {
  font-family: var(--f-mono);
  font-size: 12px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.status-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--accent);
  flex-shrink: 0;
}

/* Buttons: background-size fill sweep + lift + active detent */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 36px;
  padding: 0 14px;
  border-radius: var(--r);
  border: 1px solid var(--line-strong);
  background-color: var(--surface);
  background-image: linear-gradient(var(--ink), var(--ink));
  background-repeat: no-repeat;
  background-position: left center;
  background-size: 0% 100%;
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.01em;
  text-decoration: none;
  cursor: pointer;
  transition: transform 0.24s var(--ease), background-size 0.3s var(--ease), color 0.22s var(--ease), border-color 0.22s var(--ease);
}
@media (hover: hover) {
  .btn:hover:not(:disabled) {
    transform: translateY(-1px);
    background-size: 100% 100%;
    color: var(--ground);
    border-color: var(--ink);
  }
}
.btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  background-size: 100% 100%;
  color: var(--ground);
  border-color: var(--ink);
}
.btn:active:not(:disabled) { transform: translateY(0) scale(0.98); }
.btn:disabled { opacity: 0.55; cursor: not-allowed; }
.btn-sm { min-height: 32px; padding: 0 11px; font-size: 12px; }

.btn-primary {
  min-height: 42px;
  padding: 0 22px;
  background-color: var(--accent);
  background-image: linear-gradient(var(--accent-deep), var(--accent-deep));
  color: var(--accent-fg);
  border-color: var(--accent);
  font-size: 14px;
}
@media (hover: hover) {
  .btn-primary:hover:not(:disabled) { color: var(--accent-fg); border-color: var(--accent-deep); }
}
.btn-primary:focus-visible { color: var(--accent-fg); border-color: var(--accent-deep); }
.btn-arrow { display: inline-block; transition: transform 0.26s var(--ease); }
@media (hover: hover) {
  .btn-primary:hover:not(:disabled) .btn-arrow { transform: translateX(4px); }
}

.btn-stop {
  min-height: 32px;
  padding: 0 11px;
  font-size: 12px;
  color: var(--ink);
  border-color: var(--line-strong);
  background-color: var(--surface);
  background-image: linear-gradient(var(--warn), var(--warn));
}
@media (hover: hover) {
  .btn-stop:hover:not(:disabled) { color: var(--warn-fg); border-color: var(--warn); }
  .btn-stop:hover:not(:disabled) .status-dot { background: var(--warn-fg); }
}
.btn-stop:focus-visible { color: var(--warn-fg); border-color: var(--warn); }
.btn-stop:focus-visible .status-dot { background: var(--warn-fg); }

.btn-pdf {
  background-color: var(--accent);
  background-image: linear-gradient(var(--accent-deep), var(--accent-deep));
  color: var(--accent-fg);
  border-color: var(--accent);
}
@media (hover: hover) {
  .btn-pdf:hover { color: var(--accent-fg); border-color: var(--accent-deep); }
}
.btn-pdf:focus-visible { color: var(--accent-fg); border-color: var(--accent-deep); }

/* Main layout */
main { flex: 1; padding-block: clamp(18px, 2.4vw, 30px) 40px; }

/* Hero split: Masthead + Optical Calibration Plate */
.hero-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 20px 28px;
  align-items: end;
  padding-bottom: clamp(16px, 2vw, 24px);
  border-bottom: 1px solid var(--line);
}
.hero-copy { grid-column: 1 / 8; }
.hero-copy h1 {
  margin: 0 0 10px;
  font-family: var(--f-display);
  font-size: var(--t-display);
  font-weight: 500;
  line-height: 0.99;
  letter-spacing: -0.03em;
  text-wrap: balance;
}
.hero-copy h1.results-h1 {
  font-size: var(--t-results-h1);
  line-height: 1.1;
  letter-spacing: -0.022em;
  margin-bottom: 9px;
}
.hero-lead {
  margin: 0;
  max-width: 54ch;
  font-size: clamp(0.94rem, 0.92rem + 0.14vw, 1.02rem);
  color: var(--muted);
  line-height: 1.48;
  text-wrap: pretty;
}
.query-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}
.q-chip {
  padding: 2px 7px;
  border-radius: 2px;
  background: var(--surface-alt);
  border: 1px solid var(--line);
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--ink);
}
.hero-plate {
  grid-column: 8 / 13;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  padding: 13px 16px 12px;
}
.plate-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 6px;
}
.plate-title {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}
.plate-mode {
  font-family: var(--f-mono);
  font-size: 11.5px;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
.ruler-svg { display: block; width: 100%; height: auto; overflow: visible; }
.ruler-band, .ruler-floor, .ruler-cut {
  transition: x 0.45s var(--ease), width 0.45s var(--ease), transform 0.45s var(--ease);
}
.paper-dot { transition: r 0.2s var(--ease), opacity 0.2s var(--ease); }
.paper-dot.is-active { r: 5.5; opacity: 1; }
.plate-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
.pm { display: flex; flex-direction: column; gap: 1px; }
.pm span { font-size: 11px; color: var(--muted); }
.pm strong {
  font-family: var(--f-mono);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  white-space: nowrap;
}

/* Search Instrument */
.instrument {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  padding: clamp(16px, 2vw, 22px) clamp(16px, 2.2vw, 24px);
  margin-top: 18px;
}
.field-label {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px 14px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
  margin-bottom: 6px;
}
.field-hint { font-size: 12px; font-weight: 400; color: var(--muted); }
textarea {
  width: 100%;
  min-height: 80px;
  padding: 10px 12px;
  resize: none;
  font-family: var(--f-sans);
  font-size: 15px;
  line-height: 1.48;
  color: var(--ink);
  background: var(--ground);
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
  transition: border-color 0.2s var(--ease);
}
textarea:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-color: var(--accent); }

/* Sample query strip */
.samples {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  margin-top: 10px;
}
.samples-label { font-size: 12px; color: var(--muted); margin-right: 2px; }
.sample-row { display: flex; flex-wrap: wrap; gap: 7px; }
.sample-btn {
  display: inline-flex;
  align-items: center;
  min-height: 29px;
  padding: 0 11px;
  font-family: var(--f-sans);
  font-size: 12px;
  font-weight: 500;
  color: var(--ink);
  background: var(--ground);
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
  cursor: pointer;
  white-space: nowrap;
  transition: transform 0.22s var(--ease), border-color 0.2s var(--ease), background-color 0.2s var(--ease);
}
@media (hover: hover) {
  .sample-btn:hover {
    border-color: var(--accent);
    background: var(--accent-soft);
    transform: translateX(2px);
  }
}
.sample-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.sample-btn:active { transform: scale(0.98); }

/* Sources section */
.sources-grid {
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  gap: 16px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.group-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  margin-bottom: 7px;
}
.chip-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.chip-row-keys {
  display: grid;
  grid-template-columns: minmax(106px, 0.9fr) minmax(172px, 1.55fr) minmax(90px, 0.78fr);
  gap: 8px;
}
.toggle-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 36px;
  padding: 0 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
  background: var(--ground);
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: transform 0.2s var(--ease), background-color 0.2s var(--ease), border-color 0.2s var(--ease);
}
.toggle-pill[aria-pressed="true"] {
  background: var(--accent-soft);
  border-color: var(--accent);
  font-weight: 600;
}
.toggle-pill[aria-pressed="true"]::before {
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 1px;
  background: var(--accent);
  flex-shrink: 0;
}
.key-tag {
  font-family: var(--f-mono);
  font-size: 10px;
  color: var(--muted);
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  padding: 0 4px;
  line-height: 1.35;
}
@media (hover: hover) {
  .toggle-pill:hover {
    background: var(--surface-alt);
    border-color: var(--accent);
    transform: translateY(-1px);
  }
  .toggle-pill[aria-pressed="true"]:hover {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-fg);
  }
  .toggle-pill[aria-pressed="true"]:hover::before { background: var(--accent-fg); }
  .toggle-pill[aria-pressed="true"]:hover .key-tag { color: var(--accent-fg); border-color: var(--accent-fg); }
}
.toggle-pill:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.toggle-pill:active { transform: scale(0.98); }

/* Full-width balanced parameters row */
.params-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(84px, 0.65fr)) minmax(160px, 1fr) minmax(240px, 1.8fr);
  gap: 12px 14px;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.param { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.param label { font-size: 12px; font-weight: 600; color: var(--ink); }
.param input, .param select {
  width: 100%;
  min-height: 38px;
  padding: 0 10px;
  font-family: var(--f-mono);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  background: var(--ground);
  border: 1px solid var(--line-strong);
  border-radius: var(--r);
}
.param input[type="email"] { font-family: var(--f-sans); }
.select-wrap { position: relative; }
.select-wrap select { appearance: none; padding-right: 28px; cursor: pointer; }
.select-wrap::after {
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
}
.param input:focus-visible, .param select:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  border-color: var(--accent);
}
.param-note { font-size: 11px; color: var(--muted); line-height: 1.28; }

/* Options + primary CTA row */
.submit-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px 18px;
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.options-row {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, auto));
  gap: 8px 18px;
}
.opt-toggle {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 34px;
  padding: 0 7px;
  border: 1px solid transparent;
  border-radius: var(--r);
  background: transparent;
  color: var(--ink);
  font-family: var(--f-sans);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: transform 0.2s var(--ease), background-color 0.2s var(--ease);
}
.opt-box {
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
}
.opt-toggle[aria-pressed="true"] .opt-box {
  background: var(--accent);
  border-color: var(--accent);
}
.opt-toggle[aria-pressed="true"] .opt-box::after {
  content: "";
  width: 8px;
  height: 4px;
  border-left: 1.8px solid var(--accent-fg);
  border-bottom: 1.8px solid var(--accent-fg);
  transform: translateY(-1px) rotate(-45deg);
}
@media (hover: hover) {
  .opt-toggle:hover {
    background: var(--surface-alt);
    transform: translateY(-1px);
  }
  .opt-toggle:hover .opt-box { border-color: var(--accent); }
}
.opt-toggle:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
  background: var(--surface-alt);
}
.opt-toggle:active { transform: scale(0.98); }
.cta-group { display: inline-flex; align-items: center; gap: 10px; }
.desktop-hint { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; color: var(--muted); }
kbd {
  font-family: var(--f-mono);
  font-size: 10.5px;
  padding: 2px 5px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  background: var(--ground);
  color: var(--ink);
  line-height: 1.2;
}
.search-status { font-family: var(--f-mono); font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
.search-status:empty { display: none; }

/* Pre-search 4-stage pipeline ledger */
.pipeline-ledger {
  margin-top: 26px;
  padding-top: 18px;
  border-top: 1px solid var(--line);
}
.ledger-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 12px;
}
.ledger-head h2 {
  margin: 0;
  font-family: var(--f-display);
  font-size: var(--t-lg);
  font-weight: 500;
  letter-spacing: -0.02em;
}
.ledger-head span { font-size: 12px; color: var(--muted); }
.stages {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}
.stage { padding: 14px 18px 16px; border-right: 1px solid var(--line); }
.stage:first-child { padding-left: 0; }
.stage:last-child { border-right: none; padding-right: 0; }
.stage-num { font-family: var(--f-mono); font-size: 12px; color: var(--accent); font-variant-numeric: tabular-nums; }
.stage h3 { margin: 5px 0 5px; font-size: 15px; font-weight: 700; }
.stage p { margin: 0; font-size: 13px; color: var(--muted); line-height: 1.48; }

/* Error banner */
.error-banner {
  margin-top: 16px;
  padding: 12px 16px;
  background: var(--err-soft);
  color: var(--err);
  border: 1px solid var(--err);
  border-radius: var(--r);
  font-size: 13px;
  font-weight: 500;
}

/* Results summary & funnel */
.results-section { margin-top: 18px; }
.summary-grid {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
  align-items: start;
  margin-bottom: 20px;
}
.panel {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r);
  padding: 14px 18px;
}
.panel-policy { grid-column: 1 / 7; }
.panel-diag { grid-column: 7 / 13; }
.panel h2 {
  margin: 0 0 9px;
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--muted);
}
.sub-h2 { margin-top: 14px !important; }
.kv {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 4px 12px;
  margin: 0;
  font-size: 13px;
}
.kv dt { color: var(--muted); }
.kv dd {
  margin: 0;
  font-family: var(--f-mono);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  text-align: right;
}
.weight-bar { display: flex; height: 8px; border-radius: 2px; overflow: hidden; margin: 11px 0 7px; background: var(--surface-alt); }
.w-rel { background: var(--accent); }
.w-imp { background: var(--impact); }
.w-rec { background: var(--recency); }
.legend-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 12px;
  color: var(--muted);
  font-family: var(--f-mono);
  font-variant-numeric: tabular-nums;
}
.legend-item { display: inline-flex; align-items: center; gap: 5px; }
.swatch { width: 8px; height: 8px; border-radius: 2px; display: inline-block; flex-shrink: 0; }
.anchors { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.anchor-chip {
  padding: 2px 8px;
  border-radius: var(--r);
  background: var(--accent-soft);
  border: 1px solid var(--accent);
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
}
.funnel-bars { display: grid; gap: 6px; }
.funnel-row {
  display: grid;
  grid-template-columns: 104px 1fr 34px;
  align-items: center;
  gap: 10px;
  font-size: 12px;
}
.funnel-row span { color: var(--muted); }
.funnel-row strong { font-family: var(--f-mono); text-align: right; font-variant-numeric: tabular-nums; }
.funnel-track { height: 7px; background: var(--surface-alt); border-radius: 2px; overflow: hidden; }
.funnel-fill { height: 100%; background: var(--accent); }
.funnel-fill-drop { background: var(--warn); }
.list { list-style: none; padding: 0; margin: 0; font-size: 12.5px; }
.list li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 3px 0;
  border-bottom: 1px solid var(--line);
}
.list li:last-child { border-bottom: none; }
.list strong { font-family: var(--f-mono); font-size: 12px; font-variant-numeric: tabular-nums; }

/* Bibliographic Index Rows */
.papers-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px 16px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--ink);
}
.papers-head h2 {
  margin: 0;
  font-family: var(--f-display);
  font-size: var(--t-lg);
  font-weight: 500;
}
.papers-sub { font-size: 12px; color: var(--muted); }
.paper-row {
  display: grid;
  grid-template-columns: 42px minmax(0, 1fr) 88px;
  gap: 12px 18px;
  padding: 16px 0;
  border-bottom: 1px solid var(--line);
  align-items: start;
  transition: background-color 0.2s var(--ease);
}
@media (hover: hover) {
  .paper-row:hover { background: var(--surface); margin-inline: -12px; padding-inline: 12px; }
}
.paper-rank {
  font-family: var(--f-mono);
  font-size: 13px;
  font-weight: 700;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  padding-top: 3px;
}
.paper-body h3 {
  margin: 0 0 4px;
  font-family: var(--f-display);
  font-size: clamp(1.04rem, 0.98rem + 0.32vw, 1.22rem);
  font-weight: 600;
  line-height: 1.26;
}
.paper-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  margin: 0;
  font-size: 13px;
  color: var(--muted);
}
.paper-snippet {
  margin: 7px 0 0;
  max-width: 72ch;
  font-size: 13.5px;
  line-height: 1.48;
  color: var(--ink);
}
.source-tag {
  display: inline-block;
  padding: 0 6px;
  border: 1px solid var(--line-strong);
  border-radius: 2px;
  font-family: var(--f-mono);
  font-size: 11px;
  color: var(--ink);
  line-height: 1.5;
}
.paper-metrics {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 7px;
  font-size: 12px;
  color: var(--muted);
}
.paper-metrics strong { font-family: var(--f-mono); color: var(--ink); font-variant-numeric: tabular-nums; }
.score-bars { display: grid; gap: 4px; max-width: 360px; margin-top: 9px; }
.sbar-row {
  display: grid;
  grid-template-columns: 74px 1fr 34px;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  color: var(--muted);
}
.sbar { height: 5px; background: var(--surface-alt); border-radius: 2px; overflow: hidden; }
.sbar-fill { height: 100%; }
.sbar-relevance { background: var(--accent); }
.sbar-impact { background: var(--impact); }
.sbar-recency { background: var(--recency); }
.paper-links { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }
.no-pdf-note { font-size: 12px; color: var(--muted); }
.paper-score { text-align: right; }
.paper-score strong {
  display: block;
  font-family: var(--f-mono);
  font-size: 20px;
  font-weight: 700;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}
.paper-score span { font-size: 11px; color: var(--muted); }
.empty-state {
  padding: 36px 20px;
  text-align: center;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 14px;
}

/* Footer */
footer { border-top: 1px solid var(--line); padding-block: 14px; font-size: 12px; color: var(--muted); }
.footer-inner { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 20px; }
.mono-inline { font-family: var(--f-mono); font-variant-numeric: tabular-nums; }
.hidden { display: none !important; }

/* Responsive */
@media (max-width: 960px) {
  .hero-copy { grid-column: 1 / -1; }
  .hero-plate { grid-column: 1 / -1; }
  .sources-grid { grid-template-columns: 1fr; }
  .params-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .params-grid .param-emb { grid-column: 1 / 4; }
  .params-grid .param-wide { grid-column: 1 / -1; }
  .options-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stages { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stage { padding: 14px 16px 14px 0; border-right: none; border-bottom: 1px solid var(--line); }
  .stage:nth-child(even) { padding-left: 16px; padding-right: 0; border-left: 1px solid var(--line); }
  .stage:nth-last-child(-n+2) { border-bottom: none; }
  .panel-policy, .panel-diag { grid-column: 1 / -1; }
}

@media (max-width: 640px) {
  .loopback-note { display: none; }
  .topbar-inner { min-height: 52px; }
  .ledger-head { flex-direction: column; gap: 2px; }
  .field-label { flex-direction: column; gap: 2px; }
  .samples { flex-direction: column; align-items: stretch; gap: 6px; }
  .sample-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
  .sample-btn { justify-content: center; white-space: normal; text-align: center; min-height: 36px; padding: 4px 8px; }
  .chip-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  /* Preserve exact desktop order on mobile: OpenAlex, Semantic Scholar, CORE */
  .chip-row-keys { grid-template-columns: 1fr; }
  .params-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
  .params-grid .param-emb { grid-column: 1 / -1; }
  .params-grid .param-wide { grid-column: 1 / -1; }
  .options-row { grid-template-columns: repeat(2, minmax(0, 1fr)); width: 100%; gap: 6px 8px; }
  .opt-toggle { padding-inline: 4px; }
  .cta-group { width: 100%; flex-direction: column; align-items: stretch; gap: 8px; }
  .cta-group .btn-primary, .cta-group .btn { width: 100%; min-height: 46px; }
  .desktop-hint { display: none; }
  textarea { min-height: 88px; }
  .stages { grid-template-columns: 1fr; }
  .stage, .stage:nth-child(even) { padding: 14px 0; border-left: none; border-bottom: 1px solid var(--line); }
  .stage:last-child { border-bottom: none; }
  .paper-row { grid-template-columns: 30px minmax(0, 1fr) auto; gap: 6px 10px; }
  .paper-row .paper-body { grid-row: 1; grid-column: 2 / 4; }
  .paper-score { grid-column: 3; grid-row: 1; text-align: right; }
  .paper-body h3 { padding-right: 68px; margin-top: -2px; }
}

@media (hover: none) {
  .desktop-hint { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
  .btn:hover:not(:disabled), .btn-primary:hover:not(:disabled) .btn-arrow,
  .sample-btn:hover, .toggle-pill:hover, .opt-toggle:hover { transform: none !important; }
}
"""


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _truncate_words(s: str, limit: int = 48) -> str:
    clean = " ".join(s.split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return (cut if cut else clean[:limit]) + "..."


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


def _snippet(abstract: str | None, limit: int = 185) -> str:
    if not abstract:
        return ""
    return _truncate_words(abstract, limit)


def _head(title: str, description: str) -> str:
    ld_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "Paperfinder",
        "applicationCategory": "ResearchApplication",
        "operatingSystem": "macOS, Linux, Windows",
        "description": description,
    })
    return (
        f'<meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="robots" content="noindex, nofollow">'
        f'<meta name="description" content="{_esc(description)}">'
        f'<meta property="og:title" content="{_esc(title)}">'
        f'<meta property="og:description" content="{_esc(description)}">'
        f'<meta name="twitter:card" content="summary">'
        f'<link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}">'
        f'<title>{_esc(title)}</title>'
        f'<script type="application/ld+json">{ld_json}</script>'
        f'<style>{_CSS}</style>'
    )


def _calibration_svg(
    *,
    noise_floor: float = 0.30,
    target_keep: float | None = None,
    effective_cut: float | None = None,
    paper_sims: list[tuple[int, float]] | None = None,
) -> str:
    """Signature Optical Sieve Calibration Ruler SVG (cosine 0.00 to 1.00).

    In standby mode, merges noise & floor into one clean label (zero overlap).
    When results are present, plots every kept paper's exact cosine similarity dot.
    """
    x0, w = 22.0, 376.0
    floor_x = x0 + max(0.0, min(1.0, noise_floor)) * w
    cut_val = noise_floor if effective_cut is None else max(0.0, min(1.0, effective_cut))
    cut_x = x0 + cut_val * w
    keep_x = cut_x
    keep_w = max(8.0, (x0 + w) - keep_x)

    ticks = []
    for i in range(21):
        val = i / 20.0
        tx = x0 + val * w
        is_major = (i % 5 == 0)
        y2 = 76 if is_major else 69
        ticks.append(
            f'<line x1="{tx:.1f}" y1="60" x2="{tx:.1f}" y2="{y2}" '
            f'stroke="var(--line-strong)" stroke-width="{1.2 if is_major else 0.8}"/>'
        )
        if is_major:
            ticks.append(
                f'<text x="{tx:.1f}" y="91" text-anchor="middle" fill="var(--muted)" '
                f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="10">{val:.2f}</text>'
            )

    separated = abs(cut_x - floor_x) >= 34.0
    noise_label = ""
    if separated:
        nlx = max(36.0, min(floor_x, 360.0))
        noise_label = (
            f'<text id="ruler-noise-label" x="{nlx:.1f}" y="22" text-anchor="middle" fill="var(--muted)" '
            f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9">noise</text>'
        )
    else:
        noise_label = (
            f'<text id="ruler-noise-label" x="{floor_x:.1f}" y="22" text-anchor="middle" fill="var(--muted)" '
            f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9" opacity="0">noise</text>'
        )

    dots = []
    if paper_sims:
        placed_x: list[tuple[float, float]] = []
        for rank, sim in sorted(paper_sims, key=lambda pair: (pair[1], pair[0])):
            dx = x0 + max(0.0, min(1.0, sim)) * w
            # Gentle vertical beeswarm stagger when two papers land within ~8px on the ruler.
            level = sum(1 for px, _ in placed_x if abs(dx - px) < 8.0)
            offsets = (0.0, -6.5, 6.5, -11.0, 11.0)
            dy = 46.0 + offsets[level % len(offsets)]
            placed_x.append((dx, dy))
            dots.append(
                f'<circle class="paper-dot" data-rank="{rank}" cx="{dx:.1f}" cy="{dy:.1f}" r="3.4" '
                f'fill="var(--accent)" opacity="0.9" stroke="var(--surface)" stroke-width="1">'
                f'<title>#{rank:02d} similarity {sim:.3f}</title></circle>'
            )

    if effective_cut is None:
        label_text = f"noise / floor {noise_floor:.2f}"
        keep_label = "signal band"
    else:
        label_text = f"cut {cut_val:.3f}"
        keep_label = f"top {int(round((target_keep or 0.0) * 100))}% cutoff" if target_keep is not None else "retained"

    return (
        f'<svg id="ruler-svg" class="ruler-svg" viewBox="0 0 420 100" role="img" '
        f'aria-label="Adaptive cosine similarity calibration ruler from 0.00 to 1.00">'
        f'<rect x="{x0:.1f}" y="34" width="{w:.1f}" height="24" rx="2" fill="var(--surface-alt)"/>'
        f'<rect id="ruler-noise" x="{x0:.1f}" y="34" width="{max(0.0, floor_x - x0):.1f}" height="24" fill="var(--line)" opacity="0.6"/>'
        f'<rect id="ruler-band" class="ruler-band" x="{keep_x:.1f}" y="34" width="{keep_w:.1f}" height="24" fill="var(--accent)" opacity="0.20"/>'
        f'<line id="ruler-floor" class="ruler-floor" x1="{floor_x:.1f}" y1="26" x2="{floor_x:.1f}" y2="62" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="3 2"/>'
        f'{noise_label}'
        f'<g id="ruler-cut-group" class="ruler-cut">'
        f'<line id="ruler-cut-line" x1="{cut_x:.1f}" y1="22" x2="{cut_x:.1f}" y2="62" stroke="var(--accent)" stroke-width="2.4"/>'
        f'<circle id="ruler-cut-dot" cx="{cut_x:.1f}" cy="22" r="3.5" fill="var(--accent)"/>'
        f'</g>'
        f'<g id="ruler-dots">{"".join(dots)}</g>'
        f'<text id="ruler-keep-label" x="{min(384.0, keep_x + keep_w * 0.5):.1f}" y="50" text-anchor="middle" fill="var(--ink)" '
        f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" font-weight="600">{_esc(keep_label)}</text>'
        f'<text id="ruler-cut-label" x="{max(64.0, min(356.0, cut_x)):.1f}" y="11" text-anchor="middle" fill="var(--accent)" '
        f'font-family="ui-monospace,SF Mono,Menlo,monospace" font-size="9.5" font-weight="700">{_esc(label_text)}</text>'
        f'{"".join(ticks)}'
        f'</svg>'
    )


def render_404_html() -> bytes:
    """Designed zero-leak 404 page with <h1>."""
    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("Paperfinder: Route not indexed", "Requested path does not match the active local Paperfinder session.")}
</head>
<body>
<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <span class="loopback-note">127.0.0.1 loopback</span>
  </div>
</header>
<main id="main-content" class="shell">
  <div style="max-width:560px;padding-top:48px">
    <p class="mono-inline" style="color:var(--accent);font-size:13px;margin:0 0 10px">HTTP 404</p>
    <h1 style="font-family:var(--f-display);font-size:clamp(2rem,4vw,3rem);margin:0 0 12px;letter-spacing:-0.03em">Route not indexed</h1>
    <p style="color:var(--muted);margin:0 0 22px">This local session only responds on the private URL opened by your terminal. Check the address printed when Paperfinder launched.</p>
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


def render_results_html(result, token: str, explain: bool = False) -> bytes:
    """Server-side rendered static results page for `--topic ... --serve`."""
    data = report.to_dict(result, explain=explain)
    query = data.get("query") or {}
    pol = data.get("policy") or {}
    papers = data.get("papers") or []
    diag = data.get("diagnostics") or {}

    abstract_by_rank = {
        idx: _snippet(getattr(p, "abstract", ""))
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
    denom = max(1, after_f)

    query_terms_html = "".join(
        f'<span class="q-chip">{_esc(t)}</span>'
        for t in str(query.get("retrieval_query") or "").split()
    )

    anchors_html = "".join(
        f'<span class="anchor-chip">{_esc(a)}</span>' for a in (pol.get("anchors") or [])
    ) or '<span class="field-hint">No anchors (anchor gate disabled)</span>'

    clamps = pol.get("clamps_fired") or []
    clamps_text = ", ".join(_esc(c) for c in clamps) if clamps else "None"

    filters_items = "".join(
        f"<li><span>{_esc(_human_filter(k))}</span><strong>{int(v)}</strong></li>"
        for k, v in (diag.get("filters") or {}).items()
    ) or '<li><span>None dropped</span><strong>0</strong></li>'

    sources_items = "".join(
        f'<li><span>{_esc(_human_source(name))}</span><strong>'
        f'{_esc("Error: " + str(info["error"]) if "error" in info else str(info.get("returned", 0)) + (" cached" if info.get("cached") else ""))}'
        f'</strong></li>'
        for name, info in (diag.get("sources") or {}).items()
    )

    paper_sims = [(int(r.get("rank", 0)), float(r.get("similarity", 0.0))) for r in papers]

    paper_rows: list[str] = []
    for row in papers:
        rank = int(row.get("rank", 0))
        title = _esc(row.get("title", ""))
        year = _esc(row.get("year") if row.get("year") is not None else "n/a")
        venue = _esc(row.get("venue") or "Unknown venue")
        source_label = _esc(_human_source(str(row.get("source") or "")))
        cites = row.get("citations")
        cites_label = f"{int(cites):,} cites" if cites is not None else "Cites n/a"
        sim = f"{float(row.get('similarity', 0.0)):.3f}"
        hits = int(row.get("anchor_hits", 0))
        score = f"{float(row.get('score', 0.0)):.3f}"
        snip = abstract_by_rank.get(rank, "")
        snip_html = f'<p class="paper-snippet">{_esc(snip)}</p>' if snip else ""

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
            for label, key in (("Rel", "relevance"), ("Impact /yr", "impact"), ("Recency", "recency")):
                if key in comps:
                    val = float(comps[key])
                    pct = max(0, min(100, int(round(val * 100))))
                    segs.append(
                        f'<div class="sbar-row"><span>{label}</span>'
                        f'<div class="sbar"><div class="sbar-fill sbar-{key}" style="width:{pct}%"></div></div>'
                        f'<strong class="mono-inline">{val:.2f}</strong></div>'
                    )
            bars_html = f'<div class="score-bars">{"".join(segs)}</div>'

        paper_rows.append(
            f'<article class="paper-row" data-rank="{rank}">'
            f'<div class="paper-rank">#{rank:02d}</div>'
            f'<div class="paper-body">'
            f'<h3>{title}</h3>'
            f'<p class="paper-meta"><span>{year}</span><span>{venue}</span>'
            f'<span class="source-tag">{source_label}</span><span>{_esc(cites_label)}</span></p>'
            f'{snip_html}'
            f'<div class="paper-metrics"><span>Similarity <strong>{sim}</strong></span>'
            f'<span>Anchor hits <strong>{hits}</strong></span></div>'
            f'{bars_html}'
            f'<div class="paper-links">{"".join(links)}</div>'
            f'</div>'
            f'<div class="paper-score"><strong>{score}</strong><span>score</span></div>'
            f'</article>'
        )

    papers_html = "\n".join(paper_rows) if paper_rows else (
        '<div class="empty-state">No papers matched after eligibility filtering and adaptive gating.</div>'
    )

    topic_raw = str(query.get("topic", ""))
    topic_display = _title_case_first(topic_raw)
    title_str = f"Paperfinder: {_truncate_words(topic_display, 48)}"
    token_js = json.dumps(token)
    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head(title_str, f"Ranked open-access literature results for {_truncate_words(topic_display, 90)}")}
</head>
<body>
<a class="skip-link" href="#main-content">Skip to results</a>
<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <div class="top-right">
      <span class="loopback-note">live viewer</span>
      <a class="btn btn-sm" href="/{_esc(token)}/data.json" download="paperfinder-results.json">JSON</a>
      <button id="close-btn" class="btn btn-stop" type="button">
        <span class="status-dot" aria-hidden="true"></span><span>Stop server</span>
      </button>
    </div>
  </div>
</header>

<main id="main-content" class="shell">
  <section class="hero-grid">
    <div class="hero-copy">
      <h1 class="results-h1">{_esc(topic_display)}</h1>
      <p class="hero-lead">Showing {_plural_papers(len(papers))} scored with {_esc(embedder_label)}. Dots on the ruler mark each kept paper's cosine similarity.</p>
      <div class="query-chips" aria-label="Retrieval query terms">{query_terms_html}</div>
    </div>
    <div class="hero-plate">
      <div class="plate-head">
        <span class="plate-title">Calibration Plate</span>
        <span class="plate-mode">{_esc(pol.get("mode", "fallback"))} / {_esc(rule_label)}</span>
      </div>
      {_calibration_svg(noise_floor=noise_floor, target_keep=target_keep, effective_cut=eff_cut, paper_sims=paper_sims)}
      <div class="plate-metrics">
        <div class="pm"><span>r&#772; rarity</span><strong>{float(pol.get("r_bar", 0.0)):.3f}</strong></div>
        <div class="pm"><span>target</span><strong>{_esc("n/a" if target_keep is None else f"{int(round(float(target_keep) * 100))}%")}</strong></div>
        <div class="pm"><span>cut</span><strong>{eff_cut:.3f}</strong></div>
        <div class="pm"><span>hits</span><strong>{int(pol.get("min_anchor_hits", 0))}/{int(pol.get("n_anchors", 0))}</strong></div>
      </div>
    </div>
  </section>

  <section class="results-section">
    <div id="server-status" class="search-status" aria-live="polite" style="margin-bottom:8px"></div>
    <div class="summary-grid">
      <div class="panel panel-policy">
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
        <div class="anchors" style="margin-top:0">{anchors_html}</div>
        <h2 class="sub-h2">Sources</h2>
        <ul class="list">{sources_items}</ul>
      </div>

      <div class="panel panel-diag">
        <h2>Retrieval Funnel</h2>
        <div class="funnel-bars">
          <div class="funnel-row"><span>Eligible pool</span><div class="funnel-track"><div class="funnel-fill" style="width:100%"></div></div><strong>{after_f}</strong></div>
          <div class="funnel-row"><span>Anchor drop</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(gate_drop * 100 / denom)))}%"></div></div><strong>{gate_drop}</strong></div>
          <div class="funnel-row"><span>Outlier drop</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(out_drop * 100 / denom)))}%"></div></div><strong>{out_drop}</strong></div>
          <div class="funnel-row"><span>Deduped</span><div class="funnel-track"><div class="funnel-fill funnel-fill-drop" style="width:{min(100, int(round(dup_drop * 100 / denom)))}%"></div></div><strong>{dup_drop}</strong></div>
          <div class="funnel-row"><span>Final ranked</span><div class="funnel-track"><div class="funnel-fill" style="width:{min(100, int(round(final_n * 100 / denom)))}%"></div></div><strong>{final_n}</strong></div>
        </div>
        <h2 class="sub-h2">Filter Drops</h2>
        <ul class="list">{filters_items}</ul>
      </div>
    </div>

    <div class="papers-head">
      <h2>Ranked Literature</h2>
      <span class="papers-sub">Factor bars normalized 0 to 1 within this pool (impact uses citations per year).</span>
    </div>
    {papers_html}
  </section>
</main>

<footer>
  <div class="shell footer-inner">
    <span>Paperfinder local ephemeral viewer</span>
    <span>Zero browser tracking or third-party scripts.</span>
  </div>
</footer>

<script>
(function() {{
  const token = {token_js};
  const btn = document.getElementById("close-btn");
  const status = document.getElementById("server-status");
  Array.from(document.querySelectorAll(".paper-row[data-rank]")).forEach(function(row) {{
    const rank = row.getAttribute("data-rank");
    const dot = document.querySelector('.paper-dot[data-rank="' + rank + '"]');
    if (!dot) return;
    row.addEventListener("pointerenter", function() {{ dot.classList.add("is-active"); }});
    row.addEventListener("pointerleave", function() {{ dot.classList.remove("is-active"); }});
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


def render_dashboard_html(token: str, defaults: dict) -> bytes:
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
        title_attr = f' title="Requires {env_var} in environment"' if env_var else ""
        return (
            f'<button type="button" class="toggle-pill" data-source="{_esc(name)}" '
            f'aria-pressed="{pressed}"{title_attr}>{_esc(label)}{kbadge}</button>'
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
    token_js = json.dumps(token)
    source_labels_js = json.dumps({k: v[0] for k, v in _SOURCE_META.items()})
    filter_labels_js = json.dumps(_FILTER_LABELS)
    rule_labels_js = json.dumps(_RULE_LABELS)
    noise_floors_js = json.dumps(config.NOISE_FLOOR)

    doc = f"""<!doctype html>
<html lang="en">
<head>
{_head("Paperfinder: Search Dashboard", "Local open-access academic paper finder using adaptive keyword-driven rarity and similarity thresholds.")}
</head>
<body>
<a class="skip-link" href="#topic-input">Skip to search</a>

<header class="topbar">
  <div class="shell topbar-inner">
    <span class="brand">{_BRAND_MARK}<span>Paperfinder</span></span>
    <div class="top-right">
      <span class="loopback-note">127.0.0.1 loopback</span>
      <button id="close-btn" class="btn btn-stop" type="button">
        <span class="status-dot" aria-hidden="true"></span><span>Stop server</span>
      </button>
    </div>
  </div>
</header>

<main id="main-content" class="shell">
  <section class="hero-grid" aria-label="Overview and calibration instrument">
    <div class="hero-copy">
      <h1>Find papers that match your actual question.</h1>
      <p class="hero-lead">Search open scholarly indexes locally using adaptive thresholds derived from your query's own rarity, returning legal open-access links.</p>
    </div>
    <div class="hero-plate">
      <div class="plate-head">
        <span class="plate-title">Calibration Plate</span>
        <span id="plate-mode" class="plate-mode">standby / {_esc(embedder_val)}</span>
      </div>
      {_calibration_svg(noise_floor=initial_floor, target_keep=None, effective_cut=None)}
      <div class="plate-metrics">
        <div class="pm"><span>r&#772; rarity</span><strong id="pm-rbar">pending</strong></div>
        <div class="pm"><span>target</span><strong id="pm-keep">15 to 60%</strong></div>
        <div class="pm"><span>floor</span><strong id="pm-floor">{initial_floor:.2f}</strong></div>
        <div class="pm"><span>anchors</span><strong id="pm-anchors">up to 5</strong></div>
      </div>
    </div>
  </section>

  <section class="instrument" aria-label="Search controls">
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
          <span class="group-label">Optional databases (requires env API key)</span>
          <div class="chip-row-keys">{"".join(_source_btn(n) for n in keyed)}</div>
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
          <span class="desktop-hint"><kbd>Cmd/Ctrl</kbd>+<kbd>Enter</kbd></span>
          <button id="download-btn" class="btn hidden" type="button">Download JSON</button>
          <button id="new-search-btn" class="btn hidden" type="button">New search</button>
          <button id="search-btn" class="btn btn-primary" type="submit">
            <span>Find Papers</span><span class="btn-arrow" aria-hidden="true">&rarr;</span>
          </button>
        </div>
      </div>
      <div id="search-status" class="search-status" aria-live="polite" style="margin-top:8px"></div>
    </form>
  </section>

  <div id="error-box" class="error-banner hidden" role="alert"></div>

  <section id="results-section" class="results-section hidden" aria-label="Search results">
    <div id="summary-grid" class="summary-grid"></div>
    <div id="results-list"></div>
  </section>

  <section id="pipeline-ledger" class="pipeline-ledger" aria-label="How adaptive filtering works">
    <div class="ledger-head">
      <h2>How each query calibrates</h2>
      <span>Deterministic, auditable, zero LLM required</span>
    </div>
    <div class="stages">
      <div class="stage">
        <span class="stage-num">01</span>
        <h3>Extract &amp; role-flag</h3>
        <p>Separates entities, methods, outcomes, and generic filler, then seeds anchors from a 50k Zipf frequency table.</p>
      </div>
      <div class="stage">
        <span class="stage-num">02</span>
        <h3>Retrieve concurrently</h3>
        <p>Queries selected open APIs in parallel with linear retry backoff, JATS cleanup, and optional disk response caching.</p>
      </div>
      <div class="stage">
        <span class="stage-num">03</span>
        <h3>Calibrate &amp; gate</h3>
        <p>Recomputes pool IDF, derives bounded similarity and anchor-hit cutoffs, and removes retracted or off-topic noise.</p>
      </div>
      <div class="stage">
        <span class="stage-num">04</span>
        <h3>Dedupe &amp; diversify</h3>
        <p>Collapses DOI and near-duplicate preprints, winsorizes citations to preserve landmarks, and ranks via MMR.</p>
      </div>
    </div>
  </section>
</main>

<footer>
  <div class="shell footer-inner">
    <span>Paperfinder local ephemeral dashboard</span>
    <span id="footer-status">Zero browser tracking or third-party scripts.</span>
  </div>
</footer>

<script>
(function() {{
  const token = {token_js};
  const sourceLabels = {source_labels_js};
  const filterLabels = {filter_labels_js};
  const ruleLabels = {rule_labels_js};
  const noiseFloors = {noise_floors_js};
  const form = document.getElementById("search-form");
  const topicInput = document.getElementById("topic-input");
  const embedderInput = document.getElementById("embedder-input");
  const searchBtn = document.getElementById("search-btn");
  const downloadBtn = document.getElementById("download-btn");
  const newSearchBtn = document.getElementById("new-search-btn");
  const searchStatus = document.getElementById("search-status");
  const closeBtn = document.getElementById("close-btn");
  const footerStatus = document.getElementById("footer-status");
  const errorBox = document.getElementById("error-box");
  const resultsSection = document.getElementById("results-section");
  const summaryGrid = document.getElementById("summary-grid");
  const resultsList = document.getElementById("results-list");
  const pipelineLedger = document.getElementById("pipeline-ledger");
  const plateMode = document.getElementById("plate-mode");
  const pmRbar = document.getElementById("pm-rbar");
  const pmKeep = document.getElementById("pm-keep");
  const pmFloor = document.getElementById("pm-floor");
  const pmAnchors = document.getElementById("pm-anchors");
  const rulerNoise = document.getElementById("ruler-noise");
  const rulerNoiseLabel = document.getElementById("ruler-noise-label");
  const rulerBand = document.getElementById("ruler-band");
  const rulerFloor = document.getElementById("ruler-floor");
  const rulerCutLine = document.getElementById("ruler-cut-line");
  const rulerCutDot = document.getElementById("ruler-cut-dot");
  const rulerCutLabel = document.getElementById("ruler-cut-label");
  const rulerKeepLabel = document.getElementById("ruler-keep-label");
  const rulerDots = document.getElementById("ruler-dots");
  let lastPayload = null;
  let timerId = null;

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

  function clear(node) {{
    while (node.firstChild) node.removeChild(node.firstChild);
  }}

  function showError(msg) {{
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }}

  function hideError() {{
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }}

  function isPressed(id) {{
    const node = document.getElementById(id);
    return node ? node.getAttribute("aria-pressed") === "true" : false;
  }}

  function humanSource(name) {{
    return sourceLabels[name] || String(name || "").replace(/_/g, " ");
  }}

  function humanFilter(name) {{
    return filterLabels[name] || String(name || "").replace(/_/g, " ");
  }}

  function humanRule(name) {{
    return ruleLabels[name] || String(name || "").replace(/_/g, " ");
  }}

  function pluralPapers(n) {{
    return n === 1 ? "1 paper" : n + " papers";
  }}

  Array.from(document.querySelectorAll(".toggle-pill, .opt-toggle")).forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      const next = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", next ? "true" : "false");
    }});
  }});

  function updateRuler(floorVal, cutVal, targetKeep, modeText, papers) {{
    const x0 = 22, w = 376;
    const fClamped = Math.max(0, Math.min(1, Number(floorVal)));
    const cClamped = Math.max(0, Math.min(1, Number(cutVal)));
    const floorX = x0 + fClamped * w;
    const cutX = x0 + cClamped * w;
    const keepW = Math.max(8, (x0 + w) - cutX);

    rulerNoise.setAttribute("width", Math.max(0, floorX - x0).toFixed(1));
    rulerFloor.setAttribute("x1", floorX.toFixed(1));
    rulerFloor.setAttribute("x2", floorX.toFixed(1));
    rulerNoiseLabel.setAttribute("x", Math.max(36, Math.min(floorX, 360)).toFixed(1));
    rulerNoiseLabel.setAttribute("opacity", Math.abs(cutX - floorX) >= 34 ? "1" : "0");
    rulerBand.setAttribute("x", cutX.toFixed(1));
    rulerBand.setAttribute("width", keepW.toFixed(1));
    rulerCutLine.setAttribute("x1", cutX.toFixed(1));
    rulerCutLine.setAttribute("x2", cutX.toFixed(1));
    rulerCutDot.setAttribute("cx", cutX.toFixed(1));
    rulerCutLabel.setAttribute("x", Math.max(64, Math.min(356, cutX)).toFixed(1));
    rulerCutLabel.textContent = targetKeep === null && !papers
      ? "noise / floor " + fClamped.toFixed(2)
      : "cut " + cClamped.toFixed(3);
    rulerKeepLabel.setAttribute("x", Math.min(384, cutX + keepW * 0.5).toFixed(1));
    rulerKeepLabel.textContent = targetKeep === null
      ? (papers ? "retained" : "signal band")
      : "top " + Math.round(targetKeep * 100) + "% cutoff";
    plateMode.textContent = modeText;

    while (rulerDots.firstChild) rulerDots.removeChild(rulerDots.firstChild);
    if (Array.isArray(papers)) {{
      const placed = [];
      const sorted = papers.slice().sort(function(a, b) {{
        return Number(a.similarity || 0) - Number(b.similarity || 0) || Number(a.rank || 0) - Number(b.rank || 0);
      }});
      const offsets = [0, -6.5, 6.5, -11, 11];
      sorted.forEach(function(p) {{
        const sim = Math.max(0, Math.min(1, Number(p.similarity || 0)));
        const dx = x0 + sim * w;
        const level = placed.filter(function(px) {{ return Math.abs(dx - px) < 8; }}).length;
        const dy = 46 + offsets[level % offsets.length];
        placed.push(dx);
        const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        c.setAttribute("class", "paper-dot");
        c.setAttribute("data-rank", String(p.rank));
        c.setAttribute("cx", dx.toFixed(1));
        c.setAttribute("cy", dy.toFixed(1));
        c.setAttribute("r", "3.4");
        c.setAttribute("fill", "var(--accent)");
        c.setAttribute("opacity", "0.9");
        c.setAttribute("stroke", "var(--surface)");
        c.setAttribute("stroke-width", "1");
        const t = document.createElementNS("http://www.w3.org/2000/svg", "title");
        t.textContent = "#" + String(p.rank).padStart(2, "0") + " similarity " + sim.toFixed(3);
        c.appendChild(t);
        rulerDots.appendChild(c);
      }});
    }}
  }}

  embedderInput.addEventListener("change", function() {{
    const val = embedderInput.value;
    const floor = val === "tfidf" ? Number(noiseFloors.tfidf || 0.10) : Number(noiseFloors.model2vec || 0.30);
    pmFloor.textContent = floor.toFixed(2);
    if (!lastPayload) {{
      updateRuler(floor, floor, null, "standby / " + val, null);
    }}
  }});

  Array.from(document.querySelectorAll(".sample-btn")).forEach(function(btn) {{
    btn.addEventListener("click", function() {{
      topicInput.value = btn.getAttribute("data-topic") || "";
      topicInput.focus();
      searchStatus.textContent = "Sample loaded. Select Find Papers to run.";
    }});
  }});

  function resetSearch() {{
    topicInput.value = "";
    lastPayload = null;
    resultsSection.classList.add("hidden");
    pipelineLedger.classList.remove("hidden");
    downloadBtn.classList.add("hidden");
    newSearchBtn.classList.add("hidden");
    const floor = embedderInput.value === "tfidf" ? Number(noiseFloors.tfidf || 0.10) : Number(noiseFloors.model2vec || 0.30);
    updateRuler(floor, floor, null, "standby / " + embedderInput.value, null);
    pmRbar.textContent = "pending";
    pmKeep.textContent = "15 to 60%";
    pmFloor.textContent = floor.toFixed(2);
    pmAnchors.textContent = "up to 5";
    searchStatus.textContent = "";
    hideError();
    topicInput.focus();
  }}

  newSearchBtn.addEventListener("click", resetSearch);

  function addKv(dl, k, v) {{
    dl.appendChild(el("dt", "", k));
    dl.appendChild(el("dd", "", v));
  }}

  function addLi(ul, k, v) {{
    const li = el("li");
    li.appendChild(el("span", "", k));
    li.appendChild(el("strong", "", v));
    ul.appendChild(li);
  }}

  function addFunnel(box, label, count, denom, isDrop) {{
    const row = el("div", "funnel-row");
    row.appendChild(el("span", "", label));
    const track = el("div", "funnel-track");
    const fill = el("div", "funnel-fill" + (isDrop ? " funnel-fill-drop" : ""));
    fill.style.width = Math.min(100, Math.round((Number(count) * 100) / denom)) + "%";
    track.appendChild(fill);
    row.appendChild(track);
    row.appendChild(el("strong", "", String(count)));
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

  function renderResults(data) {{
    clear(summaryGrid);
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

    updateRuler(floorVal, cutVal, tKeep, (pol.mode || "adaptive") + " / " + humanRule(diag.outlier_rule || emb), papers);
    pmRbar.textContent = Number(pol.r_bar || 0).toFixed(3);
    pmKeep.textContent = tKeep === null ? "n/a" : Math.round(tKeep * 100) + "%";
    pmFloor.textContent = cutVal.toFixed(3);
    pmAnchors.textContent = String(pol.min_anchor_hits || 0) + "/" + String(pol.n_anchors || 0);

    const weights = pol.weights || {{}};
    const wRel = Number(weights.relevance || 0);
    const wImp = Number(weights.impact || 0);
    const wRec = Number(weights.recency || 0);

    const polPanel = el("div", "panel panel-policy");
    polPanel.appendChild(el("h2", "", "Adaptive Policy"));
    const dl = el("dl", "kv");
    addKv(dl, "Mode / rarity", (pol.mode || "?") + " / " + (pol.rarity_source || "?"));
    addKv(dl, "Query terms", query.retrieval_query || "-");
    addKv(dl, "Floor / mod-z / IQR", Number(pol.abs_floor || 0).toFixed(3) + " / " + Number(pol.modz_cut || 0).toFixed(2) + " / " + Number(pol.iqr_mult || 0).toFixed(2));
    addKv(dl, "Max age", String(pol.max_age || 30) + " yrs");
    const clamps = pol.clamps_fired || [];
    addKv(dl, "Clamps fired", clamps.length ? clamps.join(", ") : "None");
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
    anchorBox.style.marginTop = "0";
    const anchors = pol.anchors || [];
    if (anchors.length) {{
      anchors.forEach(function(a) {{ anchorBox.appendChild(el("span", "anchor-chip", a)); }});
    }} else {{
      anchorBox.appendChild(el("span", "field-hint", "No anchors (anchor gate disabled)"));
    }}
    polPanel.appendChild(anchorBox);

    polPanel.appendChild(el("h2", "sub-h2", "Sources"));
    const sUl = el("ul", "list");
    const sources = diag.sources || {{}};
    Object.keys(sources).forEach(function(name) {{
      const info = sources[name] || {{}};
      const val = info.error
        ? "Error: " + info.error
        : String(info.returned || 0) + (info.cached ? " cached" : "");
      addLi(sUl, humanSource(name), val);
    }});
    polPanel.appendChild(sUl);
    summaryGrid.appendChild(polPanel);

    const diagPanel = el("div", "panel panel-diag");
    diagPanel.appendChild(el("h2", "", "Retrieval Funnel (" + embLabel + ")"));
    const rem = diag.removed || {{}};
    const afterF = Number(diag.after_filters || 0);
    const denom = Math.max(1, afterF);
    const fBars = el("div", "funnel-bars");
    addFunnel(fBars, "Eligible pool", afterF, denom, false);
    addFunnel(fBars, "Anchor drop", rem.anchor_gate || 0, denom, true);
    addFunnel(fBars, "Outlier drop", rem.topical_outliers || 0, denom, true);
    addFunnel(fBars, "Deduped", rem.duplicates || 0, denom, true);
    addFunnel(fBars, "Final ranked", diag.final || papers.length, denom, false);
    diagPanel.appendChild(fBars);

    diagPanel.appendChild(el("h2", "sub-h2", "Filter Drops"));
    const fUl = el("ul", "list");
    const filters = diag.filters || {{}};
    const fKeys = Object.keys(filters);
    if (fKeys.length) {{
      fKeys.forEach(function(k) {{ addLi(fUl, humanFilter(k), String(filters[k])); }});
    }} else {{
      addLi(fUl, "None dropped", "0");
    }}
    diagPanel.appendChild(fUl);
    summaryGrid.appendChild(diagPanel);

    const head = el("div", "papers-head");
    head.appendChild(el("h2", "", "Ranked Literature"));
    head.appendChild(el("span", "papers-sub", "Factor bars normalized 0 to 1 within this pool (impact uses citations per year)."));
    resultsList.appendChild(head);

    if (!papers.length) {{
      resultsList.appendChild(el("div", "empty-state", "No papers matched after eligibility filtering and adaptive gating."));
      resultsSection.classList.remove("hidden");
      pipelineLedger.classList.add("hidden");
      return;
    }}

    papers.forEach(function(row) {{
      const art = el("article", "paper-row");
      art.setAttribute("data-rank", String(row.rank));
      art.addEventListener("pointerenter", function() {{
        const dot = rulerDots.querySelector('.paper-dot[data-rank="' + row.rank + '"]');
        if (dot) dot.classList.add("is-active");
      }});
      art.addEventListener("pointerleave", function() {{
        const dot = rulerDots.querySelector('.paper-dot[data-rank="' + row.rank + '"]');
        if (dot) dot.classList.remove("is-active");
      }});
      art.appendChild(el("div", "paper-rank", "#" + String(row.rank).padStart(2, "0")));

      const body = el("div", "paper-body");
      body.appendChild(el("h3", "", row.title || "(untitled)"));
      const meta = el("p", "paper-meta");
      const yr = row.year === null || row.year === undefined ? "n/a" : String(row.year);
      const venue = row.venue || "Unknown venue";
      const cites = row.citations === null || row.citations === undefined
        ? "Cites n/a"
        : Number(row.citations).toLocaleString() + " cites";
      meta.appendChild(el("span", "", yr));
      meta.appendChild(el("span", "", venue));
      meta.appendChild(el("span", "source-tag", humanSource(row.source || "")));
      meta.appendChild(el("span", "", cites));
      body.appendChild(meta);

      if (row.snippet) {{
        body.appendChild(el("p", "paper-snippet", row.snippet));
      }}

      const metrics = el("div", "paper-metrics");
      const simS = el("span", "", "Similarity ");
      simS.appendChild(el("strong", "", Number(row.similarity || 0).toFixed(3)));
      const hitS = el("span", "", "Anchor hits ");
      hitS.appendChild(el("strong", "", String(row.anchor_hits || 0)));
      metrics.appendChild(simS);
      metrics.appendChild(hitS);
      body.appendChild(metrics);

      if (row.components && typeof row.components === "object") {{
        const bars = el("div", "score-bars");
        [["Rel", "relevance"], ["Impact /yr", "impact"], ["Recency", "recency"]].forEach(function(pair) {{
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
        body.appendChild(bars);
      }}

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
      if (!pdfUrl) {{
        links.appendChild(el("span", "no-pdf-note", "No direct OA PDF"));
      }}
      body.appendChild(links);
      art.appendChild(body);

      const scoreBox = el("div", "paper-score");
      scoreBox.appendChild(el("strong", "", Number(row.score || 0).toFixed(3)));
      scoreBox.appendChild(el("span", "", "score"));
      art.appendChild(scoreBox);

      resultsList.appendChild(art);
    }});

    resultsSection.classList.remove("hidden");
    pipelineLedger.classList.add("hidden");
    resultsSection.scrollIntoView({{ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }});
  }}

  async function runSearch(e) {{
    if (e) e.preventDefault();
    hideError();
    const topic = topicInput.value.trim();
    if (!topic) {{
      showError("Enter a topic summary or research question first.");
      topicInput.focus();
      return;
    }}
    const sources = Array.from(document.querySelectorAll('.toggle-pill[aria-pressed="true"]')).map(function(btn) {{
      return btn.getAttribute("data-source");
    }});
    if (!sources.length) {{
      showError("Select at least one open database.");
      return;
    }}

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
    downloadBtn.classList.add("hidden");
    newSearchBtn.classList.add("hidden");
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
        return;
      }}
      lastPayload = data;
      renderResults(data);
      downloadBtn.classList.remove("hidden");
      newSearchBtn.classList.remove("hidden");
      const elapsed = ((Date.now() - started) / 1000).toFixed(1);
      searchStatus.textContent = "Calibrated and ranked " + pluralPapers((data.papers || []).length) + " in " + elapsed + "s.";
    }} catch (_err) {{
      showError("Could not reach the local Paperfinder server.");
      searchStatus.textContent = "Disconnected";
    }} finally {{
      if (timerId) {{ clearInterval(timerId); timerId = null; }}
      searchBtn.disabled = false;
    }}
  }}

  form.addEventListener("submit", runSearch);
  topicInput.addEventListener("keydown", function(e) {{
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {{
      runSearch(e);
    }}
  }});

  downloadBtn.addEventListener("click", function() {{
    if (!lastPayload) return;
    const blob = new Blob([JSON.stringify(lastPayload, null, 2)], {{ type: "application/json" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "paperfinder-results.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }});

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
