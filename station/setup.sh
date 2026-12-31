#!/bin/bash
# ───────────────────────────────────────────────────────
# OpenCrow Station — first-run setup for LicheeRV Nano
# Run as root or with sudo.
#
# tap_version: 0.1
# title: OpenCrow station setup script
# source_type: collaborative
# authors:
#   - {type: human, name: Alex, roles: [ideation]}
#   - {type: ai, name: Liza, model: claude-opus-4-6, provider: anthropic, roles: [drafting]}
# updated: 2026-12-31
# ───────────────────────────────────────────────────────
set -euo pipefail

INSTALL_DIR="/opt/opencrow-station"
SERVICE_NAME="opencrow-station"
YAMNET_URL="https://storage.googleapis.com/tfhub-lite-models/google/lite-model/yamnet/classification/tflite/1.tflite"
YAMNET_FILE="yamnet.tflite"

echo "═══════════════════════════════════════════════"
echo " 🐓 OpenCrow Station — Setup"
echo "═══════════════════════════════════════════════"
echo ""

# ── 1. System packages ────────────────────────────────
echo "▸ Installing system packages…"
apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv alsa-utils \
    > /dev/null 2>&1 || true

# Check mic
echo ""
echo "▸ Checking audio devices…"
arecord -l 2>/dev/null || echo "  ⚠ No capture devices found — plug in USB mic"
echo ""

# ── 2. Install directory ──────────────────────────────
echo "▸ Setting up ${INSTALL_DIR}…"
mkdir -p "${INSTALL_DIR}"
cp crowdd.py "${INSTALL_DIR}/"
cp config.example.yaml "${INSTALL_DIR}/"

# Create config from example if not present
if [ ! -f "${INSTALL_DIR}/config.yaml" ]; then
    cp config.example.yaml "${INSTALL_DIR}/config.yaml"
    echo "  Created config.yaml — EDIT THIS with your station_id and api_key"
fi

# ── 3. Python venv ────────────────────────────────────
echo "▸ Creating Python venv…"
python3 -m venv "${INSTALL_DIR}/venv"
source "${INSTALL_DIR}/venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet numpy PyYAML

# Try sounddevice (may fail on RISC-V — that's OK, falls back to arecord)
pip install --quiet sounddevice 2>/dev/null || echo "  ℹ sounddevice not available — using arecord fallback"

# Try tflite-runtime
pip install --quiet tflite-runtime 2>/dev/null || {
    echo "  ⚠ tflite-runtime not available for this platform"
    echo "  Station will run in RMS-only mode (no ML classification)"
    echo "  To add ML: build tflite-runtime from source for RISC-V"
}

deactivate

# ── 4. Download YAMNet model ─────────────────────────
if [ ! -f "${INSTALL_DIR}/${YAMNET_FILE}" ]; then
    echo "▸ Downloading YAMNet model…"
    curl -sL "${YAMNET_URL}" -o "${INSTALL_DIR}/${YAMNET_FILE}" || {
        echo "  ⚠ Could not download model — will need manual copy"
    }
fi

# ── 5. Directories ────────────────────────────────────
mkdir -p "${INSTALL_DIR}/spool"

# ── 6. Systemd service ───────────────────────────────
echo "▸ Installing systemd service…"
cat > /etc/systemd/system/${SERVICE_NAME}.service << 'EOF'
[Unit]
Description=OpenCrow Station Daemon
After=network-online.target sound.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/opencrow-station
ExecStart=/opt/opencrow-station/venv/bin/python3 /opt/opencrow-station/crowdd.py -c /opt/opencrow-station/config.yaml
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal
# Audio access
SupplementaryGroups=audio

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable ${SERVICE_NAME}

echo ""
echo "═══════════════════════════════════════════════"
echo " ✅ Setup complete!"
echo ""
echo " Next steps:"
echo ""
echo "  1. Edit config:"
echo "     nano ${INSTALL_DIR}/config.yaml"
echo "     → Set station_id and api_key"
echo "     → Set audio_device (run: arecord -l)"
echo ""
echo "  2. Test microphone:"
echo "     cd ${INSTALL_DIR}"
echo "     venv/bin/python3 crowdd.py --test-mic"
echo ""
echo "  3. Test API connection:"
echo "     venv/bin/python3 crowdd.py --test-api"
echo ""
echo "  4. Start the daemon:"
echo "     systemctl start ${SERVICE_NAME}"
echo "     journalctl -u ${SERVICE_NAME} -f"
echo ""
echo "═══════════════════════════════════════════════"
