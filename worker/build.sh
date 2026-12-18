#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SRC_DIR="$ROOT_DIR/worker"
OUT_DIR="$ROOT_DIR/dist"
STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

mkdir -p "$OUT_DIR"

# Copy Python source files only (no secrets, data, or caches)
cp "$SRC_DIR"/*.py "$STAGE_DIR/"

python3 -m zipapp "$STAGE_DIR" -o "$OUT_DIR/gdrpm-worker.pyz" -p "/usr/bin/env python3"
chmod +x "$OUT_DIR/gdrpm-worker.pyz"

echo "Built: $OUT_DIR/gdrpm-worker.pyz ($(du -h "$OUT_DIR/gdrpm-worker.pyz" | cut -f1))"
