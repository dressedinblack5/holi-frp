# UNISOC/Spreadtrum Device — Future Unlock Playbook

> **Purpose:** When any Unisoc-powered device arrives, use this instead of re-deriving everything.
> **Case-example:** ZTE Blade A34 (P963F94, serial REDACTED_SERIAL) — see `records/ZTE-UNLOCK-RESEARCH.md` + `records/DEVICE-ZTE-P963F94.md` for the full case trail (2026-08).
> **Outcome of that case:** FRP/bootloader unlocked externally by **Best Flash Tool (BFT) v1.7 (BossV)** after our in-house spd_dump campaign exhausted read-only options. Zero writes were ever performed by our toolchain.

---

## 0. New-device triage checklist (run in order)

1. **Identify** — `lsusb` VID/PID, fastbootd `getvar all`, `adb devices`. Learn PID map of the unit (below). NEVER flash anything until identity is confirmed.
2. **Lock state** — `fastboot getvar unlocked` / `secure`. UNISOC bootloader fastboot is usually a stub (empty getvars, `unknown cmd.` for all oem).
3. **Download-mode reachability** — can the unit enter `1782:4d00` (U2S Diag / "Sprd Gadget Serial")? With `spd_dump --wait` it is catchable even in a short window.
4. **Read everything first** — run `backup-frp.sh`/`backup-zte-parts.sh` variants to capture persist + candidates before any write. Keep GPT table (`partition_list` XML).
5. **Decide FRP target** — see §3. Escalation ladder: persist-erase (guarded) → userdata/e → BFT/commercial.
6. **NEVER** write until: backup exists AND user explicitly says go AND script gate passes AND device at fresh `1782:4d00`.

---

## 1. Toolchain (local, repo `unisoc-tools/`)

| Piece | Where | Notes |
|---|---|---|
| `spd_dump` | `unisoc-tools/bin/spd_dump` | built (commit d24c21a) from TomKingZero/spreadtrum_ash; hardcoded VID 1782 PID 4d00; Linux-native |
| FDL1/FDL2 | `unisoc-tools/fdl/fdl1-dl.bin` (0x5000), `fdl2-dl.bin` (0x9efffe00) | 32-bit vAB ZTE set; v40 (861,540B Jun-2024) = 64-bit alt if flaky |
| exec payload | `custom_exec_no_verify_4ee8.bin` | MUST sit in spd_dump CWD (fopen basename); sc9863a exec_addr 0x4ee8 |
| udev | `50-unisoc.rules` + `install-udev.sh` | 1782:4d00→/dev/unisoc-brom; MODE 0666 GROUP plugdev; install needs sudo once |
| Read script | `backup-frp.sh` (persist), `backup-metadata.sh`, `backup-zte-parts.sh` | read-only; end with `reset` |
| **Guarded erase** | `erase-frp.sh` | triple-gated (backup exists + `yes` arg + typed ERASE + `check_part` first); leaves device in download mode on fail |
| Backups | `unisoc-tools/backup-zte/` | persist.bin 2MB + partitions.xml (69 rows) from A34 case — useful reference |

**Known-good recipe (one session):**
```
spd_dump --wait=300 exec_addr 0x4ee8 fdl fdl/fdl1-dl.bin 0x5000 fdl fdl/fdl2-dl.bin 0x9efffe00 exec
         path backup-zte partition_list backup-zte/partitions.xml read_part persist 0 0xffffff persist.bin reset
```

## 2. Handshake physics (learned the hard way — read BEFORE trying)

- Device matches VID/PID 1782:4d00 HARDCODED. Kernel must not claim the interface (udev rule handles).
- **FDL1 handshake is flaky (~50%)**; fails with `usb_recv failed: LIBUSB_ERROR_TIMEOUT` + 5× `CHECK_BAUD FAIL` + "wrong command or wrong mode reboot POWER+VOL_UP 7-10s". Not fatal — device is untouched.
- **FAILED sessions WEDGE the port** until a FRESH physical re-enumeration (new USB Device number). Re-running against the same stale port fails forever. The phone often re-enums itself on a ~20s MTP↔download cycle → **chase loops** (detect new Device number, reconnect, retry) work.
- Start-of-session: `wait` seconds; run as root/have udev; `--kick` = boot_diag→dl_diag (rarely needed; device usually boots straight to dl).
- Some ZTE FDL1/FDL2 are model-specific ("not very universal", issue #214) → if handshake is fine but lane breaks mid-transfer, try the other FDL arco (32 vs 64 bit, A52 vs Voyage-40se).

## 3. FRP on UNISOC — where it actually lives

- **No `frp` GPT partition on ZTE P963F94** (verified 69-table: no frp).
- Vendor/commercial tools ("Erase FRP (persist)") target the **`persist` partition flag** on this family (SC7550-era; ResearchDownload/UMT/NCK/Unlock-Tool/Eft logs on P963-family). persist was 99.9% **empty** on the A34 — the flag isn't a Google credential block.
- AOSP FRP magic 0x2014/0x2015 was NOT found in ANY partition we dumped (persist/ztepersist/ztcfcg/miscdata/misc/prodnv/metadata/l_runtimenv1 — all read, all clean of credential data). On A13 FBE the Google credential can live in **userdata** crypto region → that's the last resort but was not reachable in the short window (54GB, head-of-window flake).
- So the effective route for these UNISOC ZTE devices = **erase persist via guarded spd erase OR commercial tool (BFT et al.)**.

## 4. Commercial-tool fallback (per earlier) — BFT

- BFT = Best Flash Tool v1.7 by BossV (Miracle Team) — free+trial login (TrialUser), Windows; sends its own authorized FDL pair and a "Reset FRP" verb. It is what actually **unlocked the A34** in this case (user report: "best flash tools worked and unlocked device"). Greyware-adjacent: data.bin is an AES-encrypted 7z, VMProtect-packed, 7/26 AV flags ("spyware" per HybridAnalysis) — run in a disposable VM. Per-model list lacks A34 but the SC9863A SoC-profile entry matched.
- Alternative at higher price/risk: needrom/LionRome stock PAC + SPD ResearchDownload for reflash/recovery.

## 5. Guardrails (do not violate)

1. **No write commands** (`w`, `e`, `erase_part`, `erase_all`, `repartition`, `flush`) outside the guarded scripts. Only `erase-frp.sh` may write, and only after its 3 gates.
2. Always read+backup the partition you plan to modify first.
3. End testing sessions with `reset` or leave device in download; never in a wedged unknown.
4. Device must be at **fresh 1782:4d00** (new Device num) for every attempt.
5. Do not commit with bft files; repo stays untracked on these.