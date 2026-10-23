# Device — Samsung Galaxy A04 (SM-A045M) — FRP Clear via MediaTek BROM

_Verified hands-on 2026-09-22. Owner-authorized FRP recovery for a repair-shop handset
(owner part of the transaction). Serial **R9MW400LSBZ**. **Outcome: FRP cleared — device
unlocked.**_

> This is the first **Samsung / MediaTek** case in this repo. The Motorola playbook
> (`records/PLAYBOOK.md`, `records/COVERAGE.md`) does **not** apply — no fastboot, no
> unlock portal, no CID. The whole job runs over the MTK **BROM** protocol via `mtkclient`.

---

## 1. The problem this device documents

- **Samsung Galaxy A04, model `SM-A045M`** — MediaTek variant.
  (Trap: `SM-A047` = Galaxy A04**s** = **Exynos 850**, different silicon and different method.)
- **FRP (Factory Reset Protection) ACTIVE** — setup forces re-entry of the previously
  synced Google account.
- **Bootloader LOCKED** — but irrelevant here: BROM access does not need it.
- No fastboot, no Odin path, no ADB (setup screen blocks ADB).

## 2. Device identity (verified)

| Key | Value | Verified how |
|---|---|---|
| Marketing | **Samsung Galaxy A04** | — |
| Model | **SM-A045M** | research + firmware build string |
| Serial | **R9MW400LSBZ** | `lsusb -v` `iSerial` (MTP interface) |
| SoC | **MediaTek MT6765 / Helio P35** | mtkclient `hwcode 0x766` |
| Storage | **eMMC** (not UFS) | DA transport / GPT |
| Android | 13/14 — latest build `A045MUBSHEZH1` | samloader research |
| CSC | multi-CSC **`OWO`**; Argentina = **`ARO`** | research |
| USB — MTP | `04e8:6860`, bcdDevice `2.23`, iManufacturer `SAMSUNG`, iProduct `SAMSUNG_Android` | `lsusb -v` |
| USB — preloader | `0e8d:2000` "MT65xx Preloader", **iSerial absent**, self-drops after ~2 s | `watch-mtk-preloader.sh` |
| USB — BROM | `0e8d:0003` | `lsusb` |

### SoC / BROM parameters (`mtk.py gettargetconfig`)

| Key | Value |
|---|---|
| HW code | **0x766** (MT6765) |
| ME_ID | `7780A634D2A3894159B320360B72AF08` |
| SOC_ID | `76BDAC5E7DAFA6EA03D36BC8EA3E8779C4F4BB4250DD1242CBFD407189ECB294` |
| Var1 | `0x25` |
| BROM payload addr | `0x100a00` |
| DA payload addr | `0x201000` |
| WDT | `0x10007000` |
| Payload used | `mt6765_payload.bin` (612 bytes / `0x264`) |

**0x766 is NOT in mtkclient's V6-patched list** (V6 = MT6781, MT6789, MT6855, MT6886,
MT6895, MT6983, MT8985) → the classic **Kamakiri** payload applies and works.

### Runtime security config

| Mode | Config | SBC | SLA | DAA | Mem read auth | Mem write auth | 0xC8 blocked |
|---|---|---|---|---|---|---|---|
| Preloader `0e8d:2000` | `0x5` | True | False | True | False | False | False |
| BROM `0e8d:0003` | `0xe5` | — | — | — | True | True | True |

After the payload runs: **`Device was protected. Successfully bypassed security.`** and
**`DA SLA is disabled`** — the protection is neutralised in RAM only.

> **Cross-device caution:** `records/DEVICE-MOTO-E22-borag.md` is the **same silicon family
> (MT6765H/Helio G37)** and there the BROM was **e-fused — mtkclient was DEAD**. Exploitability
> is fuse-dependent per unit. Always probe with `gettargetconfig` before assuming. This A045M
> is exploitable; that Moto E22 is not.

## 3. The core finding — **the FRP flag is NOT in the `frp` partition**

This is the whole lesson of the case.

