#!/bin/bash
# ───────────────────────────────────────────────────────
# build-release.sh — Собрать релизный архив OpenCrow Station
#
# tap_version: 0.1
# title: OpenCrow station release builder
# source_type: collaborative
# authors:
#   - {type: human, name: Alex, roles: [ideation]}
#   - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
# updated: 2027-01-01
# ───────────────────────────────────────────────────────
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERSION="${1:-0.1.0}"
NAME="opencrow-station-v${VERSION}"
OUTDIR="/tmp/${NAME}"
YAMNET_URL="https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite"

echo "═══════════════════════════════════════════════"
echo " 🐓 OpenCrow Station — Release Builder"
echo " Version: ${VERSION}"
echo "═══════════════════════════════════════════════"

# Clean
rm -rf "${OUTDIR}"
mkdir -p "${OUTDIR}"

# ── 1. Source files ───────────────────────────────────
echo ""
echo "▸ Copying source files…"
for f in crowdd.py config.example.yaml requirements.txt setup.sh opencrow-station.service README.md SETUP_LICHEERV_NANO.md BUILD.md; do
    if [ -f "${SCRIPT_DIR}/${f}" ]; then
        cp "${SCRIPT_DIR}/${f}" "${OUTDIR}/"
        echo "  ✓ ${f}"
    else
        echo "  ⚠ ${f} not found, skipping"
    fi
done

# upload.sh — может лежать в station/ или рядом
if [ -f "${SCRIPT_DIR}/upload.sh" ]; then
    cp "${SCRIPT_DIR}/upload.sh" "${OUTDIR}/"
    echo "  ✓ upload.sh"
fi

# ── 2. YAMNet model ──────────────────────────────────
echo ""
echo "▸ YAMNet model…"
if [ -f "${SCRIPT_DIR}/yamnet.tflite" ]; then
    echo "  Using cached model"
    cp "${SCRIPT_DIR}/yamnet.tflite" "${OUTDIR}/"
else
    echo "  Downloading from Google TFHub…"
    curl -sL "${YAMNET_URL}" -o "${OUTDIR}/yamnet.tflite"
    # Cache for next build
    cp "${OUTDIR}/yamnet.tflite" "${SCRIPT_DIR}/yamnet.tflite"
fi
MODEL_SIZE=$(du -h "${OUTDIR}/yamnet.tflite" | cut -f1)
echo "  ✓ yamnet.tflite (${MODEL_SIZE})"

# ── 3. Wheels (optional) ─────────────────────────────
echo ""
echo "▸ Python wheels…"
mkdir -p "${OUTDIR}/wheels/aarch64"

# Try downloading aarch64 wheels
if command -v pip3 >/dev/null 2>&1; then
    echo "  Downloading aarch64 wheels (numpy, PyYAML)…"
    pip3 download --only-binary=:all: \
        --platform manylinux2014_aarch64 \
        --python-version 311 \
        --implementation cp \
        --abi cp311 \
        -d "${OUTDIR}/wheels/aarch64" \
        numpy PyYAML 2>/dev/null && echo "  ✓ Core wheels downloaded" || echo "  ⚠ Could not download aarch64 wheels"

    echo "  Downloading tflite-runtime…"
    pip3 download --only-binary=:all: \
        --platform manylinux2014_aarch64 \
        --python-version 311 \
        --implementation cp \
        --abi cp311 \
        -d "${OUTDIR}/wheels/aarch64" \
        tflite-runtime 2>/dev/null && echo "  ✓ tflite-runtime wheel" || echo "  ⚠ tflite-runtime wheel not available (install on device)"
else
    echo "  ⚠ pip3 not found, skipping wheel download"
fi

# Remove empty wheel dirs
find "${OUTDIR}/wheels" -type d -empty -delete 2>/dev/null || true

# ── 4. Archive ────────────────────────────────────────
echo ""
echo "▸ Creating archive…"
cd /tmp
tar czf "${NAME}.tar.gz" "${NAME}/"
ARCHIVE_SIZE=$(du -h "/tmp/${NAME}.tar.gz" | cut -f1)
ARCHIVE_SHA=$(sha256sum "/tmp/${NAME}.tar.gz" | cut -d' ' -f1)

echo ""
echo "═══════════════════════════════════════════════"
echo " ✅ Release archive ready!"
echo ""
echo " File: /tmp/${NAME}.tar.gz"
echo " Size: ${ARCHIVE_SIZE}"
echo " SHA256: ${ARCHIVE_SHA}"
echo ""
echo " Contents:"
find "${OUTDIR}" -type f | sed "s|${OUTDIR}/|  |" | sort
echo ""
echo " Upload to GitHub:"
echo "   gh release create v${VERSION} /tmp/${NAME}.tar.gz \\"
echo "     --title 'OpenCrow Station v${VERSION}' \\"
echo "     --repo liza-emergence/opencrow \
     --notes 'First release — YAMNet model included'"
echo "═══════════════════════════════════════════════"
