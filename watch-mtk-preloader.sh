#!/usr/bin/env bash
# watch-mtk-preloader.sh — read-only USB watch for MediaTek BROM/preloader enumeration.
#
# MediaTek devices enumerate on USB as vendor 0e8d:
#   0e8d:0003       BROM (BootROM) — "MTK USB Port"; the exploitable low-level mode
#   0e8d:2000       Preloader (MT65xx) — self-drops in ~2s without a DA handshake
#   0e8d:2001/2008  Preloader variants
#
# Polls sysfs (the same source `lsusb` reads) at 50 ms because a preloader only
# stays enumerated for 1-2 s. READS descriptors only — no writes, no handshake,
# no flashing.
#
# Usage: ./watch-mtk-preloader.sh [logfile]
#   WATCH_SECS=900   how long to watch          (default 900)
#   MATCH_VID=0e8d   vendor to match            (override only for self-test)
set -u

OUT="${1:-/tmp/mtk-preloader-watch.log}"
VID="${MATCH_VID:-0e8d}"
SECS="${WATCH_SECS:-900}"
DEADLINE=$(( $(date +%s) + SECS ))
mkdir -p "$(dirname "$OUT")"

capture() {
  local d="$1" devpath="$2" pid="$3"
  local ts busnum devnum f v t
  ts=$(date -Is)
  busnum=$(cat "$d/busnum" 2>/dev/null)
  devnum=$(cat "$d/devnum" 2>/dev/null)
  {
    echo "==================================================================="
    echo "[$ts] device found: ${VID}:${pid}  bus=${busnum} dev=${devnum}  sysfs=${devpath}"
    if [ "$VID" = "0e8d" ]; then
      case "$pid" in
        0003)      echo "  >>> MODE: BROM (BootROM) — MTK USB Port";;
        2000)      echo "  >>> MODE: PRELOADER (MT65xx) — drops in ~2s without handshake";;
        2001|2008) echo "  >>> MODE: PRELOADER (variant)";;
        *)         echo "  >>> MODE: unrecognised MTK PID";;
      esac
    else
      echo "  >>> MODE: not an MTK vendor (${VID}) — PID map N/A"
    fi
    echo "  --- lsusb (list) ---"
    lsusb | grep -i "${VID}:${pid}" | sed 's/^/    /'
    for f in manufacturer product serial bcdDevice bDeviceClass bDeviceSubClass \
             bDeviceProtocol bNumConfigurations bMaxPacketSize0 speed version \
             idVendor idProduct; do
      [ -r "$d/$f" ] && printf '  %-20s %s\n' "$f" "$(cat "$d/$f" 2>/dev/null)"
    done
    echo "  --- lsusb -v (descriptors, read-only) ---"
    lsusb -v -d "${VID}:${pid}" 2>&1 | sed 's/^/    /'
    echo "  --- udevadm info ---"
    udevadm info -q all -p "$(readlink -f "$d")" 2>&1 | sed 's/^/    /'
    echo "  --- driver bindings / interfaces ---"
    ls -l "$d" | sed 's/^/    /'
    for t in "$d"/*:*; do [ -e "$t" ] && printf '    iface: %s\n' "$(basename "$t")"; done
    echo
  } | tee -a "$OUT"
}

printf '[%s] watching for MediaTek USB (vid=%s) for %ss -> %s\n' \
  "$(date -Is)" "$VID" "$SECS" "$OUT" | tee -a "$OUT"

seen=""
found=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  for d in /sys/bus/usb/devices/*/; do
    [ -r "${d}idVendor" ] || continue
    [ "$(cat "${d}idVendor" 2>/dev/null)" = "$VID" ] || continue
    pid=$(cat "${d}idProduct" 2>/dev/null)
    devpath=$(basename "$d")
    devnum=$(cat "${d}devnum" 2>/dev/null)
    key="${devpath}:${pid}:${devnum}"
    [ "$key" = "$seen" ] && continue
    seen="$key"
    found=1
    capture "$d" "$devpath" "$pid"
  done
  sleep 0.05
done

printf '[%s] watch ended. matched=%s\n' "$(date -Is)" "$found" | tee -a "$OUT"
exit 0