| Step | Result |
|---|---|
| Back up `frp` (1 MB @ `0xDB00000`) — only **36 non-zero bytes** in the whole partition | done |
| Erase `frp` (`mtk.py e frp`) | `Successsfully formatted addr 0xdb00000 with length 1048576` |
| Read `frp` back | **all zero on flash** |
| Reboot → setup | **STILL FRP-LOCKED** ❌ |

`frp` was verifiably zero on flash and the phone was still locked. The real store is
**`persistent` (`0x1929A000`, 512 KB)**.

Parsed from the `persistent` backup — this is the AOSP
**`PersistentDataBlockService`** layout, and Samsung maps `ro.frp.pst` → `/dev/block/persistent`:

| Offset | Size | Content |
|---|---|---|
| `0x00` | 32 B | partition digest `590e45670c7274d4dca868484488e5b8fff73b1bd8ea775b9c4e660ff26cd881` |
| `0x20` | 4 B | **`19 90 18 73` = `0x19901873` BIG-ENDIAN** = `PARTITION_TYPE_MARKER` |
| `0x24` | 4 B | FRP data length = **77** (big-endian) |
| `0x28` | 77 B | **live FRP credential blob** (high entropy) |
| `0x7FC1A` | ~104 B | secondary structure near partition end |

Total non-zero = **194 bytes** in 512 KB. `FRP_SECRET_MAGIC` (`dac2fccdb91b0988`) is **not**
present — do not grep for it; the marker is stored **big-endian**, which is why a little-endian
search also misses.

**Erasing `persistent` is what clears FRP on this platform.**

## 4. Runbook that worked

Host: Linux, `mtkclient` in a venv, udev rule granting `0e8d` write access.

```bash
# one-time: udev (needs sudo password — must be pasted by the operator)
# this rule is tracked in the repo as 52-mtk.rules
sudo cp 52-mtk.rules /etc/udev/rules.d/
sudo udevadm control -R && sudo udevadm trigger

# one-time: tool
git clone --recursive https://github.com/bkerler/mtkclient ~/mtkclient
python3 -m venv ~/.venv/mtk && ~/.venv/mtk/bin/pip install -r ~/mtkclient/requirements.txt
~/.venv/mtk/bin/pip install -e ~/mtkclient

M=~/.venv/mtk/bin/python
T=~/mtkclient/mtk.py
cd ~/mtkclient

# enter BROM: power off, hold Vol- (or Vol+ + Vol-), plug USB → expect 0e8d:0003
lsusb | grep 0e8d

$M $T gettargetconfig          # confirm hwcode 0x766 + exploit viability
$M $T printgpt                 # full partition map

# step 0 on EVERY future MTK job: NVRAM first — this unit has no nvram/nvdata/
# nvcfg backup (only frp+persistent were saved), so it has no Linux-native
# IMEI-restore path today
$M $T r nvram  /path/backup/<model>_nvram_backup.bin
$M $T r nvdata /path/backup/<model>_nvdata_backup.bin
$M $T r nvcfg  /path/backup/<model>_nvcfg_backup.bin

$M $T r frp        /path/backup/a045m_frp_backup.bin          # 1 MB
$M $T r persistent /path/backup/a045m_persistent_backup.bin   # 512 KB

$M $T e persistent             # <-- THE ACTUAL FIX
$M $T reset
```

Then on the handset: **stock recovery → Wipe data / factory reset → Reboot**, and set up with
**no SIM and no Wi-Fi**. (Android mirrors the FRP secret at `/data/system/frp_secret`; if you boot
straight into Android without wiping `/data`, the running system can re-arm the flag.)

**Result: unlocked.** ✅

### Backups kept

| File | Size | Notes |
|---|---|---|
| `backup/a045m_frp_backup.bin` | 1,048,576 B | 36 non-zero bytes |
| `backup/a045m_persistent_backup.bin` | 524,288 B | the real FRP store — 194 non-zero bytes |

_Both are kept **locally only** — not committed, same policy as the other raw dumps under
`backup/`. They contain a live FRP credential blob; regenerate rather than redistribute._

