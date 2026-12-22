"""§11.3: ephemeral loopback viewer.

Security invariants:
- Bind 127.0.0.1:0 only (never 0.0.0.0).
- Unguessable secrets.token_urlsafe(16) path prefix.
- Strict Host header allowlist: 127.0.0.1, localhost, ::1 (else 403).
- POST-only shutdown endpoint (GET returns 405).
- Escape all untrusted metadata via html.escape; inject token via json.dumps.
- Cache-Control: no-store and X-Content-Type-Options: nosniff on every response.
- Exact Content-Length with HTTP/1.1. Zero external requests. Zero disk writes.
"""
from __future__ import annotations

import html
import json
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import report
from .sources.base import safe_http_url

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _parse_host_header(raw_host: str | None) -> str | None:
    if not raw_host:
        return None
    h = raw_host.strip()
    if h.startswith("["):
        end = h.find("]")
        if end == -1:
            return None
        return h[1:end].lower()
    if h.count(":") == 1:
        host, _port = h.rsplit(":", 1)
        return host.lower()
    return h.lower()


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _render_html(result, token: str, explain: bool = False) -> bytes:
    data = report.to_dict(result, explain=explain)
    query = data.get("query") or {}
    pol = data.get("policy") or {}
    papers = data.get("papers") or []
    diag = data.get("diagnostics") or {}

    weights = pol.get("weights") or {}
    w_rel = float(weights.get("relevance", 0.0))
    w_imp = float(weights.get("impact", 0.0))
    w_rec = float(weights.get("recency", 0.0))

    anchors_html = "".join(
        f'<span class="chip">{_esc(a)}</span>' for a in (pol.get("anchors") or [])
    ) or '<span class="muted">None (anchor gate disabled)</span>'

    clamps = pol.get("clamps_fired") or []
    clamps_html = (
        ", ".join(f"<code>{_esc(c)}</code>" for c in clamps)
        if clamps else '<span class="muted">None</span>'
    )

    papers_html_parts: list[str] = []
    for row in papers:
        title = _esc(row.get("title", ""))
        rank = int(row.get("rank", 0))
        year = _esc(row.get("year") if row.get("year") is not None else "n/a")
        venue = _esc(row.get("venue") or "Unknown venue")
        source = _esc(row.get("source") or "")
        cites = row.get("citations")
        cites_label = f"{int(cites):,} citations" if cites is not None else "Citations n/a"
        sim = f"{float(row.get('similarity', 0.0)):.3f}"
        hits = int(row.get("anchor_hits", 0))
        score = f"{float(row.get('score', 0.0)):.3f}"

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
                    f'<a class="btn btn-link" href="{_esc(doi_url)}" '
                    f'target="_blank" rel="noopener noreferrer">DOI</a>'
                )
        url_safe = safe_http_url(row.get("url"))
        if url_safe and not doi_raw:
            links.append(
                f'<a class="btn btn-link" href="{_esc(url_safe)}" '
                f'target="_blank" rel="noopener noreferrer">Landing page</a>'
            )

        comp_html = ""
        comps = row.get("components")
        if isinstance(comps, dict) and comps:
            bars = []
            for label, key in (("Rel", "relevance"), ("Impact", "impact"), ("Recency", "recency")):
                if key in comps:
                    pct = max(0, min(100, int(round(float(comps[key]) * 100))))
                    bars.append(
                        f'<div class="bar-row">'
                        f'<span>{label}</span>'
                        f'<div class="bar"><div class="fill fill-{key}" style="width:{pct}%"></div></div>'
                        f'<span>{float(comps[key]):.2f}</span>'
                        f'</div>'
                    )
            comp_html = f'<div class="bars">{"".join(bars)}</div>'

        papers_html_parts.append(
            f'<article class="card paper">'
            f'<div class="paper-head">'
            f'<span class="rank">#{rank}</span>'
            f'<div class="paper-title-wrap">'
            f'<h3>{title}</h3>'
            f'<p class="meta">{year} &middot; {venue} &middot; <span class="badge">{source}</span> &middot; {_esc(cites_label)}</p>'
            f'</div>'
            f'<div class="score-pill" title="Composite score">{score}</div>'
            f'</div>'
            f'<div class="stats">'
            f'<span>Similarity <strong>{sim}</strong></span>'
            f'<span>Anchor hits <strong>{hits}</strong></span>'
            f'</div>'
            f'{comp_html}'
            f'<div class="actions">{"".join(links)}</div>'
            f'</article>'
        )

    papers_html = (
        "\n".join(papers_html_parts)
        if papers_html_parts
        else '<div class="card empty">No papers matched after eligibility filtering and adaptive gating.</div>'
    )

    filters_items = "".join(
        f"<li><span>{_esc(k)}</span><strong>{int(v)}</strong></li>"
        for k, v in (diag.get("filters") or {}).items()
    ) or '<li class="muted">None dropped</li>'

    removed = diag.get("removed") or {}
    sources_items = "".join(
        f'<li><span>{_esc(name)}</span><strong>'
        f'{_esc("ERR: " + str(info["error"]) if "error" in info else str(info.get("returned", 0)) + (" (cached)" if info.get("cached") else ""))}'
        f'</strong></li>'
        for name, info in (diag.get("sources") or {}).items()
    )

    token_js = json.dumps(token)
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>paperfinder &mdash; {_esc(query.get("topic", ""))}</title>
<style>
:root {{
  color-scheme: light dark;
  --bg: #f6f7f9;
  --card: #ffffff;
  --fg: #14181f;
  --muted: #5a6472;
  --border: #dfe4ec;
  --accent: #1d4ed8;
  --accent-soft: #e8eefc;
  --pdf: #0f766e;
  --warn: #b45309;
  --rel: #2563eb;
  --imp: #7c3aed;
  --rec: #059669;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #0f131a;
    --card: #161c26;
    --fg: #e8ecf2;
    --muted: #98a2b3;
    --border: #2a3444;
    --accent: #60a5fa;
    --accent-soft: #1b2942;
    --pdf: #2dd4bf;
    --warn: #f59e0b;
    --rel: #60a5fa;
    --imp: #a78bfa;
    --rec: #34d399;
  }}
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: var(--bg);
  color: var(--fg);
  line-height: 1.5;
}}
.wrap {{ max-width: 980px; margin: 0 auto; padding: 28px 20px 64px; }}
header {{
  display: flex; flex-wrap: wrap; gap: 16px;
  justify-content: space-between; align-items: flex-start;
  margin-bottom: 24px;
}}
.brand {{ font-size: 12px; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); font-weight: 700; }}
h1 {{ margin: 4px 0 6px; font-size: 24px; line-height: 1.25; }}
.sub {{ margin: 0; font-size: 13px; color: var(--muted); }}
.btn {{
  display: inline-block; padding: 7px 13px; border-radius: 7px; font-size: 13px;
  font-weight: 600; text-decoration: none; cursor: pointer;
  border: 1px solid var(--border); background: var(--card); color: var(--fg);
}}
.btn-close {{ border-color: var(--border); }}
.btn-close:hover {{ border-color: var(--warn); color: var(--warn); }}
.btn-pdf {{ background: var(--pdf); color: #0b1117; border-color: transparent; }}
.btn-link:hover {{ border-color: var(--accent); color: var(--accent); }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; margin-bottom: 24px; }}
.card {{
  background: var(--card); border: 1px solid var(--border);
  border-radius: 10px; padding: 16px 18px;
}}
.card h2 {{ margin: 0 0 10px; font-size: 14px; text-transform: uppercase; letter-spacing: .06em; color: var(--muted); }}
.kv {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 14px; font-size: 13px; margin: 0; }}
.kv dt {{ color: var(--muted); }}
.kv dd {{ margin: 0; font-weight: 600; text-align: right; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }}
.chip {{ background: var(--accent-soft); color: var(--accent); padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
.muted {{ color: var(--muted); font-size: 12px; }}
.weight-bar {{ display: flex; height: 8px; border-radius: 4px; overflow: hidden; margin: 10px 0 6px; }}
.weight-rel {{ background: var(--rel); }}
.weight-imp {{ background: var(--imp); }}
.weight-rec {{ background: var(--rec); }}
ul.list {{ list-style: none; padding: 0; margin: 0; font-size: 13px; }}
ul.list li {{ display: flex; justify-content: space-between; padding: 3px 0; border-bottom: 1px dashed var(--border); }}
ul.list li:last-child {{ border-bottom: none; }}
.paper {{ margin-bottom: 12px; }}
.paper-head {{ display: flex; gap: 12px; align-items: flex-start; }}
.rank {{
  font-size: 13px; font-weight: 700; color: var(--muted);
  min-width: 30px; padding-top: 2px;
}}
.paper-title-wrap {{ flex: 1; min-width: 0; }}
.paper h3 {{ margin: 0 0 4px; font-size: 16px; line-height: 1.35; }}
.meta {{ margin: 0; font-size: 13px; color: var(--muted); }}
.badge {{
  display: inline-block; padding: 1px 7px; border-radius: 4px;
  border: 1px solid var(--border); font-size: 11px; text-transform: uppercase;
}}
.score-pill {{
  font-weight: 700; font-size: 14px; padding: 4px 10px;
  border-radius: 7px; background: var(--accent-soft); color: var(--accent);
}}
.stats {{ display: flex; gap: 18px; font-size: 12px; color: var(--muted); margin: 10px 0 0 42px; }}
.bars {{ margin: 10px 0 0 42px; max-width: 360px; display: grid; gap: 4px; }}
.bar-row {{ display: grid; grid-template-columns: 56px 1fr 34px; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); }}
.bar {{ height: 6px; border-radius: 3px; background: var(--border); overflow: hidden; }}
.fill {{ height: 100%; }}
.fill-relevance {{ background: var(--rel); }}
.fill-impact {{ background: var(--imp); }}
.fill-recency {{ background: var(--rec); }}
.actions {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 0 42px; }}
.empty {{ text-align: center; color: var(--muted); padding: 36px; }}
.status {{ font-size: 13px; color: var(--muted); margin-top: 6px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="brand">paperfinder &middot; local ephemeral viewer</div>
      <h1>{_esc(query.get("topic", ""))}</h1>
      <p class="sub">Retrieval query: <code>{_esc(query.get("retrieval_query", ""))}</code> &middot; Showing {len(papers)} paper(s) &middot; Embedder: <code>{_esc(diag.get("embedder", ""))}</code></p>
    </div>
    <div>
      <button id="close-btn" class="btn btn-close" type="button">Close server</button>
      <div id="status" class="status"></div>
    </div>
  </header>

  <section class="grid">
    <div class="card">
      <h2>Adaptive Policy</h2>
      <dl class="kv">
        <dt>Mode / rarity</dt><dd>{_esc(pol.get("mode", ""))} / {_esc(pol.get("rarity_source", ""))}</dd>
        <dt>Mean rarity (r&#772;)</dt><dd>{float(pol.get("r_bar", 0.0)):.3f}</dd>
        <dt>Target keep</dt><dd>{_esc("n/a" if pol.get("target_keep") is None else f"{float(pol['target_keep']):.3f}")}</dd>
        <dt>Effective cut</dt><dd>{float(pol.get("effective_cut", 0.0)):.3f} ({_esc(diag.get("outlier_rule", ""))})</dd>
        <dt>Abs floor / mod-z / IQR</dt><dd>{float(pol.get("abs_floor", 0.0)):.3f} / {float(pol.get("modz_cut", 0.0)):.2f} / {float(pol.get("iqr_mult", 0.0)):.2f}</dd>
        <dt>Min anchor hits</dt><dd>{int(pol.get("min_anchor_hits", 0))} of {int(pol.get("n_anchors", 0))}</dd>
        <dt>Max age</dt><dd>{int(pol.get("max_age", 30))} yrs</dd>
        <dt>Clamps fired</dt><dd>{clamps_html}</dd>
      </dl>
      <div class="weight-bar" title="Ranking weights">
        <div class="weight-rel" style="width:{w_rel * 100:.1f}%"></div>
        <div class="weight-imp" style="width:{w_imp * 100:.1f}%"></div>
        <div class="weight-rec" style="width:{w_rec * 100:.1f}%"></div>
      </div>
      <div class="muted">Rel {w_rel:.2f} &middot; Impact {w_imp:.2f} &middot; Recency {w_rec:.2f}</div>
      <div class="chips">{anchors_html}</div>
    </div>

    <div class="card">
      <h2>Pipeline Diagnostics</h2>
      <ul class="list">
        <li><span>After eligibility filters</span><strong>{int(diag.get("after_filters", 0))}</strong></li>
        <li><span>Dropped by anchor gate</span><strong>{int(removed.get("anchor_gate", 0))}</strong></li>
        <li><span>Dropped as topical outliers</span><strong>{int(removed.get("topical_outliers", 0))}</strong></li>
        <li><span>Collapsed duplicates</span><strong>{int(removed.get("duplicates", 0))}</strong></li>
        <li><span>Final ranked papers</span><strong>{int(diag.get("final", len(papers)))}</strong></li>
      </ul>
      <h2 style="margin-top:14px">Filter Drops</h2>
      <ul class="list">{filters_items}</ul>
      <h2 style="margin-top:14px">Sources</h2>
      <ul class="list">{sources_items}</ul>
    </div>
  </section>

  <section>
    {papers_html}
  </section>
</div>
<script>
(function() {{
  const token = {token_js};
  const btn = document.getElementById("close-btn");
  const status = document.getElementById("status");
  btn.addEventListener("click", async function() {{
    btn.disabled = true;
    status.textContent = "Closing server...";
    try {{
      const res = await fetch("/" + token + "/shutdown", {{ method: "POST" }});
      if (res.ok) {{
        status.textContent = "Server closed. You can close this tab.";
      }} else {{
        status.textContent = "Close failed (" + res.status + ").";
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


class _ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def start_server(
    result,
    *,
    idle_timeout: float = 1800,
    explain: bool = False,
) -> tuple[_ViewerServer, str, str, threading.Event, threading.Thread]:
    """Start the loopback viewer server and return (server, url, token, stop_event, thread)."""
    token = secrets.token_urlsafe(16)
    page_bytes = _render_html(result, token, explain=explain)
    json_bytes = report.to_json(result, explain=explain).encode("utf-8")
    stop_event = threading.Event()
    activity = {"ts": time.monotonic()}
    activity_lock = threading.Lock()

    html_path = f"/{token}/"
    json_path = f"/{token}/data.json"
    shutdown_path = f"/{token}/shutdown"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return  # keep stderr clean

        def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'",
            )
            if extra:
                for k, v in extra.items():
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _check_host(self) -> bool:
            host = _parse_host_header(self.headers.get("Host"))
            if host not in _ALLOWED_HOSTS:
                self._send(403, b"Forbidden", "text/plain; charset=utf-8")
                return False
            return True

        def _touch(self):
            with activity_lock:
                activity["ts"] = time.monotonic()

        def do_GET(self):
            if not self._check_host():
                return
            path = self.path.split("?", 1)[0]
            if path == html_path:
                self._touch()
                self._send(200, page_bytes, "text/html; charset=utf-8")
            elif path == json_path:
                self._touch()
                self._send(200, json_bytes, "application/json; charset=utf-8")
            elif path == shutdown_path:
                self._send(405, b"Method Not Allowed", "text/plain; charset=utf-8", {"Allow": "POST"})
            else:
                self._send(404, b"Not Found", "text/plain; charset=utf-8")

        def do_POST(self):
            if not self._check_host():
                return
            path = self.path.split("?", 1)[0]
            if path == shutdown_path:
                self._touch()
                body = b'{"closed": true}'
                self._send(200, body, "application/json; charset=utf-8")
                stop_event.set()
            else:
                self._send(404, b"Not Found", "text/plain; charset=utf-8")

        def do_HEAD(self):
            if not self._check_host():
                return
            self._send(404, b"", "text/plain; charset=utf-8")

    # Bind 127.0.0.1:0, retry once on transient bind error (§11.3)
    try:
        server = _ViewerServer(("127.0.0.1", 0), Handler)
    except OSError:
        server = _ViewerServer(("127.0.0.1", 0), Handler)

    server._activity = activity  # type: ignore[attr-defined]
    server._activity_lock = activity_lock  # type: ignore[attr-defined]
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}{html_path}"

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, url, token, stop_event, thread


def serve(
    result,
    open_browser: bool = True,
    idle_timeout: float = 1800,
    explain: bool = False,
) -> None:
    """Run the ephemeral loopback viewer until POST shutdown, Ctrl+C, or idle timeout."""
    server, url, _token, stop_event, thread = start_server(
        result, idle_timeout=idle_timeout, explain=explain,
    )
    activity = server._activity  # type: ignore[attr-defined]
    activity_lock = server._activity_lock  # type: ignore[attr-defined]

    try:
        if open_browser:
            opened = False
            try:
                opened = bool(webbrowser.open(url))
            except Exception:
                opened = False
            if not opened:
                print(f"Viewer URL: {url}", file=sys.stderr)
        else:
            print(f"Viewer URL: {url}", file=sys.stderr)

        timeout_s = max(0.05, float(idle_timeout))
        while not stop_event.is_set():
            with activity_lock:
                elapsed = time.monotonic() - activity["ts"]
            remaining = timeout_s - elapsed
            if remaining <= 0.0:
                break
            stop_event.wait(timeout=min(remaining, 0.25))
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
