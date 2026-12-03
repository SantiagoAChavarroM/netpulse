#!/usr/bin/env bash
# Run one NetPulse check from cron.
# cron starts with an almost empty environment, so this script moves to the
# project folder and uses the virtualenv's Python explicitly.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

# Exit code 1 only means "a device is down": that is a normal result for cron.
.venv/bin/python -m netpulse --inventory inventory.yaml --alert --report json "$@" \
  >> logs/cron.out 2>&1 || [ $? -eq 1 ]
