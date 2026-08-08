# ZTE Blade A34 (P963F94) — Bootloader Unlock & USB-Debug Research Runbook

**Created:** 2026-08-08 · **Status:** RESEARCH COMPLETE — NO FLASHING PERFORMED
**Depends on:** `records/DEVICE-ZTE-P963F94.md` (live device profile, serial REDACTED_SERIAL)
**Repo:** holi-frp (Motorola-focused; this is the first UNISOC/ZTE case)

---

## 1. Device identity (research-confirmed)

| Field | Value |
|---|---|
| Marketing name | **ZTE Blade A34** |
| Product | `P963F94` (P963 family = Blade A-series; sibling A51 = P963F60) |
| SoC | **UNISOC SC9863A** (`s9863a1h10_go_32b`), 8×Cortex-A55, GPU PowerVR GE8322 |
| RAM/storage | 2 GB / 64 GB eMMC (matches userdata ~57.5 GB) |
| Android | 13 Go edition, **32-bit userspace** (matches cpu-abi armeabi-v7a) |
| Factory OS | TP1A.220624.014, SPL 2024-11-05 (device) / 2024-03-05..2024-09-05 (public firmwares) |
| Boot chain | A/B (vAB), dynamic super, **init_boot** (GKI 2.0 Android 13), UNISOC chain BOOTROM → SPL/FDL1 → TOS(trustos) → UBOOT/FDL2 → kernel |
| Lock state | LOCKED (`unlocked: no`, `secure: yes`); bootloader fastboot is a stub (no OEM cmds, no getvars) |

Sources: Needrom DFTPRO dump (fingerprint `ZTE/P963F94/P963F94:13/TP1A.220624.014/...`, platform S9863A1H10_GO_32B, active slot _a, 69 partitions); DeviceInfoHW (kernel 5.4.233-android12); HardReset.info (SP9863A ... TP1A.220624.014 EEA); GSMArena Blade A34.

---

## 2. Bootloader unlock — verdict matrix

### No official path (state plainly)
- ZTE's only official unlock program was the **2016 US Axon 7/Pro** Developer Lounge — dead long ago. No portal for UNISOC/ZTE.
- Community wall-of-shame rates ZTE "terrible" / "avoid at all costs (Unisoc)": *"Unisoc devices will never be unlockable — Unisoc does not allow unlocking."*

### Method by method

