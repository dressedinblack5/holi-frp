#!/bin/bash
# Install UNISOC udev rules (needs sudo — ONE TIME). Run from anywhere:
#   holi-frp/unisoc-tools/install-udev.sh
# After this, spd_dump can open 1782:4d00 without root.
set -euo pipefail
TOOLS="$(cd "$(dirname "$0")" && pwd)"
RULE_SRC="$TOOLS/50-unisoc.rules"
RULE_DST="/etc/udev/rules.d/50-unisoc.rules"

sudo install -m 0644 "$RULE_SRC" "$RULE_DST"
sudo udevadm control --reload-rules
sudo udevadm trigger
echo "OK: installed $RULE_DST and reloaded rules."