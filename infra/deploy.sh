#!/usr/bin/env bash
set -euo pipefail

echo "=== TradeOS Futures Deploy ==="

# Build
docker compose build

# Run migrations (via engine startup)
docker compose up -d db redis
sleep 3

# Start services
docker compose up -d

echo "=== Deploy complete ==="
docker compose ps
