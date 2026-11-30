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
validation, ping parsing, the `UP`/`DEGRADED`/`DOWN` rules, JSON/CSV reports, logs and CLI exit codes.

## Project structure

```
netpulse/
├── netpulse/            # source code
├── tests/               # pytest tests
├── inventory.example.yaml
├── logs/                # run logs (not committed)
└── reports/             # JSON/CSV reports (not committed)
```

## Roadmap

- [x] ICMP, DNS and TCP checks
- [x] JSON/CSV reports and structured logs
- [ ] Telegram alerts
- [ ] cron and Docker examples
- [x] Tests (pytest)
- [ ] GitHub Actions CI

## License

MIT
