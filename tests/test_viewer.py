import http.client
import json
import socket
import threading
import time
from unittest.mock import patch

from paperfinder import pipeline, policy, viewer
from paperfinder.config import Weights
from paperfinder.sources.base import Paper


def _sample_result():
    p = Paper(
        title='Microgravity <script>alert("xss")</script> Study',
        abstract="Bone density loss in astronauts during long spaceflight.",
        year=2024,
        venue='<b>Journal</b> "Space"',
        doi="10.1000/viewer.1",
        url="javascript:alert(1)",
        pdf_url="https://oa.example.invalid/paper.pdf",
        citations=42,
        source="europepmc",
        similarity=0.71,
        anchor_hits=2,
        score=0.88,
        components={"relevance": 0.9, "impact": 0.7, "recency": 0.95},
    )
    pol = policy.Policy(
        mode="adaptive",
        rarity_source="pool",
        n_anchors=2,
        anchors=["bone density", "<microgravity>"],
        r_bar=0.65,
        target_keep=0.3225,
        abs_floor=0.35,
        modz_cut=-2.85,
        iqr_mult=1.5,
        effective_cut=0.35,
        min_anchor_hits=1,
        weights=Weights(),
        max_age=30,
        clamps_fired=[],
        bound_rule="abs_floor",
    )
    return pipeline.Result(
        query={"topic": "bone <density>", "retrieval_query": "bone density"},
        policy=pol,
        papers=[p],
        diagnostics={
            "sources": {"europepmc": {"returned": 10}},
            "filters": {"short_abstract": 2},
            "removed": {"anchor_gate": 1, "topical_outliers": 1, "duplicates": 0},
            "after_filters": 8,
            "final": 1,
            "embedder": "tfidf",
            "outlier_rule": "abs_floor",
        },
    )


def _request(port: int, method: str, path: str, host: str | None = None, body: bytes | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    req_headers = dict(headers or {})
    if host is not None:
        req_headers["Host"] = host
    conn.request(method, path, body=body, headers=req_headers)
    resp = conn.getresponse()
    resp_body = resp.read()
    resp_headers = dict(resp.getheaders())
    conn.close()
    return resp.status, resp_headers, resp_body


def _assert_security_headers(headers: dict, body: bytes):
    lower = {k.lower(): v for k, v in headers.items()}
    assert lower.get("cache-control") == "no-store"
    assert lower.get("x-content-type-options") == "nosniff"
    assert int(lower["content-length"]) == len(body)


def test_page_escapes_titles():
    server, url, token, stop_event, thread = viewer.start_server(_sample_result(), explain=True)
    port = server.server_address[1]
    try:
        status, headers, body = _request(port, "GET", f"/{token}/")
        assert status == 200
        _assert_security_headers(headers, body)
        html_text = body.decode("utf-8")
        assert "<script>alert" not in html_text
        assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_text
        assert "&lt;b&gt;Journal&lt;/b&gt;" in html_text
        assert "javascript:alert" not in html_text
        assert "&lt;microgravity&gt;" in html_text

        status_j, headers_j, body_j = _request(port, "GET", f"/{token}/data.json")
        assert status_j == 200
        _assert_security_headers(headers_j, body_j)
        payload = json.loads(body_j.decode("utf-8"))
        assert payload["papers"][0]["rank"] == 1
        assert "components" in payload["papers"][0]
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_wrong_path_404():
    server, _url, token, stop_event, thread = viewer.start_server(_sample_result())
    port = server.server_address[1]
    try:
        for path in ("/", "/wrong-token/", "/wrong-token/data.json", f"/{token}/secret"):
            status, headers, body = _request(port, "GET", path)
            assert status == 404
            _assert_security_headers(headers, body)
            assert token.encode() not in body
            assert b"Route not indexed" in body
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_foreign_host_403():
    server, _url, token, stop_event, thread = viewer.start_server(_sample_result())
    port = server.server_address[1]
    try:
        status, headers, body = _request(port, "POST", f"/{token}/shutdown", host="evil.example:1234")
        assert status == 403
        _assert_security_headers(headers, body)
        assert not stop_event.is_set()
        # Server stays alive and still serves legitimate loopback request
        ok_status, _, _ = _request(port, "GET", f"/{token}/", host=f"127.0.0.1:{port}")
        assert ok_status == 200
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_post_shutdown():
    with patch("paperfinder.viewer.webbrowser.open") as mock_open:
        server, _url, token, stop_event, thread = viewer.start_server(_sample_result())
        port = server.server_address[1]
        # GET shutdown must NOT stop the server (405 Method Not Allowed)
        get_status, get_headers, get_body = _request(port, "GET", f"/{token}/shutdown")
        assert get_status == 405
        _assert_security_headers(get_headers, get_body)
        assert not stop_event.is_set()

        # POST shutdown stops cleanly
        post_status, post_headers, post_body = _request(port, "POST", f"/{token}/shutdown")
        assert post_status == 200
        _assert_security_headers(post_headers, post_body)
        assert json.loads(post_body.decode("utf-8")) == {"closed": True}
        assert stop_event.is_set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
        assert not thread.is_alive()
        mock_open.assert_not_called()

        # Port refuses connections after close
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            assert sock.connect_ex(("127.0.0.1", port)) != 0
        finally:
            sock.close()


def test_idle_reap():
    with patch("paperfinder.viewer.webbrowser.open", return_value=True):
        t0 = time.monotonic()
        done = threading.Event()

        def _run():
            viewer.serve(_sample_result(), open_browser=True, idle_timeout=0.25)
            done.set()

        thr = threading.Thread(target=_run, daemon=True)
        thr.start()
        assert done.wait(timeout=3.0)
        elapsed = time.monotonic() - t0
        assert elapsed >= 0.2
        thr.join(timeout=1.0)


def test_dashboard_search_security_and_cli():
    from paperfinder import cli

    server, url, token, stop_event, thread = viewer.start_dashboard_server()
    port = server.server_address[1]
    try:
        assert url == f"http://127.0.0.1:{port}/{token}/"
        status, headers, body = _request(port, "GET", f"/{token}/")
        assert status == 200
        _assert_security_headers(headers, body)
        html_text = body.decode("utf-8")
        assert "Search Dashboard" in html_text
        assert "Calibration Plate" in html_text
        assert "Skip to search" in html_text
        assert "Find Papers" in html_text
        assert "—" not in html_text and "–" not in html_text

        # Empty topic rejected with 400
        s400, h400, b400 = _request(
            port, "POST", f"/{token}/search",
            body=b'{"topic":"   "}',
            headers={"Content-Type": "application/json"},
        )
        assert s400 == 400
        _assert_security_headers(h400, b400)

        # GET /search rejected with 405
        s405, h405, b405 = _request(port, "GET", f"/{token}/search")
        assert s405 == 405
        _assert_security_headers(h405, b405)

        # Foreign Host rejected with 403 and server stays alive
        s403, h403, b403 = _request(
            port, "POST", f"/{token}/search",
            host="evil.example",
            body=b'{"topic":"bone loss"}',
            headers={"Content-Type": "application/json"},
        )
        assert s403 == 403
        _assert_security_headers(h403, b403)

        # Valid search runs pipeline and updates /data.json
        with patch("paperfinder.viewer.pipeline.run", return_value=_sample_result()) as mock_run:
            payload = json.dumps({"topic": "bone loss", "sources": ["arxiv"], "top": 5, "explain": True}).encode()
            s200, h200, b200 = _request(
                port, "POST", f"/{token}/search",
                body=payload,
                headers={"Content-Type": "application/json"},
            )
            assert s200 == 200
            _assert_security_headers(h200, b200)
            mock_run.assert_called_once()
            data = json.loads(b200.decode("utf-8"))
            assert data["papers"][0]["rank"] == 1
            assert "components" in data["papers"][0]

        sj, hj, bj = _request(port, "GET", f"/{token}/data.json")
        assert sj == 200
        _assert_security_headers(hj, bj)
        assert json.loads(bj.decode("utf-8"))["papers"][0]["doi"] == "10.1000/viewer.1"

        # Oversized body rejected with 413
        s413, h413, b413 = _request(
            port, "POST", f"/{token}/search",
            body=b"a" * 70000,
            headers={"Content-Type": "application/json"},
        )
        assert s413 == 413
        _assert_security_headers(h413, b413)
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)

    # Bare `paperfinder` launches the dashboard
    with patch("paperfinder.viewer.serve_dashboard") as mock_dash:
        assert cli.main([]) == 0
        mock_dash.assert_called_once()
        assert mock_dash.call_args.kwargs["open_browser"] is True


