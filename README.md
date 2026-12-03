# NetPulse

NetPulse is a command-line network diagnostics monitor written in Python.
It reads a device inventory (YAML) and, for every device, checks:

- **Reachability and latency (ICMP)** using the system `ping`.
- **DNS resolution** for hostnames.
- **Open TCP ports** (for example 22, 53, 80, 443).

Results are written to structured logs and to JSON/CSV reports, and it can send a
Telegram alert when a device goes down. It is designed to run on Linux on a schedule (cron).

> Status: work in progress.

## Why

When something "doesn't work" on a network, the first questions are always the same:
is the host reachable, how much latency is there, does the name resolve, and is the
service port open? NetPulse answers those questions for a whole list of devices in one
run, and keeps a history so you can see when and why something failed.

## Quick start

```bash
git clone https://github.com/SantiagoAChavarroM/netpulse.git
cd netpulse
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp inventory.example.yaml inventory.yaml
netpulse --inventory inventory.yaml
```

## Usage

```bash
netpulse --inventory inventory.yaml   # or: python -m netpulse -i inventory.yaml
```

Example output:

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

The exit code is `1` when at least one device is `DOWN`, `2` when the inventory is invalid,
and `0` otherwise, so it can be used from cron or a CI pipeline.

### Logs and reports

Every run appends one line per device to `logs/netpulse.log` (rotated at 1 MB, 5 backups).
`DOWN` devices are logged as `ERROR` and `DEGRADED` ones as `WARNING`, so outages are easy to find:

```
2026-11-30T16:33:31-0500 INFO device=github host=github.com status=UP ping_ms=92.2 loss=0% dns=ok ports=22:open,443:open
2026-11-30T16:33:31-0500 ERROR device=local-gateway host=192.168.1.1 status=DOWN ping_ms=- loss=100% dns=n/a ports=80:filtered issues="no reply; port 80 filtered"
2026-11-30T16:33:31-0500 INFO run finished devices=5 up=3 degraded=0 down=2
```

To also save the results as files, use `--report`:

```bash
netpulse -i inventory.yaml --report json csv
# Report saved: reports/netpulse-20261130-163331.json
# Report saved: reports/netpulse-20261130-163331.csv
```

The JSON report has a summary (`up`, `degraded`, `down`) and the full detail of every check;
the CSV has one row per device, ready for Excel or pandas.

| Option | Default | Description |
|---|---|---|
| `-r, --report json csv` | none | Save JSON and/or CSV reports. |
| `--report-dir` | `reports` | Folder for the reports. |
| `--log-dir` | `logs` | Folder for `netpulse.log`. |
| `--no-log` | off | Do not write the log file. |

### Telegram alerts

With `--alert`, NetPulse sends a Telegram message **only when a device changes status**
(for example `UP -> DOWN`, or `DOWN -> UP` when it recovers). The last status of each device is
kept in `logs/netpulse-state.json` (with the time each status started), so running it every few minutes from cron does not repeat
the same alert on every run.

