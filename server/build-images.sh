#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== PTC Image Builder ==="
echo "Building unified image (ptc-sandbox:latest)"
echo ""

# Build from repo root so COPY ptc_tools/ works
docker build -t ptc-sandbox:latest -f "$SCRIPT_DIR/Dockerfile" "$REPO_ROOT"

echo ""
echo "=== Image built successfully ==="
docker images --filter reference='ptc-sandbox' --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}'
