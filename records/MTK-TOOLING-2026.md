# MediaTek FRP + IMEI bench book (2026)

*Scope: owner-authorized shop repairs only. IMEI coverage below means **restoring a
device to its own factory IMEI** (backed up before the fault), never programming a
different IMEI — re-programming is a crime in most jurisdictions (UK: Mobile
Telephones (Re-programming) Act 2002, up to 5 yrs; India: Telegraph + IT Act s.66;
Argentina: ENACOM Res. 2459/2016 + Penal Code art. 197; USA: 18 USC 1029; EU states
criminalize it; repair-to-original with proof of purchase is the exempt case). All
tools below ship restore-only disclaimers.*

*Companion record: `records/DEVICE-SM-A045M.md` (bench-proven A04 case: mtkclient
kamakiri, `e frp,persistent`). Offsets quoted anywhere below are per-device — always
use the real GPT (`mtk.py printgpt`), never another phone's numbers.*

## 1. Supported models

Confidence: **bench** = done on this bench · **log** = independent public tool log ·
**list** = appears on a tool's supported-model list · **claim** = vendor marketing,
not individually verified.

Erase targets on Samsung MTK are always **`frp` + `persistent`**
(`records/DEVICE-SM-A045M.md` §3: `frp`-only erase leaves the lock armed).

| Model | Marketing | SoC | FRP | IMEI restore | Evidence |
|---|---|---|---|---|---|
| SM-A045M | Galaxy A04 | MT6765 / Helio P35 | ✅ bench | ✅ SN Writer / Chimera | this bench; NCK + UMT + UnlockTool logs |
| SM-A045F | Galaxy A04 | MT6765 | ✅ log | ✅ generic | NCK / UMT / UnlockTool logs |
| SM-A042F | Galaxy A04e | MT6765 | ✅ log | ✅ generic | UnlockTool + Hydra logs |
| SM-A037F/M | Galaxy A03s | MT6765 | ✅ list | ✅ generic | Chimera list; EFT Forced-BROM list |
| SM-A127F/M | Galaxy A12 | MT6765 | ✅ list | ✅ generic | UMT / UnlockTool MTK lists |
| SM-A325F | Galaxy A32 | MT6768 / G80 | ✅ list | ✅ generic | UMT / UnlockTool MTK lists |
| SM-A107F | Galaxy A10s | MT6762 | ✅ log | ✅ generic | Hydra log (backs up + erases `frp`+`persistent`) |
| SM-A022F | Galaxy A02 | MT6739 | ✅ list | ✅ generic | TSM / SIM-Unlocker "Samsung Download MTK" list |
| SM-A055F | Galaxy A05 | MT6769 / G85 | ✅ log | ✅ generic | UnlockTool log (BIT-9) |
| SM-A065F | Galaxy A06 4G | MT6769 / G85 | ✅ log | ✅ generic | Pandora log (BIT4) |
| SM-A136U | Galaxy A13 5G | MT6833 / D700 | ✅ log | ✅ generic | UnlockTool log (BIT-D) |
| SM-A066B | Galaxy A06 5G | Dimensity 6300 | ✅ log | ✅ generic | UMT log (BIT-1) |
| SM-A075F | Galaxy A07 | MT6789 / G99 (V6) | ✅ log | ✅ paid only | UnlockTool PRELOADER + CUSTOM DA; EFT BROM |
| SM-A245F | Galaxy A24 | MT6789 / G99 (V6) | ✅ log | ✅ paid only | Android Utility v200 changelog (BROM FRP) |
| SM-A156U | Galaxy A15 5G | MT6835 / D6100+ | ✅ log | ✅ paid only | Octoplus log (via testpoint, BIT-7) |
| SM-A175F | Galaxy A17 4G | MT6789 | ✅ log | ✅ paid only | EFT log (MTP/ADB path) |

Vendor-claimed "Samsung Download (MTK only)" mode (TSM Tool Pro / SIM-Unlocker,
~2 credits/job; Vol+ + Vol− while plugging USB): A03, A03s, A12, A13, A14-MTK,
A02, A21, A22, A31, A41, F22, F42, M01, M02, M13 5G, M32, M53 — **claim**, not
individually log-verified.

Non-Samsung MTK (same tooling applies): Redmi 9C *angelica* (MT6765 — the NVRAM
reference device), TCL T509 (MT6765, Pandora), Realme C55 RMX3710 (MT6768, EFT),
Tecno / Infinix / Itel (free META-mode FRP), Vivo / Oppo / OnePlus / Realme
V4-security (UMT Preloader Exploit), OnePlus / Oppo / Realme MT6877 / MT6833
(UMT v3.4).

