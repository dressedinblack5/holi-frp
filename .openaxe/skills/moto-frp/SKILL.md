---
name: moto-frp
description: Use when Motorola FRP (Factory Reset Protection) bypass is needed on the `bangkk`/XT2347-1 device (the project's verified reference device) — clean LineageOS flash, Magisk root, `frp` partition wipe, or GApps reinstall. Triggers: FRP, google frp, factory reset, unlock bootloader, fastboot, adb sideload, payload.bin, MindTheGapps, Magisk.
---

# Motorola FRP Bypass (bangkk / XT2347-1) — verified workflow

Full source of truth: `moto-unlock-FRP-RUNBOOK.md` (read it first; it grows as the flow evolves).

## Key facts
- Device: `bangkk`/XT2347-1 (Moto G84 5G). Serial `ZY32HTHCBZ`. Product `bangkk`.
- Bootloader is ALREADY unlocked (per the runbook Case B unlock). Re-lock capability unverified.
- Project dir: `holi-frp`. Artifacts live in:
  - ROM: `lineage/lineage-23.2-20260731-nightly-bangkk-signed.zip`
  - GApps (safe): `lineage/MindTheGapps-16.0.0-arm64-20260409_073023.zip`
  - Magisk: `lineage/Magisk-v30.7.apk`; stock/boot: `lineage/boot.img`, `lineage/vendor_boot.img`

## CRITICAL — do not repeat these dead-ends
- The Lineage zip is a `payload.bin` **OTA package**, NOT a fastboot image set.
- `fastboot update <zip>` FAILS (no `android-info.txt`, no standalone `.img`). Adding
  `android-info.txt` passes board checks but still errors `archive does not contain 'boot.img'`.
- `fastboot erase frp` is BLOCKED by the bootloader (`Permission denied`) even unlocked.
- payload-dumper-go / `go` / pip extraction not reliably available → use **recovery `adb sideload`**.

## Verified workflow

### A. Flash clean LineageOS (no GApps) — removes GApps FRP screen
```
adb reboot recovery
# device: Apply update from ADB → wait "Now send the package..."
adb devices                 # expect: ZY32HTHCBZ  sideload
adb sideload lineage/lineage-23.2-20260731-nightly-bangkk-signed.zip
# device: wait full apply → confirm on-screen SUCCESS before factory reset
#   → Factory reset → Reboot system now
```

### B. Root with Magisk
```
adb root   # if "ADB Root access is disabled" → enable: Settings > Developer options > Root access > ADB
adb install lineage/Magisk-v30.7.apk
adb push lineage/boot.img /sdcard/boot.img
# In Magisk app: Install > Select and Patch a File > boot.img → note output
adb pull /sdcard/Download/magisk_patched-*.img /tmp/magisk_patched.img
adb reboot bootloader
fastboot flash boot /tmp/magisk_patched.img      # Sending/Writing boot_a OKAY
fastboot reboot
adb shell 'su -c id'      # expect uid=0(root) context=u:r:magisk:s0
```
- NOTE — verified boot: bangkk booted fine with the patched boot (no vbmeta flag
  needed on this device); on OTHER devices enforcing AVB, `fastboot flash vbmeta
  --disable-verity --disable-verification vbmeta.img` may be required first.

### C. Wipe the FRP partition (block-level, needs root)
```
adb shell 'su -c "
  dd if=/dev/block/by-name/frp of=/sdcard/frp_backup.img bs=512 count=128   # backup
  dd if=/dev/zero          of=/dev/block/by-name/frp bs=4096 count=128      # clear flag
  sync
  dd if=/dev/block/by-name/frp bs=1 count=8 | od -c       # verify all \0
"'
```
- `frp -> /dev/block/sde5`. `fastboot erase frp` is denied — userspace `dd` over root works.

### D. Reinstall GApps — safe now, won't re-lock to a prior account
```
adb reboot recovery; device: Apply update from ADB
adb sideload lineage/MindTheGapps-16.0.0-arm64-20260409_073023.zip   # expect total xfer 1.00x
adb reboot
```
- NOTE: signing into a Google account re-arms FRP to THAT account (normal). Root survives.
- To fully avoid Google condition: stay GApps-free → Aurora Store / microG.

## Always
- Prefer the runbook (`moto-unlock-FRP-RUNBOOK.md`) for the authoritative, current steps.
- Flash/erase commands are destructive — confirm device serial before acting.