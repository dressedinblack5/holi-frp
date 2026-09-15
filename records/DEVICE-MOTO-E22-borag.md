# Device — Motorola Moto E22 (borag / XT2239) — Unlock & Root Dead-End Case

_Facts captured hands-on via `adb getprop` + `fastboot getvar` (read-only probes,
nothing flashed). Serial **ZE223DP3CV**. This is a **second device family** — distinct
from `records/DEVICE.md` (bangkk / XT2347-1 G84 5G, which IS officially unlockable)._

---

## 1. The problem this device documents

- **Motorola Moto E22 (XT2239-10 RETBR, codename `borag`)**
- **Bootloader LOCKED** (`unlocked: no`, `secure: yes`, vbmeta `locked`, boot state `green`)
- **No software unlock path exists** — E-series is unsupported by Motorola's official
  unlock portal, and every free/paid software route was verified dead (below).
- Consequence: **no permanent Magisk root** (requires flashing a patched `boot`/`init_boot`,
  which the locked bootloader refuses).

## 2. Device identity (verified 2026-08-15)

| Key | Value | Verified how |
|---|---|---|
| Marketing | **Motorola Moto E22** | — |
| Codename | **borag** (product `borag`) | `fastboot getvar product` |
| Model | **XT2239** (RETBR build) | fingerprint |
| Serial | **ZE223DP3CV** | `fastboot devices` |
| SoC | MediaTek **MT6765H / Helio G37** | prior research |
| Carrier | **retar** | `fastboot getvar ro.carrier` |
| Android | **12 (SDK 31)**, build `SOVS32.121-56-47`, incremental `67eca` | `getprop` |
| Bootloader | `borag-33ed6e2-20240508154037-2024102600` | `getvar version-bootloader` |
| Slots | A/B (virtual A/B: `ro.virtual_ab.enabled=true`, slot `_a` active) | `getvar all` + `getprop` |
| Baseband | `MOLY.LR12A.R3.MP.V222.P32` | `getvar gsm.version.baseband` |
| Verified boot | `green` / vbmeta `locked` | `getprop ro.boot.verifiedbootstate` |
| FRP | **`Protection`** (active) | `getvar frp-state` |
| Treble / DSU | `ro.treble.enabled=true`, `ro.boot.dynamic_partitions=true` | `getprop` |

## 3. Bootloader probe results (read-only, 2026-08-15)

Ran from fastboot (device returned to Android afterwards, untouched):

```
fastboot oem get_unlock_data  → FAILED (remote: 'unknown command')
fastboot oem get_key          → FAILED (remote: 'unknown command')   ← G13/G23 keygen trick: NOT present
fastboot getvar unlocked      → no
fastboot getvar secure        → yes
fastboot getvar frp-state     → Protection
```

### Dead-end inventory (all verified or strongly evidenced)

| Route | Status | Evidence |
|---|---|---|
| Official Motorola unlock | ❌ Dead | E-series unsupported; `get_unlock_data` = unknown command |
| G13/G23 `oem get_key` + keygen (`sha256(key*2)[:32]`) | ❌ Dead | `get_key` = unknown command on THIS bootloader (tested live) |
| mtkclient (BROM/DA) | ❌ Dead | post-2022 preloader patched; BROM eFused (E-FUSED) |
| mtk-su | ❌ Dead | blocked since 2020 |
| `seccfg` flash alone | ❌ Dead | doesn't persist (validated against RPMB) |
| Val Protocol (patched lk.img) | ❌ Unconfirmed | no E22 confirmation |
| Carbonara (DA1 exploit) | ❌ Dead | in window but DAA enabled, no leaked DA |
| Paid tools (UnlockTool / TSM Pro V2.0.8) | ⚠️ Partial | XT2239-6/7/8/9 + E22i supported for **FRP removal / factory reset only — NOT bootloader unlock** |

## 4. What IS possible on the locked bootloader

