# Device Case — ZTE P963F94 (`REDACTED_SERIAL`) — fastbootd Profile

_Hands-on capture from a live `fastboot getvar all` while the device was in
**fastbootd** (user-space fastboot, `is-userspace: yes`). This is a **different
device family** from the bangkk/XT2347-1 case (`records/DEVICE.md`) — a ZTE
handset, not Motorola. The FRP-unlock tooling in this repo targets Motorola;
this document exists as a standalone case record for the ZTE unit._

---

## 1. Session metadata

| Key | Value |
|---|---|
| Mode at capture | **fastbootd** (`is-userspace: yes`) |
| Serial | `REDACTED_SERIAL` |
| Product | `P963F94` |
| `fastboot oem device-info` | FAILED — `Unable to open fastboot HAL` (expected in fastbootd; bootloader-only command) |
| Next step | Switch to bootloader **fastboot** (`fastboot reboot bootloader`) and re-capture to get bootloader-level vars |

### 1b. Bootloader-fastboot follow-up capture (mode switch done)

After `fastboot reboot bootloader` the device now enumerates as **`fastboot Data`**
— and the bootloader-side fastboot is nearly featureless:

| Probe | Result in bootloader fastboot |
|---|---|
| `fastboot devices` | `REDACTED_SERIAL  fastboot` (mode label `fastboot Data`) |
| USB ID | **`18d1:4ee0`** (Google Nexus/Pixel fastboot — the standard fastboot-class VID:PID, generic transport; exact ZTE VID not exposed) |
| `getvar product` | **empty** (no `FAILED`, just blank) |
| `getvar securestate` / `secure` / `unlocked` | **empty** |
| `getvar cpu` / `cid` / `version-bootloader` / `variant` / `hw-revision` / `snapshot-update-status` | **empty** |
| `getvar serialno` | `REDACTED_SERIAL` (works) |
| `getvar current-slot` | `b` (works) |
| `getvar all` | returns only `all:` with no variables |
| `oem device-info` / `oem info` / `oem unlock-go` (probe) | `FAILED (remote: 'unknown cmd.')` |

**Conclusion:** the ZTE bootloader fastboot exposes **no OEM/unlock interface and
no bootloader-level getvars** — only the transport-level `serialno` and
`current-slot`. The fastbootd (`getvar all`) profile in §2–§6 is therefore the
**richest data source available** for this device. Any unlock path would first
need to establish what (if anything) this bootloader accepts; there is no
evidence of a portal/`oem unlock` interface from this pass.

### 1c. USB transport — Spreadtrum VID (`1782:4d00`)

The **bootloader fastboot views USB identity completely differently**:

| Probe | fastbootd pass | bootloader fastboot pass |
|---|---|---|
| `fastboot devices` label | `fastbootd` | `fastboot` (`fastboot Data`) |
| USB VID:PID | `1782:4d00` as **fastbootd** dev | **`1782:4d00` — Spreadtrum Communications** (`New USB device found, idVendor=1782, idProduct=4d00`) |
| USB descriptor strings | product `P963F94` etc. | **none** (Mfr=0, Product=0, SerialNumber=0, bcdDevice `2.02`) |
| Boot-chain gadget (Flash tool) | — | **`Sprd Gadget Serial`** — Mfr `spreadtrum with musb-hdrc`, **full-speed**, bcdDevice `24.16` (the classic Spreadtrum download-manager / `sprd_tool` serial, NOT fastboot) |

**PID map observed across sessions (all `1782:` Spreadtrum VID unless noted):**

| PID | Mode | Observed as |
|---|---|---|
| `4d00` | fastboot downloader / Sprd Gadget Serial | anonymous enumeration; the boot-loop pair (§1c rhythm) |
| **`4ee0`** | **fastbootd (Android userspace)** | **`1782:4ee0 Spreadtrum Communications Inc. Unisoc Phone`** — `fastboot devices` says `fastbootd` |

> **Note:** the FIRST fastbootd pass enumerated as `18d1:4ee0` (generic Google
> fastboot class PID `4ee0`), while later stable-fastbootd passes showed
> `1782:4ee0` (Spreadtrum VID, same PID). Keep both behind the `4ee0` PID — the
> gadget can expose either VID alias depending on boot state; never match host-side
> rules on VID alone for mode detection.

Kernel-observed rhythm on bus `5-1` (journalctl, 12:52–12:55):

1. `1782:4d00` **fastboot** (high-speed, bcdDevice `2.02`, anonymous) — holds ~20 s, drop
2. `1782:4d00` **Sprd Gadget Serial** (full-speed, bcdDevice `24.16`) — holds ~2 s, drop
3. Loop: fastboot → gadget-serial → fastboot …

> **Interpretation:** the unit **is NOT stable in any single mode**. ~every 20 s it
> bounces off the host between the fastboot downloader and the Spreadtrum serial
> gadget — consistent with a device cycling through its boot chain (Android does
> not come up; the chain toggles between the fastboot fallback and the Spreadtrum
> gadget). Enumerations during this window were intermittent: `fastboot devices`
> / `adb devices` may briefly miss it; re-poll until the desired mode's
> enumeration appears.

## 2. Device identity (verified)

