"""§11.3: ephemeral loopback viewer and interactive dashboard.

Security invariants:
- Bind 127.0.0.1:0 only (never 0.0.0.0).
- Unguessable secrets.token_urlsafe(16) path prefix.
- Strict Host header allowlist: 127.0.0.1, localhost, ::1 (else 403).
- POST-only shutdown endpoint (GET returns 405).
- Escape all untrusted metadata via html.escape (SSR) and textContent (dashboard JS);
  inject token via json.dumps; validate link schemes are http(s).
- Cache-Control: no-store, X-Content-Type-Options: nosniff, and strict CSP on every response.
- Exact Content-Length with HTTP/1.1. Zero external requests. Zero disk writes.
"""
from __future__ import annotations

import json
import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import dashboard_ui, pipeline, report
from .sources import SOURCE_NAMES

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_MAX_SEARCH_BODY = 65536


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


def _render_html(result, token: str, explain: bool = False, canonical_url: str = "") -> bytes:
    return dashboard_ui.render_results_html(result, token, explain=explain, canonical_url=canonical_url)


def _render_dashboard_html(token: str, defaults: dict, canonical_url: str = "") -> bytes:
    return dashboard_ui.render_dashboard_html(token, defaults, canonical_url=canonical_url)


class _ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _send_response(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: bytes,
    content_type: str,
    extra: dict | None = None,
) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header(
        "Content-Security-Policy",
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data:",
    )
    if extra:
        for k, v in extra.items():
            handler.send_header(k, v)
    handler.send_header("Connection", "close")
    handler.end_headers()
    handler.wfile.write(body)


def _send_404(handler: BaseHTTPRequestHandler) -> None:
    _send_response(handler, 404, dashboard_ui.render_404_html(), "text/html; charset=utf-8")


def _bind_loopback(handler_cls) -> _ViewerServer:
    # Bind 127.0.0.1:0, retry once on transient bind error (§11.3)
    try:
        return _ViewerServer(("127.0.0.1", 0), handler_cls)
    except OSError:
        return _ViewerServer(("127.0.0.1", 0), handler_cls)


def start_server(
    result,
    *,
    idle_timeout: float = 1800,
    explain: bool = False,
) -> tuple[_ViewerServer, str, str, threading.Event, threading.Thread]:
    """Start the static loopback viewer server and return (server, url, token, stop_event, thread)."""
    token = secrets.token_urlsafe(16)
    json_bytes = report.to_json(result, explain=explain).encode("utf-8")
    og_bytes = dashboard_ui.OG_RESULTS_PNG_BYTES or dashboard_ui.OG_PNG_BYTES
    stop_event = threading.Event()
    activity = {"ts": time.monotonic()}
    activity_lock = threading.Lock()
    page_holder: dict[str, bytes] = {}

    html_path = f"/{token}/"
    json_path = f"/{token}/data.json"
    og_path = f"/{token}/og.png"
    shutdown_path = f"/{token}/shutdown"

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return

        def _check_host(self) -> bool:
            if _parse_host_header(self.headers.get("Host")) not in _ALLOWED_HOSTS:
                _send_response(self, 403, b"Forbidden", "text/plain; charset=utf-8")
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
                _send_response(self, 200, page_holder["html"], "text/html; charset=utf-8")
            elif path == json_path:
                self._touch()
                _send_response(self, 200, json_bytes, "application/json; charset=utf-8")
            elif path == og_path and og_bytes:
                _send_response(self, 200, og_bytes, "image/png")
            elif path == shutdown_path:
                _send_response(self, 405, b"Method Not Allowed", "text/plain; charset=utf-8", {"Allow": "POST"})
            else:
                _send_404(self)

        def do_POST(self):
            if not self._check_host():
                return
            path = self.path.split("?", 1)[0]
            if path == shutdown_path:
                self._touch()
                _send_response(self, 200, b'{"closed": true}', "application/json; charset=utf-8")
                stop_event.set()
            else:
                _send_404(self)

        def do_HEAD(self):
            if not self._check_host():
                return
            _send_response(self, 404, b"", "text/html; charset=utf-8")

    server = _bind_loopback(Handler)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}{html_path}"
    page_holder["html"] = _render_html(result, token, explain=explain, canonical_url=url)
    server._activity = activity  # type: ignore[attr-defined]
    server._activity_lock = activity_lock  # type: ignore[attr-defined]

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, url, token, stop_event, thread