Restore either with:
```bash
$M $T w persistent /path/backup/a045m_persistent_backup.bin
$M $T w frp        /path/backup/a045m_frp_backup.bin
```

## 5. Partition map (real GPT, from `mtk.py printgpt`)

Total disk `0x0E8F800000`, sectors `0x747C000`.

```
pgpt        0x0          0x80000      | pgpt_backup 0x80000      0x80000
nvram       0x1800000    0x4000000    | efs         0x400000     0x800000
sec_efs     0xc00000     0x800000     | steady      0x1400000    0x400000
spmfw       0x5800000    0x100000     | scp1        0x5900000    0x100000
sspm_1      0x5a00000    0x100000     | tee1        0x5b00000    0x200000
tzar        0x5d00000    0x400000     | gz1         0x6100000    0x1000000
lk          0x7100000    0x200000     | dtbo        0x7300000    0x800000
vbmeta      0x7b00000    0x10000      | btd         0x7b10000    0x4f0000
protect1    0x8000000    0x800000     | protect2    0x8800000    0x800000
seccfg      0x9000000    0x800000     | bota        0x9800000    0x2d00000
boot_para   0xc500000    0x100000     | para        0xc600000    0x80000
misc        0xc680000    0x80000      | expdb       0xc700000    0x1400000
frp         0xdb00000    0x100000     | nvcfg       0xdc00000    0x2000000
nvdata      0xfc00000    0x4000000    | metadata    0x13c00000   0x2000000
keyrefuge   0x15c00000   0x1000000    | keydata     0x16c00000   0x1000000
md_udc      0x17c00000   0x169a000    | persistent  0x1929a000   0x80000   <-- FRP
proinfo     0x1931a000   0x300000     | md1img      0x1961a000   0x6400000
logo        0x1fa1a000   0x800000     | param       0x2021a000   0x400000
up_param    0x2061a000   0x400000     | persist     0x20a1a000   0x3000000
boot        0x23a1a000   0x2000000    | recovery    0x25a1a000   0x2500000
vbmeta_system 0x27f1a000 0x10000      | vbmeta_vendor 0x27f2a000 0x10000
efuse       0x27f3a000   0x80000      | rsv1        0x27fba000   0x46000
sec1        0x28000000   0x800000     | super       0x28800000   0x1a3000000
prism       0x1cb800000  0x25800000   | optics      0x1f1000000  0x1000000
cache       0x1f2000000  0xc800000    | omr         0x1fe800000  0xf00000
spu         0x1ff700000  0x3200000    | userdata    0x202900000  0xc8cb00000
```

> **Name trap:** the FRP store is **`persistent`** (512 KB @ `0x1929A000`).
> **`persist`** (48 MB @ `0x20A1A000`) is a *different* partition holding sensor/fingerprint
> calibration — erasing it damages the device.

## 6. Gotchas learned (all encountered live)

| Symptom | Reality |
|---|---|
| `upload_data failed with error: Unknown: 0x1d18` during crash | **NON-FATAL.** `0x1d18` isn't even in mtkclient's error tables. Execution continues. |
| `Auth file is required. Use --auth option.` | **NON-FATAL warning** (`mtk_preloader.py:258-263`). No signed auth is needed for MT6765. |
| `mtk.py crash` never reaches "Kamakiri" | Correct — the `crash` **subcommand** only crashes (`mtk_main.py:540`). Only real commands (`printgpt`/`r`/`e`) run the payload via `bypass_security()`. |
| `Error on sending dev ctrl 0x4000c ...` then `Device disconnected` | The handset **self-churns its USB port every ~10 s** while idle (preloader `0e8d:2000` ↔ BROM `0e8d:0003`). **Just retry** — a 3-attempt loop succeeds reliably. |
| Tool sits at `Handshake failed, retrying...` | Same churn. Retry / re-plug. |
| `pkill -f watch-mtk-preloader.sh` kills the calling shell | The pattern matches its own command line. Use `pgrep -af '[w]atch-mtk-preloader.sh'`. |