| Method | Verdict | Why |
|---|---|---|
| `fastboot oem unlock*` / `flashing unlock` | ❌ Dead | Stub bootloader returns `unknown cmd.`; fastbootd does no OEM cmds (only logical partitions) |
| Identifier-token (`get_identifier_token` + leaked UNISOC rsa4096_vbmeta.pem) | ❌ Fails on ZTE | ZTE uses a custom key → `Unlock bootloader fail` (an A34 owner already hit this, XDA 4691529). Stub can't even serve the token command |
| **CVE-2022-38694 BootROM exploit (TomKing062)** | ✅ **THE ONLY realistic path** | BootROM-level one-time signature bypass; works in **download mode (U2S DIAG, PID 1782:4d00)** — the exact state our device cycles through. A34 not on official SupportList, but the **A52 package is marked "can use as 9863a_32 vab ZTE universal"** (same 32-bit vAB platform). NOTE: lowest-level `spl/unlock` addresses not verified for A34; **zero documented A34 successes** as of Aug 2026 (sibling A71 request #266 still open) — treat as experimental, brick risk real |
| Engineering-firmware root (PV-prefix) | ❌ None exists for A34; u-boot vuln patched on Android 12+ (ours is 13) | — |
| Paid tools (UnlockTool etc.) | ❌ Do NOT use | Only A34 report = "completed" then bricked at logo (XDA 4691529) |
| ZTE Emode dial codes | ❌ | only `android.uid.system` on old Z83X/Android 7; not a bootloader path |

### The exploit procedure (reference, addresses vary per SoC — DO NOT paste blindly)
1. Boot into **download mode** (U2S DIAG / "Sprd Gadget Serial", PID 1782:4d00). Our device auto-cycles into this every ~20 s — already happening.
2. `spd_dump` (spreadtrum_flash) FDL1/FDL2 loading → backup `splloader` + `uboot` → erase splloader (device dead to boot until restored).
3. `gen_spl-unlock splloader.bin` (Android 11+ variant) → flash patched uboot **fdl2-cboot** (patches around ZTE's `set_lock_status()` block) → send spl-unlock payload.
4. Restore stock splloader + uboot → `fastboot reboot` → device boots UNLOCKED (or returns `unknown cmd` if key differs).
5. Unlock **wipes userdata**. Relock = `fastboot flashing lock` (may be blocked by same ZTE modification).
6. Post-unlock root path: **A51/A52 use a PUBLIC signing key** (`rsa4096_boot.pem` in TomKing062/vendor_sprd_proprietories) → sign Magisk-patched boot/init_boot. **Unknown whether A34 uses the public key** — if private, unlocked ≠ flashable.

**Sources:** repo `TomKing062/CVE-2022-38694_unlock_bootloader` (SupportList wiki; release 1.72 with `sc9863a_ZTE_Blade_A52.zip` = "9863a_32 vab ZTE universal"); XDA `unlock-your-a51-a52-a5-2019-and-a7-2023-bootloader-with-cve-2022-38694`; Itel-S23 port (AureliusIvan/ubl-itel-s23); hovatek threads 32287/35845/45865.

---

## 3. Enabling ADB / USB debugging — routes (incl. locked-state feasibility)

**AOSP fastbootd (reference impl) rejects flashing while locked**: `FlashHandler` returns `FAILED (Flashing is not allowed on locked devices)` when `GetDeviceLockStatus()` (ro.boot.verifiedbootstate != orange) is locked — i.e. `fastbootd flash` of userdata/boot is typically refused locked. UNISOC's actual implementation may differ — **must test on device** (`fastbootd flash userdata` probe).

| Route | Locked? | Feasibility |
|---|---|---|
| Restore stock → boot Android → Settings → enable USB debugging (UI toggle) | n/a | ✅ EASIEST. Needs firmware (see §4) + a bootable system |
| `fastboot boot` temporary boot | ❌ locked | Boot is verified; rejected. No. |
| `--disable-verity --disable-verification flash vbmeta` | ❌ locked | Rejected while locked; AND on UNISOC even unlocked + custom key it AVB-bootloops (documented T606 case) → dead |
| Flash pre-seeded `userdata` with `/data/misc/adb/adb_keys` + `persist.sys.usb.config=adb` | ⚠️ | Requires fastbootd to allow userdata flash while locked (test). BUT Android 13 FBE encrypts userdata → vold reformats the foreign image → keys lost. Documented "won't work for encryption/FBE" + "Spreadtrum-based firmwares may not allow". **Low value** |
| CVE-2022-38694 unlock → then get adb | 🔑 | ✅ After unlock: flash userdebug/GDI/prerooted GSI, or sign Magisk init_boot with rsa4096 key → adb root (ro.adb.secure=0 works when ro.boot.fastboot_state=orange) |
| Manual: no `adb` ANYWHERE in repo (no adb-tcpip/connect) — nothing transferable there | — | — |

**Key chain:** this device has **no adb/root path that bypasses the bootloader lock**. Even the adb_keys route needs a writable userdata = unlock or compromise. THEREFORE: **USB-debugging goal is chained to the unlock goal** unless the OS can be restored and booted (Settings toggle).

---

## 4. Stock firmware sources (restore/boot-image path) — all live as of 2026-08-08

| Source | Package | Channel | Status |
|---|---|---|---|
| **firmwarefile.com** `ZTE_Blade_A34_220624_SPD.zip` (2 GB) | PAC + SPD Flash Tool / ResearchDownload set | BROM download mode | ⚠️ **GDrive mirror VERIFIED 2026-08-08: file exists (206, 2186899943 B ≈ 2.09 GB, `ZTE_Blade_A34_220624_SPD.zip`, modified 2026-03-21) BUT `Download quota exceeded` on anonymous GET — session cookie+uuid + `&confirm=t` circumvents the virus gate but NOT the quota. Retry later / needs logged-in Drive. ID `1n3Yq_aiZzg006vqg7_CoSGT_kIiYe18D`**; alt mirror firmwaredrive.com `index.php?a=downloads&b=file&id=125094` → **login-gated (302 → `?a=login`)** |
| **LionRome** `13.2_LA_P963F94V1.0.0B10_DL.Pac` (1.81 GB) | exact-LA PAC, dead-boot repair | SPD/RD | ✅ live, **$10** (id=1681; folder id=1820) |
| **NeedROM** FLASH FIRMWARE (P963F94, SP9863a A13, SPL 2024-03-05, TEL) | flashable via RD | needrom.com | ✅ free, login |
| **NeedROM** `DUMP BY DFTPRO` (P963F94, MyOS13.3, 69-partition raw dump → boot.img/vbmeta extraction) | research dump | ✅ login |
| **FilesUnlockedAV** — probed 2026-08-08: search `a=downloads&b=search&q=a34|p963f94` returns ONLY `ZTE-BLADE-A55-OSv14-Z2450-LA-DUMP-BY-UNLOCKTOOL`; **no A34 dump present** — drop from table | — | ❌ n/a |
| HardReset.info EU build `SP9863A ... TP1A.220624.014 EEA` (matches our firmware version) | their downloader 403 to bots — browser-only | ⚠️ |
| **"XIDDA"** | **does not exist** as firmware repository (dead German electronics portal) — drop all lookups for it | — |

SPD tools: ResearchDownload (hovatek/forum/printthread.php?tid=15611 all versions, verifyables 200), `sfd_tool` (C-Hidery), PAC extract `pacextractor` (HemanthJabalpuri), `spd_dump` (TomKing062/spreadtrum_flash).

---

## 4. Local repo transfer map (holi-frp → ZTE)

- **Reusable-as-is (once root/unlock exists):** `selinux-permissive/` Magisk module (SoC-agnostic sepolicy.rule; caveat always-enforce kernels), `lineage/Magisk-v30.7.apk`, `holifrp/firmware.py` (checksum logic), `holifrp/gui.py` (cmd runner+denylist), `cli.py`, ledger schema `records/unlock_data.txt`, `Makefile module-zip`.
- **No use:** `portal.py`, wizard `_unlock_data`/`_key`/`_print_stock_procedure` (ZTE has no `oem get_unlock_data`), `firmware/`+`lineage/` images (wrong kernel, MC6375), UNLOCKABLE_CIDS.
- **Adaptable:** `holifrp/device.py` probe (FASTBOOTD detect OK, locked-read OK, but NO bootloop re-poll — needs a retry loop for the 20 s cycle), `registry models.yaml` (mechanical add of `p963f94:` works, but no tier fits ZTE: tiers are Motorola-profit-semir → would need a new UNISOC tier + wizard branch — currently the wizard would decline Tier C), `.openaxe/skills/moto-frp` discipline (diagnose-first/verify-serial/dead-end discipline) transfers, commands don't.
- **Repo gap:** no adb-over-network, no UNISOC/SPD tooling knowledge (each other mention of Unisoc = "trap/decline" only).

---

## 5. Recommended path (concrete next steps, in order)

1. **Preserve boot assets NOW**: once in fastbootd, extract `spltag`, `uboot`, `boot[_a|_b]`, `cboot`, `vbmeta[_a|_b]` via `fastboot getvar` + download if supported, or ResearchDownload dump — cheap insurance & the exploit's `gen_spl-unlock` requires the device's OWN splloader (backup it before erase).
2. **Restore / boot at least once**: flash `ZTE_Blade_A34_220624_SPD.zip` PAC via ResearchDownload (BROM) → IF the OS boots, enable USB debugging in Settings → adb works, goal #2 achieved with zero unlock risk. **Do this before any unlock attempt** (unlock wipes userdata & risks brick).
3. **Only if root/FRP/etc. actually requires unlock**: attempt CVE-2022-38694 with `sc9863a_ZTE_Blade_A52.zip` (universal-32b), following SupportList wiki + release notes. Expect userdata wipe; verify dr. A34 FDL compatibility unverified — **have stock PAC + dump ready before any erase of splloader**; failure recovery = ResearchDownload reflash of the PAC above.
4. After any successful boot, register the case: `code` record in `records/` + optionally models.yaml new tier (documents in §4 what must change).

## Backup capability probe (2026-08-08, fastbootd session, READ-ONLY)
- **`fastboot fetch` is NOT supported** — `getvar max-fetch-size` returns `no` → `Unable to get max-fetch-size. Device does not support fetch command.` So no read-only partition extraction via fastbootd. The 0-byte `backup-zte/vbmeta_a.img` artifact was removed.
- fastbootd getvar all DOES expose the full raw partition table + sizes (all non-logical, incl. spl_a/b 0x400000, uboot_a/b 0x300000, boot_a/b 0x4000000, init_boot_a/b 0x800000, vbmeta* 0x100000, super 0xF1000000, userdata 0xD6A500000) + `unlocked:no`, `secure:yes`, `current-slot:b`, `max-download-size:0x10000000`, `security-patch-level:2024-11-05`. Confirms b1 device facts.
- **Implication:** the only partition-backup channel is UNISOC download mode via `spd_dump`/ResearchDownload (BROM, PID 1782:4d00) — requires the spd toolchain + FDL1/FDL2 extracted from stock PAC first. Device currently stable in fastbootd; do NOT disturb until stock PAC is downloaded and spd tooling is ready.

## 6. A52 unlock package internals — VERIFIED (2026-08-08, TomKing062 repo release 1.72)

`sc9863a_ZTE_Blade_A52.zip` (13 files) — the "9863a_32 vab ZTE universal" package, most relevant to A34:

| File | Size/Role |
|---|---|
| fdl1-dl.bin 52,324B / fdl1-sign.bin | FDL1 download + signed variant (0x5000) |
| fdl2-dl.bin / fdl2-sign.bin (780,596B) | FDL2 download + signed (0x9efffe00) |
| **fdl2-cboot.bin** (780,596B) | **ALREADY contains the ZTE do_cboot() unlock patch** (strings: `VerifiedBoot-UNLOCK`, `WARNNING: LOCK FLAG IS : UNLOCK, SKIP VERIFY!!!`, `androidboot.flash.locked=0/1`). Differs from fdl2-dl at **exactly 2 sites**: byte 17493 (`0100 a0e3` MOV R0,#1 replaces lock check) + byte 434501 (secure-part write check → `00f0 20e3` NOPs). NO manual patching needed |
| custom_exec_no_verify_4ee8.bin (128B) | Byte-identical across EVERY sc9863a zip (A31/A51/A52/A5/A7/v2020, Itel Vision3, Nokia C3, Realme C11, Hisense v40) — ROP: 0x1054a0 x30 → j__memcpy@0x4ee8, 0x108e3c, 0x5000 FDL1 |
| gen_spl-unlock.exe (PE32, 10,752B) | SPL sig-bypass: strips sprd 'DHTB' magic, NOPs signcheck() in nand_boot, → spl-unlock.bin (+ original backups) |
| spd_dump.exe / chsize.exe / misc-wipe.bin / unlock_autopatch_9863a.bat / Channel.ini / Channel9.dll | bat = canonical Windows flow (addresses below) |

### Bat flow (SC9863A addresses — verified from wiki table + bat)
`exec_addr 0x4ee8`, `fdl1 0x5000`, `fdl2 0x9efffe00` (ums312/512: 0x5500; ums9230 T606: 0x65001508).  
1) `dump splloader + dump uboot` 2) `eraseloader splloader+splloader_bak` 3) `gen_spl-unlock` → `spl-unlock.bin` 4) `write uboot = fdl2-cboot.bin` 5) `exec_addr` load spl-unlock → unlock flag set 6) verify via `read miscdata` 7) restore originals + misc-wipe → `reset`.

