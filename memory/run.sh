#!/bin/sh
# Bellek servisini baslatir. macOS (uv) ve Linux konteynerinde ayni calisir.
# Ayarlar ortam degiskenidir; dosyadan okumak icin MEMORY_ENV_FILE ve MEMORY_SECRET_FILE verilir.
set -eu
[ -n "${MEMORY_ENV_FILE:-}" ] && [ -f "$MEMORY_ENV_FILE" ] && { set -a; . "$MEMORY_ENV_FILE"; set +a; }
[ -n "${MEMORY_SECRET_FILE:-}" ] && [ -f "$MEMORY_SECRET_FILE" ] && { set -a; . "$MEMORY_SECRET_FILE"; set +a; }
: "${MEMORY_DATA_DIR:?MEMORY_DATA_DIR gerekli}"
: "${MCP_API_KEY:?MCP_API_KEY gerekli}"
mkdir -p "$MEMORY_DATA_DIR/backups"
export MCP_MEMORY_BASE_DIR="$MEMORY_DATA_DIR"
export MCP_MEMORY_SQLITE_PATH="$MEMORY_DATA_DIR/sqlite_vec.db"
export MCP_MEMORY_BACKUPS_PATH="$MEMORY_DATA_DIR/backups"
exec "${MEMORY_BIN:-memory}" server --streamable-http --sse-host "${MEMORY_HOST:-127.0.0.1}" --sse-port "${MEMORY_PORT:-8766}"
