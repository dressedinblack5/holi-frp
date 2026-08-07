"""Device state autodetection for the holi-frp wizard.

Detects which of the known Motorola physical states the device is currently
in, by probing the ``adb``/``fastboot`` binaries. Then prints the exact
physical button sequence to move the device to a target state.

The tool is *stateless*: every step re-probes the device fresh.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from enum import StrEnum

# Registered target unit: the reference serial the workflow was authorized for.
# For a multi-device shop the *set* of registered serials is supplied per-probe
# (typically by the registry); ``REGISTERED_SERIAL`` is kept as the hard fallback
# used when calling code pins a single known-good unit (e.g. the CLI default).
REGISTERED_SERIAL = "ZY32HTHCBZ"


class DeviceState(StrEnum):
    """Logical device state the wizard reasons about."""

    ABSENT = "absent"  # no Motorola found at all
    OS = "os"  # booted into Android / LineageOS (adb 'device')
    UNAUTHORIZED = "unauthorized"  # RSA key not yet accepted (adb 'unauthorized')
    RECOVERY = "recovery"  # custom/stock recovery (adb 'recovery')
    SIDELOAD = "sideload"  # OTA sideload mode (adb 'sideload')
    FASTBOOT = "fastboot"  # AP fastboot / bootloader (fastboot 'fastboot')
    FASTBOOTD = "fastbootd"  # userspace fastboot for super/logical partitions
    AMBIGUOUS = "ambiguous"  # more than one device attached; must -s <serial>
    UNKNOWN = "unknown"  # offline / transitional
    WRONG_SERIAL = "wrong_serial"  # attached serial fails a hard serial pin; do not proceed
    UNREGISTERED = "unregistered"  # attached serial is not in the registered allowlist

    @property
    def label(self) -> str:
        return {
            DeviceState.ABSENT: "No Motorola device detected",
            DeviceState.OS: "Booted to Android (adb device)",
            DeviceState.UNAUTHORIZED: "adb unauthorized (allow the prompt on screen)",
            DeviceState.RECOVERY: "Booted to recovery",
            DeviceState.SIDELOAD: "Recovery in ADB sideload mode",
            DeviceState.FASTBOOT: "Bootloader / AP Fastboot",
            DeviceState.FASTBOOTD: "Fastbootd (userspace fastboot)",
            DeviceState.AMBIGUOUS: "Multiple devices attached - require -s <serial>",
            DeviceState.UNKNOWN: "Unknown / transitional (offline)",
            DeviceState.WRONG_SERIAL: "Attached serial != pinned serial (refusing to proceed)",
            DeviceState.UNREGISTERED: "Attached serial not in this device profile's allowlist",
        }[self]


@dataclass
class DeviceSnapshot:
    """A captured view of what the device looks like right now."""

    state: DeviceState
    adb_state: str | None  # raw adb state token (device/unauthorized/...)
    fastboot_state: str | None  # raw fastboot state token
    serial: str | None
    product: str | None  # from fastboot 'getvar product'
    serials: list[str] = field(default_factory=list)  # all attached serials (multi)

    def __bool__(self) -> bool:
        return self.state not in (
            DeviceState.ABSENT,
            DeviceState.AMBIGUOUS,
            DeviceState.WRONG_SERIAL,
        )


def _run_binary(binary: str, args: list[str], timeout: float = 8.0) -> str:
    """Run ``binary`` and return combined output, or ``""`` on any error."""
    try:
        proc = subprocess.run(
            [binary, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return (proc.stdout or "") + "\n" + (proc.stderr or "")
    except (OSError, subprocess.TimeoutExpired, subprocess.CalledProcessError):
        return ""


class DeviceProbe:
    """Probes the attached device and derives its current ``DeviceState``."""

    ADB_STATES = {"device", "recovery", "sideload", "unauthorized", "offline", "bootloader"}
    FASTBOOT_STATES = {"fastboot", "fastbootd", "udp", "oem"}
    _GETVAR_RE = re.compile(r"^\s*\(?(?:bootloader)\)?\s*([a-z0-9_-]+):\s*(.+?)\s*$", re.IGNORECASE)

    def __init__(
        self,
        adb: str = "adb",
        fastboot: str = "fastboot",
        serial: str | None = None,
        registered_serial: str | None = None,
        registered_serials: set[str] | None = None,
    ) -> None:
        self.adb = adb
        self.fastboot = fastboot
        self.serial = serial  # -s <serial>; None = single-device assumption
        self.registered_serial = registered_serial  # hard pin: any other serial -> WRONG_SERIAL
        self.registered_serials = registered_serials  # allowlist -> else UNREGISTERED
        self._adb_available = shutil.which(adb) is not None
        self._fb_available = shutil.which(fastboot) is not None

    def adb_devices(self) -> list[tuple[str, str]]:
        """Return (serial, state) pairs from ``adb devices``, filtered by -s."""
        if not self._adb_available:
            return []
        out = _run_binary(self.adb, ["devices"])
        devices: list[tuple[str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("*") or line.startswith("List") or not line:
                continue
            parts = line.split()
            if parts:
                serial = parts[0]
                state = parts[1] if len(parts) > 1 else "unknown"
                if self.serial and serial != self.serial:
                    continue
                devices.append((serial, state))
        return devices

    def fastboot_devices(self) -> list[tuple[str, str]]:
        """Return (serial, state) pairs from ``fastboot devices``, filtered by -s."""
        if not self._fb_available:
            return []
        out = _run_binary(self.fastboot, ["devices"])
        result: list[tuple[str, str]] = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                serial = parts[0]
                state = parts[1]
                if self.serial and serial != self.serial:
                    continue
                result.append((serial, state))
        return result

    def _registration_state(self, serial: str | None) -> DeviceState | None:
        """Classify a serial against the pin/allowlist policies.

        Returns None when the serial is accepted, or a DeviceState override
        that must be returned instead of the detected logical state:
        ``WRONG_SERIAL`` when a hard pin is set and the serial differs,
        ``UNREGISTERED`` when no pin is set but an allowlist excludes it.
        """
        if serial is None:
            return None
        if self.registered_serial is not None:
            if serial == self.registered_serial:
                return None
            return DeviceState.WRONG_SERIAL
        if self.registered_serials is not None and serial not in self.registered_serials:
            return DeviceState.UNREGISTERED
        return None

    def probe(self) -> DeviceSnapshot:
        """Probe the device and return its current logical state.

        Falls back to ``DeviceState.AMBIGUOUS`` when more than one distinct
        device is present and no ``-s <serial>`` is set, instead of silently
        picking one (which could flash the wrong device).
        """
        adb_list = self.adb_devices()
        fb_list = self.fastboot_devices()

        all_serials = sorted({s for s, _ in fb_list} | {s for s, _ in adb_list})
        if len(all_serials) > 1:
            return DeviceSnapshot(
                DeviceState.AMBIGUOUS, None, None, None, None, serials=all_serials
            )

        serial: str | None = None
        product: str | None = None
        adb_state: str | None = None
        fb_state: str | None = None

        # Fastboot transport takes precedence when present (most decisive signal).
        if fb_list:
            serial = fb_list[0][0]
            fb_state = fb_list[0][1].lower()
            product = self.fb_product()
            override = self._registration_state(serial)
            if override is not None:
                return DeviceSnapshot(override, None, fb_state, serial, product)
            if fb_state == "fastbootd":
                return DeviceSnapshot(DeviceState.FASTBOOTD, adb_state, fb_state, serial, product)
            return DeviceSnapshot(DeviceState.FASTBOOT, adb_state, fb_state, serial, product)

        # Only adb side (or nothing).
        if adb_list:
            serial = adb_list[0][0]
            adb_state = adb_list[0][1].lower()
            # Best-effort product id from adb (OS / some recovery states).
            product = self._adb_product(serial) if adb_state == "device" else None
            override = self._registration_state(serial)
            if override is not None:
                return DeviceSnapshot(override, adb_state, None, serial, product)
            if adb_state == "device":
                state = DeviceState.OS
            elif adb_state == "unauthorized":
                state = DeviceState.UNAUTHORIZED
            elif adb_state == "sideload":
                state = DeviceState.SIDELOAD
            elif adb_state == "recovery":
                state = DeviceState.RECOVERY
            else:  # offline / transitional
                state = DeviceState.UNKNOWN
            return DeviceSnapshot(state, adb_state, fb_state, serial, product)

        return DeviceSnapshot(DeviceState.ABSENT, None, None, None, None)

    def _adb_product(self, serial: str) -> str | None:
        """Best-effort product id via adb (``ro.product.device``), or None.

        Works while the device is booted to the OS (and in some recovery
        states) where fastboot getvar is unavailable. Returns None if adb is
        absent or the prop is empty.
        """
        if not self._adb_available:
            return None
        out = _run_binary(self.adb, ["-s", serial, "shell", "getprop", "ro.product.device"])
        return out.strip() or None

    def reboot_to_bootloader(self, serial: str | None = None) -> None:
        """Ask the device to reboot to the bootloader (best-effort, OS state)."""
        target = serial or self.serial
        if not (self._adb_available and target):
            return
        _run_binary(
            self.adb,
            ["-s", target, "reboot", "bootloader"],
            timeout=6.0,
        )

    def _getvar(self, key: str) -> str | None:
        """Return the value of a single fastboot getvar key, or None on error.

        Strictly matches a ``(bootloader) <key>: <value>`` line so a fuzzy
        multi-token response can't be mis-parsed into a wrong value.
        """
        if not self._fb_available:
            return None
        out = _run_binary(self.fastboot, ["getvar", key], timeout=6.0)
        needle = key.lower()
        for line in out.splitlines():
            m = self._GETVAR_RE.match(line.strip())
            if not m:
                continue
            if m.group(1).lower() == needle:
                return m.group(2).strip()
        return None

    def fb_product(self) -> str | None:
        """Read the ``product`` getvar exactly (P2: exact key, not substring)."""
        return self._getvar("product")

    def unlocked(self) -> bool | None:
        """Return True if bootloader is unlocked, False if locked, None if unknowable.

        Prefers the ``securestate`` key (``flashing_unlocked`` = unlocked) and
        falls back to ``unlocked: yes``.
        """
        state = self._getvar("securestate")
        if state is not None:
            return "unlocked" in state.lower()
        unlocked = self._getvar("unlocked")
        if unlocked is not None:
            return unlocked.strip().lower() == "yes"
        return None

    def rollback_index(self) -> int | None:
        """Return a monotonic rollback/anti-downgrade index, or None if unavailable.

        The exact getvar key differs across bootloaders (``version-bootloader``
        on many UEFI Moto, ``rollback_index`` on others); returns the first key
        that parses as an integer build token.
        """
        for key in ("rollback_index", "version-boot", "version-bootloader"):
            val = self._getvar(key)
            if val:
                digits = "".join(c for c in val if c.isdigit())
                if digits:
                    return int(digits)
        return None

    def snapshot_update_status(self) -> str | None:
        """Return the snapshot-update-status getvar value, or None if unavailable.

        Critical for virtual-A/B devices: if a snapshot update is pending,
        erasing userdata can cause a stuck boot. The value is typically
        'pending', 'none', or 'merged'.
        """
        return self._getvar("snapshot-update-status")


class ButtonGuide:
    """Maps how to move between the known Motorola physical device states.

    These are the canonical key sequences for the MBM-3.x-uefi (Tier 1) family
    typified by bangkk. Tier 2 (legacy aboot) may differ and the wizard can
    special-case it.
    """

    # Templates; {from_state} / {to_state} placeholder for clarity.
    TO_BOOTLOADER = (
        "Power the phone off, then hold **Volume Down + Power** until the "
        "**AP Fastboot / bootloader** screen appears (release when it shows)."
    )
    TO_RECOVERY = (
        "Power off the device. Hold **Volume Down + Power** to reach AP "
        "Fastboot, then use **Volume keys** to highlight **Recovery mode** "
        "and press **Power** to confirm."
    )
    OS_TO_FASTBOOT = "In the OS, run `adb reboot bootloader` (works from the terminal)."
    FASTBOOT_TO_RECOVERY = (
        "On the AP Fastboot screen, use the **Volume keys** to highlight "
        "**Recovery mode**, then press **Power**."
    )
    SIDELOAD_INSTRUCTION = (
        "In recovery, choose **Apply update**, then **Apply from ADB**. "
        "The screen will show that it is waiting for a sideload."
    )

    @staticmethod
    def instructions(from_state: DeviceState, to_state: DeviceState) -> str:
        """Return human-readable button sequence to move between states."""
        pairs = {
            (DeviceState.OS, DeviceState.FASTBOOT): ButtonGuide.OS_TO_FASTBOOT,
            (DeviceState.ABSENT, DeviceState.FASTBOOT): ButtonGuide.TO_BOOTLOADER,
            (DeviceState.ABSENT, DeviceState.RECOVERY): ButtonGuide.TO_RECOVERY,
            (DeviceState.OS, DeviceState.RECOVERY): ButtonGuide.TO_RECOVERY,
            (DeviceState.RECOVERY, DeviceState.FASTBOOT): ButtonGuide.FASTBOOT_TO_RECOVERY,
            (DeviceState.FASTBOOT, DeviceState.RECOVERY): ButtonGuide.FASTBOOT_TO_RECOVERY,
            (DeviceState.RECOVERY, DeviceState.SIDELOAD): ButtonGuide.SIDELOAD_INSTRUCTION,
        }
        return pairs.get(
            (from_state, to_state),
            f"Reach **{to_state.label}** (refer to your model's button combo; see coverage notes).",
        )