1. **ADB debloat** — remove/disable bloatware via `pm uninstall --user 0` (no root needed).
2. **DSU / GSI temporary install** — device is Treble + dynamic-partitions + virtual-A/B capable,
   so a GSI can run as a temporary system without unlocking (no bootloader modification).
   → **This is also the ONLY path to Magisk on this device: root baked into a GSI image,
   running via DSU.** See section 5.
   - **CONFIRMED on-device (2026-08-15):** "DSU Loader" is present in Developer Options
     (user-reported), and `com.android.dynsystem` (the DSU Loader component) is installed.
     The CLI binary `/system/bin/dsu` does NOT exist on this build — the Developer Options
     UI is the supported entry point (it internally runs the same flow as `adb shell dsu <url>`).
   - `adb shell cmd dsu` returning `Can't find service: dsu` is EXPECTED pre-session — the
     service starts when a DSU install begins. Not a blocker.

## 5. Magisk via DSU/GSI (the only viable root path)

**Verdict (librarian research, 2026-08): Magisk root inside a DSU is NOT achievable on the
locked bootloader.** Magisk needs init hooks in the boot/vendor_boot ramdisk, which in a DSU
comes from the host's stock, AVB-signed boot image — untouchable on a locked device. The only
image class that can pass AVB on a locked bootloader is **Google-signed GSI builds** (their
private keys are not public; community GSIs are testkey-signed and fail AVB on locked devices).
Patching any GSI invalidates its AVB signature and re-signing with a key the E22 trusts is
impossible.

**What IS achievable — the ceiling: DSU + Google userdebug GSI → `adb root` inside the DSU.**
Root shell (not app root, no `su` for apps, no Magisk modules) — usable for partition backups,
`dd`, debugging. Gone when returning to stock.

### Install procedure (read-only until user approves — writes only to /data/gsi/, never stock partitions)

Device already confirmed: DSU Loader present in Developer Options + `com.android.dynsystem` installed.

**Path A — UI (simplest):** Developer options → DSU Loader → pick "GSI+GMS ARM64" (userdebug
`-exp` Google build) → download → Restart from the DSU notification.

**Path B — adb (raw image, official procedure):**

```bash
simg2img system.img system_raw.img        # if sparse
gzip -c system_raw.img > system_raw.gz
adb push system_raw.gz /storage/emulated/0/Download/
adb shell am start-activity \
  -n com.android.dynsystem/com.android.dynsystem.VerificationActivity \
  -a android.os.image.action.START_INSTALL \
  -d file:///storage/emulated/0/Download/system_raw.gz \
  --el KEY_SYSTEM_SIZE $(du -b system_raw.img | cut -f1) \
  --el KEY_USERDATA_SIZE 8589934592
```

Requirements: free storage ≥ GSI size + 8 GiB userdata; GSI security patch ≥ device's
(E22 stock = May 2023; Google 2023-12 / 2026-01 builds both pass).

### Persistence / reversibility

- One-shot by default: next reboot boots the GSI; the reboot after returns to stock (GSI stays installed, disabled).
- Sticky mode (always boot GSI): from inside DSU `adb shell gsi_tool enable`; revert `gsi_tool disable`.
- Removal: **Discard** on the DSU notification, or `adb shell gsi_tool wipe`. Nothing ever
  touches stock partitions — all lives in `/data/gsi/` + a scratch dynamic partition.
- Data sandbox: DSU has its own userdata image; app data does NOT carry over; lost on wipe.

### Risks (brick-averse user — READ)

1. **Locked-bootloader DSU boot is UNVERIFIED on the E22 and leans pessimistic.** Google docs
   require GSIs "signed by Google or your OEMs as a trusted system image"; some OEMs ship those
   AVB keys (OnePlus does), Motorola's stance on E22 is unknown. **First DSU boot is the risk point.**
2. **Worst case:** Nokia devices bricked (stuck in fastboot) after failed locked DSU boots.
   E22 recovery would be stock reflash via fastboot (signed) or EDL — EDL only via paid DA tools
   (e-fused, mtkclient dead, Valeria unlock list excludes E22).
3. **MTK-on-GSI quirks (if boot succeeds):** VoLTE broken (fix: `ims-mtk-q.apk` via Treble settings
   / `persist.dbg.allow_ims_off`+`volte_avail_ovr`), BT/audio ("use alternative audio policy"),
   sensors ("enable extra sensors"), camera ("Force enable Camera2API HAL3"), headphone jack
   ("alternate way to detect headsets"). GSI uses the device's own vendor partition → RIL/camera
   HALs mostly survive.
