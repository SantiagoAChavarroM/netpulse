"""Command-line interface: `netpulse --inventory inventory.yaml`.

Exit codes: 0 everything answered, 1 at least one device is DOWN,
2 invalid inventory or arguments. Cron and CI can act on them.
"""

from __future__ import annotations

import argparse
import signal
import sys
import time

from . import __version__
from .alerts import ALERT_LEVELS, LANGUAGES, AlertError, process_alerts
from .checks import check_all
from .inventory import Inventory, InventoryError, load_inventory
from .models import DOWN, DeviceResult
from .storage.history import save_results
from .storage.reports import log_results, setup_logging, write_reports

# ---------------------------------------------------------------- terminal output


def _fmt_ms(value: float | None) -> str:
    return f"{value:.1f} ms" if value is not None else "-"


def format_table(results: list[DeviceResult]) -> str:
    """Plain-text table, one row per device, columns sized to their content."""
    headers = ["DEVICE", "HOST", "STATUS", "PING", "LOSS", "DNS", "PORTS"]
    rows = []
    for r in results:
        dns = "n/a" if r.dns is None else ("ok" if r.dns.resolved else "FAIL")
        ports = " ".join(f"{p.port}:{p.state}" for p in r.ports) or "-"
        loss = f"{r.ping.packet_loss_pct:g}%" if r.ping.sent else "-"
        rows.append([r.name, r.host, r.status, _fmt_ms(r.ping.avg_ms), loss, dns, ports])

    # Each column is as wide as its longest value.
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows, strict=True)]

    def join(cells: list[str]) -> str:
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip()

    lines = [join(headers), join(["-" * w for w in widths])]
    lines += [join(row) for row in rows]
    return "\n".join(lines)


def format_issues(results: list[DeviceResult]) -> str:
    lines = [f"- {r.name}: {'; '.join(r.issues)}" for r in results if r.issues]
    return "Issues:\n" + "\n".join(lines) if lines else "No issues found."


# ---------------------------------------------------------------- arguments


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netpulse",
        description="Check ICMP reachability, latency, DNS and TCP ports for a device inventory.",
    )
    parser.add_argument("-i", "--inventory", default="inventory.yaml", help="path to the YAML inventory")
    parser.add_argument(
        "-r",
        "--report",
        nargs="+",
        choices=["json", "csv"],
        default=[],
        help="also save the results as JSON and/or CSV files",
    )
    parser.add_argument("--report-dir", default="reports", help="folder for reports (default: reports)")
    parser.add_argument("--log-dir", default="logs", help="folder for the run log (default: logs)")
    parser.add_argument("--no-log", action="store_true", help="do not write to the log file")
    parser.add_argument(
        "--db",
        default="data/netpulse.db",
        help="SQLite history used by the dashboard (default: data/netpulse.db)",
    )
    parser.add_argument("--no-db", action="store_true", help="do not save the results in the history")
    parser.add_argument(
        "--alert",
        action="store_true",
        help="send a Telegram message when a device changes status (needs .env)",
    )
    parser.add_argument(
        "--alert-on",
        choices=list(ALERT_LEVELS),
        default="down",
        help="statuses that trigger an alert: down (default) or degraded (down + degraded)",
    )
    parser.add_argument(
        "--alert-lang",
        choices=LANGUAGES,
        help="language of the Telegram messages (default: NETPULSE_LANG or en)",
    )
    parser.add_argument("--env-file", default=".env", help="file with the Telegram settings (default: .env)")
    parser.add_argument(
        "--state-file",
        default="logs/netpulse-state.json",
        help="where the last status of each device is kept (default: logs/netpulse-state.json)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        metavar="SECONDS",
        help="keep running and repeat the checks every SECONDS (watch mode, min 10)",
    )
    parser.add_argument("--version", action="version", version=f"netpulse {__version__}")
    return parser


# ---------------------------------------------------------------- running


def run_once(args: argparse.Namespace, inventory: Inventory) -> int:
    """One full pass: checks, table, log, reports and alerts. Returns the exit code."""
    results = check_all(inventory.devices, inventory.defaults)
    print(format_table(results))
    print()
    print(format_issues(results))

    # Outputs are independent: one failing never blocks the others.
    if not args.no_log:
        log_results(results, setup_logging(args.log_dir))
    if not args.no_db:
        try:
            save_results(args.db, results)
        except Exception as exc:  # the history is a bonus: never stop the checks for it
            print(f"warning: history not saved: {exc}", file=sys.stderr)
    if args.report:
        formats = list(dict.fromkeys(args.report))  # keep order, drop repeats
        for path in write_reports(results, args.report_dir, formats):
            print(f"Report saved: {path}")
    if args.alert:
        # A failed alert must not hide the check results or change the exit code.
        try:
            changes = process_alerts(results, args.state_file, args.env_file, args.alert_on, args.alert_lang)
        except AlertError as exc:
            print(f"warning: alert not sent: {exc}", file=sys.stderr)
        else:
            print(f"Alert sent: {len(changes)} status change(s)." if changes else "No status changes: no alert sent.")

    # Non-zero exit code when something is down, so cron or CI can react to it.
    return 1 if any(r.status == DOWN for r in results) else 0


def watch(args: argparse.Namespace, inventory: Inventory, sleep=time.sleep, max_runs: int | None = None) -> int:
    """Repeat run_once every --interval seconds until Ctrl+C (or SIGTERM in Docker)."""
    runs = 0
    try:
        while True:
            print(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} ===", flush=True)
            run_once(args, inventory)
            sys.stdout.flush()
            runs += 1
            if max_runs is not None and runs >= max_runs:
                return 0
            sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


def _stop_on_sigterm(signum, frame):
    # `docker stop` sends SIGTERM: treat it like Ctrl+C for a clean exit.
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.interval is not None and args.interval < 10:
        print("error: --interval must be at least 10 seconds", file=sys.stderr)
        return 2

    try:
        inventory = load_inventory(args.inventory)
    except InventoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.interval is None:
        return run_once(args, inventory)
    signal.signal(signal.SIGTERM, _stop_on_sigterm)
    return watch(args, inventory)


if __name__ == "__main__":
    sys.exit(main())
