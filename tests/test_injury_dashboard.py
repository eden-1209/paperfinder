"""Tests for injury_viewer.py and injury_dashboard_ui.py."""
from __future__ import annotations

import http.client
import json
import urllib.parse

import pandas as pd

import injury_viewer as iv


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Season": "24/25",
                "Injury": "Hamstring injury",
                "Days": "40 days",
                "Games missed": 6,
                "injury_from_parsed": "11/1/2024",
                "injury_until_parsed": "12/10/2024",
                "player_name": "Aaron Ramsdale",
                "player_age": 27,
                "player_position": "Goalkeeper",
                "club": "Arsenal",
                "league": "Premier League",
            },
            {
                "Season": "24/25",
                "Injury": "Hamstring injury",
                "Days": "40 days",
                "Games missed": 6,
                "injury_from_parsed": "11/1/2024",
                "injury_until_parsed": "12/10/2024",
                "player_name": "Aaron Ramsdale",
                "player_age": 27,
                "player_position": "Goalkeeper",
                "club": "Southampton",
                "league": "Premier League",
            },
            {
                "Season": "23/24",
                "Injury": "Cruciate ligament tear",
                "Days": "220 days",
                "Games missed": 30,
                "injury_from_parsed": "8/10/2023",
                "injury_until_parsed": "3/17/2024",
                "player_name": "<script>alert(1)</script>",
                "player_age": 24,
                "player_position": "Centre-Back",
                "club": "Bayern Munich",
                "league": "Bundesliga",
            },
            {
                "Season": "21/22",
                "Injury": "Corona virus",
                "Days": "12 days",
                "Games missed": 2,
                "injury_from_parsed": "1/5/2022",
                "injury_until_parsed": "1/17/2022",
                "player_name": "Player C",
                "player_age": 29,
                "player_position": "Forward",
                "club": "Real Madrid",
                "league": "La Liga",
            },
            {
                "Season": "22/23",
                "Injury": "Muscle fatigue",
                "Days": "6 days",
                "Games missed": 1,
                "injury_from_parsed": "2/1/2023",
                "injury_until_parsed": "2/7/2023",
                "player_name": "Player D",
                "player_age": 22,
                "player_position": "Midfielder",
                "club": "Napoli",
                "league": "Serie A",
            },
        ]
    )


