#!/usr/bin/env bash
set -euo pipefail

PORT="${PLAYWRIGHT_MCP_PORT:-8931}"
HOST="${PLAYWRIGHT_MCP_HOST:-localhost}"

exec npx -y @playwright/mcp@latest \
  --port "$PORT" \
  --host "$HOST" \
  --shared-browser-context
