# LG LM-G910HM (Velvet 4G / caymanslm) — FRP Clear via EDL 9008 + Signed Firehose

**Device** : LM-G910HM (Velvet **4G**, NOT 5G) · Snapdragon 845 (SDM845) · UFS · board `caymanslm`
**Sahara ID** : HWID `0x0008b0e100310000` (MSM `0x0008b0e1`, OEM `0x0031`) ·
  PK_HASH `0x1030cd12ce708f29d6914d7529df75149d8ef91c27daf0e1f84b90f4b707329a` ·
  PBL serial `REDACTED_SERIAL` (USB iSerial `REDACTED_SERIAL`)
**State**  : ✅ **COMPLETED 2026-09-15** — `frp` erased via EDL, readback verified all-zeros,
  device rebooted to setup wizard, new Google account accepted (FRP gone).

---

## 1. Mode identification (do this first, every time)

| Mode | `lsusb` | Screen | Tooling |
|---|---|---|---|
| LG Download Mode (LAF) | `1004:633a` LGE | Firmware Update | LGUP / LG UP KDZ flash — **cannot clear FRP** |
| EDL 9008 (target) | `05c6:9008` Qualcomm QDL | Black, no logo/LED | Sahara/Firehose only |
| EDL 9008 mis-captured | `05c6:9008` but `USBError(16) Resource busy` | Black | Host lost it to a VM — see §4 |

No `/dev/ttyUSB*` or `/dev/ttyACM*` in EDL is **normal** (raw bulk, `Driver=usbfs`).
Empty `adb`/`fastboot` in EDL is **normal**.

## 2. Enter EDL 9008 (button dance, no disassembly)

USB plugged to host, then: hold `Vol Down + Power` until screen goes fully black
(ignore 4-3-2-1 countdown), **keeping them held** rapidly tap `Vol Up` 5–10×.
Takes 3–5 tries; <1s timing window. Verify with `lsusb | grep 05c6:9008`.

## 3. Loader selection — THE critical step (generalizes to all 9008 families)

1. Run Sahara hello with **any** loader to read `HWID` + `PK_HASH` (read-only, safe).
2. Pick the loader whose filename matches **both**: bkerler `Loaders/<OEM>/<hwid>_<pkhash[0:16]>_fhprg.bin`.
3. This case: `Loaders/LG/0008b0e100310000_1030cd12ce708f29_fhprg.bin`
   (ELF aarch64, 666737 B, signed by LG).
4. **Unsigned/generic loaders get rejected**: Sahara upload starts, `64-Bit mode detected`,
   then the device USB-resets (`USBError(19)`, re-enumerates with a new Dev number).
   Symptom ≠ cable fault — it means wrong signature. Re-enter EDL and use the signed loader.
5. Never use a cross-SoC loader (e.g. Velvet-5G SM7250 `.elf` on SD845) — incompatible.

## 4. Host environment (Linux, validated)

- PyPI `edlclient` was **unavailable** (`from versions: none`) → clone `github.com/bkerler/edl`
  + submodule `Loaders`, `pip install colorama docopt pyusb pyserial lxml requests
  pycryptodome pycryptodomex` in a venv (here: `~/velvet-venv`, repo at `~/bkerler-edl`).
- `/tmp` was at 81% quota → keep venv, loader copies, and backups on `$HOME`, not `/tmp`.
- **VirtualBox stole the device**: VM `scriptOS` had Captured `05C6:9008` (check
  `VBoxManage list usbhost`, `Current State: Captured`). Fix:
  `VBoxManage controlvm <vm> usbdetach <uuid>`. Re-check after every re-plug.
- Phone USB flaps on entry (Dev 017→020→021→022 observed); wait for the Dev number to
  hold still ~30 s (`for` loop over `lsusb`) before the handshake, don't touch the phone/cable.

## 5. Procedure (exact commands)

```bash
L=$HOME/bkerler-edl/Loaders/LG/0008b0e100310000_1030cd12ce708f29_fhprg.bin
cd ~/bkerler-edl

# a. Sahara hello + GPT map (read-only). Confirm SDM845 + PK_HASH match §3.
~/velvet-venv/bin/python edl.py printgpt --loader=$L --memory=ufs | tee ~/velvet-edl/printgpt.txt

# b. Backup identity + target partitions BEFORE any write (all exit=0, sizes = GPT lengths).
for p in modemst1 modemst2 fsg ftm persist misc frp; do
  ~/velvet-venv/bin/python edl.py r $p ~/velvet-edl/backup/$p.bin --loader=$L --memory=ufs
done
# ftm 32 MB, persist 32 MB, frp/fsg/modemst1/modemst2 2 MB each, misc 1 MB

# c. Erase FRP (this build uses `e`, not `erase`).
~/velvet-venv/bin/python edl.py e frp --loader=$L --memory=ufs
# expect: "Erased frp starting at sector 6 with sector count 512."

# d. Verify: read back, must be all zeros.
~/velvet-venv/bin/python edl.py r frp /tmp/frp_verify.bin --loader=$L --memory=ufs
tr -d '\0' < /tmp/frp_verify.bin | wc -c   # expect 0

# e. Reboot (USBError(19) + disappearance from lsusb = success, it rebooted).
~/velvet-venv/bin/python edl.py reset --loader=$L
```

## 6. GPT map (UFS, from `printgpt.txt`, 155 lines)

- LUN0: `p_persist_lg`, `persist` (0x2000000), `misc` (0x100000), `ftm` (0x2000000),
  `userdata` (0x1819754000)
- LUN5: `modemst1`, `modemst2`, `fsg` (2 MB each)
- **LUN6: `frp` — offset 0x6000, length 0x200000 (sector 6, 512 sectors)**

## 7. Result & fallback ladder

- ✅ `frp` erased → setup wizard accepted a new Google account, no prior-account prompt.
- If FRP had persisted: next rung is erasing `userdata` too (full wipe); identity
  partitions already backed up, so IMEI/EFS restore is possible.
- SamFW FRP Tool was evaluated and **rejected** for this family: Velvet not in its LG EDL
  support list (G5–V60/Q6 only), LAF mode can't Remove FRP, and official-vs-cracked
  supply-chain risk (Vidar stealer in cracked copies). Native `edl.py` + signed loader is
  the reproducible path.

## 8. Artifacts

- `~/velvet-edl/printgpt.txt` — full GPT
- `~/velvet-edl/backup/{modemst1,modemst2,fsg,ftm,persist,misc,frp}.bin` + per-partition logs
- `~/velvet-edl/prog_sdm845_firehose_ddr.elf` — generic OneLabs fallback (rejected by PBL, kept for reference)
- Loader of record lives in `~/bkerler-edl/Loaders/LG/0008b0e100310000_1030cd12ce708f29_fhprg.bin`
