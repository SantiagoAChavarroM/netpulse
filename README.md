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

- [ ] ICMP, DNS and TCP checks
- [ ] JSON/CSV reports and structured logs
- [ ] Telegram alerts
- [ ] cron and Docker examples
- [ ] Tests and GitHub Actions CI

## License

MIT
