"""Structured run logs and JSON/CSV reports."""

from __future__ import annotations

import csv
import json
import logging
import time
from dataclasses import asdict
from logging.handlers import RotatingFileHandler
from pathlib import Path

from ..models import DEGRADED, DOWN, DeviceResult

LOGGER_NAME = "netpulse"
LOG_FILE_NAME = "netpulse.log"

CSV_FIELDS = [
    "checked_at",
    "name",
    "host",
    "status",
    "ping_reachable",
    "ping_avg_ms",
    "packet_loss_pct",
    "dns_resolved",
    "dns_addresses",
    "ports",
    "issues",
]

# Log level per device status, so `grep ERROR` finds the outages.
_LEVELS = {DOWN: logging.ERROR, DEGRADED: logging.WARNING}


# ---------------------------------------------------------------- logs

def setup_logging(log_dir: str | Path, max_bytes: int = 1_000_000, backups: int = 5) -> logging.Logger:
    """Send NetPulse logs to a rotating file: logs/netpulse.log, .log.1, ..."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):  # avoid duplicate lines if called twice
        logger.removeHandler(handler)
        handler.close()

    handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME, maxBytes=max_bytes, backupCount=backups, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S%z"))
    logger.addHandler(handler)
    return logger


def format_log_line(result: DeviceResult) -> str:
    """One key=value line per device: easy to read and easy to grep."""
    fields = {
        "device": result.name,
        "host": result.host,
        "status": result.status,
        "ping_ms": f"{result.ping.avg_ms:.1f}" if result.ping.avg_ms is not None else "-",
        "loss": f"{result.ping.packet_loss_pct:g}%" if result.ping.sent else "-",
        "dns": "n/a" if result.dns is None else ("ok" if result.dns.resolved else "fail"),
        "ports": ",".join(f"{p.port}:{p.state}" for p in result.ports) or "-",
    }
    line = " ".join(f"{k}={v}" for k, v in fields.items())
    if result.issues:
        line += ' issues="' + "; ".join(result.issues).replace('"', "'") + '"'
    return line


def log_results(results: list[DeviceResult], logger: logging.Logger | None = None) -> None:
    logger = logger or logging.getLogger(LOGGER_NAME)
    for r in results:
        logger.log(_LEVELS.get(r.status, logging.INFO), format_log_line(r))
    down = sum(r.status == DOWN for r in results)
    degraded = sum(r.status == DEGRADED for r in results)
    logger.info(f"run finished devices={len(results)} up={len(results) - down - degraded} "
                f"degraded={degraded} down={down}")


# ---------------------------------------------------------------- reports

def results_to_dict(results: list[DeviceResult], generated_at: str | None = None) -> dict:
    return {
        "generated_at": generated_at or time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "summary": {
            "total": len(results),
            "up": sum(r.status not in (DOWN, DEGRADED) for r in results),
            "degraded": sum(r.status == DEGRADED for r in results),
            "down": sum(r.status == DOWN for r in results),
        },
        "devices": [asdict(r) for r in results],
    }


def result_to_csv_row(result: DeviceResult) -> dict:
    return {
        "checked_at": result.checked_at,
        "name": result.name,
        "host": result.host,
        "status": result.status,
        "ping_reachable": result.ping.reachable,
        "ping_avg_ms": "" if result.ping.avg_ms is None else result.ping.avg_ms,
        "packet_loss_pct": result.ping.packet_loss_pct if result.ping.sent else "",
        "dns_resolved": "" if result.dns is None else result.dns.resolved,
        "dns_addresses": " ".join(result.dns.addresses) if result.dns else "",
        "ports": " ".join(f"{p.port}:{p.state}" for p in result.ports),
        "issues": "; ".join(result.issues),
    }


def write_json(results: list[DeviceResult], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results_to_dict(results), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_csv(results: list[DeviceResult], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(result_to_csv_row(r) for r in results)
    return path


def write_reports(results: list[DeviceResult], report_dir: str | Path, formats: list[str],
                  stamp: str | None = None) -> list[Path]:
    """Write one file per format, e.g. reports/netpulse-20261130-163000.json."""
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
    base = Path(report_dir) / f"netpulse-{stamp}"
    writers = {"json": write_json, "csv": write_csv}
    return [writers[fmt](results, base.with_suffix(f".{fmt}")) for fmt in formats]
