import csv
import json
import logging

from netpulse.storage.reports import (
    CSV_FIELDS,
    LOGGER_NAME,
    format_log_line,
    log_results,
    setup_logging,
    write_reports,
)


def test_json_report(tmp_path, sample_results):
    [path] = write_reports(sample_results, tmp_path, ["json"], stamp="20261130-100000")
    assert path.name == "netpulse-20261130-100000.json"
    data = json.loads(path.read_text())
    assert data["summary"] == {"total": 3, "up": 1, "degraded": 1, "down": 1}
    assert [d["name"] for d in data["devices"]] == ["router", "web", "branch-fw"]
    assert data["devices"][1]["ports"][1] == {
        "port": 443,
        "state": "closed",
        "latency_ms": None,
        "error": None,
    }


def test_csv_report(tmp_path, sample_results):
    [path] = write_reports(sample_results, tmp_path, ["csv"], stamp="x")
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == CSV_FIELDS
    assert [r["status"] for r in rows] == ["UP", "DEGRADED", "DOWN"]
    assert rows[1]["ports"] == "80:open 443:closed"
    assert rows[1]["dns_addresses"] == "93.184.216.34"
    assert rows[2]["issues"] == "no reply; port 443 filtered"


def test_both_formats_share_the_same_stamp(tmp_path, sample_results):
    paths = write_reports(sample_results, tmp_path / "new-dir", ["json", "csv"], stamp="s")
    assert [p.name for p in paths] == ["netpulse-s.json", "netpulse-s.csv"]
    assert all(p.is_file() for p in paths)


def test_log_line_format(sample_results):
    line = format_log_line(sample_results[2])
    assert line.startswith("device=branch-fw host=10.0.9.1 status=DOWN ping_ms=- loss=100%")
    assert 'issues="no reply; port 443 filtered"' in line


def test_log_levels_and_summary(tmp_path, sample_results):
    logger = setup_logging(tmp_path)
    log_results(sample_results, logger)
    for handler in logger.handlers:
        handler.flush()
    lines = (tmp_path / "netpulse.log").read_text().splitlines()
    assert [line.split()[1] for line in lines] == ["INFO", "WARNING", "ERROR", "INFO"]
    assert lines[-1].endswith("devices=3 up=1 degraded=1 down=1")


def test_setup_logging_twice_does_not_duplicate(tmp_path):
    setup_logging(tmp_path)
    logger = setup_logging(tmp_path)
    assert len(logger.handlers) == 1
    assert logging.getLogger(LOGGER_NAME) is logger
