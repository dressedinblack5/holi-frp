# Motorola XT2347-1 (moto g84 5G / bangkk) — FRP Clear via Official Bootloader Unlock

**Device** : XT2347-1 · serial ZY32HTHCBZ · CID 0x0032
**Build**   : V1TCS35H.88-20-1-6-3 · ro.carrier retar · kernel May 22 2026
**Bootloader**: MBM-3.0-uefi-f51affc154fa-260522 (ABL is UEFI-based, `secure: yes`)
**State**  : ✅ **COMPLETED** — bootloader UNLOCKED, FRP cleared & verified. Original capture:
            `securestate oem_locked`, `token: inactive`, `iswarrantyvoid: no`.
**Goal**   : Case B — clear FRP without the prior Google account (device stuck at FRP / Google verification).

---

## Why the official unlock solves this (Case B)
- FRP only clears one of two ways: a factory reset that re-logs the SAME Google account, OR a bootloader
  unlock whose full userdata wipe clears the device-side FRP keystore so a NEW/different account can be set up.
- You don't have the prior account → the unlock wipe is the path.
- IMPORTANT: unlocking the bootloader does NOT depend on the OS being FRP-free. `fastboot oem unlock` runs
  in the bootloader. It works even if the OS won't boot past Google verification.
- The 7-day wait is a device **online check-in timer** (server-side). Wi-Fi is enough. It does NOT need the
  prior Google account on the device. **Motorola Privacy must be enabled** in Settings for the check-in to count.

---

## STEP 1 — Unlock key email  ✅ DONE
- Request already submitted on the Motorola portal. ✔
- Watch the Motorola-account email (check Spam) for the **20-character alphanumeric UNIQUE_KEY**.
- Keep the phone ONLINE (Wi-Fi ok, no SIM needed) for the full ~7 days so the timer completes.
- Keep logging into the Dev settings: Settings > Motorola Privacy ON ensures the weekly check-in.
- ✅ Marked complete: the unlock ran successfully with the emailed key (see APPENDIX for the
  full verified reflash workflow that followed).

---

## STEP 2 — Boot to fastboot and run the unlock  (✅ DONE 2026-08-07)
```
fastboot devices                        # expect ZY32HTHCBZ fastboot
fastboot oem unlock <UNIQUE_KEY>        # key is case-sensitive; confsw on-device warning
```
- Expect: `(bootloader) Bootloader is unlocked!` → `OKAY [~6s]`.
- This wipes all userdata → **FRP keystore cleared** → device boots to fresh setup.

---

## STEP 3 — Set up with a new/different Google account  (FRP gone)
- Device wipes to first-boot setup; enter any Google account (or create one) → FRP is now cleared.
- From here you can: set up normally, or flash a custom recovery / GSI if that's ever wanted.

---

## STEP 4 — Known after-effects / caveats
- bangkk is reported by e/OS as **"bootloader not lockable"** → you CANNOT re-lock afterward
  (`fastboot oem lock`). The device stays unlocked (warranty-void cosmetic).
- `is_warranty_void` will flip to `yes`; play-integrited device will report a PoE/Play Integrity bootstrap
  downgraded only when a custom build is flashed (stock staytated Android 15 is fine).

---

## Backup: full unlock-data string (already used on the portal)
Stored in this file before the `---` markers of this comment:
- serial/device fragments as submitted successfully (Device ID ACCEPTED, key email issued).

## Files of interest (already analyzed elsewhere in this project)
- `bootloader.img` (22MB) → 13 ELFs at /tmp/bangkk_ota/elf_*.bin
- `elf_9.bin` = Keymaster TA; `elf_6.bin` = XBL/TZ firmware; no OEM command table (MBM-3.0-uefi stores elsewhere).
- select-display-panel absent (CVE-2026-24091/92 not applicable).

---

# APPENDIX — Full FRP-clear reflash workflow (VERIFIED 2026-08-07, serial ZY32HTHCBZ)

> Supersedes the "setup with a new account only" Step 3 when you also want a clean OS +
> root + Google apps afterward. All steps below ran successfully on this exact device.

