#!/bin/bash
# backup-frp.sh — READ-ONLY FRP backup probe for ZTE Blade A34 (UNISOC SC9863A)
# Single session: handshake -> partition table capture -> persist backup -> reset.
# Writes NOTHING to the device. persist = FRP flag partition on SC9863A (~1 MB).
#
# Usage:  ./backup-frp.sh            (waits up to 300s for download mode; device auto-cycles)
#         ./backup-frp.sh 600        (override wait)
set -euo pipefail

TOOLS="$(cd "$(dirname "$0")" && pwd)"
SPD="$TOOLS/bin/spd_dump"
FDL_DIR="$TOOLS/fdl"
OUT="${ZTE_BACKUP_DIR:-$(pwd)/backup-zte}"
WAIT="${1:-300}"

# spd_dump resolves custom_exec_no_verify_<addr>.bin from ITS CWD (fopen, spd_dump.c:774);
# exec_addr 0x4ee8 must precede fdl loads or ZTE brom rejects unsigned fdl1 (CHECK_BAUD fail).
cd "$TOOLS"
EXEC_PAYLOAD="$TOOLS/fdl/custom_exec_no_verify_4ee8.bin"
[ -f "$EXEC_PAYLOAD" ] || { echo "FATAL: exec payload missing at $EXEC_PAYLOAD"; exit 2; }
# spd_dump fopen()'s the basename in its CWD — mirror it at $TOOLS root.
[ -f "$TOOLS/custom_exec_no_verify_4ee8.bin" ] || ln -s "$EXEC_PAYLOAD" "$TOOLS/custom_exec_no_verify_4ee8.bin"

mkdir -p "$OUT"
FDL1="$FDL_DIR/fdl1-dl.bin"
FDL2="$FDL_DIR/fdl2-dl.bin"

[ -x "$SPD" ] || { echo "FATAL: spd_dump not found at $SPD"; exit 2; }
[ -f "$FDL1" ] && [ -f "$FDL2" ] || { echo "FATAL: FDL files missing in $FDL_DIR"; exit 2; }

echo "=== Waiting up to ${WAIT}s for download mode 1782:4d00 (Sprd Gadget Serial) ==="
echo "=== ONE session: partition_list + persist backup + reset. READ-ONLY. ==="

# Mirror of the official bat: exec_addr 0x4ee8 fdl fdl1-dl.bin 0x5000 fdl fdl2-dl.bin 0x9efffe00 exec ...
# If persist name not in table, the error prints the table; corrected follow-up
# re-uses the same session's handshake (device stays in download mode on failure).
"$SPD" --wait "$WAIT" \
  exec_addr 0x4ee8 \
  fdl "$FDL1" 0x5000 \
  fdl "$FDL2" 0x9efffe00 \
  exec \
  partition_list "$OUT/partitions.xml" \
  print \
  read_part persist 0 0xffffffff "$OUT/persist.bin" \
  reset

echo
echo "=== Artifacts in $OUT ==="
ls -la "$OUT"
echo
echo "Reference persist size on identical-build SC9866A: 1,048,576 B (1 MB)."
echo "If persist.bin is ~1 MB: SUCCESS. If absent: partition is named differently in"
echo "partitions.xml (check for e.g. 'frp', 'persist' variants, or hidden dynamic list)."