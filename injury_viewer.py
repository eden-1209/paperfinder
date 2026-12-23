"""Ephemeral loopback server and in-memory query engine for European Football Injuries.

Reuses the paperfinder viewer security model:
- Bind 127.0.0.1:0 only (never 0.0.0.0).
- Unguessable secrets.token_urlsafe(16) path prefix.
- Strict Host header allowlist: 127.0.0.1, localhost, ::1 (else 403).
- POST-only shutdown and query endpoints (GET returns 405).
- Strict CSP, Cache-Control: no-store, X-Content-Type-Options: nosniff,
  Referrer-Policy: no-referrer. Zero external requests.
"""
from __future__ import annotations

import json
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pandas as pd

import filter_football_injuries as ffi
import injury_dashboard_ui as ui

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_MAX_BODY_BYTES = 65536
_SORTABLE_ROLES = {
    "season": "season",
    "league": "league",
    "days": "days",
    "games_missed": "games_missed",
    "age": "age",
    "player": "player",
    "club": "club",
    "position": "position",
    "injury": "injury",
    "start_date": "start_date",
    "exclusion_reason": "exclusion_reason",
}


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


def _send_response(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: bytes,
    content_type: str,
    extra: dict[str, str] | None = None,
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
    _send_response(handler, 404, ui.render_404_html(), "text/html; charset=utf-8")


class _LoopbackServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _bind_loopback(handler_cls) -> _LoopbackServer:
    try:
        return _LoopbackServer(("127.0.0.1", 0), handler_cls)
    except OSError:
        return _LoopbackServer(("127.0.0.1", 0), handler_cls)


def _safe_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(val), hi))
    except (TypeError, ValueError):
        return default