## Path overview
1. Official bootloader unlock (Steps 1–2 above) → fresh userdata wipe.
2. Flash clean **LineageOS 23.2** (no GApps) via **recovery `adb sideload`** — removes the
   GApps-driven Google-verification/FRP screen at boot.
3. Reboot to LineageOS setup, enable USB debugging.
4. Root with **Magisk v30.7** (patch `boot.img`, flash to active slot).
5. As `su`, at the **block level** wipe the `frp` partition (`/dev/block/sde5`) → clears the
   persistent Google FRP flag.
6. Reinstall **MindTheGapps 16.0.0** via recovery `adb sideload` → Google apps now safe to
   install because the FRP flag is wiped at partition level (won't re-lock to a prior account).

## Why fastboot `update` did NOT work / the zips are OTA packages
- The zip is a **payload.bin OTA** (dynamic partitions), NOT a fastboot image set.
- `fastboot update <zip>` fails: zip has no `android-info.txt` and no standalone `.img` files
  (adding `android-info.txt` lets the board/product checks pass but fastboot still errors
  `archive does not contain 'boot.img'`). **Do not go down the fastbootd route.**
- The payload.bin is flashable only from **recovery via `adb sideload`**. payload-dumper-go /
  `go` / pip extraction was not available on this box — sideload is the reliable path.

## Exact commands (all verified)

### A. Flash clean LineageOS (no GApps)
```
adb reboot recovery
# on device: Apply update from ADB → wait for "Now send the package..."
adb devices                        # expect: ZY32HTHCBZ  sideload
adb sideload lineage-23.2-20260731-nightly-bangkk-signed.zip
# on device: wait for full apply; then Factory reset; then Reboot system now
```

### B. Root with Magisk
```
adb install Magisk-v30.7.apk
adb push lineage/boot.img /sdcard/boot.img
# in Magisk app: Install → Select and Patch a File → boot.img → note output path
adb pull /sdcard/Download/magisk_patched-*.img  /tmp/magisk_patched.img
adb reboot bootloader
fastboot devices                  # expect ZY32HTHCBZ fastboot
fastboot flash boot /tmp/magisk_patched.img     # Sending/Writing boot_a OKAY
fastboot reboot
adb shell 'su -c id'              # expect: uid=0(root) context=u:r:magisk:s0  ← root OK
```

### C. Clear the FRP partition (block-level, needs root)
```
adb shell 'su -c "
  dd if=/dev/block/by-name/frp of=/sdcard/frp_backup.img bs=512 count=128   # backup (512K)
  dd if=/dev/zero          of=/dev/block/by-name/frp bs=4096 count=128      # wipe flag
  sync
  dd if=/dev/block/by-name/frp bs=1 count=8 | od -c   # verify: all \\0
"'
```
- `frp -> /dev/block/sde5`. Backup lands at `/sdcard/frp_backup.img`.
- NOTE: `fastboot erase frp` is BLOCKED by the bootloader (`Permission denied`) even unlocked —
  userspace `dd` over root is the working method.

### D. Reinstall Google apps (safe now)
```
adb reboot recovery; on device: Apply update from ADB
adb sideload MindTheGapps-16.0.0-arm64-20260409_073023.zip   # expect total xfer 1.00x
adb reboot
# completion → boot progressed to GApps setup wizard; Magisk root survived the reinstall
#  (su works: uid=0 root context=u:r:magisk:s0)
```

## Post-reinstall FRP note (read carefully)
- Once you sign into any Google account during GApps setup, the `frp` partition is
  re-initialized (non-zero bytes). This is NORMAL — FRP re-armed to the NEW account.
- FRP is now set to the account you choose, so a future factory reset requires THAT account —
  that is correct, intended behaviour.
- Use `Magisk` root (Step C) any time you need to clear it again, or to remove an account
  "burn" from a resale device.
- If you need a truly un-lockable device (no Google condition at all): stay on clean Lineage
  without GApps (skip Step D) and use Aurora Store / microG instead.