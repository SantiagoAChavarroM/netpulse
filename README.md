# NetPulse

**Author:** Santiago Alejandro Chavarro Murillo  
**GitHub:** [SantiagoAChavarroM](https://github.com/SantiagoAChavarroM)

[![CI](https://github.com/SantiagoAChavarroM/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/SantiagoAChavarroM/netpulse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

NetPulse is a network monitoring tool written in Python. It reads a list of devices from a
YAML file and checks, for each one, ICMP reachability and latency, DNS resolution and TCP ports.
Results go to the terminal, a rotating log, JSON/CSV reports and a SQLite history that feeds a
small web dashboard. When a device goes down or comes back, it can send a Telegram alert.

It runs on Linux and macOS, as a one-off command, from cron, in watch mode or with Docker Compose.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img alt="NetPulse dashboard: device table, status timeline, latency chart and status changes" src="docs/images/dashboard-light.png">
</picture>

The screenshot comes from a demo run against public servers (Google, Cloudflare and Quad9 DNS,
GitHub, example.com) and `192.0.2.10`, an address reserved for documentation that never answers.
During the run, an extra port was added to `example-web` for a few minutes to show a real
status change.

## Why

When something on a network stops working, the first questions are usually the same: does the
host answer, how much latency is there, does the name resolve, is the service port open?
NetPulse answers them for a whole inventory in one run and keeps a history, so it is possible to
see when a problem started and what exactly failed.

## Features

- ICMP checks with the system `ping` (latency and packet loss), parsed on Linux and macOS.
- DNS resolution with a timeout, and TCP port checks that tell `open`, `closed` and `filtered` apart.
- Devices checked in parallel and classified as `UP`, `DEGRADED` or `DOWN`.
- Exit codes for automation: `0` all fine, `1` a device is down, `2` invalid inventory.
- Rotating log with one `key=value` line per device, plus JSON and CSV reports.
- Telegram alerts sent only when a status changes, in English or Spanish.
- SQLite history, REST API (FastAPI) and a web dashboard.
- Docker image (non-root) and a Compose file that runs the monitor and the dashboard.
- 80 offline tests with pytest, ruff for style, and GitHub Actions CI on Python 3.10 to 3.13.

## Quick start

```bash
git clone https://github.com/SantiagoAChavarroM/netpulse.git
cd netpulse
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dashboard]"
cp inventory.example.yaml inventory.yaml
netpulse --inventory inventory.yaml
```

## Inventory

```yaml
defaults:
  timeout_seconds: 2
  ping_count: 3

devices:
  - name: google-dns
    host: 8.8.8.8
    ports: [53]

  - name: github
    host: github.com
    ports: [22, 443]
```

Each device needs a `name` and a `host` (IP address or hostname). `ports` is optional. Hostnames
are also checked for DNS resolution. See `inventory.example.yaml`.

## Usage

```bash
netpulse --inventory inventory.yaml   # or: python -m netpulse -i inventory.yaml
```

```
DEVICE          HOST                              STATUS  PING     LOSS  DNS   PORTS
--------------  --------------------------------  ------  -------  ----  ----  ----------------
google-dns      8.8.8.8                           UP      23.9 ms  0%    n/a   53:open
cloudflare-dns  1.1.1.1                           UP      13.1 ms  0%    n/a   53:open 443:open
github          github.com                        UP      87.0 ms  0%    ok    22:open 443:open
local-gateway   192.168.1.1                       DOWN    -        100%  n/a   80:filtered
no-such-host    this-host-does-not-exist.invalid  DOWN    -        -     FAIL  443:error

Issues:
- local-gateway: no reply; port 80 filtered
- no-such-host: DNS lookup failed: nodename nor servname provided, or not known
```

| Option | Default | Description |
|---|---|---|
| `-i, --inventory` | `inventory.yaml` | Inventory file. |
| `-r, --report json csv` | none | Also save JSON and/or CSV reports. |
| `--report-dir` | `reports` | Folder for the reports. |
| `--log-dir` | `logs` | Folder for `netpulse.log`. |
| `--no-log` | off | Do not write the log file. |
| `--db` | `data/netpulse.db` | SQLite history used by the dashboard. |
| `--no-db` | off | Do not save the history. |
| `--interval SECONDS` | off | Keep running and repeat the checks (minimum 10). |

### How a device is classified

| Status | Meaning |
|---|---|
| `UP` | Ping replies with no packet loss, the name resolves and every port is open. |
| `DEGRADED` | Partially working: packet loss, a closed or filtered port, or ping blocked while a service still answers. |
| `DOWN` | The name does not resolve, or there is no ping reply and no port answers. |

| Port state | Meaning |
|---|---|
| `open` | The TCP handshake completed: a service is listening. |
| `closed` | The host answered with a reset (RST): it is reachable, but nothing listens on that port. |
| `filtered` | No answer before the timeout: usually a firewall dropping packets, or the host is down. |
| `error` | Any other socket error, such as "no route to host". |

### Logs and reports

Every run appends one line per device to `logs/netpulse.log` (rotated at 1 MB, 5 backups).
`DOWN` devices are logged as `ERROR` and `DEGRADED` ones as `WARNING`, so `grep ERROR` finds the outages:

```
2026-11-30T16:33:31-0500 INFO device=github host=github.com status=UP ping_ms=92.2 loss=0% dns=ok ports=22:open,443:open
2026-11-30T16:33:31-0500 ERROR device=local-gateway host=192.168.1.1 status=DOWN ping_ms=- loss=100% dns=n/a ports=80:filtered issues="no reply; port 80 filtered"
2026-11-30T16:33:31-0500 INFO run finished devices=5 up=3 degraded=0 down=2
```

`--report json csv` writes `reports/netpulse-YYYYMMDD-HHMMSS.json` (summary and full detail)
and `.csv` (one row per device).

## Telegram alerts

With `--alert`, NetPulse sends a message only when a device changes status, for example from
`UP` to `DOWN`, or back to `UP` when it recovers. The last status of each device and the time it
started are kept in `logs/netpulse-state.json`, so running it every few minutes does not repeat
the same alert.

Setup:

1. Create a bot with [@BotFather](https://t.me/BotFather) (`/newbot`) and copy its token.
2. Send a message to the bot, open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
3. Copy `.env.example` to `.env` and fill in both values. `.env` is ignored by git.

```bash
netpulse -i inventory.yaml --alert                      # alert on DOWN devices
netpulse -i inventory.yaml --alert --alert-on degraded  # also alert on DEGRADED
```

Each message explains what failed and what to check. On recovery it says how long the device
was down. Example:

```
local-gateway is down
192.168.1.1

Now: down (before: working)
What is happening:
- It does not answer ping.
- Port 80 (HTTP): no answer. A firewall may be blocking it, or the device is off.
Check that the device is on, connected to the network and that the address is right.

Checked: Dec 3, 2026, 01:14
```

If Telegram cannot be reached, NetPulse prints a warning and keeps the previous state, so the alert
is retried on the next run. The checks and the exit code are not affected.

| Option | Default | Description |
|---|---|---|
| `--alert` | off | Send Telegram alerts on status changes. |
| `--alert-on down\|degraded` | `down` | `degraded` also alerts on `DEGRADED` devices. |
| `--alert-lang en\|es` | `NETPULSE_LANG` or `en` | Language of the messages. |
| `--env-file` | `.env` | File with the Telegram settings. |
| `--state-file` | `logs/netpulse-state.json` | Last known status of each device. |

## Dashboard

`netpulse-dashboard` serves a web page and a REST API on top of the SQLite history. The checks
keep running separately (watch mode, cron or Docker); the dashboard only reads the history.

```bash
netpulse --interval 300 &   # check every 5 minutes
netpulse-dashboard          # http://127.0.0.1:8000
```

The page refreshes every 30 seconds and covers the last hour, 6 hours, 24 hours or 7 days:
device counters, a table with the latest check and availability of each device, a status
timeline, a latency chart and the list of status changes. It follows the system light or dark
theme and can be shown in English or Spanish (`--lang es`).

| Endpoint | Returns |
|---|---|
| `GET /api/summary?range=24h` | Latest check of every device, availability and totals. |
| `GET /api/latency?range=24h` | Ping latency per device over time. |
| `GET /api/timeline?range=24h&buckets=60` | Worst status per device in each time slice. |
| `GET /api/events?range=24h` | Status changes, newest first. |

`range` can be `1h`, `6h`, `24h` or `7d`. Interactive API docs are available at `/docs`.

## Running on a schedule

### Watch mode

```bash
netpulse -i inventory.yaml --alert --interval 300
```

Stops cleanly with `Ctrl+C` or `SIGTERM`.

### cron

`deploy/netpulse-cron.sh` runs one check with alerts and a JSON report using the project's
virtual environment, and appends the output to `logs/cron.out`:

```
*/5 * * * * /opt/netpulse/deploy/netpulse-cron.sh
```

### Docker

The image is based on `python:3.13-slim`, adds `ping` and runs as a non-root user. Compose starts
two containers: the monitor (checks every 5 minutes with alerts) and the dashboard on
`http://127.0.0.1:8000`. `inventory.yaml`, `logs/`, `reports/` and `data/` are mounted from the
project folder.

```bash
docker compose up -d --build
docker compose logs -f
docker compose down
```

One-off check without Compose:

```bash
docker build -t netpulse .
docker run --rm -v "$PWD/inventory.yaml:/app/inventory.yaml:ro" netpulse -i inventory.yaml
```

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests run without network access. Network checks are replaced with prepared results, ping
parsing is tested against real Linux and macOS output, TCP checks only use `127.0.0.1` and the
Telegram API is mocked. GitHub Actions runs them on Python 3.10 to 3.13 and builds the Docker image.

## Project structure

```
netpulse/
├── src/netpulse/
│   ├── cli.py              # command line and watch mode
│   ├── inventory.py        # YAML inventory loading and validation
│   ├── models.py           # result types and status names
│   ├── checks/             # one module per protocol
│   │   ├── icmp.py         #   ping, latency and packet loss
│   │   ├── dns.py          #   name resolution with a timeout
│   │   ├── tcp.py          #   open, closed or filtered ports
│   │   └── status.py       #   UP / DEGRADED / DOWN rules
│   ├── alerts/
│   │   ├── config.py       #   Telegram credentials and language
│   │   ├── state.py        #   last known status of each device
│   │   ├── messages.py     #   texts in English and Spanish
│   │   └── telegram.py     #   Bot API client
│   ├── storage/
│   │   ├── reports.py      #   rotating log, JSON and CSV reports
│   │   └── history.py      #   SQLite history and queries
│   └── dashboard/
│       ├── app.py          #   FastAPI app and REST API
│       └── static/         #   dashboard page
├── tests/                  # one test file per module, no network needed
├── deploy/                 # cron script
├── docs/images/            # screenshots
├── .github/workflows/      # CI: lint, tests and Docker build
├── Dockerfile
├── docker-compose.yml
└── inventory.example.yaml
```

The code is checked with [ruff](https://docs.astral.sh/ruff/) (`ruff check .` and `ruff format --check .`),
which also runs in CI.

## License

MIT. See [LICENSE](LICENSE).
