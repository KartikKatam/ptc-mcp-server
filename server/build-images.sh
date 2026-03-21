#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

ROLES=(explorer coder auditor tester researcher strategist general)

echo "=== PTC Image Builder ==="
echo "Building base image + ${#ROLES[@]} role images"
echo ""

# Step 1: Build base image
echo "[1/$((${#ROLES[@]} + 1))] Building base image (ptc-sandbox:latest)..."
docker build -t ptc-sandbox:latest -f Dockerfile .
echo "  Base image built."
echo ""

# Step 2: Build each role image
STEP=2
for role in "${ROLES[@]}"; do
    echo "[$STEP/$((${#ROLES[@]} + 1))] Building role image (ptc-${role}:latest)..."
    docker build -t "ptc-${role}:latest" -f "Dockerfile.${role}" .
    echo "  ptc-${role}:latest built."
    echo ""
    STEP=$((STEP + 1))
done

echo "=== All images built successfully ==="
docker images --filter reference='ptc-*' --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}'
