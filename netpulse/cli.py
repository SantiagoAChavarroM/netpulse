"""Command-line interface: `netpulse --inventory inventory.yaml`."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .checks import DOWN, DeviceResult, check_all
from .inventory import InventoryError, load_inventory


def _fmt_ms(value: float | None) -> str:
    return f"{value:.1f} ms" if value is not None else "-"


def format_table(results: list[DeviceResult]) -> str:
    headers = ["DEVICE", "HOST", "STATUS", "PING", "LOSS", "DNS", "PORTS"]
    rows = []
    for r in results:
        if r.dns is None:
            dns = "n/a"
        else:
            dns = "ok" if r.dns.resolved else "FAIL"
        ports = " ".join(f"{p.port}:{p.state}" for p in r.ports) or "-"
        loss = f"{r.ping.packet_loss_pct:g}%" if r.ping.sent else "-"
        rows.append([r.name, r.host, r.status, _fmt_ms(r.ping.avg_ms), loss, dns, ports])

    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    def join(cells: list[str]) -> str:
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths)).rstrip()

    lines = [join(headers), join(["-" * w for w in widths])]
    lines += [join(row) for row in rows]
    return "\n".join(lines)


def format_issues(results: list[DeviceResult]) -> str:
    lines = [f"- {r.name}: {'; '.join(r.issues)}" for r in results if r.issues]
    return "Issues:\n" + "\n".join(lines) if lines else "No issues found."


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netpulse",
        description="Check ICMP reachability, latency, DNS and TCP ports for a device inventory.",
    )
    parser.add_argument("-i", "--inventory", default="inventory.yaml", help="path to the YAML inventory")
    parser.add_argument("--version", action="version", version=f"netpulse {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        inventory = load_inventory(args.inventory)
    except InventoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = check_all(inventory.devices, inventory.defaults)
    print(format_table(results))
    print()
    print(format_issues(results))

    # Non-zero exit code when something is down, so cron or CI can react to it.
    return 1 if any(r.status == DOWN for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