## 7. Dead ends (documented so nobody re-walks them)

| Route | Verdict | Why |
|---|---|---|
| **Odin / stock firmware flash** | ❌ | `frp` and `persistent` are not in the download set — a full stock flash never clears FRP. |
| **Heimdall partition dump** | ❌ | `heimdall` v2.2.2 has **no `dump`/`read` action** (only detect, download-pit, flash, print-pit, close-pc-screen, info, version, help). `backup/heimdall/dump_all.sh` is therefore **non-runnable**. |
| **`backup/loke_pit.bin`** | ❌ | Wrong device. Header `COM_TAR2` / project `MT6789` → belongs to **SM-A165M (Galaxy A16, Helio G99)**, not the A045M. |
| **`odin_loke` clients** (`odin_loke.py`, `odin_loke_usb.py`) | ❌ | Handshake/dvif/read_pit/flash only — **Odin/LOKE is write-only, there is no partition read.** |
| **Erasing `nvdata`/`nvcfg`/`seccfg`/`efs`** | ❌ | Do not hold the FRP flag; causes IMEI/baseband/calibration loss. |
| **RPMB** | — | Not the FRP store. Also unwritable by mtkclient (needs authenticated HMAC frames) and not needed. |
| **SamFW TestMode `*#0*#` → ADB** | ❌ | Patched by Samsung's Jan-2023 security update. |
| **SamFW paid service** | ❌ | Server 1 = Exynos only, Server 2 = Android 16 only; the web IMEI servers are offline. **No SamFW server covers MediaTek — do not buy credits.** |
| **SamFW MediaTek module** | ⚠️ redundant | Its "Remove FRP / bypass Auth" is the same free Kamakiri exploit mtkclient already does. |
| **Factory reset alone** | ❌ | Surviving factory reset is FRP's definition. |
| **Erasing `frp` alone** | ❌ | Proven in this case — see §3. |

**KnoxGuard (KG) is a separate lock.** If the screen says *"Device locked / contact your
carrier"* rather than a Google sign-in prompt, that is KG — server-side (RPMB + `nvdata`/`nvcfg`/
`efs` + `protect1/2`) and **no `frp`/`persistent` erase will clear it**. Needs its own flow.

## 8. Research basis (agents acknowledged)

Work on this case was fed by parallel research agents whose briefs are the source for the
partition-second-location finding and the dead-end table:

| Agent | Session | Contribution |
|---|---|---|
| `librarian` | `ses_f361c54a4ffevan84pu0tqI4zK` | SamFW / SamFirm / samloader tooling for SM-A045M |
| `librarian` | `ses_f361b653fffey8FVqJgeCFfF0U` | FRP removal method ranking for SM-A045M |
| `librarian` | `ses_f362356aaffeff6dyoNiqyeHkg` | A04 partition-dump methods |
| `librarian` | `ses_f362264aeffei4akGntYWNk1xo` | mtkclient dump on A04 MTK |
| `librarian` | `ses_f35fdf18bffeoVsNGU6jxHVXKs` | How SamFW FRP Tool works internally |
| `librarian` | `ses_f35fde286ffeDMo1uKI9F7Bw5v` | **Samsung MTK FRP second storage location → `persistent`** |
| `librarian` | `ses_f35fdd83affeWTBnuGrpPIeLjG` | SamFW paid-service MTK coverage |

Host tooling baseline: mtkclient `cd25cf9c1ff6d36e82697ac2c798e69e9cfb78c3` (2026-09-12);
udev rule `/etc/udev/rules.d/52-mtk.rules` (`idVendor 0e8d`, MODE 0666, TAG uaccess);
watcher `watch-mtk-preloader.sh` (read-only sysfs poller, 50 ms).

---

## 9. Portable takeaway

> On Samsung MediaTek (AOSP `PersistentDataBlockService`), **FRP lives in `persistent`
> (`ro.frp.pst`), not in `frp`.** Zeroing `frp` looks like success and changes nothing.
> Erase `persistent`, then wipe `/data` so the `/data/system/frp_secret` mirror can't re-arm it.