4. If it boots: verified state stays **green** (no orange warnings); `adb root` works on userdebug.

### Bottom line

| Want | Possible? | How |
|---|---|---|
| Bootloader unlock | ❌ | no path (all dead-ends, §3) |
| Magisk (app root, modules) | ❌ | AVB signature wall + boot-ramdisk dependency |
| Temporary root shell | ✅ | DSU + Google userdebug GSI → `adb root` inside DSU |
| ADB debloat | ✅ | `pm uninstall --user 0` on stock, no root |

## 6. Paid root/unlock services — how they work & why none apply here (researched 2026-08-15)

### Mechanisms modern paid MTK tools use (2024–2026)

1. **EDL + licensed Download Agents (DA)**: BROM → preloader → DA1 → DA2. Three stacked
   auths gate access: SLA (BROM challenge), DAA (DA1 signature vs eFuse key, `auth_sv5.auth`),
   DA SLA (V5+, RSA challenge, `SLA_Challenge.dll`). Tools don't buy DAs from MediaTek — they
   harvest vendor-signed DAs from official firmware and use DA exploits when DAA blocks.
2. **DA exploits**: mtkclient kamakiri (legacy, un-fused only) / carbonara (DA1 hash overwrite —
   works ONLY on G13/G24/E15, patched on others). Commercial family: Chimera's HeapB8 overflow
   in `CMD:SECURITY-SET-ALLINONE-SIGNATURE` (Jan 2026 writeup). "DA ARB" bypass referenced by
   UnlockTool in PLPatcher tables.
