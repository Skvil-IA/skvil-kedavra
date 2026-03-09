#!/usr/bin/env bash
# Quick lint check — runs ruff check + format verification
set -e

cd "$(dirname "$0")"

echo "=== ruff check ==="
ruff check .

echo "=== ruff format --check ==="
ruff format --check .

echo "✓ All clean"