def _optional_float(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _fmt_date(val: Any) -> str:
    if pd.isna(val):
        return ""
    try:
        return pd.Timestamp(val).strftime("%Y-%m-%d")
    except Exception:
        return str(val)


def _fmt_num(val: Any) -> int | float | None:
    if pd.isna(val):
        return None
    num = float(val)
    return int(num) if num.is_integer() else round(num, 2)


class InjuryStore:
    """Thread-safe in-memory dataset cache and query engine."""

    def __init__(self, raw_df: pd.DataFrame, source_label: str = ""):
        self.raw_df = raw_df.copy()
        self.cols = ffi.map_columns(self.raw_df)
        self.source_label = source_label
        self.total_rows = int(len(self.raw_df))
        self._lock = threading.Lock()
        self._cache: dict[tuple[bool, bool], tuple[pd.DataFrame, pd.DataFrame]] = {}
        # Pre-warm default configuration (dedupe=True, drop_ambiguous=True)
        self._get_split(dedupe_transfers=True, drop_ambiguous=True)

    def _get_split(
        self,
        *,
        dedupe_transfers: bool,
        drop_ambiguous: bool,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        key = (bool(dedupe_transfers), bool(drop_ambiguous))
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached
            kept, excluded = ffi.clean_and_sort(
                df=self.raw_df,
                cols=self.cols,
                sort_by=["season", "league", "days", "games_missed"],
                ascending=[True, True, False, False],
                dedupe_transfer_entries=key[0],
                drop_ambiguous=key[1],
            )
            self._cache[key] = (kept, excluded)
            return kept, excluded

    def facets(self, dedupe_transfers: bool = True, drop_ambiguous: bool = True) -> dict[str, Any]:
        kept, excluded = self._get_split(
            dedupe_transfers=dedupe_transfers,
            drop_ambiguous=drop_ambiguous,
        )
        c = self.cols
        leagues = sorted(kept[c["league"]].dropna().astype(str).unique().tolist()) if c["league"] else []
        seasons = sorted(kept[c["season"]].dropna().astype(str).unique().tolist()) if c["season"] else []
        positions = sorted(kept[c["position"]].dropna().astype(str).unique().tolist()) if c["position"] else []
        if c["injury"]:
            inj_series = kept[c["injury"]].dropna().astype(str)
            inj_key = inj_series.str.lower()
            canon = (
                pd.DataFrame({"k": inj_key, "v": inj_series})
                .groupby("k")["v"]
                .agg(lambda s: s.value_counts().index[0])
            )
            counts = inj_key.value_counts().head(60)
            injuries = [str(canon[k]) for k in counts.index]
        else:
            injuries = []
        reasons = (
            excluded["exclusion_reason"].value_counts().index.tolist()
            if not excluded.empty
            else []
        )
        days_min = int(kept[c["days"]].min()) if (c["days"] and not kept.empty and kept[c["days"]].notna().any()) else 0
        days_max = int(kept[c["days"]].max()) if (c["days"] and not kept.empty and kept[c["days"]].notna().any()) else 0
        age_min = int(kept[c["age"]].min()) if (c["age"] and not kept.empty and kept[c["age"]].notna().any()) else 0
        age_max = int(kept[c["age"]].max()) if (c["age"] and not kept.empty and kept[c["age"]].notna().any()) else 0
        return {
            "source_label": self.source_label,
            "total_rows": self.total_rows,
            "leagues": leagues,
            "seasons": seasons,
            "positions": positions,
            "injuries": injuries,
            "reasons": reasons,
            "days_bounds": [days_min, days_max],
            "age_bounds": [age_min, age_max],
        }

    def _serialize_rows(self, df: pd.DataFrame, *, include_reason: bool) -> list[dict[str, Any]]:
        c = self.cols
        rows: list[dict[str, Any]] = []
        for _, r in df.iterrows():
            rows.append(
                {
                    "season": "" if not c["season"] or pd.isna(r[c["season"]]) else str(r[c["season"]]),
                    "league": "" if not c["league"] or pd.isna(r[c["league"]]) else str(r[c["league"]]),
                    "club": "" if not c["club"] or pd.isna(r[c["club"]]) else str(r[c["club"]]),
                    "player": "" if not c["player"] or pd.isna(r[c["player"]]) else str(r[c["player"]]),
                    "age": _fmt_num(r[c["age"]]) if c["age"] else None,
                    "position": "" if not c["position"] or pd.isna(r[c["position"]]) else str(r[c["position"]]),
                    "injury": "" if not c["injury"] or pd.isna(r[c["injury"]]) else str(r[c["injury"]]),
                    "days": _fmt_num(r[c["days"]]) if c["days"] else None,
                    "games_missed": _fmt_num(r[c["games_missed"]]) if c["games_missed"] else None,
                    "start_date": _fmt_date(r[c["start_date"]]) if c["start_date"] else "",
                    "end_date": _fmt_date(r[c["end_date"]]) if c["end_date"] else "",
                    "exclusion_reason": (
                        "" if not include_reason or pd.isna(r["exclusion_reason"]) else str(r["exclusion_reason"])
                    ),
                }
            )
        return rows

    def _apply_common_filters(self, df: pd.DataFrame, params: dict[str, Any]) -> pd.DataFrame:
        c = self.cols
        out = df
        if out.empty:
            return out

        leagues = params.get("leagues")
        if c["league"] and isinstance(leagues, list) and leagues:
            allowed = {str(x).strip() for x in leagues if str(x).strip()}
            if allowed:
                out = out[out[c["league"]].astype(str).isin(allowed)]

        seasons = params.get("seasons")
        if c["season"] and isinstance(seasons, list) and seasons:
            allowed = {str(x).strip() for x in seasons if str(x).strip()}
            if allowed:
                out = out[out[c["season"]].astype(str).isin(allowed)]

        position = str(params.get("position") or "").strip()
        if c["position"] and position:
            out = out[out[c["position"]].astype(str) == position]

        injury = str(params.get("injury") or "").strip()
        if c["injury"] and injury:
            out = out[out[c["injury"]].astype(str).str.lower() == injury.lower()]

        min_days = _optional_float(params.get("min_days"))
        if c["days"] and min_days is not None:
            out = out[out[c["days"]] >= min_days]

        max_days = _optional_float(params.get("max_days"))
        if c["days"] and max_days is not None:
            out = out[out[c["days"]] <= max_days]

        min_age = _optional_float(params.get("min_age"))
        if c["age"] and min_age is not None:
            out = out[out[c["age"]] >= min_age]

        max_age = _optional_float(params.get("max_age"))
        if c["age"] and max_age is not None:
            out = out[out[c["age"]] <= max_age]

        search = str(params.get("search") or "").strip().lower()
        if search:
            mask = pd.Series(False, index=out.index)
            for role in ("player", "club", "injury", "position", "league"):
                col = c.get(role)
                if col:
                    mask = mask | out[col].astype("string").str.lower().str.contains(
                        search, regex=False, na=False
                    )
            out = out[mask]

        return out

    def query(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        p = dict(params or {})
        c = self.cols
        dedupe_transfers = bool(p.get("dedupe_transfers", True))
        drop_ambiguous = bool(p.get("drop_ambiguous", True))
        tab = str(p.get("tab") or "kept").lower()
        if tab not in ("kept", "excluded"):
            tab = "kept"

        kept_all, excl_all = self._get_split(
            dedupe_transfers=dedupe_transfers,
            drop_ambiguous=drop_ambiguous,
        )

        # Build funnel stages from the rule-level full dataset (independent of UI slice filters).
        excl_counts_all = (
            excl_all["exclusion_reason"].value_counts().to_dict()
            if not excl_all.empty
            else {}
        )
        n_non_inj = int(excl_counts_all.get("non_injury_absence", 0))
        n_missing = int(excl_counts_all.get("missing_injury_label", 0))
        n_sport = int(excl_counts_all.get("unrelated_sport_or_nfl", 0)) + int(
            excl_counts_all.get("outside_big_five_european_leagues", 0)
        )
        n_clin = int(excl_counts_all.get("unrelated_clinical_disease", 0))
        n_ambig = int(excl_counts_all.get("ambiguous_without_active_play_cause", 0))
        n_dups = int(excl_counts_all.get("duplicate_cross_club_entry", 0)) + int(
            excl_counts_all.get("duplicate_injury_interval", 0)
        )
        after_rules = self.total_rows - (n_non_inj + n_missing + n_sport + n_clin)
        after_ambig = after_rules - n_ambig
        funnel = [
            {"label": "Raw Kaggle rows", "count": self.total_rows, "kind": "base"},
            {"label": "Non-injury / clinical", "count": n_non_inj + n_missing + n_sport + n_clin, "kind": "drop"},
            {"label": "Ambiguous labels", "count": n_ambig, "kind": "drop"},
            {"label": "Transfer repeats", "count": n_dups, "kind": "drop"},
            {"label": "Clean athletic injuries", "count": int(len(kept_all)), "kind": "keep"},
        ]

        kept_filt = self._apply_common_filters(kept_all, p)
        excl_filt = self._apply_common_filters(excl_all, p)
        reason_filter = str(p.get("reason") or "").strip()
        if reason_filter and not excl_filt.empty:
            excl_filt = excl_filt[excl_filt["exclusion_reason"].astype(str) == reason_filter]

        # Aggregates for charts (reflect current slice filters on kept_filt)
        days_col, games_col, age_col = c["days"], c["games_missed"], c["age"]
        total_days = int(round(kept_filt[days_col].sum())) if (days_col and not kept_filt.empty) else 0
        median_days = round(float(kept_filt[days_col].median()), 1) if (days_col and not kept_filt.empty and kept_filt[days_col].notna().any()) else 0.0
        max_days = int(round(kept_filt[days_col].max())) if (days_col and not kept_filt.empty and kept_filt[days_col].notna().any()) else 0
        total_games = int(round(kept_filt[games_col].sum())) if (games_col and not kept_filt.empty) else 0
        avg_age = round(float(kept_filt[age_col].mean()), 1) if (age_col and not kept_filt.empty and kept_filt[age_col].notna().any()) else 0.0
        unique_players = int(kept_filt[c["player"]].nunique()) if (c["player"] and not kept_filt.empty) else 0

        top_by_count: list[dict[str, Any]] = []
        top_by_days: list[dict[str, Any]] = []
        if c["injury"] and not kept_filt.empty:
            tmp = kept_filt.copy()
            tmp["_inj_key"] = tmp[c["injury"]].astype(str).str.lower()
            canon = (
                tmp.groupby("_inj_key")[c["injury"]]
                .agg(lambda s: s.astype(str).value_counts().index[0])
            )
            grp = tmp.groupby("_inj_key", dropna=True).agg(
                count=("_inj_key", "size"),
                days=(days_col, "sum") if days_col else ("_inj_key", "size"),
                games=(games_col, "sum") if games_col else ("_inj_key", "size"),
                median_days=(days_col, "median") if days_col else ("_inj_key", "size"),
            ).reset_index()
            grp["label"] = grp["_inj_key"].map(canon).astype(str)
            for _, r in grp.sort_values(["count", "days"], ascending=[False, False]).head(10).iterrows():
                top_by_count.append(
                    {
                        "label": str(r["label"]),
                        "count": int(r["count"]),
                        "days": int(round(r["days"])) if days_col else 0,
                        "games": int(round(r["games"])) if games_col else 0,
                        "median_days": round(float(r["median_days"]), 1) if days_col else 0.0,
                    }
                )
            for _, r in grp.sort_values(["days", "count"], ascending=[False, False]).head(10).iterrows():
                top_by_days.append(
                    {
                        "label": str(r["label"]),
                        "count": int(r["count"]),
                        "days": int(round(r["days"])) if days_col else 0,
                        "games": int(round(r["games"])) if games_col else 0,
                        "median_days": round(float(r["median_days"]), 1) if days_col else 0.0,
                    }
                )

        by_league: list[dict[str, Any]] = []
        if c["league"] and not kept_filt.empty:
            lgrp = kept_filt.groupby(c["league"], dropna=True).agg(
                count=(c["league"], "size"),
                days=(days_col, "sum") if days_col else (c["league"], "size"),
                games=(games_col, "sum") if games_col else (c["league"], "size"),
            ).reset_index().sort_values("count", ascending=False)
            for _, r in lgrp.iterrows():
                by_league.append(
                    {
                        "label": str(r[c["league"]]),
                        "count": int(r["count"]),
                        "days": int(round(r["days"])) if days_col else 0,
                        "games": int(round(r["games"])) if games_col else 0,
                    }
                )

        by_season: list[dict[str, Any]] = []
        if c["season"] and not kept_filt.empty:
            sgrp = kept_filt.groupby(c["season"], dropna=True).agg(
                count=(c["season"], "size"),
                days=(days_col, "sum") if days_col else (c["season"], "size"),
                games=(games_col, "sum") if games_col else (c["season"], "size"),
            ).reset_index().sort_values(c["season"], ascending=True)
            for _, r in sgrp.iterrows():
                by_season.append(
                    {
                        "label": str(r[c["season"]]),
                        "count": int(r["count"]),
                        "days": int(round(r["days"])) if days_col else 0,
                        "games": int(round(r["games"])) if games_col else 0,
                    }
                )

        exclusion_breakdown = [
            {"reason": str(k), "count": int(v)}
            for k, v in excl_all["exclusion_reason"].value_counts().items()
        ] if not excl_all.empty else []

        # Table sorting and pagination
        table_df = excl_filt if tab == "excluded" else kept_filt
        sort_by = str(p.get("sort_by") or ("days" if tab == "kept" else "exclusion_reason"))
        sort_dir = str(p.get("sort_dir") or ("desc" if sort_by in ("days", "games_missed", "age") else "asc")).lower()
        asc = sort_dir != "desc"

        sort_col = None
        if sort_by == "exclusion_reason" and tab == "excluded":
            sort_col = "exclusion_reason"
        elif sort_by in _SORTABLE_ROLES:
            sort_col = c.get(_SORTABLE_ROLES[sort_by])

        if sort_col and sort_col in table_df.columns and not table_df.empty:
            tie_cols = [sort_col]
            tie_asc = [asc]
            if c["days"] and sort_col != c["days"]:
                tie_cols.append(c["days"])
                tie_asc.append(False)
            table_df = table_df.sort_values(
                by=tie_cols,
                ascending=tie_asc,
                na_position="last",
                kind="mergesort",
            )

        page_size = _safe_int(p.get("page_size", 50), 50, 10, 200)
        total_table_rows = int(len(table_df))
        total_pages = max(1, (total_table_rows + page_size - 1) // page_size)
        page = _safe_int(p.get("page", 1), 1, 1, total_pages)
        start = (page - 1) * page_size
        page_slice = table_df.iloc[start : start + page_size]

        table_max_days = (
            int(round(table_df[days_col].max()))
            if (days_col and not table_df.empty and table_df[days_col].notna().any())
            else 1
        )
        rows = self._serialize_rows(page_slice, include_reason=(tab == "excluded"))

        return {
            "rules": {
                "dedupe_transfers": dedupe_transfers,
                "drop_ambiguous": drop_ambiguous,
            },
            "totals": {
                "raw_rows": self.total_rows,
                "kept_all": int(len(kept_all)),
                "excluded_all": int(len(excl_all)),
                "after_rules": int(after_rules),
                "after_ambig": int(after_ambig),
                "kept_filtered": int(len(kept_filt)),
                "excluded_filtered": int(len(excl_filt)),
                "retention_pct": round((len(kept_all) / self.total_rows) * 100, 1) if self.total_rows else 0.0,
            },
            "kpis": {
                "records": int(len(kept_filt)),
                "total_days": total_days,
                "median_days": median_days,
                "max_days": max_days,
                "total_games": total_games,
                "avg_age": avg_age,
                "unique_players": unique_players,
            },
            "funnel": funnel,
            "charts": {
                "top_by_count": top_by_count,
                "top_by_days": top_by_days,
                "by_league": by_league,
                "by_season": by_season,
                "exclusion_breakdown": exclusion_breakdown,
            },
            "table": {
                "tab": tab,
                "page": page,
                "page_size": page_size,
                "total_rows": total_table_rows,
                "total_pages": total_pages,
                "sort_by": sort_by,
                "sort_dir": "asc" if asc else "desc",
                "max_days": max(1, table_max_days),
                "rows": rows,
            },
        }

    def player_history(
        self,
        name: str,
        *,
        dedupe_transfers: bool = True,
        drop_ambiguous: bool = True,
    ) -> dict[str, Any]:
        target = name.strip()
        if not target or not self.cols["player"]:
            return {"player": target, "kept": [], "excluded": []}
        kept_all, excl_all = self._get_split(
            dedupe_transfers=dedupe_transfers,
            drop_ambiguous=drop_ambiguous,
        )
        pcol = self.cols["player"]
        scol = self.cols["start_date"]
        k = kept_all[kept_all[pcol].astype(str) == target]
        e = excl_all[excl_all[pcol].astype(str) == target]
        if scol:
            k = k.sort_values(scol, ascending=False, na_position="last")
            e = e.sort_values(scol, ascending=False, na_position="last")
        return {
            "player": target,
            "kept": self._serialize_rows(k, include_reason=False),
            "excluded": self._serialize_rows(e, include_reason=True),
        }

    def export_csv(
        self,
        kind: str,
        *,
        dedupe_transfers: bool = True,
        drop_ambiguous: bool = True,
    ) -> bytes:
        kept, excluded = self._get_split(
            dedupe_transfers=dedupe_transfers,
            drop_ambiguous=drop_ambiguous,
        )
        df = excluded if kind == "audit" else kept
        return df.to_csv(index=False).encode("utf-8")

    def export_summary_json(
        self,
        *,
        dedupe_transfers: bool = True,
        drop_ambiguous: bool = True,
    ) -> bytes:
        payload = self.query(
            {
                "dedupe_transfers": dedupe_transfers,
                "drop_ambiguous": drop_ambiguous,
                "page_size": 10,
                "tab": "kept",
            }
        )
        payload["source"] = self.source_label
        return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def _bool_q(qs: dict[str, list[str]], key: str, default: bool) -> bool:
    vals = qs.get(key)
    if not vals:
        return default
    raw = vals[0].strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if raw in ("1", "true", "yes", "on"):
        return True
    return default


def start_dashboard_server(
    store: InjuryStore,
    *,
    idle_timeout: float = 1800,
) -> tuple[_LoopbackServer, str, str, threading.Event, threading.Thread]:
    """Start the interactive loopback injury dashboard server."""
    token = secrets.token_urlsafe(16)
    stop_event = threading.Event()
    activity = {"ts": time.monotonic()}
    activity_lock = threading.Lock()
    page_holder: dict[str, bytes] = {}

    html_path = f"/{token}/"
    query_path = f"/{token}/query"
    player_path = f"/{token}/player"
    clean_csv_path = f"/{token}/export/clean.csv"
    audit_csv_path = f"/{token}/export/audit.csv"
    summary_json_path = f"/{token}/export/summary.json"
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

        def _touch(self) -> None:
            with activity_lock:
                activity["ts"] = time.monotonic()

        def _handle_query(self) -> None:
            try:
                content_len = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                _send_response(self, 400, b'{"error":"invalid Content-Length"}', "application/json; charset=utf-8")
                return
            if content_len < 0 or content_len > _MAX_BODY_BYTES:
                _send_response(self, 413, b'{"error":"request body too large"}', "application/json; charset=utf-8")
                return
            raw = self.rfile.read(content_len) if content_len else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object expected")
            except (UnicodeDecodeError, ValueError) as exc:
                err_b = json.dumps({"error": f"bad JSON: {exc}"}).encode("utf-8")
                _send_response(self, 400, err_b, "application/json; charset=utf-8")
                return

            self._touch()
            try:
                data = store.query(body)
                out_bytes = json.dumps(data, ensure_ascii=False).encode("utf-8")
            except Exception as exc:
                err_b = json.dumps({"error": f"query error: {exc}"}).encode("utf-8")
                _send_response(self, 500, err_b, "application/json; charset=utf-8")
                return
            _send_response(self, 200, out_bytes, "application/json; charset=utf-8")

        def do_GET(self) -> None:
            if not self._check_host():
                return
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == html_path:
                self._touch()
                _send_response(self, 200, page_holder["html"], "text/html; charset=utf-8")
            elif path == player_path:
                self._touch()
                name = (qs.get("name") or [""])[0]
                dedupe = _bool_q(qs, "dedupe_transfers", True)
                drop_amb = _bool_q(qs, "drop_ambiguous", True)
                payload = json.dumps(
                    store.player_history(name, dedupe_transfers=dedupe, drop_ambiguous=drop_amb),
                    ensure_ascii=False,
                ).encode("utf-8")
                _send_response(self, 200, payload, "application/json; charset=utf-8")
            elif path == clean_csv_path:
                self._touch()
                dedupe = _bool_q(qs, "dedupe_transfers", True)
                drop_amb = _bool_q(qs, "drop_ambiguous", True)
                _send_response(
                    self,
                    200,
                    store.export_csv("clean", dedupe_transfers=dedupe, drop_ambiguous=drop_amb),
                    "text/csv; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="european_football_injuries_clean.csv"'},
                )
            elif path == audit_csv_path:
                self._touch()
                dedupe = _bool_q(qs, "dedupe_transfers", True)
                drop_amb = _bool_q(qs, "drop_ambiguous", True)
                _send_response(
                    self,
                    200,
                    store.export_csv("audit", dedupe_transfers=dedupe, drop_ambiguous=drop_amb),
                    "text/csv; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="european_football_injuries_excluded_audit.csv"'},
                )
            elif path == summary_json_path:
                self._touch()
                dedupe = _bool_q(qs, "dedupe_transfers", True)
                drop_amb = _bool_q(qs, "drop_ambiguous", True)
                _send_response(
                    self,
                    200,
                    store.export_summary_json(dedupe_transfers=dedupe, drop_ambiguous=drop_amb),
                    "application/json; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="european_football_injuries_summary.json"'},
                )
            elif path in (shutdown_path, query_path):
                _send_response(self, 405, b"Method Not Allowed", "text/plain; charset=utf-8", {"Allow": "POST"})
            else:
                _send_404(self)

        def do_POST(self) -> None:
            if not self._check_host():
                return
            path = urllib.parse.urlsplit(self.path).path
            if path == query_path:
                self._handle_query()
            elif path == shutdown_path:
                self._touch()
                _send_response(self, 200, b'{"closed": true}', "application/json; charset=utf-8")
                stop_event.set()
            else:
                _send_404(self)

        def do_HEAD(self) -> None:
            if not self._check_host():
                return
            _send_response(self, 404, b"", "text/html; charset=utf-8")

    initial_facets = store.facets(dedupe_transfers=True, drop_ambiguous=True)
    initial_data = store.query({"tab": "kept", "page": 1, "page_size": 50})

    server = _bind_loopback(Handler)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}{html_path}"
    page_holder["html"] = ui.render_dashboard_html(
        token=token,
        facets=initial_facets,
        initial_data=initial_data,
        canonical_url=url,
    )
    server._activity = activity  # type: ignore[attr-defined]
    server._activity_lock = activity_lock  # type: ignore[attr-defined]

    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    return server, url, token, stop_event, thread


def serve_dashboard(
    raw_df: pd.DataFrame,
    *,
    source_label: str = "",
    open_browser: bool = True,
    idle_timeout: float = 1800,
) -> None:
    """Run the interactive loopback dashboard until POST shutdown, Ctrl+C, or idle timeout."""
    store = InjuryStore(raw_df, source_label=source_label)
    server, url, _token, stop_event, thread = start_dashboard_server(
        store, idle_timeout=idle_timeout,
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
            if opened:
                print(f"Dashboard running at {url} (Ctrl+C or click Stop server to exit)", file=sys.stderr)
            else:
                print(f"Dashboard URL: {url}", file=sys.stderr)
        else:
            print(f"Dashboard URL: {url}", file=sys.stderr)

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
