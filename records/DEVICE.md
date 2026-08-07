# Device — Motorola moto g84 5G (bangkk) — Verified Hardware Profile

_Canonical facts captured from hands-on `fastboot getvar all`, firmware analysis, and the
Motorola unlock portal. This is the reference "in" state the FRP-unlock tool is built to
detect and act on._

---

## 1. The problem this device documents

The tool's entire purpose is a phone that arrives in this exact state:

- **Motorola smartphone**
- **Bootloader LOCKED** (`securestate: oem_locked`)
- **FRP (Factory Reset Protection) ACTIVE** — the Google-account screen cannot be skipped
  at setup ("genuinely forced into Google auth")

Both locks are independently enforced:

| Lock | Where it lives | How it blocks | Tool action |
|---|---|---|---|
| **Bootloader (OEM lock)** | UEFI bootloader (MBM-3.0-uefi) | Refuses `fastboot flash`, `oem unlock` w/o key | Official Motorola portal unlock (email key; immediate after receipt) |
| **FRP flag** | `frp` partition; also GMS/GApps-implemented | At setup, forces Google-account re-entry | The unlock wipe; or a custom ROM **without GApps** (no account screen at all) |

> **Key finding (why the tool works):** `frp` partition erase is **hard-denied by the
> bootloader even when unlocked** — `"frp is NOT erased. Permission denied."` So FRP is
> NOT cleared by `fastboot erase frp` or by `fastboot -w`. The working paths are (a) a
> bootloader unlock whose full userdata wipe clears the device-side keystore, and/or
> (b) a GApps-free custom ROM where the Google account screen never appears.

## 2. Device identity (verified)

| Key | Value | Verified how |
|---|---|---|
| Marketing | **Motorola moto g84 5G** | — |
| Codename | **bangkk** (product `bangkk`, ASF `bangkka`) | `fastboot getvar product` |
| Model | **XT2347-1** | `fastboot getvar carrier_sku`, SKU |
| CID | **0x0032** (unlockable) | `fastboot getvar cid` |
| Carrier | **retar** (Argentina retail) | `fastboot getvar ro.carrier` |
| Serial | **ZY32HTHCBZ** | `fastboot devices` |
| SoC | **SM6375 — Qualcomm Snapdragon 695** | `fastboot getvar cpu` (`SM_STRAIT`) |
| Storage / RAM | 256 GB UFS / 8 GB | `getvar storage/ram` |
| IMEI | _[oculto — no commitear]_ | `getvar imei` |
| Android shipped | 15 (latest RETAR build `V1TCS35H.88-16-1`) | lolinet |
| Bootloader | **MBM-3.0-uefi-...2622** (UEFI ABL, virtual A/B, seamless) | `getvar version-bootloader`, `kernel:uefi` |
| Secure | yes (hardware-backed Verified Boot) | `getvar secure` |

## 3. Bootloader state (original → now)

```
Original (the documented problem):  securestate = oem_locked · token inactive · iswarrantyvoid no
After official unlock + plan_al:   securestate = flashing_unlocked · iswarrantyvoid yes
```

- bangkk is reported by e/OS as **"bootloader not lockable"** — it CANNOT be re-locked after
  unlocking (`fastboot oem lock` is a no-op / blocked). Device stays unlocked (warranty-void cosmetic).
- Virtual A/B (seamless) → firmware updates apply to the inactive slot; `current-slot` matters.

## 4. USB transport IDs (Linux)

| Mode | USB VID:PID | `adb devices` state | `fastboot devices` state |
|------|------------|----------------------|--------------------------|
| AP Fastboot / bootloader | `22b8:2e80` | `bootloader` | `fastboot` |
| Normal OS | `22b8:2e82` | `device` | — |

## 5. Firmware / build map (personal-reuse reference)

- All official Motorola firmware at `mirrors.lolinet.com/firmware/lenomola/2023/bangkk/official/`
  with region subdirs — the Argentine retail = **RETAR** (other regions: OPENPUB, RETEU, RETBR, RETAPAC).
- This device matches **RETAR**: `XT2347-1_BANGKK_OPENLA_15_V1TCS35H.88-16-1` (4.87 GB, verified valid zip).
- Flash verbatim `API ORDER` (from the shipped `flashfile.xml`), which the tool reproduces:
  `oem fb_mode_set` → gpt → bootloader → vbmeta → vbmeta_system → radio → bluetooth(`BTFN.bin`)
  → dsp(`dspso.bin`) → logo → boot → vendor_boot → dtbo → super (sparsechunk 0-11)
  → erase carrier,userdata,metadata,ddr → `oem fb_mode_clear`.

## 6. The verified-clear FRP recipe (what the tool must reproduce)

1. **Official Motorola bootloader unlock** — portal submission of the `get_unlock_data`
   4-fragment string, then wait for the emailed **20-char UNIQUE_KEY** (immediate after
   receipt; the 7-day wait applies only to legacy FRP bypass), then
   `fastboot oem unlock <KEY>`.
2. **Either** (a) boot into the fresh setup (unlock wipe clears the device FRP keystore) and
   sign in with a NEW Google account, or
   (b) flash **LineageOS WITHOUT Google Apps** — then there is **no Google-account screen at all**,
   and Setup Wizard completes fully with no GMS. Play Integrity will not pass on a custom build,
   and Play Store is absent unless GApps are added.

## 7. History / records on disk

- `records/unlock_data.txt` — the full `get_unlock_data` string already submitted successfully.
- `firmware/` — the matching **stock RETAR 88-16-1** (verified restore, proven to build-brand flash cleanly).
- `lineage/` — **LineageOS 23.2 (Android 16)** + MindTGApps 16 + Magisk v30.7 (verified, custom path).
- Unlock key used: `TWOWEZ4GE2VWYYEUDCDH` (email; case-sensitive).