def _req(port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, dict(resp.getheaders()), data
    finally:
        conn.close()


def test_dashboard_server_security_queries_exports_and_shutdown():
    store = iv.InjuryStore(_sample_df(), source_label="sample.csv")
    server, url, token, stop_event, thread = iv.start_dashboard_server(store, idle_timeout=60)
    port = server.server_address[1]
    try:
        # Bad Host rejected
        status, _, _ = _req(port, "GET", f"/{token}/", headers={"Host": "evil.example"})
        assert status == 403

        # Unknown path -> 404
        status, _, body404 = _req(port, "GET", "/wrong-token/")
        assert status == 404
        assert b"Route not indexed" in body404

        # GET on POST-only endpoints -> 405
        for ep in ("shutdown", "query"):
            status, hdrs, _ = _req(port, "GET", f"/{token}/{ep}")
            assert status == 405
            assert hdrs.get("Allow") == "POST"

        # HTML served with strict CSP and escaped inline JSON
        status, hdrs, html_bytes = _req(port, "GET", f"/{token}/")
        assert status == 200
        assert "default-src 'none'" in hdrs["Content-Security-Policy"]
        assert hdrs["Cache-Control"] == "no-store"
        assert hdrs["X-Content-Type-Options"] == "nosniff"
        html_text = html_bytes.decode("utf-8")
        assert "<script>alert(1)</script>" not in html_text
        assert "\\u003cscript>alert(1)\\u003c/script>" in html_text
        assert "https://fonts." not in html_text
        assert "cdn." not in html_text

        # Default query: 2 kept (Ramsdale deduped + Bayern), 3 excluded (dup + covid + muscle fatigue)
        payload = json.dumps({"tab": "kept"}).encode("utf-8")
        status, _, q_bytes = _req(
            port, "POST", f"/{token}/query", body=payload, headers={"Content-Type": "application/json"}
        )
        assert status == 200
        q = json.loads(q_bytes)
        assert q["totals"]["raw_rows"] == 5
        assert q["totals"]["kept_all"] == 2
        assert q["totals"]["excluded_all"] == 3
        assert q["kpis"]["total_days"] == 260

        # Toggle rules off live: both dedupe_transfers=False and drop_ambiguous=False -> 4 kept, 1 excluded
        payload2 = json.dumps(
            {"tab": "kept", "dedupe_transfers": False, "drop_ambiguous": False}
        ).encode("utf-8")
        status, _, q2_bytes = _req(
            port, "POST", f"/{token}/query", body=payload2, headers={"Content-Type": "application/json"}
        )
        assert status == 200
        q2 = json.loads(q2_bytes)
        assert q2["totals"]["kept_all"] == 4
        assert q2["totals"]["excluded_all"] == 1

        # Filter by league and reason
        payload3 = json.dumps(
            {"tab": "excluded", "reason": "duplicate_cross_club_entry"}
        ).encode("utf-8")
        status, _, q3_bytes = _req(
            port, "POST", f"/{token}/query", body=payload3, headers={"Content-Type": "application/json"}
        )
        assert status == 200
        q3 = json.loads(q3_bytes)
        assert len(q3["table"]["rows"]) == 1
        assert q3["table"]["rows"][0]["club"] == "Southampton"

        # Player history shows both kept and cross-club repeat
        status, _, p_bytes = _req(
            port, "GET", f"/{token}/player?name={urllib.parse.quote('Aaron Ramsdale')}"
        )
        assert status == 200
        pinfo = json.loads(p_bytes)
        assert len(pinfo["kept"]) == 1
        assert len(pinfo["excluded"]) == 1
        assert pinfo["excluded"][0]["exclusion_reason"] == "duplicate_cross_club_entry"

        # Exports return attachments with accurate content
        status, hdrs, clean_csv = _req(port, "GET", f"/{token}/export/clean.csv")
        assert status == 200
        assert "attachment" in hdrs["Content-Disposition"]
        assert b"Aaron Ramsdale" in clean_csv
        assert b"Corona virus" not in clean_csv

        status, hdrs, audit_csv = _req(port, "GET", f"/{token}/export/audit.csv")
        assert status == 200
        assert b"duplicate_cross_club_entry" in audit_csv
        assert b"ambiguous_without_active_play_cause" in audit_csv

        status, hdrs, summary_json = _req(port, "GET", f"/{token}/export/summary.json")
        assert status == 200
        assert json.loads(summary_json)["totals"]["kept_all"] == 2

        # POST shutdown stops server
        status, _, _ = _req(port, "POST", f"/{token}/shutdown")
        assert status == 200
        assert stop_event.wait(timeout=2.0)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_case_insensitive_injury_grouping_in_facets_and_charts():
    df = _sample_df()
    extra = pd.DataFrame(
        [
            {
                "Season": "23/24",
                "Injury": "Ankle sprain",
                "Days": "10 days",
                "Games missed": 1,
                "injury_from_parsed": "3/1/2024",
                "injury_until_parsed": "3/11/2024",
                "player_name": "Player E",
                "player_age": 24,
                "player_position": "Winger",
                "club": "Inter",
                "league": "Serie A",
            },
            {
                "Season": "23/24",
                "Injury": "ankle sprain",
                "Days": "15 days",
                "Games missed": 2,
                "injury_from_parsed": "4/1/2024",
                "injury_until_parsed": "4/16/2024",
                "player_name": "Player F",
                "player_age": 25,
                "player_position": "Winger",
                "club": "Milan",
                "league": "Serie A",
            },
            {
                "Season": "23/24",
                "Injury": "Ankle sprain",
                "Days": "12 days",
                "Games missed": 2,
                "injury_from_parsed": "5/1/2024",
                "injury_until_parsed": "5/13/2024",
                "player_name": "Player G",
                "player_age": 26,
                "player_position": "Winger",
                "club": "Roma",
                "league": "Serie A",
            },
        ]
    )
    store = iv.InjuryStore(pd.concat([df, extra], ignore_index=True))
    facets = store.facets()
    ankle_facets = [x for x in facets["injuries"] if x.lower() == "ankle sprain"]
    assert ankle_facets == ["Ankle sprain"]
    q = store.query({"tab": "kept"})
    ankle_chart = [x for x in q["charts"]["top_by_count"] if x["label"].lower() == "ankle sprain"]
    assert len(ankle_chart) == 1
    assert ankle_chart[0]["label"] == "Ankle sprain"
    assert ankle_chart[0]["count"] == 3
    assert ankle_chart[0]["days"] == 37
