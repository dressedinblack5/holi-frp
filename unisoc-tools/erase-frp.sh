#!/bin/bash
# erase-frp.sh — ERASES the persist partition (FRP flag) on ZTE Blade A34.
#
# *** DESTRUCTIVE — last resort only. Zero-brick policy: ***
#  1. NEVER run until backup-frp.sh succeeded (persist.bin + partitions.xml exist).
#  2. Requires explicit double confirmation: "erase" then "yes".
#  3. Runs read_part right before erasing to re-verify partition still present.
#  4. On failure: REMAINS in download mode (no reset) so you can recover.
#
# Usage:  ./erase-frp.sh
set -euo pipefail

TOOLS="$(cd "$(dirname "$0")" && pwd)"
SPD="$TOOLS/bin/spd_dump"
FDL_DIR="$TOOLS/fdl"
OUT="${ZTE_BACKUP_DIR:-$(pwd)/backup-zte}"
FDL1="$FDL_DIR/fdl1-dl.bin"
FDL2="$FDL_DIR/fdl2-dl.bin"

echo "=== ERASE-FRP: persist partition (FRP flag) erase — ZTE Blade A34 ==="
echo "Zero-brick guards: backup must exist + explicit double confirmation +"
echo "read-only re-check immediately BEFORE any write. Device stays in download"
echo "mode if anything fails (no reset), so it can be recovered."

[ -f "$OUT/persist.bin" ] && [ -f "$OUT/partitions.xml" ] || {
  echo "REFUSED: $OUT/persist.bin or partitions.xml missing. Run ./backup-frp.sh first."
  exit 1
}
[ "${1:-}" = "yes" ] || {
  echo "REFUSED: pass 'yes' as argument (after having a confirmed backup)."
  exit 1
}
read -r -p "TYPE 'ERASE' to confirm: " C
[ "$C" = "ERASE" ] || { echo "ABORT"; exit 1; }

echo
echo "=== STEP 1 (read-only): re-verify persist partition still present ==="
"$SPD" --wait 300 \
  fdl "$FDL1" 0x5000 \
  fdl "$FDL2" 0x9efffe00 \
  exec \
  check_part persist \
  || { echo "ABORT: persist partition not found — nothing was written, device untouched."; exit 1; }

echo
echo "=== STEP 2 (WRITE): erase persist — DO NOT UNPLUG ==="
"$SPD" --wait 300 \
  fdl "$FDL1" 0x5000 \
  fdl "$FDL2" 0x9efffe00 \
  exec \
  e persist \
  || { echo "FAILED (device presumed still in download mode — re-run backup-frp.sh to re-check)."; exit 1; }

echo
echo "=== STEP 3: reset to boot with erased FRP ==="
"$SPD" --wait 30 \
  fdl "$FDL1" 0x5000 \
  fdl "$FDL2" 0x9efffe00 \
  exec \
  reset \
  || echo "WARNING: reset did not confirm. Device may still be in download mode — that is SAFE."
echo "=== persist erased. FRP should be clear on next boot. ==="
echo "Restore if ever needed (DO NOT restore over FRP-gated flow):"
echo "  $SPD ... exec w persist $OUT/persist.bin reset"