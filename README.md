# holi-frp

Guided CLI + GUI tool for owner-authorized Motorola bootloader unlock and FRP
(Factory Reset Protection) handling, targeting the `bangkk` / XT2347-1
(Moto G84 5G) device family.

## Safety notice

FRP and bootloader-unlock tools operate on hardware you own. Only use this
tool on devices you have explicit authority to unlock and reset.

- The bootloader unlock wipes all user data and cannot be undone on some
  devices (bangkk cannot be re-locked).
- Flash / erase / wipe operations can permanently damage the device if
  performed incorrectly. Follow the printed guidance exactly.
- The tool prints guidance only - it never executes flash or wipe commands
  on your behalf. You run the commands yourself, after confirming the device.

## Requirements

- Python >= 3.11
- `adb` and `fastboot` available on `PATH`
- A Motorola device with an unlockable CID (for bangkk / XT2347-1, CID
  `0x0032`) and an enabled Motorola Privacy / unlockable bootloader
- Runtime dependencies: `rich`, `PyYAML` (GUI additionally needs `PySide6`)

## Install

Install from the project root (hatchling build backend):

```bash
pip install -e .
```

The package is also directly importable and runnable:

```bash
python -m holifrp
```

If you use `hatch` or `uv`, both work with the same `pyproject.toml`:

```bash
hatch env create && hatch run holi-frp --help
# or
uv pip install -e .
```

## Usage

Two entry points are installed (see `pyproject.toml`):

- `holi-frp` - the guided CLI wizard
- `holi-frp-gui` - the PySide6 supervisor console

### CLI

```bash
holi-frp start                 # run the guided FRP-recovery wizard
holi-frp start -s <SERIAL>     # target a specific device (required when >1 attached)
holi-frp start --models <PATH> # use an alternate models.yaml registry
holi-frp gui                   # launch the embedded-console GUI
holi-frp --version             # show version
holi-frp -h, --help            # show help
```

Exact option surface (from `holifrp/cli.py`):

| Flag | Meaning |
| --- | --- |
| `start` | Run the guided FRP-recovery wizard |
| `gui` | Launch the embedded-console GUI |
| `-s, --serial <SERIAL>` | Target device serial (required when >1 device attached) |
| `--models <PATH>` | Alternate `models.yaml` registry |
| `--version` | Show version |
| `-h, --help` | Show help |

### GUI

`holi-frp-gui` opens a supervisor console for a repair-shop technician. It
embeds a live read-only console, runs the wizard on a background thread, and
provides an adb/fastboot command runner with a denylist (dangerous commands
require an explicit confirmation dialog).

## Workflow summary

The wizard is stateless: every step re-probes the device and prints the exact
next action. It never executes destructive commands.

1. **Probe state** - `DeviceProbe` detects the current device state over
   `adb devices` / `fastboot devices` (OS, recovery, sideload, fastboot,
   fastbootd, absent, ambiguous, wrong device).
2. **Registered-serial gate** - the attached serial is checked against the
   `registered_serials` allowlist in `models.yaml` (default: `ZY32HTHCBZ` +
   the `REGISTERED_SERIAL` fallback pin). A serial that is not on the
   allowlist is reported as `UNREGISTERED`: the wizard refuses to print
   destructive guidance unless the technician explicitly confirms that exact
   unit is authorized. A serial that is pinned (mismatch) is refused outright
   (`WRONG_SERIAL`).
3. **Owner gate** - a verbal confirmation that the device owner is present and
   authorizes the procedure (recorded to the job ledger).
4. **Unlock branch** - if the bootloader is already unlocked
   (`fastboot getvar securestate` reports `flashing_unlocked`), the portal
   flow is skipped and the wizard proceeds directly to reflash / FRP guidance.
   Otherwise it runs the official Motorola portal unlock flow (below).
5. **Reflash / FRP guidance** - guided, print-only instructions for a clean
   LineageOS (or /e/OS) install, a stock CFC reflash via fastbootd, the
   Magisk root + `dd` wipe of the `frp` partition, and verification. Per-step
   destructive commands are confirmed; the registered-serial gate is checked
   again before any flash guidance is printed.

## Official Motorola portal unlock flow

When the device is still locked, the wizard guides through the official
unlock (see `moto-unlock-FRP-RUNBOOK.md`):

1. `fastboot oem get_unlock_data` - collect the 5 hex fragments.
2. The wizard assembles the `#`-separated unlock string and prints the
   Motorola portal URLs (eligibility check + unlock request).
3. Submit the unlock URL in a browser; wait for the emailed 20-character
   `UNIQUE_KEY`.
4. Run `fastboot oem unlock <UNIQUE_KEY>` on the device.
5. The bootloader unlock wipes userdata, clearing the FRP keystore so a new
   or different Google account can be set up.

