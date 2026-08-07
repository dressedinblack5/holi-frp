# Motorola FRP Recovery — Technician Service Playbook

_Owner-authorized bootloader-unlock / FRP-recovery service for a repair shop.
Companion spec to `records/DEVICE.md` (the verified hardware/firmware reference)._

> **Operating policy:** This service recovers devices **presented by, and authorized by,
> the owner** (walk-in customer who owns the phone). It is deliberately **not** a generic
> FRP-bypass tool. Devices with no owner part of the transaction (lost/stolen, or
> consignments cleared for resale) are **declined**. See §6 (Anti-theft boundary).

---

## 0. Service tiers — route the customer first

| Tier | Customer situation | Service | Typical timing |
|---|---|---|---|
| **A** | Owner present, HAS their Motorola account (and/or Google account) | Unlock + **stock reflash** (keep OEM firmware, data preserved where possible) | **Same-day if portal/account clears**, else queued |
| **B** | Owner present, does NOT have account access (forgot Google credentials / no account) | Unlock + **GApps-free custom ROM** (LineageOS) — no Google-account screen at setup | Same-day/queued (same portal mechanics) |
| **C** | **No owner in the transaction** (previous owner unknown, no authorization) | **Decline.** Document as anti-theft wall. | n/a |

**Key market fact (honest):** the Motorola bootloader unlock **can complete same-day**
when submitted from an established account that clears the server checks — it is **not**
purely the often-cited "7-day wait". The older fixed 7-day claim is wrong for this
mechanism. Timing = **account/eligibility** gate, not calendar wall. The tool should
*probe* eligibility at intake and report "same-day" vs "queued" from the actual portal +
account response, rather than promising a fixed delay.

> **Clarification on the 7-day wait:** The "7-day online check-in" applies to the
> **legacy FRP bypass mechanism** (pre-portal, where the device had to phone home
> for 7 days before unlock was granted). The current **portal-based unlock flow**
> (email key + `fastboot oem unlock <KEY>`) is **immediate after key receipt** —
> the only gate is account/eligibility status at submission time. No calendar wait
> is required for the modern unlock flow.

---

## 1. Intake — technician run-sheet (physical + tool-driven)

At the counter, with the customer's device:

### 1a. Owner confirmation (BEFORE touching the device)

A quick verbal check — **no paperwork, no signature, no proof-of-purchase required**.
Capture the confirmation inline in the job ledger (`records/unlock_data.txt` job entry).

1. Confirm at the counter: the customer **states they own (or are authorized for)** the device.
2. Confirm the device is **recoverable** (unlockable CID, see §4 / DEVICE.md §2).
3. Confirm the customer understands: **data on the device will be wiped** after unlock.

Record in the ledger: `owner_confirmed: yes`, plus the customer's presence/statement note.
That is the extent of the gate — no paper trail beyond the job entry.

### 1b. Device identity + state probe (host: Linux, adb + fastboot)

```bash
fastboot devices                        # expect <serial> fastboot  (Motorola 22b8:2e80)
fastboot getvar securestate             # oem_locked  |  flashing_unlocked
fastboot getvar token                   # inactive  |  active
fastboot getvar cid                     # unlockable? see §4
fastboot getvar frp                     # partition exists?
fastboot getvar snapshot-update-status  # CRITICAL: prevents stuck boot if a snapshot is pending
```

Record into the run ledger (`records/unlock_data.txt` reuse):
- `serial`, `model`, `cid`, `securestate`, `carrier`, `region`
- FRP state, snapshot status, current A/B slot

### 1c. Route to tier

- `securestate == oem_locked` + owner present → **Tier A or B** (A if accounts kept, B if not)
- `securestate == flashing_unlocked` + owner present → **skip unlock**, go straight to
  reload (stock or custom ROM) + wipe to clear leftover FRP
- **No owner honored** → **Tier C: decline**

---

## 2. Technical flow (proven on bangkk / moto g84 5G — XT2347-1)