def test_og_image_authors_highlights_and_meta():
    from paperfinder import dashboard_ui

    res = _sample_result()
    res.papers[0].authors = ["Alice <img src=x onerror=alert(1)>", "Bob Smith", "Cara Lee", "Dan Wu"]
    res.papers[0].abstract = "Bone density loss under <script>bad()</script> conditions."
    res.policy.anchors = ["bone density"]
    server, url, token, stop_event, thread = viewer.start_server(res, explain=True)
    port = server.server_address[1]
    try:
        status_og, headers_og, body_og = _request(port, "GET", f"/{token}/og.png")
        assert status_og == 200
        _assert_security_headers(headers_og, body_og)
        assert {k.lower(): v for k, v in headers_og.items()}["content-type"] == "image/png"
        assert body_og.startswith(b"\x89PNG\r\n\x1a\n")

        # Wrong token path must NOT expose og.png
        s404_og, _, _ = _request(port, "GET", "/wrong/og.png")
        assert s404_og == 404

        status, headers, body = _request(port, "GET", f"/{token}/")
        assert status == 200
        html_text = body.decode("utf-8")
        assert f'<link rel="canonical" href="{url}">' in html_text
        assert f'property="og:image" content="{url}og.png"' in html_text
        assert "Alice &lt;img src=x onerror=alert(1)&gt;, Bob Smith, Cara Lee et al." in html_text
        assert '<mark class="match">Bone density</mark>' in html_text
        assert "<script>bad()" not in html_text
        assert "—" not in html_text and "–" not in html_text

        # Concise title strips dangling stopwords
        assert dashboard_ui._concise_title("bone density loss and microgravity in astronauts during spaceflight") == (
            "Paperfinder: Bone density loss and microgravity"
        )
        # Display cleanup helpers
        assert dashboard_ui._clean_venue("Advanced science (Weinheim, Baden-Wurttemberg, Germany)") == "Advanced Science"
        assert dashboard_ui._clean_venue("NPJ microgravity") == "NPJ Microgravity"
        assert dashboard_ui._format_cites(1) == "1 cite"
        assert dashboard_ui._format_cites(12) == "12 cites"
        centered = dashboard_ui._snippet(
            "Abstract " + ("intro filler words " * 20) + "target microgravity signal continues here.",
            limit=90,
            anchors=["microgravity"],
        )
        assert not centered.lower().startswith("abstract ")
        assert "microgravity" in centered.lower()
        # 404 page has no dashes or token leaks
        err_html = dashboard_ui.render_404_html().decode("utf-8")
        assert "—" not in err_html and "–" not in err_html
        assert token not in err_html
    finally:
        stop_event.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