## Advanced: verified FRP bypass (Runbook Step C)

For a device stuck at Google verification, the verified workflow (executed
successfully on ZY32HTHCBZ, documented in `moto-unlock-FRP-RUNBOOK.md`) is:

1. **Clean LineageOS (no GApps)** - via recovery `adb sideload`
   (`lineage/lineage-23.2-20260731-nightly-bangkk-signed.zip`), then factory
   reset. A GApps-free ROM removes the Google-verification / FRP screen at
   boot.
2. **Root with Magisk** - `adb install` Magisk v30.7, patch `boot.img` in the
   app, `fastboot flash boot` the patched image.
3. **Block-level FRP wipe** (needs root) - zero the `frp` partition so the
   persistent Google FRP flag is cleared:

   ```bash
   # backup first
   su -c 'dd if=/dev/block/by-name/frp of=/sdcard/frp_backup.img bs=512 count=128'
   # wipe the flag
   su -c 'dd if=/dev/zero of=/dev/block/by-name/frp bs=4096 count=128 && sync'
   # verify all zeros
   dd if=/dev/block/by-name/frp bs=1 count=8 | od -c
   ```

   Note: `fastboot erase frp` is blocked by the bootloader; the userspace
   `dd` wipe is the working method. Signing into any Google account re-arms
   FRP to that account - wipe while no account is signed in.

4. **Optional: GApps** - reinstall MindTheGapps 16.0.0 via recovery
   `adb sideload` after the FRP wipe.

### Known dead-ends (do not repeat)

- `fastboot update <zip>` fails - the Lineage zip is a `payload.bin` OTA
  package, not a fastboot image set.
- `fastboot erase frp` is blocked by the bootloader (`Permission denied`)
  even when unlocked.
- payload-dumper-go / `go` / pip payload extraction is not reliably available
  - use recovery `adb sideload` instead.

## Registering a new device (registry backfill)

The registry is deliberately conservative. To authorize a new physical unit
(or onboard a new model family), capture its identity first, then add it to
`holifrp/models.yaml`.

**Reading the device identity:**

```bash
# OS / booted Android
adb getprop ro.product.device        # codename, e.g. bangkk
adb shell getprop ro.build.product
adb shell getprop ro.boot.product.hardware.sku   # variant, if present

# Bootloader (fastboot) - identity + attestation fields
fastboot getvar product              # product short name
fastboot getvar serialno             # physical serial
fastboot getvar securestate          # flashing_unlocked / locked
fastboot getvar cid                  # 5-char CID
fastboot getvar snapshot-update-status   # virtual-A/B pending state
fastboot getvar version-bootloader   # bootloader family (aboot / uefi)
```

**Adding a unit already covered by a model entry:** append the serial to the
top-level `registered_serials:` list in `models.yaml`. That unit then inherits
the model's tier / CID / erase-list. Leaving a serial out means it is treated
as `UNREGISTERED` and requires the explicit per-device confirmation.

**Adding a new model:** add a `models:` entry with `codename`, `models`
(handset model ids), `marketing`, `soc`, `cid`, `tier`, `boot`,
`bootloader_family`, `layout`, `unlock_flow`, `regions`, and
`erase_list_on_reflash`. Never guess these - read them from a real device via
the commands above. Cross-flashing between codenames bricks the device, and
downgrading below a published build triggers rollback-index failure, so a
new-model entry must come from a device actually in hand.

## Project layout

```
holifrp/
  __init__.py      version
  cli.py           holi-frp entry point (argparse)
  device.py        device state probing, DeviceState, REGISTERED_SERIAL pin
  firmware.py      checksum verification + rollback-index helpers
  gui.py           holi-frp-gui PySide6 supervisor console
  portal.py        Motorola portal URL builders, UNIQUE_KEY validation
  registry.py      models.yaml loader (bangkk tier 1, CID 0x0032)
  wizard.py        stateless guided wizard flow
  models.yaml      per-device registry (tiers, CIDs, erase lists)
tests/             pytest suite (device, wizard, portal, registry, firmware)
records/           device profiles, playbooks, coverage notes, unlock-data ledger,
                 plus FRP case files for other families (LG Velvet EDL 9008,
                 Moto E22, Samsung A52 5G, ZTE Blade A34)
moto-unlock-FRP-RUNBOOK.md   authoritative verified workflow documentation
.openaxe/          moto-frp skill + holi-agent definition
pyproject.toml     hatchling build, ruff + pytest config
```

## Testing

```bash
python -m pytest
python -m ruff check holifrp/ tests/
```

Ruff is configured for line-length 100 and Python 3.11.

## Repository

Work happens on branch `dev` (default branch `main`), remote `origin` at
`github.com/dressedinblack5/holi-frp`.