3. **lk (bootloader) patch**: Valeria Protocol patches stock lk, updates MTK CERT1/CERT2 hashes,
   fastboot-flashes it, then `fastboot oem unlock <serial-derived key>`. kaeru = ARMv7 payload
   (G13/G23 penangf, G24 fogorow, G05/G15 lamu, E7 malta — NO E22). chouchou = custom lk for
   G13/G23. Reference supported flow (G06, mtkclient #99): erase preloader → `da seccfg unlock`
   → kaeru-patched lk_a/lk_b → write misc → restore preloader → Magisk-patch init_boot, write
   both slots.
4. **seccfg**: lock state 0x1/0x3 in seccfg partition, SHA-256 hash encrypted with device
   SEJ/AES128-CBC key. Some vendors add RPMB override layer (Xiaomi HyperOS). TSM lists RPMB
   R/W for E22 — still no unlock, so lock state isn't writable through their DA.
5. **vbmeta/AVB**: writing patched boot via EDL bypasses the *write* restriction, NOT AVB — lk
   verifies at boot. Lenovo Tab K11 case: modified vbmeta → Orange State (fake unlock) → patched
   boot failed, slot rollback. "Root without unlock via EDL-written patched boot" only worked on
   pre-AVB Android ≤9. **Does not exist on Android 12 A/B.** Locked-BL Magisk root on supported
   MTKs requires the seccfg+kaeru unlock first.

### Tool-by-tool XT2239 status (verified from changelogs/lists, 2024–2026)

| Tool | Form | XT2239 support | Source |
|---|---|---|---|
| UnlockTool | software license | E22: FRP, Flash, Screen Lock ONLY | code-gsm 2026 list |
| TSM Tool Pro V2.0.8 | software license | E22/E22i/E22s: FRP, factory reset, scatter R/W, RPMB ONLY | mistanewatech changelog |
| UMT MTK2 v2.5 | dongle | DA for MT6765 "MOTO V1" incl. E22i (FRP-class) — NOT in v3.6 BL-unlock list | a2gsm, martview |
| UAT Pro v203.01 | software | XT2239 NOT in Motorola fastboot BL-unlock list | martview |
| NCK Online Tool | dongle | "Moto e22i" preloader/BROM (FRP) | nckonlinetool |
| Octoplus FRP | box | E22 NOT in FRP changelogs (E15, G Power 2024 listed) | octoplusbox |
| Chimera | software+authenticator | Motorola MTK module exists (BROM codes, carrier relock 99 CRD); no XT2239 published | itoolab |
| TheMagicTool | software | E22i XT2239-17 / E22 XT2239-10 — MDM removal ONLY | themagictool |
| Valeria Protocol | free | E22 EXCLUDED from device list | github Maikyxd/val-protocol |
| mtkclient | free | No — e-fused | XDA |

**Verified conclusion: NO tool claims or demonstrates bootloader unlock or root for XT2239.
FRP/reset/MDM is all that exists. Any seller offering "root for Moto E22" is selling a fake.**

### Pricing

- UnlockTool: ~$16–21 / 3mo, ~$24–31 / 6mo, ~$40–50 / 12mo.
- TSM Tool Pro: $14 / 3mo, ~$25 / 6mo, $34 / 12mo.
- Chimera: $99.90–189.90/yr + credits + ~$189.90 USB authenticator.
- Octoplus FRP: $65 dongle / $69 1-yr digital / $25 renewal.
- UMT: dongle ~$35–65 + yearly activation.
- No per-device price exists for XT2239 unlock because no tool sells one.

### Risks

- **Hard-brick**: wrong/patched lk or preloader on an e-fused device with no valid auth file =
  NO recovery path (STATUS_ERR C0010001, mtkclient #229). UMT warns "may brick if wrong lk";
  kaeru warns seccfg must be unlocked first or brick risk.
- eFuse: FRP/seccfg writes don't blow fuses (already blown on E22). AVB anti-rollback can make
  downgrades permanently impossible. Warranty void once lk/vbmeta/boot touched.
- Data wipe on unlock (fastboot flow).
- **Cracked tools = malware (verified)**: fake Unlock_Tool_5.8.exe is a Vidar infostealer
  (Joe Sandbox); crack loaders score 7/10 with process injection/anti-debug (Triage). Even
  official UnlockTool is flagged "Riskware/UnlockTool" (FortiGuard) — root cert + unsigned
  kernel drivers. Only official installers, expect AV alerts.
- Legitimacy: grey market; IMEI repair illegal in many jurisdictions; FRP bypass exists to
  service stolen phones (sellers disclaim "educational/repair purposes only").

### Community results 2024–2026

- **Unlock/root: ZERO documented successes** (XDA threads Oct 2023, Dec 2023, Jan 2024, May 2024,
  Aug 2024 — mtkclient + fastboot both fail, "no way to unlock, at least not for now").
- **FRP via paid tools: confirmed repeatedly** (UnlockTool BROM FRP on E22, TSM promo E22i
  XT2239-19 FRP via preloader).
- **MDM removal: confirmed** (TheMagicTool).

### Bottom line

1. Paid tools for XT2239 = FRP/factory-reset/MDM only. No BL unlock, no root, verified across
   every vendor changelog.
2. Technical reason: e-fused BROM (no public exploit) + preloader DA access only + no
   Valeria/kaeru lk patch for this model.
3. "Root without unlock" is a myth on Android 12 A/B (AVB re-verifies; Orange State ≠ unlock).
4. Legit paid ops for this phone: FRP (~$14–50 license or ~$10–30 remote job). Nothing else.
5. For a brick-averse single-phone owner: don't pay for "unlock/root" services (fraudulent),
   don't attempt lk/preloader writes with a wrong DA. Honest answer for performance: different phone.

## 7. Guardrails (user constraints)

- User's phone is their **only phone** — brick-averse.
- Explicit constraint: **no flashing or modification of the device** until approved
  (`no flashees ni modifiques el dispositivo aun`). All verification above was read-only.
- DSU install writes only a virtual image under `/data` (removable) — but confirm with
  the user before attempting.

## 8. Related docs

- `records/DEVICE.md` — bangkk / XT2347-1 (G84 5G): the OFFICIALLY unlockable family
  this repo's tool targets (same vendor, opposite unlock story).
- `records/ZTE-UNLOCK-RESEARCH.md`, `records/UNISOC-PLAYBOOK.md` — other families.
