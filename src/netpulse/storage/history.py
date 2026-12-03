"""Check history in SQLite: every run is stored so the dashboard can show trends.

SQLite ships with Python, needs no server and is a single file
(data/netpulse.db), which is enough for thousands of checks per day.
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from ..models import DEGRADED, DOWN, UP, DeviceResult

TIME_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
DEFAULT_KEEP_DAYS = 30

# Worse status wins when several checks fall in the same time bucket.
_SEVERITY = {UP: 0, DEGRADED: 1, DOWN: 2}

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id          INTEGER PRIMARY KEY,
    run_ts      INTEGER NOT NULL,   -- unix time of the run (groups the devices of one run)
    ts          INTEGER NOT NULL,   -- unix time of this check
    checked_at  TEXT    NOT NULL,   -- local time with offset, as shown to people
    name        TEXT    NOT NULL,
    host        TEXT    NOT NULL,
    status      TEXT    NOT NULL,
    ping_ms     REAL,
    loss_pct    REAL,
    dns         TEXT,               -- ok / fail / NULL when not a hostname
    ports       TEXT,               -- "22:open 443:open"
    issues      TEXT                -- "no reply; port 80 filtered"
);
CREATE INDEX IF NOT EXISTS idx_checks_ts ON checks (ts);
CREATE INDEX IF NOT EXISTS idx_checks_name_ts ON checks (name, ts);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _to_ts(checked_at: str) -> int:
    try:
        return int(datetime.strptime(checked_at, TIME_FORMAT).timestamp())
    except ValueError:
        return int(time.time())


def save_results(db_path: str | Path, results: list[DeviceResult], keep_days: int = DEFAULT_KEEP_DAYS) -> int:
    """Store one run and delete checks older than keep_days. Returns rows written."""
    if not results:
        return 0
    rows = []
    run_ts = min(_to_ts(r.checked_at) for r in results)
    for r in results:
        rows.append(
            (
                run_ts,
                _to_ts(r.checked_at),
                r.checked_at,
                r.name,
                r.host,
                r.status,
                r.ping.avg_ms,
                r.ping.packet_loss_pct if r.ping.sent else None,
                None if r.dns is None else ("ok" if r.dns.resolved else "fail"),
                " ".join(f"{p.port}:{p.state}" for p in r.ports),
                "; ".join(r.issues),
            )
        )
    with closing(connect(db_path)) as conn, conn:
        conn.executemany(
            "INSERT INTO checks (run_ts, ts, checked_at, name, host, status, ping_ms, loss_pct, dns, ports, issues)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        if keep_days > 0:
            conn.execute("DELETE FROM checks WHERE ts < ?", (run_ts - keep_days * 86400,))
    return len(rows)


# ---------------------------------------------------------------- queries


def _rows(conn: sqlite3.Connection, since_ts: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM checks WHERE ts >= ? ORDER BY name, ts", (since_ts,)).fetchall()


def device_summary(db_path: str | Path, since_ts: int) -> list[dict]:
    """Latest check of every device seen in the range, plus its availability there.

    Availability counts UP and DEGRADED as "answering"; DOWN does not.
    """
    with closing(connect(db_path)) as conn:
        latest = conn.execute(
            "SELECT c.* FROM checks c JOIN (SELECT name, MAX(ts) AS ts FROM checks WHERE ts >= ? GROUP BY name) l"
            " ON c.name = l.name AND c.ts = l.ts ORDER BY c.name",
            (since_ts,),
        ).fetchall()
        counts = conn.execute(
            "SELECT name, status, COUNT(*) AS n, AVG(ping_ms) AS avg_ms FROM checks WHERE ts >= ?"
            " GROUP BY name, status",
            (since_ts,),
        ).fetchall()

    per_device: dict[str, dict] = {}
    for row in counts:
        d = per_device.setdefault(row["name"], {UP: 0, DEGRADED: 0, DOWN: 0})
        d[row["status"]] = d.get(row["status"], 0) + row["n"]

    devices, seen = [], set()
    for row in latest:
        if row["name"] in seen:  # two checks with the same second: keep one
            continue
        seen.add(row["name"])
        c = per_device.get(row["name"], {})
        total = sum(c.values())
        devices.append(
            {
                "name": row["name"],
                "host": row["host"],
                "status": row["status"],
                "checked_at": row["checked_at"],
                "ts": row["ts"],
                "ping_ms": row["ping_ms"],
                "loss_pct": row["loss_pct"],
                "dns": row["dns"],
                "ports": row["ports"].split() if row["ports"] else [],
                "issues": row["issues"].split("; ") if row["issues"] else [],
                "checks": total,
                "counts": c,
                "availability_pct": round(100 * (total - c.get(DOWN, 0)) / total, 1) if total else None,
            }
        )
    return devices


def latency_series(db_path: str | Path, since_ts: int) -> list[dict]:
    """Ping latency per device: [{"name", "points": [[ts, ms or None, status], ...]}]."""
    with closing(connect(db_path)) as conn:
        rows = _rows(conn, since_ts)
    series: dict[str, list] = {}
    for row in rows:
        series.setdefault(row["name"], []).append([row["ts"], row["ping_ms"], row["status"]])
    return [{"name": name, "points": points} for name, points in series.items()]


def timeline(db_path: str | Path, since_ts: int, until_ts: int, buckets: int = 48) -> dict:
    """Worst status per device in each of `buckets` equal time slices (None = no data)."""
    buckets = max(1, min(buckets, 500))
    width = max(1, (until_ts - since_ts) / buckets)
    with closing(connect(db_path)) as conn:
        rows = _rows(conn, since_ts)
    cells: dict[str, list] = {}
    for row in rows:
        slots = cells.setdefault(row["name"], [None] * buckets)
        i = min(buckets - 1, int((row["ts"] - since_ts) // width))
        current = slots[i]
        if current is None or _SEVERITY.get(row["status"], 0) > _SEVERITY.get(current, 0):
            slots[i] = row["status"]
    return {
        "since": since_ts,
        "until": until_ts,
        "bucket_seconds": width,
        "devices": [{"name": name, "cells": slots} for name, slots in cells.items()],
    }


def status_events(db_path: str | Path, since_ts: int, limit: int = 50) -> list[dict]:
    """Status changes per device, newest first.

    The last check before the range is used as the starting point, so a
    change right at the start of the range is not missed.
    """
    with closing(connect(db_path)) as conn:
        before = conn.execute(
            "SELECT c.name, c.status FROM checks c JOIN (SELECT name, MAX(ts) AS ts FROM checks WHERE ts < ?"
            " GROUP BY name) l ON c.name = l.name AND c.ts = l.ts",
            (since_ts,),
        ).fetchall()
        rows = _rows(conn, since_ts)
    last = {row["name"]: row["status"] for row in before}
    events = []
    for row in rows:
        previous = last.get(row["name"])
        if previous is not None and previous != row["status"]:
            events.append(
                {
                    "name": row["name"],
                    "host": row["host"],
                    "from": previous,
                    "to": row["status"],
                    "ts": row["ts"],
                    "checked_at": row["checked_at"],
                    "issues": row["issues"].split("; ") if row["issues"] else [],
                }
            )
        last[row["name"]] = row["status"]
    events.sort(key=lambda e: e["ts"], reverse=True)
    return events[:limit]
