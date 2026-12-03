"""Last known status of each device, kept in a small JSON file.

NetPulse usually runs every few minutes. Comparing with the previous run is
what lets it alert once per change instead of on every run.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..models import DEGRADED, DOWN, DeviceResult

# Which statuses count as a problem for each --alert-on level.
ALERT_LEVELS = {
    "down": {DOWN},
    "degraded": {DOWN, DEGRADED},
}


@dataclass
class Change:
    result: DeviceResult
    previous: str | None  # None the first time a device is seen
    since: str | None = None  # when the previous status started, if known


def load_state(path: str | Path) -> dict[str, dict]:
    """Last known status per device: {"router": {"status": "UP", "since": "..."}}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        devices = data.get("devices", {})
    except (OSError, ValueError, AttributeError):
        return {}
    state = {}
    for name, value in devices.items():
        if isinstance(value, str):  # older format: just the status
            value = {"status": value}
        if isinstance(value, dict) and "status" in value:
            state[str(name)] = {"status": str(value["status"]), "since": value.get("since")}
    return state


def next_state(results: list[DeviceResult], previous: dict[str, dict]) -> dict[str, dict]:
    """Keep "since" while a status lasts; reset it when the status changes."""
    state = {}
    for r in results:
        old = previous.get(r.name)
        if old and old["status"] == r.status and old.get("since"):
            state[r.name] = old
        else:
            state[r.name] = {"status": r.status, "since": r.checked_at}
    return state


def save_state(path: str | Path, state: dict[str, dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"devices": state}, indent=2) + "\n", encoding="utf-8")


def find_changes(results: list[DeviceResult], previous: dict[str, dict], level: str = "down") -> list[Change]:
    """Devices worth an alert: a new problem, or recovery from one.

    A device seen for the first time only alerts if it already has a problem.
    """
    problems = ALERT_LEVELS[level]
    changes = []
    for r in results:
        old = previous.get(r.name) or {}
        before = old.get("status")
        if before == r.status:
            continue
        if r.status in problems or before in problems:
            changes.append(Change(result=r, previous=before, since=old.get("since")))
    return changes