| Key | Value | Source |
|---|---|---|
| OEM / brand | **ZTE** | system fingerprint `ZTE/P963F94/...` |
| Product / model | **P963F94** | `getvar product` |
| System fingerprint | `ZTE/P963F94/P963F94:13/TP1A.220624.014/20241115.222537:user/release-keys` | `getvar all` |
| Build | `TP1A.220624.014` (user/release-keys, build date 2024-11-15) | fingerprint |
| Hardware revision | 0 | `getvar hw-revision` |
| CPU-ABI | armeabi-v7a (32-bit userspace) | `getvar cpu-abi` |

> SoC fingerprint (from partition layout, unverified): `spl`, `uboot`, `trustos`,
> `sml`, `teecfg`, `l_*` NV partitions, `mmcblk0boot0/1` → consistent with a
> **UNISOC/Spreadtrum** platform, not Qualcomm. Confirm via bootloader fastboot
> (`getvar cpu` / bootloader banner) after the mode switch.

## 3. OS / Android state

| Key | Value |
|---|---|
| Android version | **13** (`version-os: 13`) |
| First API level | 33 |
| VNDK | 33 (`version-vndk: 33`) |
| Security patch level | **2024-11-05** |
| Treble | enabled |
| Build type | user / release-keys |

## 4. Boot / partition architecture

| Key | Value |
|---|---|
| Slot count | 2 (A/B) |
| Current slot | **b** (active) |
| Dynamic partitions | yes — `super` (`super-partition-name: super`, size `0xF1000000` ≈ 3.77 GB) |
| Snapshot update status | none |
| Init boot | yes — separate `init_boot_a/b` (`0x800000`) |
| AVB chain | `vbmeta` + `vbmeta_vendor/system/system_ext/product/odm` + `avbmeta_rs_a/b` (all `0x100000`) |
| Logical partitions (slot b) | `system_b`, `system_ext_b`, `vendor_b`, `product_b`, `odm_b`, `vendor_dlkm_b`, `system_b-cow` |
| HW boot partitions | `mmcblk0boot0` / `mmcblk0boot1` (`0x400000` each), `mmcblk0` (`0xE92000000` ≈ 58.4 GB) |

Key physical partition sizes (slot a/b, bytes):

| Partition | Size |
|---|---|
| `boot` | `0x4000000` (64 MB) |
| `vendor_boot` | `0x4000000` (64 MB) |
| `dtbo` / `dtb` | `0x800000` |
| `logo` | `0x1400000` |
| `super` | `0xF1000000` (≈ 3.77 GB) |
| `userdata` | `0xD6A500000` (≈ 57.5 GB) |
| `system_b` | `0x7917A000` |
| `product_b` | `0x4820B000` |
| `odm_b` | `0x710C000` |
| `vendor_b` | `0x9023000` |
| `vendor_dlkm_b` | `0x3F0000` |
| `system_b-cow` | `0x9780000` |
| `prodnv` | `0x4000000` |

Notable partitions (spelled with the on-device typos, do not "fix" when scripting):
`hypervsior_a/b` (sic), `l_deltanv_a/b`, `l_fixnv1_a/b`, `l_fixnv2_a/b`,
`l_runtimenv1`, `l_runtimenv2`, `l_modem_a/b`, `l_gdsp_a/b`, `l_ldsp_a/b`,
`teecfg_a/b`, `sml_a/b`, `trustos_a/b`, `spl_a/b`, `calinv`, `prodnv`,
`sysdumpdb`, `blackbox`, `miscdata`, `fbootlogo`, `pm_sys_a/b`.

## 5. Security / lock state

| Key | Value |
|---|---|
| Secure | yes |
| **Unlocked** | **no** (locked) — `getvar unlocked: no` |
| `securestate` | not exposed in fastbootd (bootloader-only var) |
| max-download-size | `0x10000000` (256 MB) |

## 6. Transport / power

| Key | Value |
|---|---|
| Battery voltage | 3814 mV |
| fastboot version | `0.4` |
| `fastboot devices` | `REDACTED_SERIAL  fastbootd` |

## 7. Open questions for the bootloader-fastboot pass

1. `getvar cpu` / bootloader banner → confirm UNISOC vs Qualcomm SoC. **→ RESOLVED: not exposed; unchanged in bootloader mode. UNISOC inference from partition layout stands (§2), unverified.**
2. `getvar securestate` → exact lock state string (locked vs flashing_unlocked). **→ RESOLVED: not exposed.**
3. `getvar cid` / carrier vars → region/SKU, if exposed. **→ RESOLVED: not exposed.**
4. `getvar version-bootloader` → bootloader family (currently `unknown` in fastbootd). **→ RESOLVED: not exposed.**
5. Re-run `fastboot oem device-info` → real bootloader lock/FRP status. **→ RESOLVED: `unknown cmd.` — no OEM interface at all.**
6. `getvar snapshot-update-status` again (may differ at bootloader). **→ RESOLVED: not exposed.**

**Net:** every open question closed as *not available from the bootloader*. The
locked state (`unlocked: no`, `secure: yes` from fastbootd) remains the best
lock-state evidence, and no unlock path is evidenced.