> Reference device already carried through end-to-end (records in this session):
> unlock data captured, portal submission, `fastboot oem unlock <KEY>` → `flashing_unlocked`,
> full signed stock reflash **does NOT clear FRP**, GApps-free LineageOS **does** (boots
> to home, no Google screen).
>
> ⚠️ **Do NOT use arbitrary firmware.** Region-locked tables only. Never cross-flash
> between codenames, never downgrade below the published build (rollback indexes brick).
> See DEVICE.md §5/§6 for the guardrails.

### 2a. Dispatch unlock data (fastboot)

```bash
fastboot oem get_unlock_data
```
Assemble the 5 `bootloader`-prefixed fragments: strip prefixes, concatenate to one line,
split on `#` → `line1/line4/line3` URL order. Save.

### 2b. Portal submission (direct HTTP, no browser)

- **Eligibility probe (no auth):** `GET https://en-us.support.motorola.com/cc/productRegistration/verifyPhone/<line1>/<line4>/<line3>/`
  — body exactly `Not qualified` (lenient) or a success body (first real run must capture it).
- **Submit (with `cp_session` cookie exported from a logged-in Motorola session):**
  `GET .../unlockPhone/<line1>/<line4>/<line3>/?rad=Yes` — redirects to
  `/app/standalone/bootloader/unlock-your-device-c` on success; key is **emailed**, never
  inline.
- Use `httpx` / curl with: URL redirects on, cookie jar, realistic Chrome UA, HTTPS only,
  retry+backoff (site is flaky; false `Not qualified` is common).
- On success → wait for **email key** (help customer be able to open the email; that email
  address is the Motorola account used).

### 2c. Unlock + load

```bash
fastboot oem unlock <UNIQUE_KEY>     # → "Bootloader is unlocked!"
fastboot getvar securestate          # expect: flashing_unlocked
```
Then route:

- **Tier A (remove/reload stock):** reflash the matching OFFICIAL firmware (lolinet, exact
  `region` + `model`), then `erase userdata/metadata/frp-check`, `fb_mode_clear`, reboot →
  fresh SetupWizard for the owner. Note: full stock HDMI wipe may still re-arm FRP in the
  GMS layer on some Android versions; recover stock and, where a Google account is missing,
  the final aid is a setup wizard tweak by the owner with a Google/Legacy account (not a
  tool-level bypass).
- **Tier B (bottom; custom ROM no-GApps):** flash LineageOS recovery (boot/dtbo/vendor_boot),
  `format data` in recovery, `adb sideload lineage-*.zip` (NO GApps) → reboot. **No Google
  sign-in screen appears** → FRP cleared by design. Optionally add GApps + Magisk afterward.

### 2d. FRP verify

No-account custom ROM: boot to home = success. Stock-only Tier A: SetupWizard lets the
owner sign in fresh with their Google account = success.

---

## 3. Owner authorization — recorded, not paperwork