def start_dashboard_server(
    *,
    defaults: dict | None = None,
    idle_timeout: float = 1800,
) -> tuple[_ViewerServer, str, str, threading.Event, threading.Thread]:
    """Start the interactive loopback search dashboard server."""
    cfg = dict(defaults or {})
    token = secrets.token_urlsafe(16)
    og_bytes = dashboard_ui.OG_PNG_BYTES
    stop_event = threading.Event()
    activity = {"ts": time.monotonic()}
    activity_lock = threading.Lock()
    state_lock = threading.Lock()
    search_lock = threading.Lock()
    state = {"latest_json": b'{"query":{},"policy":{},"papers":[],"diagnostics":{}}'}
    page_holder: dict[str, bytes] = {}

    html_path = f"/{token}/"
    json_path = f"/{token}/data.json"
    og_path = f"/{token}/og.png"
    search_path = f"/{token}/search"
    shutdown_path = f"/{token}/shutdown"
    allowed_sources = set(SOURCE_NAMES)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            return

        def _check_host(self) -> bool:
            if _parse_host_header(self.headers.get("Host")) not in _ALLOWED_HOSTS:
                _send_response(self, 403, b"Forbidden", "text/plain; charset=utf-8")
                return False
            return True

        def _touch(self):
            with activity_lock:
                activity["ts"] = time.monotonic()

        def _handle_search(self):
            try:
                content_len = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                _send_response(self, 400, b'{"error":"invalid Content-Length"}', "application/json; charset=utf-8")
                return
            if content_len < 0 or content_len > _MAX_SEARCH_BODY:
                _send_response(self, 413, b'{"error":"request body too large"}', "application/json; charset=utf-8")
                return
            raw = self.rfile.read(content_len) if content_len else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object expected")
            except (UnicodeDecodeError, ValueError) as e:
                err_b = json.dumps({"error": f"bad JSON: {e}"}).encode("utf-8")
                _send_response(self, 400, err_b, "application/json; charset=utf-8")
                return

            topic = str(body.get("topic") or "").strip()
            if not topic:
                _send_response(self, 400, b'{"error":"topic must not be empty"}', "application/json; charset=utf-8")
                return

            raw_sources = body.get("sources")
            if raw_sources is None:
                req_sources = ["arxiv", "europepmc", "crossref", "doaj"]
            elif isinstance(raw_sources, list):
                req_sources = [str(s).strip().lower() for s in raw_sources if str(s).strip().lower() in allowed_sources]
            else:
                _send_response(self, 400, b'{"error":"sources must be a list"}', "application/json; charset=utf-8")
                return
            if not req_sources:
                _send_response(self, 400, b'{"error":"select at least one valid source"}', "application/json; charset=utf-8")
                return

            try:
                top = max(1, min(int(body.get("top", cfg.get("top", 15))), 100))
                per_source = max(1, min(int(body.get("per_source", cfg.get("per_source", 60))), 200))
                max_age_raw = body.get("max_age")
                max_age = None if max_age_raw in (None, "") else max(1, min(int(max_age_raw), 60))
            except (TypeError, ValueError) as e:
                err_b = json.dumps({"error": f"invalid numeric parameter: {e}"}).encode("utf-8")
                _send_response(self, 400, err_b, "application/json; charset=utf-8")
                return

            emb_name = str(body.get("embedder_name") or cfg.get("embedder_name") or "auto").lower()
            if emb_name not in ("auto", "model2vec", "tfidf"):
                emb_name = "auto"

            explain = bool(body.get("explain", True))
            opts = {
                "sources": req_sources,
                "top": top,
                "per_source": per_source,
                "max_age": max_age,
                "oa_only": bool(body.get("oa_only", False)),
                "resolve_pdf": bool(body.get("resolve_pdf", False)),
                "cache": bool(body.get("cache", False)),
                "cache_dir": str(cfg.get("cache_dir") or ".cache"),
                "email": (str(body.get("email")).strip() or None) if body.get("email") is not None else cfg.get("email"),
                "embedder_name": emb_name,
                "seed": int(cfg.get("seed", 0) or 0),
            }

            self._touch()
            try:
                with search_lock:
                    res = pipeline.run(topic, **opts)
                    pure_bytes = report.to_json(res, explain=explain).encode("utf-8")
                    ui_dict = report.to_dict(res, explain=explain)
                    ui_dict["_dropped_sims"] = list(getattr(res, "dropped_sims", []) or [])
                    ui_anchors = list(res.policy.anchors) if res.policy else []
                    for row, paper_obj in zip(ui_dict.get("papers") or [], res.papers or []):
                        row["snippet"] = dashboard_ui._snippet(
                            getattr(paper_obj, "abstract", ""), anchors=ui_anchors
                        )
                        row["authors"] = dashboard_ui._format_authors(getattr(paper_obj, "authors", None))
                    out_bytes = json.dumps(ui_dict, indent=2, ensure_ascii=False).encode("utf-8")
                    with state_lock:
                        state["latest_json"] = pure_bytes
            except ValueError as e:
                err_b = json.dumps({"error": str(e)}).encode("utf-8")
                _send_response(self, 400, err_b, "application/json; charset=utf-8")
                return
            except Exception as e:
                err_b = json.dumps({"error": f"search error: {e}"}).encode("utf-8")
                _send_response(self, 500, err_b, "application/json; charset=utf-8")
                return
            finally:
                self._touch()

            _send_response(self, 200, out_bytes, "application/json; charset=utf-8")

        def do_GET(self):
            if not self._check_host():
                return
            path = self.path.split("?", 1)[0]
            if path == html_path:
                self._touch()
                _send_response(self, 200, page_holder["html"], "text/html; charset=utf-8")
            elif path == json_path:
                self._touch()
                with state_lock:
                    body = state["latest_json"]
                _send_response(self, 200, body, "application/json; charset=utf-8")
            elif path == og_path and og_bytes:
                _send_response(self, 200, og_bytes, "image/png")
            elif path in (shutdown_path, search_path):
                _send_response(self, 405, b"Method Not Allowed", "text/plain; charset=utf-8", {"Allow": "POST"})
            else:
                _send_404(self)

        def do_POST(self):
            if not self._check_host():
                return
            path = self.path.split("?", 1)[0]
            if path == search_path:
                self._handle_search()
            elif path == shutdown_path:
                self._touch()
                _send_response(self, 200, b'{"closed": true}', "application/json; charset=utf-8")
                stop_event.set()
            else:
                _send_404(self)

        def do_HEAD(self):
            if not self._check_host():
                return
            _send_response(self, 404, b"", "text/html; charset=utf-8")

    server = _bind_loopback(Handler)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}{html_path}"
    page_holder["html"] = _render_dashboard_html(token, cfg, canonical_url=url)
    server._activity = activity  # type: ignore[attr-defined]
    server._activity_lock = activity_lock  # type: ignore[attr-defined]

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, url, token, stop_event, thread


def _run_until_stopped(
    server,
    url: str,
    stop_event: threading.Event,
    thread: threading.Thread,
    open_browser: bool,
    idle_timeout: float,
) -> None:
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
                print(f"Paperfinder running at {url} (Ctrl+C or click Stop server to exit)", file=sys.stderr)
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


def serve(
    result,
    open_browser: bool = True,
    idle_timeout: float = 1800,
    explain: bool = False,
) -> None:
    """Run the static loopback results viewer until POST shutdown, Ctrl+C, or idle timeout."""
    server, url, _token, stop_event, thread = start_server(
        result, idle_timeout=idle_timeout, explain=explain,
    )
    _run_until_stopped(server, url, stop_event, thread, open_browser, idle_timeout)


def serve_dashboard(
    open_browser: bool = True,
    idle_timeout: float = 1800,
    defaults: dict | None = None,
) -> None:
    """Run the interactive loopback search dashboard until POST shutdown, Ctrl+C, or idle timeout."""
    server, url, _token, stop_event, thread = start_dashboard_server(
        defaults=defaults, idle_timeout=idle_timeout,
    )
    _run_until_stopped(server, url, stop_event, thread, open_browser, idle_timeout)
