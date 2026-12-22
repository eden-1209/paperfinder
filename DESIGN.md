# Paperfinder Dashboard — Design & Art Direction

## Phase 0: Brief
- **Subject:** Paperfinder, a local, legal, open-access research paper finder whose differentiating layer is its adaptive keyword-driven thresholding policy (no fixed similarity cutoff; thresholds derive from the query's own rarity and pool spread).
- **Audience:** Researchers, engineers, and students running `paperfinder` locally from the terminal to gather real, legally accessible literature without paywalls.
- **Job:** Turn a free-text topic summary into a transparent, auditable, ranked reading list in seconds, while making *why* each paper survived or was dropped immediately legible.
- **Hard constraints (from SPEC §11.3):** Single self-contained in-memory HTTP response served from `127.0.0.1:0` under an unguessable token path. Zero external requests (no CDNs, no Google Fonts, no external JS/CSS/images), zero disk template reads, strict CSP, `html.escape` / DOM `textContent` escaping only, `Host` allowlist (`403`), `POST`-only shutdown (`405` on `GET`).
- **Baseline `/jury` score (blind critic, prior UI):** `5.4 / 10` (Design 5, Usability 6, Creativity 5, Content 6; Sem/SEO 4, Anim 5, A11y 5, WPO 9, Resp 6, Markup 4).

## Phase 1: Concept

| | A. Optical Sieve / Calibration Plate | B. Card Catalog Drawer | C. Tabular Ledger |
|---|---|---|---|
| Idea | The dashboard is a precision optical sieve: your topic sets the aperture, and candidate papers pass through visible rarity and similarity gates until only the sharpest matches lock in. | Each search pulls a library card-catalog drawer with stacked source tabs. | A single monospace spreadsheet ledger where every metric is a column header. |
| Anchor | Paperfinder's literal core engine: adaptive `r̄`, `target_keep`, `NOISE_FLOOR`, `modz_cut`, `iqr_mult`, and anchor gate. | Multi-database scholarly search. | Auditable component scores. |
| Signature | Live SVG Calibration Ruler: subtly breathes at rest; slides and locks to real `NOISE_FLOOR` on embedder switch and to real derived `policy` metrics + 4-stage funnel counts after search. | Drawer pull / tab flip. | Column sort highlight. |
| Emotion | Calm precision, scholarly authority, trustworthy instrument. | Nostalgic, warm. | Utilitarian, austere. |
| O / F / Fe / P | **5 / 5 / 5 / 1** | 3 / 4 / 4 / 3 | 3 / 3 / 4 / 4 |

**Selected:** **A. Optical Sieve / Calibration Plate** — impossible to transplant onto another product because every coordinate on the SVG instrument maps directly to Paperfinder's actual policy math.

```text
Idea:        A precision calibration plate where your topic sets the aperture and an adaptive sieve separates open-access research from noise.
Metaphor:    Optical bench / archival scientific plate (rulers, ticks, hairlines, apertures, bibliographic index rows).
Signature:   Live SVG Adaptive Calibration Ruler + 4-stage retrieval funnel that breathes subtly at rest, shifts immediately when switching embedders, and locks to real derived policy values on search.
Emotion:     Calm, exact, trustworthy, unmistakably academic.
Motion verb: "Calibrate and lock" (crisp decelerating settle, hairline tick glides, flood inversions, zero bounce).
Screenshot:  Full 1440x900 bench: high-contrast serif masthead paired with the dark-ink optical sieve plate, clean full-width query instrument, and crisp 4-stage pipeline ledger below.
```

## Phase 2: Art Direction System

### Palette (two intentional designed themes via `prefers-color-scheme`)
Avoids SaaS `#1D4ED8` blue, warm cream + terracotta, acid-green on black, and purple-blue gradients.

**Light theme — Archival Mineral Vellum (default)**
- `ground`: `#ECEFED` (cool mineral archival paper)
- `surface`: `#F7F9F7` (calibration plate face)
- `ink`: `#101917` (deep forest-carbon ink, contrast > 15:1 on ground)
- `muted`: `#475752` (secondary copy, contrast > 6.4:1 on ground — clears AA with margin)
- `line`: `#C5CFCB` (precision ruling hairlines)
- `accent`: `#0B5D4E` (botanical Prussian teal — primary action, signal band, active controls, contrast > 7.2:1 with `#F7F9F7`)
- `accent-soft`: `#D9E8E4` (active pill tint)
- `warn`: `#9A4D00` (burnt ochre-amber — stop server hover fill & clamp alerts, contrast > 5.7:1 with `#F7F9F7`)
- `impact`: `#5B4B8A` (muted archival slate-violet — impact weight bar segment only)
- `recency`: `#2D6A4F` (sage mineral — recency weight bar segment only)

**Dark theme — Observatory Slate**
- `ground`: `#0C1211`
- `surface`: `#131C1A`
- `ink`: `#E7ECEA`
- `muted`: `#94A6A0` (contrast > 7.1:1 on ground)
- `line`: `#263532`
- `accent`: `#4CD3B8` (signal mineral mint, dark ink `#081412` on filled CTA)
- `accent-soft`: `#142E29`
- `warn`: `#F2B44C`

### Typography (zero CDN, zero disk reads, offline cross-platform)
- **Display (`--f-display`):** `"Iowan Old Style", "New York", "Baskerville", Georgia, serif` — optical monograph voice, negative tracking `-0.03em` to `-0.04em`, line-height `0.98`, descender padding safe.
- **Body / UI (`--f-sans`):** `"Avenir Next", "Helvetica Neue", "Segoe UI", system-ui, sans-serif` — clean humanist-geometric legibility, 15 to 17 px body, 1.5 leading.
- **Data / Instrument (`--f-mono`):** `ui-monospace, "SF Mono", Menlo, Consolas, monospace` with `font-variant-numeric: tabular-nums` — reserved strictly for numeric readouts, cosine ticks, DOIs, and filter counters.
- **Fluid scale:** `--t-display: clamp(2.35rem, 1.2rem + 3.8vw, 4.25rem)`, `--t-lg: clamp(1.35rem, 1.1rem + 1vw, 1.9rem)`, `--t-body: clamp(0.95rem, 0.92rem + 0.15vw, 1.05rem)`, `--t-sm: 0.85rem`, `--t-xs: 0.75rem`.

### Grid, Rhythm & Shape
- **Grid:** 12-column CSS Grid (`max-width: 1240px`, `--gutter: clamp(18px, 3vw, 40px)`), collapsing cleanly to 1 balanced column at `<= 900px` and tailored 390 px phone composition at `<= 640px`.
- **Radius:** One strict instrument radius: `3px` for controls, surfaces, and plates (`999px` only for the 7 px loopback status indicator dot). Zero soft SaaS drop shadows; elevation uses crisp hairline rules and solid fills.
- **Motion language:** Single ease `cubic-bezier(0.22, 1, 0.36, 1)` ("calibrate and lock"). One subtle resting idle animation on the SVG calibration scan reticle (`transform` only, paused under `prefers-reduced-motion`). Primary buttons use **directional fill-flood + `-1px` lift + `:active` scale detent** (never color-only or opacity-only). Every hover rule lives inside `@media (hover: hover)` and mirrors on `:focus-visible`.

### Composition Plan (Desktop 1440×900)
```text
[Skip to search (focus-only)]
+-----------------------------------------------------------------------------+
| [Aperture SVG] Paperfinder          Local loopback | [● Local / Stop]       |
+-----------------------------------------------------------------------------+
| Col 1..7                                  | Col 8..12                       |
|  Find papers that match                   |  [Live SVG Calibration Ruler]   |
|  your actual question.                    |  0.00  noise  |floor|  signal   |
|  Short 2-line honest explanation.         |  r̄ · keep · cut · active mode  |
|                                           |  Embedder slider ticks live     |
+-----------------------------------------------------------------------------+
| FULL-WIDTH 12-COL SEARCH INSTRUMENT                                         |
|  Topic textarea (clean, no autofocus trap)                                  |
|  Sample query chips (4 clickable real examples)                             |
|  Sources: 7 styled pill toggles (proper names: arXiv, Europe PMC, Crossref, |
|           DOAJ, OpenAlex [key], Semantic Scholar [key], CORE [key])         |
|  Params (5-col full width): Top | Per source | Max age | Embedder | Email   |
|  Options (balanced row) + [Find Papers CTA (fill flood)] + [Download JSON]  |
+-----------------------------------------------------------------------------+
| [RESULTS SECTION — appears on submit, hidden cleanly pre-search]            |
|  Policy & Funnel Strip | Ranked Bibliographic Ledger Rows (inline score bar)|
+-----------------------------------------------------------------------------+
| PRE-SEARCH BENCH (fills 1440x900 with purpose, zero dead void)              |
|  01 Extract  |  02 Retrieve  |  03 Calibrate  |  04 Rank (4-col ledger)     |
+-----------------------------------------------------------------------------+
| Footer colophon: Legal open-access only · 127.0.0.1 loopback · Zero tracking|
+-----------------------------------------------------------------------------+
```

### Genericness Test
- Removed eyebrow pill `"PAPERFINDER · LEGAL OPEN-ACCESS RESEARCH FINDER"` and middle-dot strings.
- Removed `#1D4ED8` blue SaaS card centered over empty pale gray.
- Removed raw OS checkboxes, `autofocus` jump, and desktop-only shortcut copy on phone.
- Removed em/en dashes from visible UI copy.
- Replaced with a bespoke mineral-vellum calibration bench featuring an actual live SVG **Adaptive Policy Ruler** tied to `NOISE_FLOOR` and real `Policy` output.
- Idle motion: subtle horizontal sweep of the calibration reticle hairline on the SVG ruler (`transform`, single clock, disabled under `prefers-reduced-motion`).
