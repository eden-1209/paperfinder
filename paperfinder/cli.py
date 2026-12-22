"""Exit codes: 0 ok, 1 no results, 2 bad input, 3 all sources failed."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import calibrate, pipeline, report, viewer


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="paperfinder")
    g = p.add_mutually_exclusive_group(required=False)
    g.add_argument("--topic")
    g.add_argument("--topic-file")
    g.add_argument("--calibrate", action="store_true", help="Run §5.4 calibration probes")
    p.add_argument("--top", type=int, default=15)
    p.add_argument("--sources", default="arxiv,europepmc,crossref,doaj")
    p.add_argument("--json")
    p.add_argument("--max-age", type=int)  # None lets the topic text decide
    p.add_argument("--per-source", type=int, default=60)
    p.add_argument("--idle-timeout", type=int, default=1800)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--email", help="Contact email for Crossref polite pool / Unpaywall")
    p.add_argument("--embedder", choices=("auto", "model2vec", "tfidf"), default="auto")
    p.add_argument("--cache-dir", default=".cache")
    for flag in ("oa-only", "resolve-pdf", "explain", "serve", "no-browser", "quiet"):
        p.add_argument(f"--{flag}", action="store_true")
    p.add_argument("--cache", action=argparse.BooleanOptionalAction, default=False)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.calibrate:
        data = calibrate.run_calibration(embedder_name=args.embedder)
        print(calibrate.format_calibration(data))
        return 0

    # No topic given -> launch the interactive loopback dashboard (§11.3).
    if args.topic is None and args.topic_file is None:
        defaults = {
            "top": args.top,
            "sources": args.sources,
            "max_age": args.max_age,
            "per_source": args.per_source,
            "seed": args.seed,
            "email": args.email,
            "embedder_name": args.embedder,
            "cache_dir": args.cache_dir,
            "oa_only": args.oa_only,
            "resolve_pdf": args.resolve_pdf,
            "explain": True if not args.explain else args.explain,
            "cache": args.cache,
        }
        viewer.serve_dashboard(
            open_browser=not args.no_browser,
            idle_timeout=args.idle_timeout,
            defaults=defaults,
        )
        return 0

    try:
        topic = args.topic if args.topic is not None else Path(args.topic_file).read_text("utf-8")
        if not topic.strip():
            raise ValueError("empty topic")
        if args.top <= 0:
            raise ValueError("--top must be positive")
        if args.per_source <= 0:
            raise ValueError("--per-source must be positive")
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2

    try:
        opts = {
            k: v
            for k, v in vars(args).items()
            if k not in ("topic", "topic_file", "calibrate", "json", "explain",
                         "serve", "no_browser", "quiet", "idle_timeout", "embedder")
        }
        opts["embedder_name"] = args.embedder
        result = pipeline.run(topic, **opts)
        if args.json:
            Path(args.json).write_text(report.to_json(result, args.explain), "utf-8")
        if not args.quiet:
            print(report.render_text(result))
        if args.serve:
            viewer.serve(
                result,
                open_browser=not args.no_browser,
                idle_timeout=args.idle_timeout,
                explain=args.explain,
            )
    except ValueError as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2

    if result.diagnostics.get("all_sources_failed"):
        return 3
    return 0 if result.papers else 1


if __name__ == "__main__":
    raise SystemExit(main())