1. Create a bot with [@BotFather](https://t.me/BotFather) (`/newbot`) and copy its token.
2. Send any message to your bot, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
3. Copy `.env.example` to `.env` and fill in both values (`.env` is never committed).

```bash
netpulse -i inventory.yaml --alert                    # alert on DOWN devices
netpulse -i inventory.yaml --alert --alert-on degraded  # also alert on DEGRADED
```

Messages are written for people: they say what changed, explain each failure in plain
language (with the service name of well-known ports) and, on recovery, how long the device was down.
They can be in English or Spanish (`--alert-lang es` or `NETPULSE_LANG=es` in `.env`).

```
🔴 local-gateway is down
📍 192.168.1.1

Now: down (before: working)
What is happening:
• It does not answer ping.
• Port 80 (HTTP): no answer. A firewall may be blocking it, or the device is off.
👉 Check that the device is on, connected to the network and that the address is right.

🕐 Checked: Dec 3, 2026, 01:14
```

```
✅ google-dns volvió a funcionar
📍 8.8.8.8

Ahora: funcionando (antes: caído)
Estuvo caído durante 25 min.

🕐 Revisado: 3 dic 2026, 01:13
```

If Telegram cannot be reached, NetPulse prints a warning and keeps the previous state, so the
alert is retried on the next run; the checks and the exit code are not affected.
`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` can also be set as environment variables.

| Option | Default | Description |
|---|---|---|
| `--alert` | off | Send Telegram alerts on status changes. |
| `--alert-on down\|degraded` | `down` | `degraded` also alerts on `DEGRADED` devices. |
| `--alert-lang en\|es` | `NETPULSE_LANG` or `en` | Language of the messages. |
| `--env-file` | `.env` | File with the Telegram settings. |
| `--state-file` | `logs/netpulse-state.json` | Where the last status of each device is kept. |

## Running on a schedule

### Watch mode

`--interval SECONDS` keeps NetPulse running and repeats the checks (minimum 10 seconds).
Stop it with `Ctrl+C`.

```bash
netpulse -i inventory.yaml --alert --interval 300   # every 5 minutes
```

### cron (Linux)

`deploy/netpulse-cron.sh` runs one check with alerts and a JSON report, using the project's
virtualenv, and appends the output to `logs/cron.out`. Install it with `crontab -e`:

```
*/5 * * * * /opt/netpulse/deploy/netpulse-cron.sh
```

See `deploy/crontab.example`.

### Docker

The image is based on `python:3.13-slim`, adds `ping`, and runs as a non-root user.
`docker compose` mounts your `inventory.yaml`, `logs/` and `reports/`, reads `.env`
for Telegram, and restarts the container if it stops:

```bash
docker compose up -d --build   # checks every 5 minutes in the background
docker compose logs -f         # follow the output
docker compose down            # stop (handles SIGTERM cleanly)
```

One-off check without compose:

```bash
docker build -t netpulse .
docker run --rm -v "$PWD/inventory.yaml:/app/inventory.yaml:ro" netpulse -i inventory.yaml
```

### How a device is classified

| Status | Meaning |
|---|---|
| `UP` | Ping replies with no packet loss, the name resolves and every port is open. |
| `DEGRADED` | Partially working: packet loss, a closed/filtered port, or ping blocked while a service still answers. |
| `DOWN` | The name does not resolve, or there is no ping reply and no port answers. |

### Port states

| State | Meaning |
|---|---|
| `open` | The TCP handshake completed: a service is listening. |
| `closed` | The host answered with a reset (RST): reachable, but nothing listens on that port. |
| `filtered` | No answer before the timeout: usually a firewall dropping packets, or the host is down. |
| `error` | Other socket errors, such as "no route to host". |

## Running the tests

```bash
pip install -e ".[dev]"
pytest
```

The test suite runs offline: network checks are replaced with prepared results, ping parsing is
tested against real Linux and macOS outputs, and TCP checks only use `127.0.0.1`. It covers inventory
validation, ping parsing, the `UP`/`DEGRADED`/`DOWN` rules, JSON/CSV reports, logs, Telegram alerts
(with the Bot API mocked) and CLI exit codes.

## Project structure

```
netpulse/
├── netpulse/            # source code
├── tests/               # pytest tests
├── deploy/              # cron script and crontab example
├── Dockerfile
├── docker-compose.yml
├── inventory.example.yaml
├── logs/                # run logs (not committed)
└── reports/             # JSON/CSV reports (not committed)
```

## Roadmap

- [x] ICMP, DNS and TCP checks
- [x] JSON/CSV reports and structured logs
- [x] Telegram alerts (only on status changes)
- [x] Watch mode, cron script and Docker / docker compose
- [x] Tests (pytest)
- [ ] GitHub Actions CI

## License

MIT