### Critical warnings (research-hard)
- **`fdl2-cboot` ALREADY patches ZTE's `set_lock_status()/get_lock_status()` lock block** ("some manufacturers (eg: ZTE TECNO BBK) modified ... to block bootloader unlock") — but patch is in the A52 cboot, **NOT guaranteed to match A34's cboot layout**.
- **ZTE FDLs are NOT universal across ZTE models** (maintainer, issue #214: "zte fdls are not very universal for all zte devices" — recommends gen_fdl1-dl or model-accurate FDLs).
- **Address table**: sc9863a → 0x5000 / 0x9efffe00 / exec_addr 0x4ee4; A34 = 32-bit vAB but addresses identical to 64-bit Voyage 40se (arch diff is binary width, not addresses).

### A34-relevant evidence (all negative/unverified so far)
- **Issue #228 'ZTE Blade A34 (linux)'**: user attempted Linux build → `FDL NOT READY`, device stuck, **unrecoverable** (closed. THIS IS THE ONLY DOCUMENTED A34 CVE ATTEMPT = BRICK).
- **XDA thread 4691529**: UnlockTool shows 'completed' then **stuck at logo** (no rescue reported).
- No A34 in SupportList wiki (edited 2026-07). A34 NOT in any public spd_dump/ResearchDownload dump.
- A34 4d00 (BROM) port confirmed alive via EFT Pro full flash (SPRD3 handshake, uint dump: flash 2.57GB @15.73MB/s) — so download mode IS reachable & works.

## 7. spd_dump toolchain — local readiness (2026-08-08)
- Source present & buildable: `/tmp/spreadtrum_flash/` (TomKing062 clone, complete). Build: `cd /tmp/spreadtrum_flash && make` (needs build-essential + libusb-1.0-0-dev; libusb dev headers already present).
- Device matching: spd_dump HARDCODES VID 1782 PID 4d00 (added 9503750). Works over libusb bulk — no serial driver needed.
- sc9863a FDL1 0x5500 (T310) vs 0x5000 (sc9863a): `unlock_autopatch_9863a.bat` uses 0x5000+0x9efffe00.
- gen_spl-unlock.c builds standalone with gcc (on repo only via TomKing062/CVE release bin).

## Live device state at LAST CHECK (2026-08-08, after the mass probes)
- USB shows **19d2:0307 MTP** only (no fastboot/adb). This suggests the Android OS has booted into normal mode — **the OS is UP**.
- **FASTEST ROUTE NOW**: on the phone, enable Developer Options → USB debugging → `adb devices` + `adb shell` works WITHOUT any unlock. This obsoletes the download-mode backup for the USERDATA question until a reboot cycle.
- OUI 19d2 (ZTE WCDMA); 15d2:0307 = MTP.

## 8. FRP-on-UNISOC discovery + FRP unlock toolchain (2026-08-08) — goal refocus: FRP UNLOCK (NOT bootloader unlock)
**Key architectural fact:** UNISOC SC9863A stores the FRP flag in the **`persist` partition (~1 MB, 1,048,576 B)**, NOT a dedicated `frp` partition. Confirmed by 5 independent commercial-tool logs (UnlockTool "Erasing FRP (persist)... OK"; UMT/NCK "[1]FRP: persist"; Samsung A03 Core with **same build TP1A.220624.014**: "Found [persistent] Size to download: 1024 KB [1]FRP: persistent Format OK"; Itel Vision 1 P36 SC9863A_32; Nokia C31). Hovatek: UNISOC FRP bypass = erase `persist`.
- **fastbootd does NOT expose `persist`** in getvar list (hidden-set) — GPT ground truth via spd_dump `partition_list`/`print`.
- **FRP erase is MUCH safer than CVE-2026-38694 unlock**: does NOT touch splloader, no exec_addr ROP payload needed, no bootloader unlock requirement. state_policy: `backup persist (read-only) → verify → erase persist` only.

### Local toolchain in repo at **`unisoc-tools/`** (moved out of /tmp + out of ~/tools, 2026-08-08):
- `bin/spd_dump` (built from /tmp/spreadtrum_flash commit d24c21a0, 84,768 B) — HARDCODED VID 1782 PID 4d00.
- `fdl/fdl1-dl.bin` `fdl1-sign.bin` `fdl2-dl.bin` `fdl2-sign.bin` `fdl2-cboot.bin` `custom_exec_no_verify_4ee8.bin` `misc-wipe.bin` (from A52 9863a-32b vAB ZTE universal package).
- `50-unisoc.rules` (udev: 1782:4d00/4e96/4ee0, 18d1:4e96, 19d2:0307 → MODE 0666 GROUP plugdev) + `install-udev.sh` (run from repo, `$(dirname $0)`-relative, needs a one-time `sudo` + reload; installs to /etc/udev/rules.d/50-unisoc.rules).
- `backup-frp.sh` — READ-ONLY session: `--wait N fdl fdl1 0x5000 fdl fdl2 0x9efffe00 exec partition_list partitions.xml print read_part persist 0 0xffffffff persist.bin reset` (zero brick: only partition_list/print/read_part, no erase anywhere).
- `erase-frp.sh` — DESTRUCTIVE, triple-gated: requires `persist.bin` backup AND explicit `yes` arg AND typed `ERASE`; does `check_part persist` BEFORE any erase; on failure leaves device in download mode (no reset) for recovery; separate file, needs explicit user go-ahead.
- Verified spd_dump grammar from source: `fdl <file> <addr>`, `exec`, `partition_list <file>`, `print`/`p`, `read_part <part> <offset> <size> <file>` (0xffffffff=whole), `r <part>`/`r all`/`r all_lite`, `e|erase_part <part>`, `w|write_part <part> <file>`, `reset`/`poweroff`/`reboot-recovery`, `check_part`, `size_part`. `exec_addr` ROP only for CVE bypass — NOT needed for FRP erase.
- **Strategy note**: the FRP-erase path fully replaces bootloader-unlock for the FRP goal; the CVE-2022-38694 unlock path is deprioritized (persistent brick risk, zero A34 successes).

## Open questions (tracking) — FRP-focus revision
- [ ] persist partition present/exposed by name in FDL2 table on A34? (probe: one `partition_list` run in download mode)
- [ ] FRP flag location WITHIN persist (offset) — erase clears whole part; may also carry custom NV radio/other data; backup REQUIRED before erase. If persist absent → FRP may live in a differently-named part (e.g. `frp`, `miscdata`) per GPT scan.
- [ ] Does a Download-mode handshake + read trigger any lock/AVB side effect? (spd_dump is passive read; low risk)
- [ ] Run the read-only FRP backup probe (backup-frp.sh) once device is in 1782:4d00 download mode — requires udev rules installed (sudo) + user to switch mode
- [ ] A34 actual FDL compatibility with the A52 universal package (empirical only; highest uncertainty)
- [ ] A34 boot signing key: public (like A51/A52: `rsa4096_boot.pem`) or private → determines post-unlock flashability
- [ ] Does OS stay up? (MTP observed once — re-verify; bootloop may resume)
- [**IN PROGRESS**] Full stock PAC download (GDrive quota retry loop pid 12330; 2009-byte stub so far)
---

## §9 CASE RESOLUTION — 2026-08-08 (FRP chapter CLOSED)

**OUTCOME: Bootloader unlock achieved via Best Flash Tool (BFT) v1.7 by BossV (Miracle Team), run by the user against device serial REDACTED_SERIAL (ZTE Blade A34, P963F94, UNISOC SC9863A).** User report (verbatim): "best flash tools worked and unlocked device."

### What our campaign established (all transparent, zero writes):
1. **Partition-level FRP hunt exhausted** — 8 partitions dumped read-only via spd_dump FDL1/FDL2 download-mode recipe (exec_addr 0x4ee8 + custom_exec_no_verify_4ee8.bin): persist (2MB, 99.98% empty, 190 stray NV/journal bytes), ztepersist (32MB, battery telemetry), ztecfg (8MB, cfg props), miscdata (1MB, factory info), misc (1MB, 20 bytes), prodnv (64MB, calibration), metadata (64MB, media manifest), l_runtimenv1 (2MB, UNISOC NV). NO AOSP persistent-data-block magic (0x2014/0x2015) anywhere; NO `frp` GPT partition exists (69-part table).
2. **Suspicion confirmed**: vendor "Erase FRP (persist)" operations target a flag-esque persist, NOT a Google credential block; the Google gate ("reset this device") reads data the small partitions did not hold (userdata/FBE region inaccessible in the brief download window).
3. **Toolchain proven** (persist/metadata/l_runtimenv1 reads landed; FDL2 executes; SPRD3 boot confirmed) but FDL1 handshake flake blocks ~50% sessions; only fresh physical re-enumerations (new 1782:4d00 Device number) answer. Chase-loops were killed per user request ("stop polling").
4. **Safety**: zero write commands ever executed against the device. erase-frp.sh (triple-gated: backup+partitions.xml exist, `yes` arg, typed ERASE, `check_part` pre-write, no-reset-on-failure) never fired. Backup persist.bin 2MB + partitions.xml 69-row retained in unisoc-tools/backup-zte/. Recovery line: `spd_dump ... exec w persist <backup>/persist.bin reset`.
5. **Residual tooling value**: `unisoc-tools/` (spd_dump, FDL packages both 32/64-bit, rules, guarded scripts) remains for future UNISOC bootloader work (unlock verification, RPMB/persist backup restore).

### Outstanding / not done:
- BFT login/binary not locally vetted (greyware-adjacent per earlier forensics: VMProtect, data.bin AES-7z device DB, 7/26 AV flags) — user ran it externally at own risk; device is unlocked per user.
- Post-unlock state (slot/verified-bootstate/relock status) not verified on device — optional next step.
