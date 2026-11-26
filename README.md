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
- [ ] JSON/CSV reports and structured logs
- [ ] Telegram alerts
- [ ] cron and Docker examples
- [ ] Tests and GitHub Actions CI

## License

MIT
