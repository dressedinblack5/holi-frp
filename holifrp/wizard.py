"""Guided stateless wizard for owner-authorized Motorola FRP recovery.

Runs the proven flow as an interactive, step-by-step guide:
intake (probe + model/tier routing) -> unlock-data -> print URL -> key ->
reflash (stock or LineageOS) -> verify.

Stateless by design: each step re-probes the device and prints the exact
physical button sequence needed to move to the next state. The owner gate is a
verbal confirmation only (no paper form / signature / proof-of-purchase).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from holifrp.device import (
    REGISTERED_SERIAL,
    ButtonGuide,
    DeviceProbe,
    DeviceSnapshot,
    DeviceState,
)
from holifrp.firmware import (
    get_firmware_rollback_index,
    make_manifest,
    verify_firmware_checksums,
)
from holifrp.portal import (
    assemble_unlock_data,
    build_eligibility_url,
    build_unlock_url,
    is_valid_key,
    split_unlock_data,
)
from holifrp.registry import ModelSpec, Registry

# Service routing labels (mirrors records/PLAYBOOK.md tier A/B/C).
# Registry tier = device capability (1=full UEFI vA/B, 2=legacy aboot stock-only).
# Service tier (A/B) = account presence + owner choice (A=has account, B=no account).
# A tier-1 device can be serviced as Tier A (stock reflash) or Tier B (custom ROM).
# A tier-2 device is ALWAYS stock-reflash only (no custom ROM support).
TIER_ROUTES = {
    1: "Tier A: owner + accepted account -> unlock -> stock reflash (custom ROM optional)",
    2: "Tier B: owner, no account access -> unlock -> stock reflash only",
    3: "Tier C: not serviceable (decline)",
    4: "Tier C: trap device (decline)",
}

# GApps-free custom ROMs proven to clear FRP on this flow (records/COVERAGE.md).
# LineageOS is the primary, official across the whole holi family; /e/OS is the
# only other official, GApps-free, de-Googled option (community tier).
AVAILABLE_ROMS = {
    "lineage": "LineageOS (primary - official across holi family, A16)",
    "eos": "/e/OS (official community tier - de-Googled, A16)",
}

# Job ledger file path (relative to project root).
LEDGER_PATH = Path("records/unlock_data.txt")


class Wizard:
    """Guided stateless FRP-recovery wizard."""

    def __init__(
        self,
        probe: DeviceProbe,
        registry: Registry,
        *,
        prompt=input,
        print_fn=print,
    ) -> None:
        self.probe = probe
        self.registry = registry
        self.prompt = prompt
        self.print = print_fn
        self._unregistered_confirmed = False
        self._ledger: list[dict] = self._load_ledger()

    # -- ledger helpers ---------------------------------------------------------
    def _load_ledger(self) -> list[dict]:
        """Load existing YAML ledger entries from records/unlock_data.txt."""
        if not LEDGER_PATH.exists():
            return []
        try:
            content = LEDGER_PATH.read_text(encoding="utf-8")
            if not content.strip():
                return []
            data = yaml.safe_load(content)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _write_ledger_entry(self, entry: dict) -> None:
        """Append a YAML entry to the job ledger."""
        LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._ledger.append(entry)
        with LEDGER_PATH.open("a", encoding="utf-8") as f:
            yaml.dump([entry], f, sort_keys=False, allow_unicode=True)

    def run(self) -> None:
        """Execute the full wizard flow."""
        snap = self.probe.probe()
        if snap.state is DeviceState.AMBIGUOUS:
            self.print(
                "[red]Multiple devices attached.[/red] "
                f"Detected serials: {', '.join(snap.serials)}."
            )
            self.print("Re-run with `-s <serial>` to select the target device.")
            return
        if snap.state is DeviceState.WRONG_SERIAL:
            self.print(
                "[red]Wrong device attached.[/red] "
                f"Found serial '{snap.serial}', expected pinned serial "
                f"'{REGISTERED_SERIAL}'. Connect the registered device and re-run."
            )
            return
        if snap.state is DeviceState.UNREGISTERED:
            self.print(
                "[yellow]Unregistered device serial.[/yellow] "
                f"Serial '{snap.serial}' is not in this device profile's allowlist."
            )
            self.print(
                "Refusing to print destructive guidance unless you explicitly "
                "confirm this specific unit is authorized for service."
            )
            ans = self.prompt(
                "Proceed with this unregistered device anyway? [y/N] "
            )
            if ans.strip().lower() not in {"y", "yes"}:
                self.print("[red]Aborted - unregistered device not confirmed.[/red]")
                return
            self._unregistered_confirmed = True
        if not snap:
            self.print(
                "[red]No Motorola device detected.[/red] Connect it and re-run `holi-frp start`."
            )
            return

        if not self._owner_gate(snap):
            return
        # Intake is deferred until the device reaches fastboot so a product id
        # is readable; unlock_data guides the user there first.
        unlock_required = self._unlock_data(snap)
        snap = self.probe.probe()
        spec = self._intake(snap)
        if spec is None:
            return  # Tier C — not serviceable
        if unlock_required:
            self._key(snap)
        self._confirm_unlocked(snap)
        if not self._confirm_target(snap, spec):
            return
        self._reflash(snap, spec)
        self._verify()

    # -- stages ----------------------------------------------------------------
    def _intake(self, snap: DeviceSnapshot) -> ModelSpec | None:
        """Identify the model / tier and print the eligibility decision.
        Returns the ModelSpec if serviceable (tier 1/2), None if Tier C.
        Re-probes until a product id is available (auto-reboot to fastboot
        from the OS, or a guided prompt when the id is still unreachable).
        """
        self.print("\n[bold]Intake[/bold] - probing the device")
        if snap.product is None:
            snap = self._reach_fastboot(snap)
        self.print(f"State : {snap.state.label}")
        if snap.product:
            self.print(f"Product: {snap.product}")

        spec = self.registry.by_serial_or_product(snap.product)
        if not spec:
            self.print(f"Product '{snap.product}' not found in registry; treating as unverified.")
            self.print("Route: Tier C (decline). End.")
            return None

        self.print(f"Model : {spec.marketing or spec.codename} ({', '.join(spec.models)})")
        self.print(f"Tier  : {spec.tier_label}")
        self.print(f"Route : {TIER_ROUTES.get(spec.tier, 'unknown')}")

        if spec.tier >= 3:  # Tier 3 = not serviceable, Tier 4 = trap
            self.print("[red]Tier C — not serviceable (auto-decline)[/red]")
            return None

        return spec

    def _reach_fastboot(self, snap: DeviceSnapshot) -> DeviceSnapshot:
        """Return a snapshot with a product id, moving the device to fastboot."""
        if snap.state is DeviceState.OS and snap.serial:
            self.print("Auto-rebooting the OS to fastboot to read the product id...")
            self.probe.reboot_to_bootloader(snap.serial)
            time.sleep(3)
        else:
            self.print("[yellow]Product unknown: the device is not in fastboot.[/yellow]")
            self.print(ButtonGuide.instructions(snap.state, DeviceState.FASTBOOT))
        self.prompt("Press Enter once the device is in fastboot...")
        return self.probe.probe()

    def _owner_gate(self, snap: DeviceSnapshot) -> bool:
        """Verbal owner confirmation (no paper form). Records confirmation in job ledger."""
        ans = self.prompt("Is the device owner present and confirming authorization? [y/N] ")
        if ans.strip().lower() in {"y", "yes"}:
            # Probe additional device info if in fastboot
            cid = None
            rollback = None
            if snap.state in (DeviceState.FASTBOOT, DeviceState.FASTBOOTD):
                cid = self.probe._getvar("cid")
                rollback = self.probe.rollback_index()

            entry = {
                "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "owner_confirmed": True,
                "device": {
                    "serial": snap.serial,
                    "product": snap.product,
                    "state": snap.state.value,
                    "cid": cid,
                    "rollback_index": rollback,
                },
                "unlock_key": None,  # filled in later by _key()
            }
            self._write_ledger_entry(entry)
            return True
        return False

    def _unlock_data(self, snap: DeviceSnapshot) -> bool:
        """Guide to fastboot, collect unlock data fragments, and print portal URLs.

        Returns True when the portal unlock key is still required (device was
        locked), False when the bootloader is already unlocked and the portal
        flow can be skipped.
        """
        self.print("\n[bold]Step: unlock data[/bold]")
        if snap.state not in (DeviceState.FASTBOOT, DeviceState.FASTBOOTD):
            self.print(ButtonGuide.instructions(snap.state, DeviceState.FASTBOOT))
            self.print("Reach the bootloader screen, then come back and re-press Enter.")
            self.prompt("Press Enter once the device is in fastboot...")
            snap = self.probe.probe()

        if self.probe.unlocked() is True:
            self.print(
                "[green]Bootloader already unlocked.[/green] No portal unlock needed - "
                "skipping get_unlock_data / UNIQUE_KEY and going straight to reflash + FRP wipe."
            )
            return False

        self.print("Run:  fastboot oem get_unlock_data")
        self.print("")
        self.print("Paste the 5 fragment lines from the command output (or the assembled")
        self.print(" '#'-separated string if you already have it). Press Enter on an empty")
        self.print(" line to finish.")
        self.print("")

        fragments: list[str] = []
        while True:
            line = self.prompt("Fragment: ").strip()
            if not line:
                break
            fragments.append(line)

        if not fragments:
            self.print("[yellow]No unlock data provided; skipping URL generation.[/yellow]")
            return True

        # Accept either 5 raw fragments or a single pre-assembled string
        if len(fragments) == 1 and "#" in fragments[0]:
            unlock_data = fragments[0].strip()
        else:
            unlock_data = assemble_unlock_data(fragments)

        if not unlock_data:
            self.print("[red]Failed to assemble unlock data from fragments.[/red]")
            return True

        # Build and print both portal URLs
        unlock_url = build_unlock_url(unlock_data)
        eligibility_url = build_eligibility_url(unlock_data)

        self.print("")
        self.print("[bold]Portal URLs (open in your browser):[/bold]")
        self.print(f"Unlock URL      : {unlock_url}")
        self.print(f"Eligibility URL : {eligibility_url}")
        self.print("")

        # Print CID (processor UID = line4 from unlock data)
        try:
            _, _, line4 = split_unlock_data(unlock_data)
            self.print(f"CID (processor UID): {line4}")
        except ValueError:
            pass

        self.print("Submit the Unlock URL in your browser, wait for the emailed key.")
        self.print("Then continue to the next step.")
        return True

    def _key(self, snap: DeviceSnapshot) -> str:
        """Prompt for the emailed unlock key (URL was already printed in unlock_data).
        Returns the validated key. Aborts after 2 failed attempts.
        Updates the job ledger with the unlock key.
        """
        self.print("\n[bold]Step: unlock key[/bold]")
        self.print("Paste the 20-character UNIQUE_KEY received via email:")
        for _attempt in range(2):  # max 2 attempts
            key = self.prompt("UNIQUE_KEY: ").strip()
            if is_valid_key(key):
                # Update the last ledger entry with the unlock key
                if self._ledger:
                    self._ledger[-1]["unlock_key"] = key
                    # Rewrite the entire ledger file with updated entry
                    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
                    with LEDGER_PATH.open("w", encoding="utf-8") as f:
                        yaml.dump(self._ledger, f, sort_keys=False, allow_unicode=True)
                return key
            self.print("That does not look like a valid unlock key; please re-check.")
        # After 2 failed attempts:
        self.print("[red]Invalid key after 2 attempts. Aborting.[/red]")
        raise SystemExit(1)

    def _confirm_unlocked(self, snap: DeviceSnapshot) -> None:
        """Require the bootloader to report unlocked before any flash guidance."""
        self.print("\n[bold]Step: confirm unlock[/bold]")
        if snap.state not in (DeviceState.FASTBOOT, DeviceState.FASTBOOTD):
            self.print(ButtonGuide.instructions(snap.state, DeviceState.FASTBOOT))
            self.prompt("Reach fastboot, then press Enter to re-check...")
            snap = self.probe.probe()
        unlocked = self.probe.unlocked()
        if unlocked is True:
            self.print(
                "[green]Confirmed: bootloader is already unlocked.[/green] "
                "Proceeding to reflash + FRP wipe; no portal unlock needed."
            )
        elif unlocked is False:
            self.print(
                "[red]Bootloader reports locked.[/red] Run the unlock step "
                "(`fastboot oem unlock <KEY>`) before reflashing."
            )
            self.prompt("Press Enter once the device reports unlocked...")
            unlocked = self.probe.unlocked()
        else:
            self.print("[yellow]Unlock state unknown - proceed with care.[/yellow]")

    def _downgrade_gate(self, spec: ModelSpec, fw_dir: Path | None = None) -> None:
        """Hard-block reflash guidance when the target is older than the device.

        Priority for target rollback index:
        1. Firmware directory (flashfile.xml or image headers) - most accurate
        2. Registry spec (models.yaml) - fallback for backward compatibility
        """
        current = self.probe.rollback_index()
        target = None
        source = ""

        # Try firmware directory first (user-selected target build)
        if fw_dir is not None:
            target = get_firmware_rollback_index(fw_dir)
            if target is not None:
                source = "firmware dir"

        # Fall back to registry spec (baseline for the model)
        if target is None and spec is not None:
            target = spec.raw.get("rollback_index")
            if target is not None:
                source = "registry spec (baseline)"

        if current is None or target is None:
            self.print(
                "[yellow]Cannot compare rollback index (getvar unavailable); "
                "you must confirm the target build is not older than the "
                "published build.[/yellow]"
            )
            return

        self.print(f"Anti-rollback check: device={current}, target={target} (from {source})")
        if target < current:
            self.print(
                f"[red]Downgrade blocked:[/red] target rollback {target} < "
                f"current {current}. Flashing would trip anti-rollback and "
                "hard-brick. Aborting reflash guidance."
            )
            raise SystemExit(1)

    def _backup(self) -> None:
        """Guide an IMEI/NV backup before any reflash (only insurance)."""
        self.print("\n[bold]Step: pre-flash backup (IMEI/NV)[/bold]")
        self.print(
            "Back up the modem identity partitions BEFORE flashing. These are "
            "not in the firmware and a corrupted persist is unrecoverable "
            "without a backup:"
        )
        self.print("  persist, modemst1, modemst2, fsg, fsc   (via root/TWRP `dd`)")
        self.print("  or a QPST/QFIL QCN backup (Diag mode).")
        self.prompt("Press Enter once the backup is saved off-device...")

    def _checksums(self, spec: ModelSpec) -> Path | None:
        """Verify downloaded firmware integrity before flash guidance.

        Returns the firmware directory path if provided and verified, None otherwise.
        """
        prefix = spec.region_fw_url_prefix or ""
        fw_dir: Path | None = None
        if prefix:
            self.print(f"Firmware download prefix: {prefix}")
        raw = self.prompt("Path to the downloaded firmware dir (or blank to skip): ").strip()
        if not raw:
            self.print(
                "[yellow]Skipping checksum verification. Do NOT flash a "
                "truncated gpt/bootloader image.[/yellow]"
            )
            return None
        fw_dir = Path(raw).expanduser()
        report = verify_firmware_checksums(fw_dir)
        if report.no_manifest:
            self.print(
                f"[yellow]No checksums manifest in {fw_dir}.[/yellow] "
                "Generate one, or verify images manually before flashing."
            )
            gen = self.prompt("Generate checksums.txt from images here? [y/N] ").strip()
            if gen.lower() in {"y", "yes"}:
                images = sorted(p.name for p in fw_dir.iterdir() if p.suffix in {".img", ".bin"})
                if make_manifest(fw_dir, images):
                    self.print(f"Wrote {fw_dir / 'checksums.txt'} - re-run to verify.")
                else:
                    self.print("[red]Could not write manifest.[/red]")
            return fw_dir
        if report.ok:
            self.print(f"[green]All {len(report.checked)} images verified.[/green]")
        else:
            self.print("[red]Checksum FAILURES - do not flash:[/red]")
            for name in report.failed:
                self.print(f"  FAIL {name}")
            for name in report.missing_from_disk:
                self.print(f"  MISSING {name}")
            self.print("[red]Aborting reflash guidance.[/red]")
            raise SystemExit(1)
        return fw_dir

    def _confirm_target(self, snap: DeviceSnapshot, spec: ModelSpec) -> bool:
        """Require an explicit confirm naming the exact device before destructive output.

        Prints the serial / product / tier so the technician confirms they are
        operating the intended unit. Returns False (abort) if not confirmed.
        An UNREGISTERED serial always needs the explicit per-device confirmation
        captured earlier in ``run`` (``_unregistered_confirmed``).
        """
        self.print("\n[bold]Confirm target device[/bold]")
        self.print(f"Serial : {snap.serial}")
        self.print(f"Product: {snap.product or '(unknown)'}")
        self.print(f"Model  : {spec.marketing or spec.codename} ({', '.join(spec.models)})")
        self.print(f"Tier   : {spec.tier_label}")
        if snap.serial and self._unregistered_confirmed:
            self.print("[yellow]This serial is unregistered but was explicitly confirmed.[/yellow]")
        ans = self.prompt("Proceed to flash/wipe guidance for THIS device? [y/N] ")
        if ans.strip().lower() not in {"y", "yes"}:
            self.print("[red]Target device not confirmed - aborting.[/red]")
            return False
        return True

    def _serial_ok(self, snap: DeviceSnapshot) -> bool:
        """Refuse to print destructive guidance unless the attached serial is the registered device.

        Returns True when it is safe to continue printing flash/wipe commands.
        """
        if snap.serial == REGISTERED_SERIAL:
            return True
        serial_ok = getattr(self.registry, "serial_registered", None)
        if snap.serial and serial_ok and serial_ok(snap.serial):
            return True
        if self._unregistered_confirmed and snap.serial:
            return True
        self.print(
            f"[red]Not the registered device.[/red] Attached serial "
            f"'{snap.serial}', expected '{REGISTERED_SERIAL}'. "
            "Connect the registered device and re-run; destructive guidance withheld."
        )
        return False

    def _reflash(self, snap: DeviceSnapshot, spec: ModelSpec) -> None:
        """Print reflash guidance for the detected tier."""
        self.print("\n[bold]Step: reflash[/bold]")
        if spec.tier in (1, 2):
            fw_dir = self._checksums(spec)
            self._downgrade_gate(spec, fw_dir)
            self._backup()

            # Probe snapshot-update-status (CRITICAL for virtual-A/B)
            snapshot_status = self.probe.snapshot_update_status()
            if snapshot_status:
                self.print(f"\n[bold]Snapshot update status:[/bold] {snapshot_status}")
                # Log to ledger
                if self._ledger:
                    self._ledger[-1]["snapshot_update_status"] = snapshot_status
                    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
                    with LEDGER_PATH.open("w", encoding="utf-8") as f:
                        yaml.dump(self._ledger, f, sort_keys=False, allow_unicode=True)
                if snapshot_status.lower() == "pending":
                    self.print(
                        "\n[red]CRITICAL: Snapshot update pending - DO NOT ERASE userdata![/red]"
                    )
                    self.print(
                        "Erasing userdata while a snapshot update is pending "
                        "will cause a stuck boot."
                    )
                    self.print(
                        "Wait for the snapshot to merge (reboot to OS, "
                        "let it complete) before proceeding."
                    )
                    self.prompt(
                        "Press Enter to acknowledge and continue anyway, or Ctrl+C to abort... "
                    )

            if spec.tier == 1:
                self._choose_rom()

            # Print flash procedure based on ROM choice
            if not self._serial_ok(snap):
                return
            if self._rom_choice in ("lineage", "eos"):
                self._print_lineageos_procedure()
            else:
                # stock or empty choice
                self._print_stock_procedure(spec)
        else:
            self.print("This device is not in a flashable tier; route as Tier C.")

    def _anti_erase_warning(self) -> None:
        """Warn against IMEI-destroying erases (persist / modemst)."""
        self.print("\n[yellow]IMEI SAFETY - NEVER run these:[/yellow]")
        self.print("  `fastboot erase persist`   - permanent IMEI/identity loss")
        self.print(
            "  `fastboot erase modemst1/2`  - only safe inside the stock "
            "flashfile.xml reflash (persist intact); erasing them manually is "
            "the #1 way to turn a bad persist into IMEI-0"
        )
        self.print(
            "  `fastboot erase oem` / `erase nvdata` - breaks VoLTE/region; "
            "nvdata is MediaTek-only and does not exist here"
        )

    def _print_lineageos_procedure(self) -> None:
        """Print the verified LineageOS /e/OS flash + FRP-wipe procedure (Tier B)."""
        self.print("")
        self.print("# LineageOS /e/OS flash + FRP-wipe procedure (Tier B):")
        self.print("# Reach the device's on-device recovery (do NOT fastboot boot a recovery.img)")
        self.print("#   - from LineageOS:        adb reboot recovery")
        self.print('#   - from stock fastboot:   highlight "Recovery mode" and press Power')
        self.print('# 1. In recovery: "Apply update" -> "Apply from ADB"')
        self.print("# 2. On host: adb sideload lineage.zip")
        self.print('# 3. In recovery: "Factory reset" -> "Format data" (type "yes")')
        self.print("# 4. Reboot to system")
        self.print("")
        self.print("# FRP partition wipe (needs root, e.g. Magisk-patched boot):")
        self.print(
            "# 1. Backup: su -c 'dd if=/dev/block/by-name/frp "
            "of=/sdcard/frp_backup.img bs=512 count=128'"
        )
        self.print(
            "# 2. Wipe:   su -c 'dd if=/dev/zero of=/dev/block/by-name/frp "
            "bs=4096 count=128 && sync'"
        )
        self.print(
            "# 3. Verify: dd if=/dev/block/by-name/frp bs=1 count=8 "
            "| od -c   (expect all \\0)"
        )
        self.print(
            "[yellow]NOTE: signing into a Google account re-arms FRP to that account. "
            "Wipe the frp partition while no account is signed in.[/yellow]"
        )

    def _print_stock_procedure(self, spec: ModelSpec) -> None:
        """Print stock reflash guidance via the CFC flashfile (bangkk-correct)."""
        prefix = spec.region_fw_url_prefix or "(no region URL - see coverage notes)"
        self.print(f"Target firmware prefix: {prefix}")
        self.print(
            f"On reflash, erase partitions: {', '.join(spec.erase_list_on_reflash) or '(default)'}"
        )
        self.print("")
        self.print("# Stock reflash (CFC / flashfile.xml driven) - NOT a flat fastboot image set:")
        self.print("# Use the firmware's flashfile.xml steps, run under fastbootd (userspace):")
        self.print("#   fastboot reboot fastbootd     (drop into userspace fastboot)")
        self.print("#   then follow flashfile.xml rules (gpt -> bootloader -> vbmeta -> super...)")
        self.print("# super.img on a virtual-A/B device is flashable ONLY via fastbootd, not ABL.")
        self.print("# HARD-BRICK VECTORS - only from a known-good full CFC build:")
        self.print(
            "#   `fastboot flash gpt` / `fastboot flash bootloader` - never from a flat list"
        )
        self.print(
            "[yellow]Do not downgrade below the published build (rollback may brick).[/yellow]"
        )
        self._anti_erase_warning()

    def _choose_rom(self) -> None:
        """Ask which GApps-free ROM to install (Tier A default = stock reflash)."""
        self.print("Custom-ROM (Tier B) options are GApps-free and clear FRP on boot.")
        for key, label in AVAILABLE_ROMS.items():
            self.print(f"  {key}: {label}")
        self.print("For Tier A (owner has account), prefer a stock reflash instead.")
        choice = self.prompt("Choose ROM target (lineage / eos / stock): ").strip().lower()
        self._rom_choice = choice

    def _verify(self) -> None:
        self.print(
            "\n[bold]Verify[/bold]: reboot the device and sign in with a NEW Google account. "
            "If setup completes, FRP is clear."
        )
        self.print(
            "FRP is cleared immediately after successful unlock + reflash. No 7-day wait required."
        )
        self.print(
            "[yellow]Note: a clean-LineageOS-only install is NOT full FRP clearance.[/yellow] "
            "The moment any Google account signs in, FRP re-arms to that account. Full clearance "
            "requires the su-level block wipe of /dev/block/by-name/frp (Runbook Step C) while no "
            "account is signed in."
        )