**Not MTK — different workflow:** SM-A135 (Exynos 850), SM-A146P (Exynos 1330),
SM-A032 (Unisoc), A52 / A52s (Qualcomm). SamFW's paid servers are Exynos-only /
Android-16-only and never cover any of the rows above.

V6 ceiling (MT6789 / G99 and newer): DAA + SLA + Remote-Auth with no valid DA has
**no public free solution** (mtkclient issue #13). `carbonara` / `heapbait` are
DA-level fallbacks only where a signed DA exists; `kamakiri2` / `hashimoto`
(`--ptype`) are the MT6765-class fallbacks if plain `kamakiri` ever fails.

## 2. Free FRP methods (BROM / META)

1. **mtkclient (bench-proven, native Linux).** BROM entry on the A04 needs no
   testpoint: power off, hold Vol− (or Vol+ + Vol−), plug USB; `0e8d:2000`
   self-crashes to `0e8d:0003`. Then `r frp …`, `r persistent …`, `printgpt`,
   `e frp,persistent`, `reset`. Full runbook in `DEVICE-SM-A045M.md` §4.
2. **MTK Bypass Utility + SP Flash Tool v5.2136** (Windows). Bypass prints
   `Protection disabled`, then SPFT manual-format of `frp` + `persistent` from
   the scatter. MT6765 listed. The most transparent free fallback when mtkclient
   is not at hand.
3. **Android Utility / MTK Meta Utility v200** (Mofadal, 2026-02-19, archive
   password `mfdl`). `Crash Preloader To Brom` → `Erase FRP Samsung`, plus a
   META-mode wipe; changelog shows Samsung MTP FRP on Android 16 and A24 G99-V6
   BROM FRP.
4. **SP Flash Tool Modified** (integrated bypass) — cracked binary, AV flags it;
   treat as untrusted.
5. **Miracle Box v3.44 / GSM Aladdin V2** — META-mode `Clear Settings/FRP`.
6. **SAM SKIP TOOL V44 + PFG Tool** — BROM FRP erase, claims Auth-v6 support.
7. **mtkclient GUI forks** (Skaffall tkinter build, termux-mtkclient) — same
   backend, one-click Erase.
8. **Free META-mode** (`mtk payload --metamode` / `mtk meta`) — no exploit, and
   Samsung usually disables META while FRP is armed; worth one attempt, expect
   failure.
9. **SamFw FRP Tool v4.9 free path** (TestMode `*#0*#` → ADB) — patched by
   Samsung's Jan-2023 security update; dead on current builds.

Dead on A04 Android 13/14 (all patched): TalkBack / Voice Access / YouTube /
Alliance Shield / Package Disabler races, SIM-PIN tricks, notification-shade
races, `*#0*#` → ADB, ADB during the setup wizard, Odin stock flash (the `frp`
partition is `is_download:false` — FRP survives), SP Flash Tool without the BROM
bypass. PC + BROM is the only stable route.

## 3. IMEI restore (original factory IMEI only)

1. **SN Writer (SN_STATION) v1.1924 / v1.2020 / v2.1504** — recommended free path.
   META mode over USB VCOM, phone powered off. Needs `APDB_MT6765_*` +
   `MDDB/BPLGUInfoCustomAppSrcP_MT6765_*` from the **exact** firmware build;
   a mismatched DB aborts with `META_MAUI_DB_INCONSISTENT`. Permanent.
2. **Maui META v9 / Modem META v10** — `Load DB → From Target`, then
   `IMEI Download` (enter the first 14 digits, check digit auto-computed).
   Permanent.
3. **mtkclient NVRAM backup/restore in BROM** — `r` / `w nvram,nvdata,nvcfg`,
   block-level, permanent. Restores **your own backup only**; flashing another
   phone's NVRAM kills the baseband and clones its identity. Offsets differ per
   model — use the device's own GPT.
4. **EngineerMode `*#*#3646633#*#*` → `AT+EGMR=1,7` (SIM1) / `=1,10` (SIM2)** —
   temporary, wiped by any factory reset. Diagnostics only.
5. **Paid one-click** — Chimera `Repair IMEI` (has an SM-A045M page), UnlockTool,
   Octoplus, UMT, Hydra, Pandora, NCK, EFT.

Pitfalls: cross-flashed NVRAM = dead baseband; write **both** SIM slots; include
Wi-Fi/BT MAC in SN Writer or the phone boots with `NVRAM WARNING Err 0x10`;
verify with `*#06#` + baseband version shown + stable MAC across reboot + SIM
registration on the network.

## 4. Paid tools (2026 prices, buy-or-skip)

| Tool | Price (2026) | A04/A045-class FRP | Notes |
|---|---|---|---|
| UnlockTool | $20/3mo · $30/6mo · $50/12mo | ✅ confirmed logs | credit-free; V6 Preloader Auth — the one to buy if anything |
| Hydra | $10/3mo · $15/6mo · $25/1yr digital · $40 lifetime dongle | ✅ A042F / A10s logs | cheapest digital rental |
| TSM Tool Pro | $17.79/yr | ✅ A045F (Download Mode) | cheapest licence, least proven |
| UMT + dongle | $35–55 dongle + $29.90/yr activation | ✅ MTK lists | hardware dongle |
| Octoplus FRP | $29/3mo digital · Samsung 1yr $69 | ✅ A15 5G (TP) | 160–220 credits ≈ $22 **per FRP job** — credit trap |
| EFT Pro | $56/yr | ✅ A07 / A17 | — |
| Z3X Pandora | $75/yr online | ✅ A06 (BIT4) | — |
| NCK box | ~£131 + $24.90/yr online | ✅ A04 NCK log | hardware box |
| Chimera | $99.90 / $149.90 / $189.90/yr | ✅ SM-A045M IMEI page | only persistent KnoxGuard fix (`Set KnoxGuard State`); 43 CRD Read-Codes trap |
| SIM-Unlocker (TSM mode) | ~2 credits/job | ✅ vendor claim | Samsung-Download-MTK mode |
| ISP hardware (EasyJTAG / UFI) | $100–200 | ✅ direct eMMC | needs disassembly/soldering |

Verdict: if the bench stays on old-security MT6765-family units, **skip paid
entirely — mtkclient covers it**. Buy exactly one if V6 chips (G99 and newer) or
weekly KnoxGuard/MDM jobs appear: UnlockTool 3-month first; Chimera Basic only
when KnoxGuard `Locked/Prenormal` becomes routine.

All paid tools are **Windows-only** — run them in a Windows VM with USB
passthrough (Wine fails BROM enumeration). mtkclient is the only native-Linux
option. Buy licences/dongles from GsmServer or the official reseller only —
cloned dongles get banned. Dead or scam-adjacent: SamFirm, Miracle (dead);
`auth_sv5.auth` sellers (resold free DA packs); SamFW paid servers for MTK
(Exynos/Android-16 only).

## 5. Bench prerequisites (Linux)

- mtkclient venv (`~/.venv/mtk`) + `52-mtk.rules` in `/etc/udev/rules.d/`
  (both tracked in this repo: `52-mtk.rules`, `watch-mtk-preloader.sh`).
- samloader 2.1.0 (`topjohnwu/samloader-rs`, prebuilt binary in `~/.local/bin`,
  live FUS verified 2026-09-22: `check-update --model SM-A045M --region ARO` →
  `A045MUBSHEZH1/...`) — free firmware + APDB/MDDB pulls from this bench.
- Step 0 on every MTK job: `r nvram,nvdata,nvcfg` **before** anything else. The
  A045M has no NVRAM backup (only `frp`+`persistent` were saved), so it has no
  Linux-native IMEI-restore path today — that gap is the reason for this rule.
- ModemManager inactive (it grabs `0e8d` serial ports).
- `sudo` requires the operator's password — the udev line is the only sudo step.
- BROM writes are single-session: `e frp,persistent` in **one** command, never
  split across reconnects; keep cable/power rock-steady.

## 6. Sources

Librarian sessions: `ses_f35b79362ffeFw9F2GttWiTWQ6` (FRP exploits),
`ses_f35b7928affenFFiKOURIztKc4` (IMEI restore), `ses_f35b79204ffeTa8f8ZDunoi2mv`
(paid coverage/pricing); earlier: `ses_f361c54a4ffevan84pu0tqI4zK` (SamFW),
`ses_f361b653fffey8FVqJgeCFfF0U` (FRP methods), `ses_f35fdf18bffeoVsNGU6jxHVXKs` /
`ses_f35fde286ffeDMo1uKI9F7Bw5v` / `ses_f35fdd83affeWTBnuGrpPIeLjG` (SamFW internals,
FRP second location, paid MTK coverage). Bench evidence:
`records/DEVICE-SM-A045M.md`.
