"""Web dashboard and REST API over the check history.

    netpulse-dashboard --db data/netpulse.db --port 8000
    open http://127.0.0.1:8000

The dashboard only reads the SQLite history; the checks keep running from
cron, watch mode or Docker. Needs the optional dependencies:
    pip install "netpulse[dashboard]"
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

try:
    from fastapi import FastAPI, Query
    from fastapi.responses import FileResponse
except ImportError:  # pragma: no cover - shown only without the extra installed
    sys.exit('The dashboard needs FastAPI: pip install "netpulse[dashboard]"')

from .. import __version__
from ..alerts import LANGUAGES, alert_language
from ..models import DEGRADED, DOWN, UP
from ..storage.history import device_summary, latency_series, status_events, timeline

STATIC_DIR = Path(__file__).parent / "static"
RANGES_HOURS = {"1h": 1, "6h": 6, "24h": 24, "7d": 168}


def create_app(db_path: str | Path, lang: str = "en") -> FastAPI:
    app = FastAPI(
        title="NetPulse API",
        version=__version__,
        description="Network check history: device status, latency, availability and status changes.",
    )
    db_path = Path(db_path)

    # Every endpoint takes the same ?range=1h|6h|24h|7d and turns it into unix times.
    def window(range_: str) -> tuple[int, int]:
        now = int(time.time())
        return now - RANGES_HOURS[range_] * 3600, now

    RangeParam = Query("24h", alias="range", pattern="^(" + "|".join(RANGES_HOURS) + ")$")

    # ------------------------------------------------------------ page

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------ API
    # A missing database means "no checks yet": return empty data, never create the file.

    @app.get("/api/config")
    def config() -> dict:
        return {"lang": lang, "version": __version__, "ranges": list(RANGES_HOURS)}

    @app.get("/api/summary")
    def summary(range_: str = RangeParam) -> dict:
        """Latest status of every device and its availability in the range."""
        since, now = window(range_)
        devices = device_summary(db_path, since) if db_path.exists() else []
        totals = {status: sum(d["status"] == status for d in devices) for status in (UP, DEGRADED, DOWN)}
        last = max((d["ts"] for d in devices), default=None)
        return {"range": range_, "now": now, "last_check_ts": last, "totals": totals, "devices": devices}

    @app.get("/api/latency")
    def latency(range_: str = RangeParam) -> dict:
        since, now = window(range_)
        series = latency_series(db_path, since) if db_path.exists() else []
        return {"range": range_, "since": since, "until": now, "series": series}

    @app.get("/api/timeline")
    def status_timeline(range_: str = RangeParam, buckets: int = Query(60, ge=1, le=500)) -> dict:
        since, now = window(range_)
        if not db_path.exists():
            return {"since": since, "until": now, "bucket_seconds": (now - since) / buckets, "devices": []}
        return timeline(db_path, since, now, buckets)

    @app.get("/api/events")
    def events(range_: str = RangeParam, limit: int = Query(50, ge=1, le=500)) -> dict:
        since, _ = window(range_)
        return {"range": range_, "events": status_events(db_path, since, limit) if db_path.exists() else []}

    return app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="netpulse-dashboard", description="NetPulse web dashboard.")
    parser.add_argument("--db", default="data/netpulse.db", help="SQLite history (default: data/netpulse.db)")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 inside Docker)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lang", choices=LANGUAGES, help="interface language (default: NETPULSE_LANG or en)")
    parser.add_argument("--env-file", default=".env", help="file that may set NETPULSE_LANG")
    args = parser.parse_args(argv)

    import uvicorn

    app = create_app(args.db, alert_language(args.env_file, args.lang))
    print(f"NetPulse dashboard: http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