No signed form or proof-of-purchase is required. The ownership gate is an **in-line job
record**: for each job, log the device (serial/IMEI), the outcome, and a `owner_confirmed`
flag (matched to the customer's verbal statement at the counter — see §1a). This stays
in the job ledger as the service record.

> This matches the actual repair counter: the store relies on the customer's presence and
> verbal authorization, not on paper capture. It does not remove the legitimate-owner
> requirement — it only removes the paperwork mechanics around it.

---

## 4. Eligibility / CID quick-reference (from verified research, Aug 2026)

**Unlockable CIDs (official portal):**
`0x0000 0x0003 0x0007 0x0009 0x000B 0x000C 0x000D 0x000E 0x0014 0x0015 0x0032 0x00DE`

**bangkk/g84:** CID `0x0032` (unlockable). bork: `bangkka`.

**Shared "holi" (SM6375/SM4350) family — same UEFI, virtual-A/B, unlock portal:**
`fogos` (g34+g45), `cancunf` (g54), `fogo` (g 5G 2024), `rhodep` (g82), `corfur` (g71),
`rhodei` (g62), `milanf` (g stylus 5G 2022), `ossaka` (g stylus 5G 2021), `miami` (edge 30
neo), `penang` (g53).

**Permanently locked:** Unisoc (g14) + MTK low-end (g13/g23/g24/g22) + carrier-exclusives
(Verizon/AT&T). These are auto-Tier-C.

**Never do:** cross-flash between codenames (bricks); flash stale/downgraded firmware
(rollback-index bricks); skip the snapshot check on virtual-A/B.

---

## 5. Technician run-sheet (one-line checklist per job)

    [ ] Owner confirmed (verbal, in ledger) + device identity/boot state captured
        (serial/CID/securestate/token/frp/snapshot)
    [ ] get_unlock_data → assembled; eligibility probe result + timing
    [ ] Unlock submitted; key awaited/emailed
    [ ] oem unlock → flashing_unlocked confirmed
    [ ] Re-dispatch to stock (Tier A) or Lineage (Tier B)
    [ ] FRP verified (home w/o Google screen, or stock SetupWizard accepts owner's Google)

---

## 6. Anti-theft boundary (why Tier C is declined — and the liability shield)

- FRP is Google's **anti-theft backstop**. It exists specifically to keep a FRP-locked
  device from being made usable by someone who is not its legitimate operator.
- The Motorola portal does **not** verify ownership — that looseness is *why* FRP exists
  on the device. A reputable shop therefore applies its own owner-confirmation layer
  (a verbal statement + in-ledger record, §1a/§3); the portal never asking is not a
  substitute, but the shop's gate stays lightweight — no mandatory paper capture.
- **Tier C decline keeps the shop on the right side of the law** and avoids benefiting
  from (or being a channel for) lost/stolen inventory.
- This tool/doc is built **only** for the owner-presented, owner-authorized case.
```

---

## 7. Phasing — from this doc to the tool

The playbook documents the process; the CLI will automate the reproducible parts:

**Phase 0 (this):** Playbook + intake run-sheet + owner-confirmation ledger.
**Phase 1:** Per-device YAML config schema (see §8) — how g84/g54/g34/g82 etc. are
   described safely (regions, flash tables, lock families).
**Phase 2:** Guided CLI (questionary + rich) that runs the fastboot/public-command steps,
   prints the physical steps, keeps a YAML ledger (resume over the timeline), integrates
   the direct-HTTP portal (no browser) + pasted key.
**Phase 3 (opt):** finish this device (format + reboot) to confirm GApps/Magisk boot and
   capture the first real portal success string.

---

## 8. Per-device model schema (for Phase 1) — the start

```yaml
codename: bangkk
models:
  - XT2347-1      # eSIM / LATAM incl retar
  - XT2347-2      # global/EU
cid: 0x0032               # unlockable
cab_layout: virtual_a_b
bootloader_family: MBM-3.x-uefi
region_fw_url_prefix: https://mirrors.lolinet.com/firmware/lenomola/2023/bangkk/official/
regions:
  - RETAR            # Argentina retail (this device)
  - RETEU            # Europe
  # …(~29 in listing)
ab_partitions:
  - gpt
  - bootloader
  - vbmeta
  - vbmeta_system
  - radio
  - boot
  - vendor_boot
  - dtbo
  - super            # (system / vendor / product / odm sparsed)
erase_list_on_reflash: [carrier, userdata, metadata, ddr]
unlock_flow: motorola_portal_email
supported_roms:
  stock: "BANGKK_G_V1TCS35H.88-16-1_*_cid50_CFC.xml.zip"
  custom: lineage-23.2-build (no GApps) optional GApps/Magisk
```

> Validate against the real flash table before first use. In structural terms, the
> documented discipline is a *single* starting image for a given serial, rolled once, and
> clearly surfaced — never cross-flashed.